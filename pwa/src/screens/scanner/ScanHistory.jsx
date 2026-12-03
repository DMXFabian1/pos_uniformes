import { useState } from 'react'
import { formatMoney } from '../../services/format'

/** Boton "Recientes (n)" con los ultimos escaneos; tocar uno lo vuelve a procesar. */
export default function ScanHistory({ history, onPick }) {
  const [open, setOpen] = useState(false)
  if (history.length === 0) return null

  return (
    <div className="absolute top-3 right-3">
      <button
        onClick={() => setOpen(o => !o)}
        className="flex items-center gap-1.5 bg-ink-900/70 backdrop-blur-md
          text-white/80 text-xs font-medium px-3.5 py-2.5 rounded-full border border-white/10 touch-target"
      >
        Recientes
        <span className="bg-white/20 text-white text-[10px] rounded-full w-5 h-5 flex items-center justify-center font-bold">
          {history.length}
        </span>
      </button>

      {open && (
        <div className="absolute top-12 right-0 w-72 bg-ink-900/90 backdrop-blur-lg
          rounded-2xl overflow-hidden shadow-float border border-white/10 mt-1 animate-fade-in">
          {history.map((h, i) => (
            <button
              key={i}
              onClick={() => { setOpen(false); onPick(h.raw) }}
              className="w-full flex items-center gap-3 px-4 py-3 active:bg-white/10
                border-b border-white/5 last:border-0 text-left touch-target"
            >
              <span className="text-base shrink-0">{h.type === 'client' ? '👤' : '📦'}</span>
              <div className="flex-1 min-w-0">
                <p className="text-white text-xs font-medium truncate">{h.label}</p>
                <p className="text-white/40 text-[11px] truncate">{h.subLabel}</p>
              </div>
              {h.price && <p className="text-white/70 text-xs font-semibold shrink-0">${formatMoney(h.price)}</p>}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
