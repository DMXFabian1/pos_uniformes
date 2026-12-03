/**
 * Formato de textos para la UI (dinero, fechas, iniciales, plurales).
 * Puro: sin React ni acceso a red/almacenamiento.
 */

/** 1234.5 -> "1,234.50" (sin signo de pesos; la UI antepone "$"). */
export function formatMoney(value) {
  return Number(value ?? 0).toLocaleString('es-MX', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
}

/** ISO -> "03 dic, 14:05". Sin fecha -> "—". */
export function formatDateTime(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('es-MX', {
    day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit',
  })
}

/** "Maria Lopez Ruiz" -> "ML". Tolera espacios dobles y valores vacios. */
export function initials(name) {
  return String(name ?? '')
    .split(' ')
    .filter(Boolean)
    .map(part => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()
}

/** plural(1, 'talla') -> "1 talla"; plural(3, 'talla') -> "3 tallas". */
export function plural(count, singular, pluralForm = `${singular}s`) {
  return `${count} ${count === 1 ? singular : pluralForm}`
}
