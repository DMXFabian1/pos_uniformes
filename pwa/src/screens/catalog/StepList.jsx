import { useState } from 'react'
import SearchInput from '../../components/SearchInput'

/** Lista de opciones del guiado (niveles, escuelas) con buscador si son mas de 6. */
export default function StepList({ title, items, onSelect, filterKey = 'nombre', badgeFn }) {
  const [q, setQ] = useState('')
  const needle = q.toLowerCase()
  const filtered = items.filter(it => it[filterKey].toLowerCase().includes(needle))

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div className="px-4 pt-4 pb-3 space-y-3 shrink-0">
        <h3 className="px-1 text-xl font-extrabold text-ink-900">{title}</h3>
        {items.length > 6 && (
          <SearchInput value={q} onChange={setQ} onClear={() => setQ('')} placeholder="Escribe para buscar…" />
        )}
      </div>
      <div className="flex-1 overflow-y-auto overscroll-contain px-4 pb-28">
        <div className="card overflow-hidden divide-y divide-surface-200">
          {filtered.map(it => (
            <button
              key={it.id}
              onClick={() => onSelect(it)}
              className="w-full flex items-center justify-between px-4 py-4 min-h-[60px] text-left active:bg-brand-50"
            >
              <span className="font-bold text-ink-900">{it[filterKey]}</span>
              <span className="flex items-center gap-2 shrink-0 ml-2">
                {badgeFn && <span className="text-sm text-ink-400">{badgeFn(it)}</span>}
                <svg className="w-5 h-5 text-ink-300" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" /></svg>
              </span>
            </button>
          ))}
          {filtered.length === 0 && <p className="text-center text-ink-400 py-8">No encontré “{q}”</p>}
        </div>
      </div>
    </div>
  )
}
