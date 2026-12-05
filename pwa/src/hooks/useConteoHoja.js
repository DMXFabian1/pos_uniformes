/**
 * Estado de una hoja de conteo abierta: lo capturado, el autoguardado por
 * prenda y el borrador en el teléfono.
 *
 * Cada prenda se sube sola 1.5 s después del último cambio. Lo que no
 * alcanzó a subir queda en localStorage (`conteoBorradorKey`) y se reintenta
 * al volver a abrir la hoja: si se va el WiFi lo más que se arriesga es lo de
 * una prenda, nunca la jornada.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { conteosApi } from '../api/conteos'
import { conteoBorradorKey, readJson, writeJson, writeItem } from '../lib/storage'
import {
  avanceLocal, capturaInicial, indexarHoja, itemsDePrenda, limpiarValor, prendasConBorrador, sumar,
} from '../services/conteo'

const AUTOGUARDADO_MS = 1500

export function useConteoHoja(jornadaId) {
  const [hoja, setHoja] = useState(null)
  const [captura, setCaptura] = useState({})
  const [estados, setEstados] = useState({})        // numero → 'sucia' | 'guardando' | 'ok' | 'error'
  const [cargando, setCargando] = useState(true)
  const [errorCarga, setErrorCarga] = useState(null)
  const [conflicto, setConflicto] = useState(null)  // { numero, conflictos: [...] }

  const capturaRef = useRef({})
  const hojaRef = useRef(null)
  const timers = useRef({})
  const enVuelo = useRef({})                       // numero → promesa del guardado en curso
  const llave = conteoBorradorKey(jornadaId)

  const indice = useMemo(() => indexarHoja(hoja), [hoja])

  const marcar = useCallback((numero, estado) => setEstados(e => ({ ...e, [numero]: estado })), [])

  const leerBorrador = useCallback(() => readJson(llave) ?? {}, [llave])
  const escribirBorrador = useCallback((b) => {
    if (Object.keys(b).length) writeJson(llave, b)
    else writeItem(llave, null)
  }, [llave])

  const prendaPorNumero = useCallback(
    (numero) => hojaRef.current?.prendas.find(p => p.numero === numero), [])

  // ── Subir una prenda ──────────────────────────────────────────────────
  const guardarPrenda = useCallback(async (numero, { reemplazar = false, soloVids = null } = {}) => {
    clearTimeout(timers.current[numero])
    const prenda = prendaPorNumero(numero)
    if (!prenda) return true
    // Si ya se está subiendo, se espera y se vuelve a mandar con lo último.
    if (enVuelo.current[numero]) await enVuelo.current[numero].catch(() => {})

    let items = itemsDePrenda(prenda, capturaRef.current)
    if (soloVids) items = items.filter(it => soloVids.has(it.variante_id))
    marcar(numero, 'guardando')

    const tarea = (async () => {
      const r = await conteosApi.guardar(jornadaId, items, { reemplazar })
      // Lo que subió y no ha vuelto a cambiar ya no es borrador.
      const b = leerBorrador()
      for (const it of items) {
        if (capturaRef.current[it.variante_id] === it.fisico) delete b[it.variante_id]
      }
      escribirBorrador(b)
      if (r?.conflictos?.length) setConflicto({ numero, conflictos: r.conflictos })
      return r
    })()
    enVuelo.current[numero] = tarea
    try {
      await tarea
      marcar(numero, 'ok')
      return true
    } catch (e) {
      marcar(numero, 'error')
      return false
    } finally {
      if (enVuelo.current[numero] === tarea) delete enVuelo.current[numero]
    }
  }, [jornadaId, prendaPorNumero, marcar, leerBorrador, escribirBorrador])

  // ── Cargar la hoja ────────────────────────────────────────────────────
  const cargar = useCallback(async () => {
    setCargando(true)
    setErrorCarga(null)
    try {
      const h = await conteosApi.hoja(jornadaId)
      const borrador = leerBorrador()
      const c = capturaInicial(h, borrador)
      hojaRef.current = h
      capturaRef.current = c
      setHoja(h)
      setCaptura(c)
      setEstados({})
      // Lo que se quedó en el teléfono sin subir, se reintenta ahora.
      for (const numero of prendasConBorrador(h, borrador)) guardarPrenda(numero)
    } catch (e) {
      setErrorCarga(e)
    } finally {
      setCargando(false)
    }
  }, [jornadaId, leerBorrador, guardarPrenda])

  useEffect(() => { cargar() }, [cargar])
  useEffect(() => () => Object.values(timers.current).forEach(clearTimeout), [])

  // ── Capturar ──────────────────────────────────────────────────────────
  const poner = useCallback((varianteId, valor) => {
    const vid = Number(varianteId)
    const ubicacion = indexarHoja(hojaRef.current).get(vid)
    if (!ubicacion) return
    const limpio = limpiarValor(valor)
    capturaRef.current = { ...capturaRef.current, [vid]: limpio }
    setCaptura(capturaRef.current)
    const b = leerBorrador()
    b[vid] = limpio
    escribirBorrador(b)
    marcar(ubicacion.numero, 'sucia')
    clearTimeout(timers.current[ubicacion.numero])
    timers.current[ubicacion.numero] = setTimeout(() => guardarPrenda(ubicacion.numero), AUTOGUARDADO_MS)
  }, [leerBorrador, escribirBorrador, marcar, guardarPrenda])

  const sumarA = useCallback((varianteId, delta) => {
    const vid = Number(varianteId)
    const antes = capturaRef.current[vid] ?? null
    poner(vid, sumar(antes, delta))
    return { antes, despues: capturaRef.current[vid] ?? null }
  }, [poner])

  // ── Conflictos con otra compañera ─────────────────────────────────────
  const quedarmeConLoMio = useCallback(async () => {
    if (!conflicto) return
    const vids = new Set(conflicto.conflictos.map(c => c.variante_id))
    setConflicto(null)
    await guardarPrenda(conflicto.numero, { reemplazar: true, soloVids: vids })
  }, [conflicto, guardarPrenda])

  const dejarLoDeElla = useCallback(() => {
    if (!conflicto) return
    const nueva = { ...capturaRef.current }
    const b = leerBorrador()
    for (const c of conflicto.conflictos) {
      nueva[c.variante_id] = limpiarValor(c.fisico_suyo)
      delete b[c.variante_id]
    }
    escribirBorrador(b)
    capturaRef.current = nueva
    setCaptura(nueva)
    setConflicto(null)
  }, [conflicto, leerBorrador, escribirBorrador])

  // ── Salir y terminar ──────────────────────────────────────────────────
  const subirTodo = useCallback(async () => {
    const pendientes = prendasConBorrador(hojaRef.current, leerBorrador())
    const resultados = await Promise.all(pendientes.map(n => guardarPrenda(n)))
    return resultados.every(Boolean)
  }, [leerBorrador, guardarPrenda])

  const terminar = useCallback(async () => {
    const r = await conteosApi.terminar(jornadaId)
    writeItem(llave, null)
    return r
  }, [jornadaId, llave])

  const avance = useMemo(() => avanceLocal(hoja, captura), [hoja, captura])

  return {
    hoja, captura, estados, avance, indice, cargando, errorCarga, conflicto,
    recargar: cargar, poner, sumarA, guardarPrenda, subirTodo, terminar,
    quedarmeConLoMio, dejarLoDeElla,
  }
}
