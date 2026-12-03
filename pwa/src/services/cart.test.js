import { describe, it, expect } from 'vitest'
import { addVariant, setQuantity, removeSku, cartTotal, toQuotePayload } from './cart'

const PLAYERA = { sku: 'SKU001', talla: '10', color: 'Blanco', precio_venta: '150.00' }
const PANTS = { sku: 'SKU002', talla: '12', color: 'Azul', precio_venta: 320 }

describe('addVariant', () => {
  it('agrega una linea nueva con precio numerico y descripcion armada', () => {
    const lines = addVariant([], PLAYERA, 'Playera Polo')
    expect(lines).toHaveLength(1)
    expect(lines[0]).toMatchObject({
      sku: 'SKU001',
      nombre: 'Playera Polo',
      descripcion: 'Playera Polo 10 Blanco',
      precio: 150,
      cantidad: 1,
      subtotal: 150,
    })
  })

  it('el mismo SKU suma cantidad en vez de duplicar la linea', () => {
    let lines = addVariant([], PLAYERA, 'Playera Polo')
    lines = addVariant(lines, PLAYERA, 'Playera Polo')
    expect(lines).toHaveLength(1)
    expect(lines[0].cantidad).toBe(2)
    expect(lines[0].subtotal).toBe(300)
  })

  it('acepta cantidad (escaner con contador)', () => {
    const lines = addVariant([], PANTS, 'Pants', 3)
    expect(lines[0].cantidad).toBe(3)
    expect(lines[0].subtotal).toBe(960)
  })

  it('cantidad invalida cae a 1', () => {
    expect(addVariant([], PANTS, 'Pants', 0)[0].cantidad).toBe(1)
    expect(addVariant([], PANTS, 'Pants', 'abc')[0].cantidad).toBe(1)
  })

  it('no muta la lista original', () => {
    const original = addVariant([], PLAYERA, 'Playera')
    const copy = JSON.parse(JSON.stringify(original))
    addVariant(original, PLAYERA, 'Playera')
    expect(original).toEqual(copy)
  })

  it('descripcion sin espacios sobrantes cuando falta nombre o color', () => {
    const lines = addVariant([], { sku: 'X', talla: 'CH', color: '', precio_venta: 1 }, undefined)
    expect(lines[0].descripcion).toBe('CH')
  })
})

describe('setQuantity / removeSku', () => {
  const base = addVariant(addVariant([], PLAYERA, 'Playera'), PANTS, 'Pants')

  it('actualiza cantidad y subtotal', () => {
    const lines = setQuantity(base, 'SKU002', 2)
    expect(lines.find(l => l.sku === 'SKU002')).toMatchObject({ cantidad: 2, subtotal: 640 })
  })

  it('cantidad 0 elimina la linea', () => {
    expect(setQuantity(base, 'SKU001', 0).map(l => l.sku)).toEqual(['SKU002'])
  })

  it('removeSku elimina solo ese SKU', () => {
    expect(removeSku(base, 'SKU002').map(l => l.sku)).toEqual(['SKU001'])
  })
})

describe('cartTotal', () => {
  it('suma subtotales', () => {
    const lines = addVariant(addVariant([], PLAYERA, 'Playera', 2), PANTS, 'Pants')
    expect(cartTotal(lines)).toBe(620)
  })
  it('carrito vacio = 0', () => {
    expect(cartTotal([])).toBe(0)
  })
})

describe('toQuotePayload', () => {
  const lines = addVariant([], PLAYERA, 'Playera', 2)

  it('arma el cuerpo con cliente', () => {
    expect(toQuotePayload(lines, { id: 7, nombre: 'Juan' })).toEqual({
      cliente_id: 7,
      cliente_nombre: 'Juan',
      lineas: [{ sku: 'SKU001', cantidad: 2, precio_unitario: 150 }],
    })
  })

  it('sin cliente manda null', () => {
    const body = toQuotePayload(lines, null)
    expect(body.cliente_id).toBeNull()
    expect(body.cliente_nombre).toBeNull()
  })
})
