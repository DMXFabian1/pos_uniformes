/** Encabezado blanco de las pantallas de lista (Presupuestos, Ventas, Tickets). */
export default function ScreenHeader({ title, subtitle, children }) {
  return (
    <div className="bg-surface-0 px-5 pt-5 pb-4 border-b border-surface-200">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-bold text-ink-900 text-lg">{title}</h2>
          {subtitle && <p className="text-xs text-ink-400 mt-0.5">{subtitle}</p>}
        </div>
        {children}
      </div>
    </div>
  )
}
