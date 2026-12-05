import { formatMoney, plural } from '../../services/format'

/** Presupuestos guardados que aun no se mandan a caja. */
export default function SavedQuotes({ quotes, busyId, onSend, onCancel }) {
  if (quotes.length === 0) return null
  return (
    <section className="mt-8">
      <h3 className="px-1 text-sm font-bold text-ink-500 uppercase tracking-wide mb-3">
        Guardados · por mandar a caja
      </h3>
      <div className="space-y-3">
        {quotes.map(q => (
          <div key={q.id} className="card p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-extrabold text-ink-900">{q.folio}</p>
                <p className="text-sm text-ink-500 mt-0.5 truncate">
                  {q.cliente_nombre ? `👤 ${q.cliente_nombre} · ` : ''}{plural(q.total_lineas, 'prenda')}
                </p>
              </div>
              <p className="font-extrabold text-brand-600 text-xl shrink-0">${formatMoney(q.total)}</p>
            </div>
            <div className="flex gap-2.5 mt-4">
              <button
                onClick={() => onSend(q)}
                disabled={busyId === q.id}
                className="flex-1 bg-success-500 text-white font-bold py-3.5 rounded-2xl active:bg-success-600 active:scale-[0.98] transition-all disabled:opacity-40"
              >
                {busyId === q.id ? 'Mandando…' : 'Mandar a caja'}
              </button>
              <button
                onClick={() => onCancel(q)}
                disabled={busyId === q.id}
                className="btn-secondary px-5 py-3.5 text-sm disabled:opacity-40"
              >
                Cancelar
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
