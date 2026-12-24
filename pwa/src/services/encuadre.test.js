import { describe, it, expect } from 'vitest'
import { recorteDelMarco, tamañoDeLectura } from './encuadre'

describe('recorteDelMarco', () => {
  it('iPhone vertical: video 1080x1920 en hueco 390x700, marco 260x160', () => {
    const r = recorteDelMarco({ vw: 1080, vh: 1920, cw: 390, ch: 700, mw: 260, mh: 160, holgura: 1 })
    // escala = max(390/1080, 700/1920) = 0.3646 -> 1 px de pantalla = 2.74 px de video
    expect(r.sw).toBe(Math.round(260 / (700 / 1920)))
    expect(r.sh).toBe(Math.round(160 / (700 / 1920)))
    expect(r.sx).toBe(Math.round((1080 - r.sw) / 2))
    expect(r.sy).toBe(Math.round((1920 - r.sh) / 2))
  })

  it('video horizontal en hueco vertical: se recorta de lado, el marco queda centrado', () => {
    const r = recorteDelMarco({ vw: 1280, vh: 720, cw: 390, ch: 724, mw: 260, mh: 160, holgura: 1 })
    const escala = 724 / 720
    expect(r.sw).toBe(Math.round(260 / escala))
    expect(r.sx + r.sw / 2).toBeCloseTo(640, -0.5)
    expect(r.sy + r.sh / 2).toBeCloseTo(360, -0.5)
  })

  it('la holgura agranda el area leida sin salirse del video', () => {
    const r = recorteDelMarco({ vw: 400, vh: 300, cw: 400, ch: 300, mw: 380, mh: 280, holgura: 2 })
    expect(r).toEqual({ sx: 0, sy: 0, sw: 400, sh: 300 })
  })

  it('sin video todavia devuelve null', () => {
    expect(recorteDelMarco({ vw: 0, vh: 0, cw: 390, ch: 700, mw: 260, mh: 160 })).toBeNull()
  })
})

describe('tamañoDeLectura', () => {
  it('no agranda recortes chicos', () => {
    expect(tamañoDeLectura({ sw: 500, sh: 300 })).toEqual({ w: 500, h: 300 })
  })
  it('achica proporcional si pasa del maximo', () => {
    expect(tamañoDeLectura({ sw: 1440, sh: 900 }, 720)).toEqual({ w: 720, h: 450 })
  })
})
