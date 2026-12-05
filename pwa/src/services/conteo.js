/**
 * Reglas puras de «Contar» (sin React ni red).
 *
 * Las reglas de fondo las pone la API (`/api/v1/movil/conteos`) y aquí se
 * respetan tal cual:
 *  - vacío NO es cero: `null` = «no la conté», `0` = «conté y no hay»;
 *  - el stock del sistema nunca se enseña;
 *  - nada toca el inventario hasta que el dueño revise y aplique.
 */

/** Quita acentos y mayúsculas para buscar «Jose Maria» o «josé maría» igual. */
export function normalizar(texto) {
  return String(texto ?? '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').trim()
}

/** Porcentaje entero de tallas capturadas (0 si no hay tallas). */
export function porcentaje(avance) {
  if (!avance?.tallas_total) return 0
  return Math.round((100 * avance.tallas_hechas) / avance.tallas_total)
}

/** Días desde el último conteo, o null si nunca se contó. */
function diasDe(ultimo) {
  return ultimo && ultimo.dias !== null && ultimo.dias !== undefined ? ultimo.dias : null
}

/** ¿Se contó hace menos de una semana? Sirve para avisar antes de repetir. */
export function contadaHacePoco(ultimo) {
  const d = diasDe(ultimo)
  return d !== null && d < 7
}

/**
 * Escuelas en grupos, en el orden en que conviene contarlas:
 * En proceso → Te toca → Nunca contadas → Contadas.
 * Las que la API marca `reciente` se esconden (las empleadas pidieron que una
 * ya contada no estorbe) salvo que se pida verlas todas o se esté buscando.
 * Con texto de búsqueda: un solo grupo con todo lo que coincide.
 */
export function agruparEscuelas(escuelas, { busqueda = '', verTodas = false } = {}) {
  const q = normalizar(busqueda)
  const porNombre = (a, b) => a.nombre.localeCompare(b.nombre, 'es')
  if (q) {
    const hits = escuelas.filter(e => normalizar(e.nombre).includes(q)).sort(porNombre)
    return { grupos: hits.length ? [{ clave: 'busqueda', titulo: 'Resultados', escuelas: hits }] : [], ocultas: 0 }
  }
  let ocultas = 0
  const visibles = escuelas.filter(e => {
    if (e.en_proceso || verTodas || !e.ultimo?.reciente) return true
    ocultas++
    return false
  })
  const nunca = e => diasDe(e.ultimo) === null
  const defs = [
    ['en_proceso', 'Contando ahora', e => e.en_proceso],
    ['toca', 'Te toca contar', e => !e.en_proceso && e.toca],
    ['nunca', 'Nunca contadas', e => !e.en_proceso && !e.toca && nunca(e)],
    ['contadas', 'Contadas', e => !e.en_proceso && !e.toca && !nunca(e)],
  ]
  const grupos = defs
    .map(([clave, titulo, f]) => ({ clave, titulo, escuelas: visibles.filter(f).sort(porNombre) }))
    .filter(g => g.escuelas.length)
  return { grupos, ocultas }
}

/** Básicos que coinciden con la búsqueda (por tipo o por cualquiera de sus prendas). */
export function filtrarBasicos(basicos, busqueda = '') {
  const q = normalizar(busqueda)
  if (!q) return basicos
  return basicos.filter(b =>
    normalizar(b.tipo_pieza).includes(q) || (b.prendas ?? []).some(p => normalizar(p.nombre).includes(q)))
}

/**
 * Separa las jornadas abiertas: las que abrió esta empleada primero y las de
 * sus compañeras aparte. (La API marca `mia` en todas porque cualquiera con
 * gafete puede seguir una jornada, así que se compara el primer nombre.)
 */
export function separarAbiertas(abiertas, nombreEmpleada = '') {
  const primero = s => normalizar(s).split(/\s+/)[0] || ''
  const yo = primero(nombreEmpleada)
  const esMia = j => Boolean(yo) && primero(j.empleada_nombre || j.empleada_code) === yo
  return {
    mias: abiertas.filter(esMia),
    otras: abiertas.filter(j => !esMia(j)),
  }
}

// ── La hoja ─────────────────────────────────────────────────────────────

/** Valor válido de una talla: entero ≥ 0, o null (vacío). */
export function limpiarValor(v) {
  if (v === null || v === undefined || v === '') return null
  const n = Math.floor(Number(v))
  if (!Number.isFinite(n) || n < 0) return null
  return Math.min(n, 999999)
}

/**
 * Captura inicial de la hoja: lo que ya está en el servidor y, encima, el
 * borrador que se quedó en el teléfono sin subir (gana el borrador).
 */
export function capturaInicial(hoja, borrador = {}) {
  const captura = {}
  for (const p of hoja?.prendas ?? []) {
    for (const t of p.tallas) {
      const b = borrador[t.variante_id]
      captura[t.variante_id] = b !== undefined ? limpiarValor(b) : limpiarValor(t.fisico)
    }
  }
  return captura
}

