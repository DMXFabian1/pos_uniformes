import { Icon } from '../../components/icons'

/** Ruta del guiado (Uniformes › Primaria › Escuela). "Atras" vuelve al inicio. */
export default function Breadcrumbs({ crumbs }) {
  if (crumbs.length === 0) return null
  return (
    <div className="bg-surface-0 px-4 py-2.5 border-b border-surface-200 shrink-0">
      <div className="flex items-center gap-1.5 overflow-x-auto scrollbar-none">
        <button onClick={crumbs[0].onClick} className="shrink-0 btn-ghost text-sm px-2 py-1">
          <Icon name="chevronLeft" strokeWidth={2.5} className="w-4 h-4 inline mr-0.5" />
          Atras
        </button>
        <span className="text-surface-300 mx-0.5">|</span>
        {crumbs.map((c, i) => (
          <span key={i} className="flex items-center gap-1 shrink-0">
            {i > 0 && <span className="text-surface-300 text-xs">›</span>}
            <button onClick={c.onClick} className="text-sm text-ink-500 font-medium max-w-[120px] truncate active:text-brand-600">
              {c.label}
            </button>
          </span>
        ))}
      </div>
    </div>
  )
}
