import { describe, it, expect, vi } from 'vitest'
import { sendQuoteToCashier } from './quotes'

const BODY = { cliente_id: null, cliente_nombre: null, lineas: [{ sku: 'A', cantidad: 1, precio_unitario: 10 }] }

describe('sendQuoteToCashier', () => {
  it('crea y marca listo', async () => {
    const api = {
      create: vi.fn(async () => ({ id: 5, folio: 'PRE-5', estado: 'BORRADOR' })),
      markReady: vi.fn(async () => ({ id: 5, folio: 'PRE-5', estado: 'EMITIDO' })),
    }
    const r = await sendQuoteToCashier(api, BODY)
    expect(api.create).toHaveBeenCalledWith(BODY)
    expect(api.markReady).toHaveBeenCalledWith(5)
    expect(r).toEqual({ status: 'sent', quote: { id: 5, folio: 'PRE-5', estado: 'EMITIDO' } })
  })

  it('si falla mandar a caja, queda guardado y lo dice', async () => {
    const err = new Error('Sin conexion')
    const api = { create: async () => ({ id: 6, folio: 'PRE-6' }), markReady: async () => { throw err } }
    const r = await sendQuoteToCashier(api, BODY)
    expect(r.status).toBe('saved')
    expect(r.quote.folio).toBe('PRE-6')
    expect(r.error).toBe(err)
  })

  it('si falla al crear, lanza y no intenta mandar', async () => {
    const markReady = vi.fn()
    const api = { create: async () => { throw new Error('400') }, markReady }
    await expect(sendQuoteToCashier(api, BODY)).rejects.toThrow('400')
    expect(markReady).not.toHaveBeenCalled()
  })
})
