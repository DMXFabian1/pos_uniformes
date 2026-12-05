import { Icon } from './icons'

/**
 * Estado vacio estandar: icono en recuadro + titulo + texto opcional.
 * `size="lg"` para pantallas completas, `"md"` dentro de listas.
 */
export default function EmptyState({ icon, title, message, size = 'md', className = '', children }) {
  const box = size === 'lg'
    ? 'w-16 h-16 rounded-3xl mb-4'
    : 'w-14 h-14 rounded-2xl mb-3'
  const iconSize = size === 'lg' ? 'w-8 h-8' : 'w-7 h-7'

  return (
    <div className={`flex flex-col items-center justify-center text-center ${className}`}>
      {icon && (
        <div className={`${box} bg-surface-100 border border-surface-200 flex items-center justify-center`}>
          <Icon name={icon} className={`${iconSize} text-ink-300`} />
        </div>
      )}
      {title && <p className="text-ink-700 font-semibold">{title}</p>}
      {message && <p className="text-sm text-ink-400 mt-1">{message}</p>}
      {children}
    </div>
  )
}
