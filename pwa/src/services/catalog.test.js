import { describe, it, expect } from 'vitest'
import {
  guidedStep, groupVariantsByColor, isVisibleColor, selectFavoriteFamilies, toggleInSet, hasMixedPrices, pushRecentSchool, validRecentSchools, MAX_RECENT_SCHOOLS,
} from './catalog'

describe('guidedStep', () => {
  it('sin modo pide elegir modo', () => {
    expect(guidedStep({})).toBe('mode')
  })
  it('uniformes pide nivel y luego escuela', () => {
    expect(guidedStep({ mode: 'school' })).toBe('nivel')
    expect(guidedStep({ mode: 'school', nivelId: 1 })).toBe('escuela')
    expect(guidedStep({ mode: 'school', nivelId: 1, escuelaId: 4 })).toBe('products')
  })
  it('basicos va directo a productos', () => {
    expect(guidedStep({ mode: 'basics' })).toBe('products')
  })
})

describe('groupVariantsByColor', () => {
  it('agrupa conservando el orden de llegada', () => {
    const grouped = groupVariantsByColor([
      { sku: 'a', color: 'Azul' },
      { sku: 'b', color: 'Rojo' },
      { sku: 'c', color: 'Azul' },
    ])
    expect(Object.keys(grouped)).toEqual(['Azul', 'Rojo'])
    expect(grouped.Azul.map(v => v.sku)).toEqual(['a', 'c'])
  })
  it('sin variantes devuelve objeto vacio', () => {
    expect(groupVariantsByColor()).toEqual({})
  })
})

describe('isVisibleColor', () => {
  it('oculta "Sin color" sin importar mayusculas', () => {
    expect(isVisibleColor('Sin color')).toBe(false)
    expect(isVisibleColor('SIN COLOR')).toBe(false)
    expect(isVisibleColor('Marino')).toBe(true)
  })
})

describe('selectFavoriteFamilies', () => {
  const basics = [
    { key: 'k-calceta', nombre_base: 'Calceta', tipo_pieza: 'Calceta' },
    { key: 'k-chamarra', nombre_base: 'Chamarra', tipo_pieza: 'Chamarra' },
  ]
  const school = [
    { key: 'k-sueter', nombre_base: 'Sueter Vino', tipo_pieza: 'Sueter' },
    { key: 'k-pant-b', nombre_base: 'Pantalon Gris', tipo_pieza: 'Pantalon' },
    { key: 'k-pant-a', nombre_base: 'Pantalon Azul', tipo_pieza: 'Pantalon' },
    { key: 'k-calceta', nombre_base: 'Calceta', tipo_pieza: 'Calceta' },
  ]

  it('filtra solo favoritas, sin duplicados', () => {
    const favs = selectFavoriteFamilies([basics, school], new Set(['k-calceta', 'k-sueter']))
    expect(favs.map(f => f.key)).toEqual(['k-sueter', 'k-calceta'])
  })

  it('ordena por tipo de pieza y despues por nombre; desconocidos al final', () => {
    const all = new Set(['k-calceta', 'k-chamarra', 'k-sueter', 'k-pant-a', 'k-pant-b'])
    const favs = selectFavoriteFamilies([basics, school], all)
    expect(favs.map(f => f.key)).toEqual(['k-pant-a', 'k-pant-b', 'k-sueter', 'k-calceta', 'k-chamarra'])
  })

  it('tolera listas nulas', () => {
    expect(selectFavoriteFamilies([null, undefined], new Set(['x']))).toEqual([])
  })
})

describe('toggleInSet', () => {
  it('alterna sin mutar el original', () => {
    const original = new Set(['a'])
    expect([...toggleInSet(original, 'a')]).toEqual([])
    expect([...toggleInSet(original, 'b')]).toEqual(['a', 'b'])
    expect([...original]).toEqual(['a'])
  })
  it('respeta el estado forzado que manda el servidor', () => {
    expect(toggleInSet(new Set(['a']), 'a', true).has('a')).toBe(true)
    expect(toggleInSet(new Set(), 'a', false).has('a')).toBe(false)
  })
})

describe('hasMixedPrices', () => {
  it('detecta precios distintos aunque vengan como texto', () => {
    expect(hasMixedPrices([{ precio_venta: '150.00' }, { precio_venta: 150 }])).toBe(false)
    expect(hasMixedPrices([{ precio_venta: '150' }, { precio_venta: '170' }])).toBe(true)
    expect(hasMixedPrices([])).toBe(false)
  })
})

describe('escuelas recientes', () => {
  const e = id => ({ nivelId: 1, nivelNombre: 'Primaria', escuelaId: id, escuelaNombre: `Esc ${id}` })

  it('la mas nueva va primero y no se repite', () => {
    let r = pushRecentSchool([], e(1))
    r = pushRecentSchool(r, e(2))
    r = pushRecentSchool(r, e(1))
    expect(r.map(x => x.escuelaId)).toEqual([1, 2])
  })

  it('recorta al maximo', () => {
    let r = []
    for (let i = 1; i <= MAX_RECENT_SCHOOLS + 2; i++) r = pushRecentSchool(r, e(i))
    expect(r).toHaveLength(MAX_RECENT_SCHOOLS)
    expect(r[0].escuelaId).toBe(MAX_RECENT_SCHOOLS + 2)
  })

  it('entrada sin escuela no cambia nada', () => {
    const r = [e(1)]
    expect(pushRecentSchool(r, null)).toBe(r)
  })

  it('descarta las que ya no existen en el servidor', () => {
    const options = { niveles: [{ id: 1, escuelas: [{ id: 2 }] }] }
    expect(validRecentSchools([e(1), e(2)], options).map(x => x.escuelaId)).toEqual([2])
    expect(validRecentSchools([e(2)], null)).toEqual([])
  })
})
