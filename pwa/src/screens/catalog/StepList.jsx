import { useState } from 'react'

/** Lista de opciones del flujo guiado (niveles, escuelas) con filtro si son mas de 6. */
export default function StepList({ items, onSelect, filterKey = 'nombre', badgeFn }) {
  const [q, setQ] = useState('')
  const needle = q.toLowerCase()
  const filtered = items.filter(it => it[filterKey].toLowerCase().includes(needle))

  return (
    <div className="flex flex-col gap-0 h-full">
      {items.length > 6 && (
        <div className="px-4 pb-3">
          <input
            type="search"
            value={q}
            onChange={e => setQ(e.target.value)}
            placeholder="Buscar..."
            className="input-field"
          />
        </div>
      )}
      <div className="flex-1 overflow-y-auto overscroll-contain space-y-2 px-4">
        {filtered.map(it => (
          <button
            key={it.id}
            onClick={() => onSelect(it)}
            className="w-full flex items-center justify-between card px-4 py-4
              active:shadow-card-hover active:scale-[0.99] transition-all text-left touch-target"
          >
            <span className="font-semibold text-ink-900 text-sm">{it[filterKey]}</span>
            {badgeFn && (
              <span className="text-xs text-ink-400 bg-surface-100 px-2.5 py-1 rounded-lg shrink-0 ml-2 border border-surface-200 font-medium">
                {badgeFn(it)}
              </span>
            )}
          </button>
        ))}
        {filtered.length === 0 && (
          <p className="text-center text-ink-400 text-sm py-8">Sin resultados</p>
        )}
      </div>
    </div>
  )
}