/** Prendas (por número) que traen algo del borrador: hay que reintentar subirlas. */
export function prendasConBorrador(hoja, borrador = {}) {
  return (hoja?.prendas ?? [])
    .filter(p => p.tallas.some(t => borrador[t.variante_id] !== undefined))
    .map(p => p.numero)
}

/**
 * Sumar o restar piezas a una talla. Desde vacío, «+» da 1 y «−» deja vacío
 * (no inventa un cero que nadie contó). Nunca baja de 0.
 */
export function sumar(actual, delta) {
  if (actual === null || actual === undefined) return delta > 0 ? delta : null
  return Math.max(0, actual + delta)
}

/** variante_id → { numero de prenda, nombre, talla, color } para el escáner. */
export function indexarHoja(hoja) {
  const idx = new Map()
  for (const p of hoja?.prendas ?? []) {
    for (const t of p.tallas) {
      idx.set(Number(t.variante_id), { numero: p.numero, prenda: p.nombre, talla: t.talla, color: t.color })
    }
  }
  return idx
}

/** Lo que se manda al servidor para una prenda. */
export function itemsDePrenda(prenda, captura) {
  return prenda.tallas.map(t => ({ variante_id: t.variante_id, fisico: captura[t.variante_id] ?? null }))
}

/** Una prenda está completa cuando todas sus tallas traen número (0 cuenta). */
export function prendaCompleta(prenda, captura) {
  return prenda.tallas.length > 0 && prenda.tallas.every(t => captura[t.variante_id] !== null && captura[t.variante_id] !== undefined)
}

/** Avance calculado en el teléfono (para pintarlo al instante, antes de que conteste la API). */
export function avanceLocal(hoja, captura) {
  const prendas = hoja?.prendas ?? []
  let tallasHechas = 0
  let tallasTotal = 0
  let prendasHechas = 0
  for (const p of prendas) {
    tallasTotal += p.tallas.length
    tallasHechas += p.tallas.filter(t => captura[t.variante_id] !== null && captura[t.variante_id] !== undefined).length
    if (prendaCompleta(p, captura)) prendasHechas++
  }
  return { tallas_hechas: tallasHechas, tallas_total: tallasTotal, prendas_hechas: prendasHechas, prendas_total: prendas.length }
}

/** Total de piezas contadas en una prenda (lo que se ve junto a su nombre). */
export function piezasDePrenda(prenda, captura) {
  return prenda.tallas.reduce((n, t) => n + (captura[t.variante_id] ?? 0), 0)
}

/** "Sin color" y "Único" no dicen nada junto a la talla. */
export function colorVisible(color) {
  const c = String(color ?? '').trim()
  return c && !/^(sin color|unico|único)$/i.test(c) ? c : ''
}

/** Número de la primera prenda que falta, para «Seguir donde me quedé». */
export function primeraPendiente(hoja, captura) {
  const p = (hoja?.prendas ?? []).find(pr => !prendaCompleta(pr, captura))
  return p ? p.numero : (hoja?.prendas?.[0]?.numero ?? 1)
}

/** Qué se ofrece al terminar: cuántas prendas quedan con tallas vacías. */
export function resumenParaTerminar(hoja, captura) {
  const faltan = (hoja?.prendas ?? []).filter(p => !prendaCompleta(p, captura))
  return {
    faltan: faltan.length,
    nombres: faltan.slice(0, 3).map(p => p.nombre),
  }
}

/** Título corto de lo que se va a contar (para el «¿Empezar…?»). */
export function queSeCuenta({ escuela, tipoPieza, prenda }) {
  if (prenda) return String(prenda).split('|')[0].trim()
  if (tipoPieza) return `Básicos · ${tipoPieza}`
  return escuela?.nombre ?? 'esta escuela'
}

/**
 * Guardia del escáner al contar: la cámara lee el mismo código en cada
 * cuadro mientras la etiqueta está enfrente, así que una pieza solo cuenta
 * una vez hasta que la etiqueta sale del cuadro (varios cuadros seguidos sin
 * código). Así se pueden escanear dos piezas iguales seguidas, sin contar
 * doble la misma.
 */
export function crearGuardiaRepeticion({ cuadrosSinCodigo = 8 } = {}) {
  let ultimo = null
  let vacios = 0
  return {
    /** ¿Cuenta esta lectura? */
    leido(codigo) {
      vacios = 0
      if (codigo === ultimo) return false
      ultimo = codigo
      return true
    },
    /** Un cuadro sin código; tras varios seguidos, la etiqueta ya salió. */
    sinCodigo() {
      vacios++
      if (vacios >= cuadrosSinCodigo) ultimo = null
    },
  }
}
