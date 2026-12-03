/**
 * Estado del catalogo guiado:
 *   modo (Uniformes / Basicos) -> nivel -> escuela -> productos con filtros.
 * Carga las opciones al montar y los productos cada vez que cambia la seleccion.
 * Las reglas de pasos viven en services/catalog.js (guidedStep).
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { catalogApi } from '../api/catalog'
import { guidedStep } from '../services/catalog'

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

  // Elegir otro tipo de prenda reinicia el genero.
  const setTipoPrenda = useCallback((v) => setFilters(f => ({ ...f, tipoPrenda: v, genero: null })), [])
  const setGenero = useCallback((v) => setFilters(f => ({ ...f, genero: v })), [])
  const setTipoPiezaId = useCallback((v) => setFilters(f => ({ ...f, tipoPiezaId: v })), [])

  const nivel = useMemo(() => options?.niveles.find(n => n.id === nivelId), [options, nivelId])
  const escuela = useMemo(() => nivel?.escuelas.find(e => e.id === escuelaId), [nivel, escuelaId])
  const step = guidedStep({ mode, nivelId, escuelaId })

  const crumbs = useMemo(() => {
    if (!mode) return []
    const items = [{ label: mode === 'school' ? 'Uniformes' : 'Basicos', onClick: () => setMode(null) }]
    if (mode === 'school' && nivel) items.push({ label: nivel.nombre, onClick: () => setNivelId(null) })
    if (mode === 'school' && escuela) items.push({ label: escuela.nombre, onClick: () => setEscuelaId(null) })
    return items
  }, [mode, nivel, escuela, setMode, setNivelId, setEscuelaId])

  return {
    mode, step, nivel, escuela, filters, options, products, crumbs,
    loadingOptions, loadingProducts,
    setMode, setNivelId, setEscuelaId, setTipoPrenda, setGenero, setTipoPiezaId,
  }
}
