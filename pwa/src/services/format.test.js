import { describe, it, expect } from 'vitest'
import {
  formatMoney, formatDateTime, initials, plural, greeting, firstName, avatarColorIndex, AVATAR_COLORS,
} from './format'

describe('formatMoney', () => {
  it('usa separador de miles y dos decimales', () => {
    expect(formatMoney(1234.5)).toBe('1,234.50')
  })
  it('acepta strings numericos (la API manda Decimal como texto)', () => {
    expect(formatMoney('350')).toBe('350.00')
  })
  it('redondea a dos decimales', () => {
    expect(formatMoney(10.005)).toMatch(/^10\.0[01]$/)
    expect(formatMoney(1 / 3)).toBe('0.33')
  })
  it('null/undefined cuentan como 0', () => {
    expect(formatMoney(null)).toBe('0.00')
    expect(formatMoney(undefined)).toBe('0.00')
  })
})

describe('formatDateTime', () => {
  it('sin fecha devuelve guion largo', () => {
    expect(formatDateTime(null)).toBe('—')
    expect(formatDateTime('')).toBe('—')
  })
  it('con fecha devuelve texto no vacio', () => {
    expect(formatDateTime('2026-12-03T14:05:00Z')).not.toBe('—')
  })
})

describe('initials', () => {
  it('toma la primera letra de las dos primeras palabras', () => {
    expect(initials('maria lopez ruiz')).toBe('ML')
  })
  it('tolera espacios dobles y nombres vacios', () => {
    expect(initials('Ana  Paula')).toBe('AP')
    expect(initials('')).toBe('')
    expect(initials(undefined)).toBe('')
  })
})

describe('plural', () => {
  it('singular con 1, plural en otro caso', () => {
    expect(plural(1, 'talla')).toBe('1 talla')
    expect(plural(0, 'talla')).toBe('0 tallas')
    expect(plural(2, 'escuela')).toBe('2 escuelas')
  })
  it('acepta plural irregular', () => {
    expect(plural(3, 'linea', 'lineas')).toBe('3 lineas')
  })
})

describe('greeting', () => {
  const at = h => new Date(2026, 11, 3, h, 0)
  it('cambia segun la hora', () => {
    expect(greeting(at(8))).toBe('Buenos días')
    expect(greeting(at(12))).toBe('Buenas tardes')
    expect(greeting(at(18))).toBe('Buenas tardes')
    expect(greeting(at(19))).toBe('Buenas noches')
  })
})

describe('firstName', () => {
  it('toma la primera palabra', () => {
    expect(firstName('  Maria   Lopez ')).toBe('Maria')
    expect(firstName(undefined)).toBe('')
  })
})

describe('avatarColorIndex', () => {
  it('es estable y esta en rango', () => {
    expect(avatarColorIndex('Maria')).toBe(avatarColorIndex('Maria'))
    for (const n of ['Ana', 'Lupita', 'Sofia', '', null]) {
      const i = avatarColorIndex(n)
      expect(i).toBeGreaterThanOrEqual(0)
      expect(i).toBeLessThan(AVATAR_COLORS)
    }
  })
})
