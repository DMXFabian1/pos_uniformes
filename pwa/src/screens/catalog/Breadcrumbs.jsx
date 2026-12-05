/** "‹ Atrás" (sube un nivel) + ruta del guiado (Uniformes › Primaria › Escuela). */
export default function Breadcrumbs({ crumbs, onBack }) {
  if (crumbs.length === 0) return null
  return (
    <div className="bg-surface-0 px-2 py-1.5 border-b border-surface-200 shrink-0 flex items-center gap-1">
      <button onClick={onBack} className="shrink-0 flex items-center gap-0.5 text-brand-600 font-bold px-2 py-2 rounded-xl active:bg-brand-50">
        <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M15.75 19.5L8.25 12l7.5-7.5" /></svg>
        Atrás
      </button>
      <div className="flex items-center gap-1 overflow-x-auto scrollbar-none min-w-0">
        {crumbs.map((c, i) => (
          <span key={i} className="flex items-center gap-1 shrink-0">
            {i > 0 && <span className="text-ink-200">›</span>}
            {c.onClick ? (
              <button onClick={c.onClick} className="text-sm text-ink-500 font-semibold max-w-[140px] truncate px-1 py-2 active:text-brand-600">
                {c.label}
              </button>
            ) : (
              <span className="text-sm text-ink-900 font-bold max-w-[160px] truncate px-1 py-2">{c.label}</span>
            )}
          </span>
        ))}
      </div>
    </div>
  )
}
