/**
 * Que hacer con un codigo leido por la camara o tecleado a mano.
 *
 * Orden de resolucion (igual que el satelite de escritorio):
 *   1. QR de cliente  -> { type: 'client', data }
 *   2. SKU de variante -> { type: 'product', data }
 *   3. Nada coincide  -> { type: 'error', raw }
 *
 * Las busquedas se inyectan para poder probar la regla sin red.
 */
export async function resolveCode(raw, { findClient, findVariant }) {
  const code = String(raw ?? '').trim()
  if (!code) return { type: 'error', raw: code }

  const client = await findClient(code).catch(() => null)
  if (client) return { type: 'client', data: client }

  const variant = await findVariant(code).catch(() => null)
  if (variant) return { type: 'product', data: variant }

  return { type: 'error', raw: code }
}

export const MAX_SCAN_HISTORY = 5

/** Entrada del historial "Recientes" para un resultado exitoso (o null). */
export function historyEntry(result, raw) {
  if (result.type === 'client') {
    return { type: 'client', label: result.data.nombre, subLabel: result.data.tipo || 'Cliente', raw }
  }
  if (result.type === 'product') {
    const v = result.data
    return { type: 'product', label: v.nombre, subLabel: `${v.talla} · ${v.color}`, price: v.precio_venta, raw }
  }
  return null
}

/** Agrega al inicio y recorta a `max`. */
export function pushHistory(history, entry, max = MAX_SCAN_HISTORY) {
  if (!entry) return history
  return [entry, ...history].slice(0, max)
}
