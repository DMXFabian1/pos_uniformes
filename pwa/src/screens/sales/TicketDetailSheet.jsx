import { ListSkeleton } from '../../components/Skeleton'
import { Icon } from '../../components/icons'
import { formatMoney, formatDateTime } from '../../services/format'

/** Detalle de un ticket confirmado (prendas, descuento y total). */
export default function TicketDetailSheet({ ticket, loading, onClose }) {
  return (
    <div className="fixed inset-0 z-50 flex items-end animate-fade-in" onClick={onClose}>
      <div className="absolute inset-0 bg-ink-900/40 backdrop-blur-[2px]" />
      <div
        className="relative w-full bg-surface-0 rounded-t-[32px] p-6 max-h-[80vh] overflow-y-auto shadow-float animate-slide-up safe-area-bottom"
        onClick={e => e.stopPropagation()}
      >
        {loading && <div className="py-8"><ListSkeleton count={2} /></div>}
        {ticket && (
          <>
            <div className="flex items-start justify-between mb-5">
              <div>
                <p className="font-extrabold text-ink-900 text-xl">{ticket.folio}</p>
                {ticket.cliente_nombre && <p className="text-sm text-ink-500 mt-0.5">👤 {ticket.cliente_nombre}</p>}
                <p className="text-sm text-ink-400 mt-0.5">{formatDateTime(ticket.confirmada_at)}</p>
              </div>
              <button onClick={onClose} aria-label="Cerrar" className="text-ink-400 w-11 h-11 flex items-center justify-center rounded-xl active:bg-surface-100">
                <Icon name="close" strokeWidth={2} className="w-6 h-6" />
              </button>
            </div>

            <div className="space-y-2 mb-5">
              {ticket.lineas.map(l => (
                <div key={l.id} className="flex items-center justify-between bg-surface-100 rounded-2xl px-4 py-3">
                  <div className="flex-1 min-w-0">
                    <p className="font-semibold text-ink-900 truncate">{l.descripcion_snapshot ?? l.sku_snapshot}</p>
                    <p className="text-sm text-ink-400 mt-0.5">{l.cantidad} × ${formatMoney(l.precio_unitario)}</p>
                  </div>
                  <p className="font-bold text-ink-900 ml-3">${formatMoney(l.subtotal_linea)}</p>
                </div>
              ))}
            </div>

            <div className="border-t border-surface-200 pt-4 space-y-2">
              {Number(ticket.descuento_monto) > 0 && (
                <div className="flex justify-between text-ink-500">
                  <span>Descuento</span>
                  <span className="text-success-500 font-semibold">−${formatMoney(ticket.descuento_monto)}</span>
                </div>
              )}
              <div className="flex justify-between items-baseline">
                <span className="text-ink-700 font-semibold">Total</span>
                <span className="text-2xl font-black text-ink-900">${formatMoney(ticket.total)}</span>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
