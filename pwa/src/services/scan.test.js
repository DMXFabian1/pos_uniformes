import { describe, it, expect, vi } from 'vitest'
import { resolveCode, historyEntry, pushHistory, MAX_SCAN_HISTORY } from './scan'

const CLIENTE = { id: 1, nombre: 'Juan', tipo_cliente: 'GENERAL' }
const VARIANTE = { sku: 'SKU1', nombre: 'Playera', talla: '10', color: 'Blanco', precio_venta: '150' }

describe('resolveCode', () => {
  it('primero intenta cliente', async () => {
    const findVariant = vi.fn()
    const r = await resolveCode('CLI-1', { findClient: async () => CLIENTE, findVariant })
    expect(r).toEqual({ type: 'client', data: CLIENTE })
    expect(findVariant).not.toHaveBeenCalled()
  })

  it('si no es cliente (404), busca SKU', async () => {
    const r = await resolveCode('SKU1', {
      findClient: async () => { throw new Error('404') },
      findVariant: async () => VARIANTE,
    })
    expect(r).toEqual({ type: 'product', data: VARIANTE })
  })

  it('sin coincidencias devuelve error con el codigo', async () => {
    const r = await resolveCode(' XYZ ', {
      findClient: async () => null,
      findVariant: async () => { throw new Error('404') },
    })
    expect(r).toEqual({ type: 'error', raw: 'XYZ' })
  })

  it('codigo vacio no llama a la API', async () => {
    const findClient = vi.fn()
    const r = await resolveCode('   ', { findClient, findVariant: findClient })
    expect(r.type).toBe('error')
    expect(findClient).not.toHaveBeenCalled()
  })
})

describe('historial de escaneos', () => {
  it('arma entradas de cliente y producto; error no entra', () => {
    expect(historyEntry({ type: 'client', data: CLIENTE }, 'CLI-1'))
      .toEqual({ type: 'client', label: 'Juan', subLabel: 'GENERAL', raw: 'CLI-1' })
    expect(historyEntry({ type: 'product', data: VARIANTE }, 'SKU1'))
      .toEqual({ type: 'product', label: 'Playera', subLabel: '10 · Blanco', price: '150', raw: 'SKU1' })
    expect(historyEntry({ type: 'error', raw: 'X' }, 'X')).toBeNull()
  })

  it('el mas reciente va primero y se recorta al maximo', () => {
    let h = []
    for (let i = 0; i < MAX_SCAN_HISTORY + 2; i++) h = pushHistory(h, { raw: String(i) })
    expect(h).toHaveLength(MAX_SCAN_HISTORY)
    expect(h[0].raw).toBe(String(MAX_SCAN_HISTORY + 1))
  })

  it('entrada nula no cambia el historial', () => {
    const h = [{ raw: 'a' }]
    expect(pushHistory(h, null)).toBe(h)
  })
})
