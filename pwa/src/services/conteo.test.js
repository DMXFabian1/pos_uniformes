import { describe, it, expect } from 'vitest'
import {
  normalizar, porcentaje, contadaHacePoco, agruparEscuelas, filtrarBasicos, separarAbiertas,
  limpiarValor, capturaInicial, prendasConBorrador, sumar, indexarHoja, itemsDePrenda,
  prendaCompleta, avanceLocal, piezasDePrenda, colorVisible, primeraPendiente,
  resumenParaTerminar, queSeCuenta, crearGuardiaRepeticion,
} from './conteo'

const HOJA = {
  jornada: { id: 7, titulo: 'Colegio Juárez' },
  avance: { tallas_hechas: 1, tallas_total: 4, prendas_hechas: 0, prendas_total: 2 },
  prendas: [
    { numero: 1, total: 2, nombre: 'Pants', tallas: [
      { variante_id: 10, talla: '8', color: 'Azul', fisico: 3 },
      { variante_id: 11, talla: '10', color: 'Azul', fisico: null },
    ] },
    { numero: 2, total: 2, nombre: 'Playera', tallas: [
      { variante_id: 20, talla: 'CH', color: 'Sin color', fisico: null },
      { variante_id: 21, talla: 'M', color: '', fisico: null },
    ] },
  ],
}

describe('normalizar', () => {
  it('quita acentos, mayúsculas y espacios de las orillas', () => {
    expect(normalizar('  José MARÍA ')).toBe('jose maria')
  })
  it('null cuenta como texto vacío', () => {
    expect(normalizar(null)).toBe('')
  })
})

describe('porcentaje', () => {
  it('redondea tallas hechas entre total', () => {
    expect(porcentaje({ tallas_hechas: 1, tallas_total: 3 })).toBe(33)
  })
  it('sin tallas es 0, no NaN', () => {
    expect(porcentaje({ tallas_hechas: 0, tallas_total: 0 })).toBe(0)
    expect(porcentaje(null)).toBe(0)
  })
})

describe('contadaHacePoco', () => {
  it('menos de 7 días sí; 7 o nunca, no', () => {
    expect(contadaHacePoco({ dias: 6 })).toBe(true)
    expect(contadaHacePoco({ dias: 7 })).toBe(false)
    expect(contadaHacePoco({ dias: null })).toBe(false)
    expect(contadaHacePoco(null)).toBe(false)
  })
})

describe('agruparEscuelas', () => {
  const E = [
    { escuela_id: 1, nombre: 'Zaragoza', toca: true, ultimo: { dias: 120 } },
    { escuela_id: 2, nombre: 'Álamos', toca: false, ultimo: { dias: null } },
    { escuela_id: 3, nombre: 'Benito', toca: false, ultimo: { dias: 2, reciente: true } },
    { escuela_id: 4, nombre: 'Colón', toca: false, ultimo: { dias: 40 } },
    { escuela_id: 5, nombre: 'Delta', toca: true, ultimo: { dias: 100, reciente: false }, en_proceso: { quien: 'Fanny' } },
  ]

  it('ordena En proceso → Te toca → Nunca → Contadas y esconde las recientes', () => {
    const { grupos, ocultas } = agruparEscuelas(E)
    expect(grupos.map(g => g.clave)).toEqual(['en_proceso', 'toca', 'nunca', 'contadas'])
    expect(grupos.map(g => g.escuelas.map(e => e.escuela_id))).toEqual([[5], [1], [2], [4]])
    expect(ocultas).toBe(1)
  })

  it('«Ver todas» trae las recientes', () => {
    const { grupos, ocultas } = agruparEscuelas(E, { verTodas: true })
    expect(ocultas).toBe(0)
    expect(grupos.find(g => g.clave === 'contadas').escuelas.map(e => e.nombre)).toEqual(['Benito', 'Colón'])
  })

  it('al buscar sale todo lo que coincide, sin acentos y sin esconder', () => {
    const { grupos } = agruparEscuelas(E, { busqueda: 'alamos' })
    expect(grupos).toHaveLength(1)
    expect(grupos[0].escuelas[0].escuela_id).toBe(2)
    expect(agruparEscuelas(E, { busqueda: 'ben' }).grupos[0].escuelas[0].escuela_id).toBe(3)
  })

  it('búsqueda sin resultados no trae grupos', () => {
    expect(agruparEscuelas(E, { busqueda: 'xyz' }).grupos).toEqual([])
  })
})

describe('filtrarBasicos', () => {
  const B = [
    { tipo_pieza: 'Pantalón', prendas: [{ nombre: 'Pantalón Gabardina Azul' }] },
    { tipo_pieza: 'Calceta', prendas: [{ nombre: 'Calceta Blanca' }] },
  ]
  it('busca por tipo o por prenda', () => {
    expect(filtrarBasicos(B, 'pantalon')).toHaveLength(1)
    expect(filtrarBasicos(B, 'blanca')[0].tipo_pieza).toBe('Calceta')
    expect(filtrarBasicos(B, '')).toHaveLength(2)
  })
})

