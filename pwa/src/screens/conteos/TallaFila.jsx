/**
 * Una talla de la hoja: talla grande a la izquierda y, a la derecha, − número +
 * con botones del tamaño del pulgar. Vacío se ve como «—» (no la conté), que
 * no es lo mismo que 0 (conté y no hay).
 */
import { colorVisible } from '../../services/conteo'

export default function TallaFila({ talla, valor, onPoner, onSumar, deshabilitada }) {
  const color = colorVisible(talla.color)
  const vacia = valor === null || valor === undefined
  return (
    <div className={`flex items-center gap-3 px-3 py-2.5 rounded-2xl ${vacia ? 'bg-surface-100' : 'bg-success-50'}`}>
      <div className="flex-1 min-w-0">
        <p className="text-[22px] font-black text-ink-900 leading-none">{talla.talla}</p>
        {(color || talla.quien) && (
          <p className="text-xs text-ink-400 mt-1 truncate">
            {color}{color && talla.quien ? ' · ' : ''}{talla.quien && !vacia ? `contó ${talla.quien}` : ''}
          </p>
        )}
      </div>
      <button
        onClick={() => onSumar(-1)}
        disabled={deshabilitada || vacia}
        aria-label={`Una menos en talla ${talla.talla}`}
        className="w-12 h-12 rounded-2xl bg-surface-0 border border-surface-300 text-2xl font-bold text-ink-700 active:scale-95 active:bg-surface-200 disabled:opacity-40 transition-transform"
      >−</button>
      <input
        inputMode="numeric"
        pattern="[0-9]*"
        aria-label={`Cuántas hay de talla ${talla.talla}`}
        value={vacia ? '' : String(valor)}
        placeholder="—"
        disabled={deshabilitada}
        onFocus={e => e.target.select()}
        onChange={e => onPoner(e.target.value.replace(/\D/g, ''))}
        className="w-16 h-12 rounded-2xl bg-surface-0 border-2 border-surface-300 focus:border-brand-500 outline-none text-center text-[22px] font-black text-ink-900 placeholder:text-ink-300"
      />
      <button
        onClick={() => onSumar(1)}
        disabled={deshabilitada}
        aria-label={`Una más en talla ${talla.talla}`}
        className="w-12 h-12 rounded-2xl bg-brand-600 text-white text-2xl font-bold active:scale-95 active:bg-brand-700 disabled:opacity-40 transition-transform"
      >+</button>
    </div>
  )
}
