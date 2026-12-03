/**
 * Reglas del carrito (presupuesto en construccion).
 * Funciones puras: reciben la lista de lineas y devuelven una nueva.
 *
 * Una linea: { sku, nombre, descripcion, talla, color, precio, cantidad, subtotal }
 */

/**
 * Agrega `cantidad` piezas de una variante. Si el SKU ya esta en el carrito,
 * suma a la linea existente en lugar de duplicarla.
 *
 * @param {Array} lines
 * @param {{ sku, talla, color, precio_venta }} variante
 * @param {string} nombre  nombre del producto (para la descripcion)
 * @param {number} cantidad
 */
export function addVariant(lines, variante, nombre, cantidad = 1) {
  const qty = Math.max(1, Math.floor(Number(cantidad) || 1))
  const precio = Number(variante.precio_venta)
  const existing = lines.find(l => l.sku === variante.sku)

  if (existing) {
    return lines.map(l => (l.sku === variante.sku ? withQuantity(l, l.cantidad + qty) : l))
  }

  return [
    ...lines,
    {
      sku: variante.sku,
      nombre: nombre ?? '',
      descripcion: `${nombre ?? ''} ${variante.talla ?? ''} ${variante.color ?? ''}`.replace(/\s+/g, ' ').trim(),
      talla: variante.talla,
      color: variante.color,
      precio,
      cantidad: qty,
      subtotal: precio * qty,
    },
  ]
}

/** Cambia la cantidad de un SKU. Cantidad 0 o menor elimina la linea. */
export function setQuantity(lines, sku, cantidad) {
  if (cantidad <= 0) return removeSku(lines, sku)
  return lines.map(l => (l.sku === sku ? withQuantity(l, cantidad) : l))
}

export function removeSku(lines, sku) {
  return lines.filter(l => l.sku !== sku)
}

export function cartTotal(lines) {
  return lines.reduce((acc, l) => acc + Number(l.subtotal), 0)
}

/** Cuerpo para `POST /api/v1/quotes` a partir del carrito y el cliente opcional. */
export function toQuotePayload(lines, client) {
  return {
    cliente_id: client?.id ?? null,
    cliente_nombre: client?.nombre ?? null,
    lineas: lines.map(l => ({
      sku: l.sku,
      cantidad: l.cantidad,
      precio_unitario: l.precio,
    })),
  }
}

function withQuantity(line, cantidad) {
  return { ...line, cantidad, subtotal: line.precio * cantidad }
}