describe('separarAbiertas', () => {
  const A = [
    { id: 1, empleada_nombre: 'Fanny López Ruiz', mia: true },
    { id: 2, empleada_nombre: 'María José Pérez', mia: true },
    { id: 3, empleada_nombre: '', empleada_code: 'FANNY', mia: true },
  ]
  it('las que abrió ella (por primer nombre, sin acentos) aparte de las de otras', () => {
    const r = separarAbiertas(A, 'Fanny L.')
    expect(r.mias.map(j => j.id)).toEqual([1, 3])
    expect(r.otras.map(j => j.id)).toEqual([2])
    expect(separarAbiertas(A, 'maria').mias.map(j => j.id)).toEqual([2])
  })
  it('sin nombre de sesión, todas van con las compañeras', () => {
    expect(separarAbiertas(A, '').mias).toEqual([])
  })
})

describe('limpiarValor', () => {
  it('vacío es null, no cero', () => {
    expect(limpiarValor('')).toBeNull()
    expect(limpiarValor(null)).toBeNull()
    expect(limpiarValor(undefined)).toBeNull()
  })
  it('cero es un número válido', () => {
    expect(limpiarValor('0')).toBe(0)
  })
  it('negativos y basura son vacío; decimales se cortan', () => {
    expect(limpiarValor(-2)).toBeNull()
    expect(limpiarValor('abc')).toBeNull()
    expect(limpiarValor('4.7')).toBe(4)
  })
})

describe('capturaInicial / prendasConBorrador', () => {
  it('toma lo del servidor y el borrador le gana', () => {
    const c = capturaInicial(HOJA, { 11: 5, 10: null })
    expect(c).toEqual({ 10: null, 11: 5, 20: null, 21: null })
  })
  it('sabe qué prendas tienen algo sin subir', () => {
    expect(prendasConBorrador(HOJA, { 21: 0 })).toEqual([2])
    expect(prendasConBorrador(HOJA, {})).toEqual([])
  })
})

describe('sumar', () => {
  it('desde vacío, + da 1 y − se queda vacío', () => {
    expect(sumar(null, 1)).toBe(1)
    expect(sumar(null, -1)).toBeNull()
  })
  it('nunca baja de cero', () => {
    expect(sumar(0, -1)).toBe(0)
    expect(sumar(3, -1)).toBe(2)
  })
})

describe('indexarHoja', () => {
  it('ubica cada variante en su prenda y talla', () => {
    const idx = indexarHoja(HOJA)
    expect(idx.get(21)).toEqual({ numero: 2, prenda: 'Playera', talla: 'M', color: '' })
    expect(idx.get(99)).toBeUndefined()
  })
})

describe('prendas', () => {
  const captura = { 10: 3, 11: 0, 20: null, 21: 2 }
  it('itemsDePrenda manda null para lo vacío', () => {
    expect(itemsDePrenda(HOJA.prendas[1], captura)).toEqual([
      { variante_id: 20, fisico: null }, { variante_id: 21, fisico: 2 },
    ])
  })
  it('completa = todas con número, cero incluido', () => {
    expect(prendaCompleta(HOJA.prendas[0], captura)).toBe(true)
    expect(prendaCompleta(HOJA.prendas[1], captura)).toBe(false)
  })
  it('avanceLocal cuenta tallas y prendas', () => {
    expect(avanceLocal(HOJA, captura)).toEqual({ tallas_hechas: 3, tallas_total: 4, prendas_hechas: 1, prendas_total: 2 })
  })
  it('piezasDePrenda suma lo contado', () => {
    expect(piezasDePrenda(HOJA.prendas[0], captura)).toBe(3)
  })
  it('primeraPendiente va a la primera incompleta', () => {
    expect(primeraPendiente(HOJA, captura)).toBe(2)
    expect(primeraPendiente(HOJA, { 10: 1, 11: 1, 20: 1, 21: 1 })).toBe(1)
  })
  it('resumenParaTerminar dice cuántas faltan', () => {
    expect(resumenParaTerminar(HOJA, captura)).toEqual({ faltan: 1, nombres: ['Playera'] })
  })
})

describe('colorVisible', () => {
  it('esconde «Sin color» y «Único»', () => {
    expect(colorVisible('Sin color')).toBe('')
    expect(colorVisible('ÚNICO')).toBe('')
    expect(colorVisible('Marino')).toBe('Marino')
  })
})

describe('queSeCuenta', () => {
  it('prenda, básicos o escuela', () => {
    expect(queSeCuenta({ prenda: 'Pants Azul | X' })).toBe('Pants Azul')
    expect(queSeCuenta({ tipoPieza: 'Calceta' })).toBe('Básicos · Calceta')
    expect(queSeCuenta({ escuela: { nombre: 'Juárez' } })).toBe('Juárez')
  })
})

describe('crearGuardiaRepeticion', () => {
  it('la misma etiqueta enfrente cuenta una sola vez', () => {
    const g = crearGuardiaRepeticion({ cuadrosSinCodigo: 3 })
    expect(g.leido('A')).toBe(true)
    expect(g.leido('A')).toBe(false)
    g.sinCodigo(); g.sinCodigo()
    expect(g.leido('A')).toBe(false)   // dos cuadros vacíos no bastan, y leer reinicia la cuenta
  })
  it('cuenta otra vez cuando la etiqueta salió del cuadro', () => {
    const g = crearGuardiaRepeticion({ cuadrosSinCodigo: 3 })
    g.leido('A')
    g.sinCodigo(); g.sinCodigo(); g.sinCodigo()
    expect(g.leido('A')).toBe(true)
  })
  it('una etiqueta distinta cuenta de inmediato', () => {
    const g = crearGuardiaRepeticion()
    g.leido('A')
    expect(g.leido('B')).toBe(true)
  })
})
