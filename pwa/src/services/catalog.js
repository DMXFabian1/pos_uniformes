/**
 * Reglas del catalogo guiado (Uniformes escolares / Basicos).
 * Puro: sin React ni red.
 */

export const GENERO_LABEL = {
  HOMBRE: 'Niño', NINO: 'Niño',
  MUJER: 'Niña', NINA: 'Niña',
  UNISEX: 'Todos', COMPARTIDO: 'Todos', TODOS: 'Todos',
}

export const PRENDA_LABEL = { DEPORTIVO: 'Deportivo', OFICIAL: 'Oficial' }

/** Orden en que se muestran las piezas en Favoritos. Lo demas va al final. */
export const PIEZA_ORDER = ['Pantalon', 'Falda', 'Sueter', 'Camisa', 'Playera', 'Calceta', 'Malla']

/** Paso actual del flujo guiado: 'mode' -> 'nivel' -> 'escuela' -> 'products'. */
export function guidedStep({ mode, nivelId, escuelaId }) {
  if (!mode) return 'mode'
  if (mode === 'school' && !nivelId) return 'nivel'
  if (mode === 'school' && !escuelaId) return 'escuela'
  return 'products'
}

/** Agrupa variantes por color conservando el orden en que llegan. */
export function groupVariantsByColor(variantes = []) {
  const map = {}
  for (const v of variantes) {
    if (!map[v.color]) map[v.color] = []
    map[v.color].push(v)
  }
  return map
}

/** "Sin color" no se muestra como etiqueta. */
export function isVisibleColor(color) {
  return String(color ?? '').toLowerCase() !== 'sin color'
}

/**
 * Junta las familias de Basicos y Uniformes, deja solo las favoritas,
 * quita duplicados por `key` y ordena por tipo de pieza y luego por nombre.
 */
export function selectFavoriteFamilies(familyLists, favKeys) {
  const seen = new Set()
  const favs = []
  for (const list of familyLists) {
    for (const f of list ?? []) {
      if (!favKeys.has(f.key) || seen.has(f.key)) continue
      seen.add(f.key)
      favs.push(f)
    }
  }
  return favs.sort((a, b) => {
    const byPieza = piezaRank(a) - piezaRank(b)
    if (byPieza !== 0) return byPieza
    return a.nombre_base.localeCompare(b.nombre_base, 'es', { sensitivity: 'base' })
  })
}

function piezaRank(family) {
  const i = PIEZA_ORDER.indexOf(family.tipo_pieza ?? '')
  return i === -1 ? PIEZA_ORDER.length : i
}

/** Alterna una llave en un Set sin mutarlo. */
export function toggleInSet(set, key, active = !set.has(key)) {
  const next = new Set(set)
  if (active) next.add(key)
  else next.delete(key)
  return next
}

/** true si las tallas de una familia no cuestan lo mismo (se muestra precio por talla). */
export function hasMixedPrices(variantes = []) {
  return new Set(variantes.map(v => Number(v.precio_venta))).size > 1
}

export const MAX_RECENT_SCHOOLS = 4

/**
 * Escuelas consultadas recientemente (la mas nueva primero, sin repetir).
 * Una entrada: { nivelId, nivelNombre, escuelaId, escuelaNombre }.
 */
export function pushRecentSchool(recents, entry, max = MAX_RECENT_SCHOOLS) {
  if (!entry?.escuelaId) return recents
  const rest = (recents ?? []).filter(r => r.escuelaId !== entry.escuelaId)
  return [entry, ...rest].slice(0, max)
}

/** Quita escuelas recientes que ya no existen en las opciones del servidor. */
export function validRecentSchools(recents, options) {
  if (!options?.niveles) return []
  return (recents ?? []).filter(r =>
    options.niveles.some(n => n.id === r.nivelId && n.escuelas.some(e => e.id === r.escuelaId)),
  )
}
