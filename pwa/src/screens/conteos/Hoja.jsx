/**
 * Hoja inferior fija (encima de la barra de pestañas), como el detalle de
 * un ticket. Tocar el fondo la cierra si se pasa `onClose`.
 */
export default function Hoja({ children, onClose, className = '' }) {
  return (
    <div className="fixed inset-0 z-50 flex items-end animate-fade-in" onClick={onClose}>
      <div className="absolute inset-0 bg-ink-900/40 backdrop-blur-[2px]" />
      <div
        className={`relative w-full bg-surface-0 rounded-t-[32px] px-5 pt-6 pb-6 max-h-[85vh] overflow-y-auto shadow-float animate-slide-up safe-area-bottom ${className}`}
        onClick={e => e.stopPropagation()}
      >
        {children}
      </div>
    </div>
  )
}
