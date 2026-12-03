/**
 * Estado del catalogo guiado:
 *   modo (Uniformes / Basicos) -> nivel -> escuela -> productos con filtros.
 * Carga las opciones al montar y los productos cada vez que cambia la seleccion.
 * Las reglas de pasos viven en services/catalog.js (guidedStep).
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { catalogApi } from '../api/catalog'
import { guidedStep, pushRecentSchool, validRecentSchools } from '../services/catalog'
import { KEYS, readJson, writeJson } from '../lib/storage'

const EMPTY_FILTERS = { tipoPrenda: null, genero: null, tipoPiezaId: null }

export function useGuidedCatalog() {
  const [mode, setModeState] = useState(null)       // 'school' | 'basics' | null
  const [nivelId, setNivelIdState] = useState(null)
  const [escuelaId, setEscuelaIdState] = useState(null)
  const [filters, setFilters] = useState(EMPTY_FILTERS)

  const [options, setOptions] = useState(null)
  const [loadingOptions, setLoadingOptions] = useState(true)
  const [products, setProducts] = useState(null)
  const [loadingProducts, setLoadingProducts] = useState(false)
  const [recents, setRecents] = useState(() => readJson(KEYS.recentSchools) ?? [])

  useEffect(() => {
    catalogApi.guidedOptions()
      .then(setOptions)
      .catch(() => {})
      .finally(() => setLoadingOptions(false))
  }, [])

  useEffect(() => {
    if (!mode || (mode === 'school' && !escuelaId)) { setProducts(null); return }

    let alive = true
    setLoadingProducts(true)
    catalogApi.guidedProducts({
      mode,
      escuela_id: escuelaId,
      tipo_prenda: filters.tipoPrenda,
      genero: filters.genero,
      tipo_pieza_id: filters.tipoPiezaId,
    })
      .then(data => { if (alive) setProducts(data) })
      .catch(() => {})
      .finally(() => { if (alive) setLoadingProducts(false) })
    return () => { alive = false }
  }, [mode, escuelaId, filters])

  // Cada nivel de la ruta limpia lo que cuelga de el.
  const setMode = useCallback((m) => {
    setModeState(m); setNivelIdState(null); setEscuelaIdState(null); setFilters(EMPTY_FILTERS)
  }, [])
  const setNivelId = useCallback((id) => {
    setNivelIdState(id); setEscuelaIdState(null); setFilters(EMPTY_FILTERS)
  }, [])
  const setEscuelaId = useCallback((id) => {
    setEscuelaIdState(id); setFilters(EMPTY_FILTERS)
  }, [])

  // Recuerda la escuela elegida para ofrecerla a un toque la proxima vez.
  const rememberSchool = useCallback((entry) => {
    setRecents(prev => {
      const next = pushRecentSchool(prev, entry)
      writeJson(KEYS.recentSchools, next)
      return next
    })
  }, [])

  /** Elegir escuela dentro del nivel actual (y recordarla). */
  const pickEscuela = useCallback((escuelaObj) => {
    const nivelObj = options?.niveles.find(n => n.id === nivelId)
    rememberSchool({
      nivelId, nivelNombre: nivelObj?.nombre,
      escuelaId: escuelaObj.id, escuelaNombre: escuelaObj.nombre,
    })
    setEscuelaId(escuelaObj.id)
  }, [options, nivelId, rememberSchool, setEscuelaId])

  /** Saltar directo a una escuela reciente: Uniformes -> nivel -> escuela. */
  const goToSchool = useCallback((recent) => {
    setModeState('school')
    setNivelIdState(recent.nivelId)
    setEscuelaIdState(recent.escuelaId)
    setFilters(EMPTY_FILTERS)
    rememberSchool(recent)
  }, [rememberSchool])

  // Elegir otro tipo de prenda reinicia el genero.
  const setTipoPrenda = useCallback((v) => setFilters(f => ({ ...f, tipoPrenda: v, genero: null })), [])
  const setGenero = useCallback((v) => setFilters(f => ({ ...f, genero: v })), [])
  const setTipoPiezaId = useCallback((v) => setFilters(f => ({ ...f, tipoPiezaId: v })), [])

  const nivel = useMemo(() => options?.niveles.find(n => n.id === nivelId), [options, nivelId])
  const escuela = useMemo(() => nivel?.escuelas.find(e => e.id === escuelaId), [nivel, escuelaId])
  const step = guidedStep({ mode, nivelId, escuelaId })
  const recentSchools = useMemo(() => validRecentSchools(recents, options), [recents, options])

  // Migas: tocar una abre ese punto de la ruta; la ultima es donde estas.
  const crumbs = useMemo(() => {
    if (!mode) return []
    const items = [{ label: mode === 'school' ? 'Uniformes' : 'Básicos', onClick: mode === 'school' ? () => setNivelId(null) : null }]
    if (mode === 'school' && nivel) items.push({ label: nivel.nombre, onClick: () => setEscuelaId(null) })
    if (mode === 'school' && escuela) items.push({ label: escuela.nombre, onClick: null })
    items[items.length - 1].onClick = null
    return items
  }, [mode, nivel, escuela, setNivelId, setEscuelaId])

  /** Sube un nivel: escuela -> lista de escuelas -> niveles -> inicio. */
  const goBack = useCallback(() => {
    if (escuelaId) setEscuelaId(null)
    else if (nivelId) setNivelId(null)
    else setMode(null)
  }, [escuelaId, nivelId, setEscuelaId, setNivelId, setMode])

  return {
    mode, step, nivel, escuela, filters, options, products, crumbs, goBack, recentSchools,
    loadingOptions, loadingProducts,
    setMode, setNivelId, setEscuelaId, pickEscuela, goToSchool,
    setTipoPrenda, setGenero, setTipoPiezaId,
  }
}
