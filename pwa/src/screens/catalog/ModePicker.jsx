import { plural } from '../../services/format'

/**
 * Inicio del catalogo: escuelas recientes a un toque y, abajo, las dos
 * puertas grandes (Uniformes escolares / Basicos).
 */
export default function ModePicker({ options, recentSchools, onSelect, onPickRecent }) {
  return (
    <div className="flex-1 overflow-y-auto overscroll-contain px-4 pt-4 pb-28">
      {recentSchools.length > 0 && (
        <section className="mb-6">
          <h3 className="px-1 text-sm font-bold text-ink-500 uppercase tracking-wide mb-3">Escuelas recientes</h3>
          <div className="grid grid-cols-2 gap-2.5">
            {recentSchools.map(r => (
              <button
                key={r.escuelaId}
                onClick={() => onPickRecent(r)}
                className="card px-4 py-3.5 text-left active:scale-[0.98] active:bg-brand-50 transition-all"
              >
                <p className="font-bold text-ink-900 leading-tight line-clamp-2">{r.escuelaNombre}</p>
                <p className="text-xs text-ink-400 mt-1">{r.nivelNombre}</p>
              </button>
            ))}
          </div>
        </section>
      )}

      <h3 className="px-1 text-sm font-bold text-ink-500 uppercase tracking-wide mb-3">¿Qué buscas?</h3>
      <div className="space-y-3">
        <BigDoor
          emoji="🎒"
          title="Uniformes escolares"
          hint={options ? `Por nivel y escuela · ${plural(options.niveles.length, 'nivel', 'niveles')}` : 'Por nivel y escuela'}
          tone="bg-brand-100"
          onClick={() => onSelect('school')}
        />
        <BigDoor
          emoji="👕"
          title="Básicos"
          hint={options ? `Playeras, pants, calcetas… · ${plural(options.tipo_pieza_basics.length, 'tipo')}` : 'Playeras, pants, calcetas…'}
          tone="bg-avatar-2"
          onClick={() => onSelect('basics')}
        />
      </div>
    </div>
  )
}

function BigDoor({ emoji, title, hint, tone, onClick }) {
  return (
    <button
      onClick={onClick}
      className="w-full card p-5 flex items-center gap-4 text-left active:scale-[0.98] active:bg-surface-100 transition-all"
    >
      <span className={`w-16 h-16 rounded-2xl ${tone} flex items-center justify-center text-3xl shrink-0`}>{emoji}</span>
      <span className="flex-1 min-w-0">
        <span className="block text-lg font-extrabold text-ink-900">{title}</span>
        <span className="block text-sm text-ink-400 mt-0.5">{hint}</span>
      </span>
      <svg className="w-6 h-6 text-ink-300 shrink-0" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" /></svg>
    </button>
  )
}
