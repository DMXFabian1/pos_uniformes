import SwipeToDelete from '../../components/SwipeToDelete'
import { formatMoney } from '../../services/format'
import { isVisibleColor } from '../../services/catalog'

/** Una prenda del presupuesto: nombre, talla, contador grande y subtotal. */
export default function CartLine({ line, onQty, onRemove }) {
  return (
    <SwipeToDelete onDelete={onRemove} rounded={false}>
      <div className="bg-surface-0 p-4 flex items-center gap-3">
        <div className="flex-1 min-w-0">
          <p className="font-bold text-ink-900 leading-snug">{line.nombre || line.descripcion}</p>
          <p className="text-sm text-ink-500 mt-0.5">
            Talla <b className="text-ink-900">{line.talla}</b>
            {isVisibleColor(line.color) && line.color ? ` · ${line.color}` : ''}
            <span className="text-ink-400"> · ${formatMoney(line.precio)} c/u</span>
          </p>
          <p className="font-extrabold text-brand-600 text-lg mt-1">${formatMoney(line.subtotal)}</p>
        </div>
        <div className="flex items-center bg-surface-100 rounded-2xl border border-surface-200 shrink-0">
          <button
            onClick={() => onQty(line.cantidad - 1)}
            aria-label={line.cantidad === 1 ? 'Quitar prenda' : 'Una menos'}
            className="w-12 h-12 flex items-center justify-center text-2xl font-bold text-ink-700 active:bg-surface-200 rounded-l-2xl"
          >
            {line.cantidad === 1 ? '🗑' : '−'}
          </button>
          <span className="w-8 text-center text-lg font-extrabold text-ink-900">{line.cantidad}</span>
          <button
            onClick={() => onQty(line.cantidad + 1)}
            aria-label="Una más"
            className="w-12 h-12 flex items-center justify-center text-2xl font-bold text-brand-600 active:bg-surface-200 rounded-r-2xl"
          >
            +
          </button>
        </div>
      </div>
    </SwipeToDelete>
  )
}
