/**
 * Hojas inferiores que aparecen despues de escanear:
 * cliente identificado, producto encontrado o codigo no reconocido.
 */
import BottomSheet from '../../components/BottomSheet'
import { formatMoney } from '../../services/format'

function SheetBody({ children }) {
  return <div className="flex-1 overflow-y-auto overscroll-contain px-5 pt-2 pb-2">{children}</div>
}

function SheetFooter({ children }) {
  return <div className="px-5 py-4 border-t border-surface-200 flex gap-3 shrink-0">{children}</div>
}

export function ClientSheet({ client, onCancel, onConfirm, autoSeconds }) {
  return (
    <BottomSheet onClose={onCancel} maxHeight="50vh">
      <SheetBody>
        <div className="flex items-center gap-4 mb-4">
          <div className="w-14 h-14 rounded-2xl bg-success-50 border border-success-100 flex items-center justify-center shrink-0 text-2xl">👤</div>
          <div className="flex-1 min-w-0">
            <p className="text-xs text-success-600 uppercase tracking-wide font-bold">¡Cliente encontrado!</p>
            <p className="font-bold text-ink-900 truncate text-lg mt-0.5">{client.nombre}</p>
            <p className="text-xs text-ink-500 mt-0.5">{client.tipo_cliente} · {client.nivel_lealtad}</p>
          </div>
          {client.descuento_preferente > 0 && (
            <span className="shrink-0 bg-success-50 text-success-500 border border-success-100 text-xs font-bold px-2.5 py-1.5 rounded-xl">
              -{client.descuento_preferente}%
            </span>
          )}
        </div>
        <p className="text-center text-sm text-ink-400">Te llevo al catálogo en {autoSeconds} segundos…</p>
      </SheetBody>
      <SheetFooter>
        <button onClick={onCancel} className="btn-secondary flex-1 py-4 text-base">Cancelar</button>
        <button onClick={onConfirm} className="btn-primary flex-[2] py-4 text-base">Ir al catálogo</button>
      </SheetFooter>
    </BottomSheet>
  )
}

export function ProductSheet({ variant, qty, onQtyChange, onCancel, onAdd }) {
  const chip = 'bg-surface-100 text-ink-500 text-xs font-medium px-3 py-1.5 rounded-xl border border-surface-200'
  return (
    <BottomSheet onClose={onCancel} maxHeight="60vh">
      <SheetBody>
        <div className="flex items-start justify-between mb-4">
          <div className="flex-1 min-w-0 pr-3">
            <p className="font-bold text-ink-900 text-lg leading-tight">{variant.nombre ?? variant.sku}</p>
            {variant.categoria && (
              <p className="text-xs text-ink-400 mt-1">{variant.categoria}{variant.marca ? ` · ${variant.marca}` : ''}</p>
            )}
          </div>
          <p className="text-3xl font-extrabold text-brand-600 shrink-0">${formatMoney(variant.precio_venta)}</p>
        </div>

        <div className="flex gap-2 flex-wrap mb-5">
          <span className={chip}>SKU: {variant.sku}</span>
          <span className={chip}>Talla {variant.talla}</span>
          <span className={chip}>{variant.color}</span>
        </div>

        <div className="flex items-center justify-between bg-surface-100 rounded-2xl px-5 py-4 border border-surface-200">
          <span className="text-sm text-ink-500 font-medium">Cantidad</span>
          <div className="flex items-center gap-5">
            <button onClick={() => onQtyChange(Math.max(1, qty - 1))} aria-label="Una menos"
              className="w-12 h-12 rounded-full bg-surface-0 border border-surface-300 text-ink-700 text-lg font-bold flex items-center justify-center active:bg-surface-200 shadow-card touch-target">−</button>
            <span className="text-2xl font-bold text-ink-900 w-6 text-center">{qty}</span>
            <button onClick={() => onQtyChange(qty + 1)} aria-label="Una más"
              className="w-12 h-12 rounded-full bg-brand-600 text-white text-lg font-bold flex items-center justify-center active:bg-brand-700 shadow-card touch-target">+</button>
          </div>
        </div>
        {qty > 1 && (
          <p className="text-right text-xs text-ink-400 mt-2">
            Subtotal: <span className="font-semibold text-ink-700">${formatMoney(variant.precio_venta * qty)}</span>
          </p>
        )}
      </SheetBody>
      <SheetFooter>
        <button onClick={onCancel} className="btn-secondary flex-1 py-4 text-base">Otro</button>
        <button onClick={onAdd} className="btn-primary flex-[2] py-4 text-base">
          Agregar{qty > 1 ? ` ${qty}` : ''} al presupuesto
        </button>
      </SheetFooter>
    </BottomSheet>
  )
}

export function UnknownCodeSheet({ raw, onRetry }) {
  return (
    <BottomSheet onClose={onRetry} maxHeight="40vh">
      <SheetBody>
        <div className="flex items-center gap-4">
          <div className="w-14 h-14 rounded-2xl bg-warning-50 border border-warning-100 flex items-center justify-center text-2xl shrink-0">?</div>
          <div>
            <p className="font-bold text-ink-900 text-lg">No encontré este código</p>
            <p className="text-sm text-ink-500 mt-0.5">Revisa que la etiqueta no esté maltratada o escríbelo a mano.</p>
            <p className="text-xs text-ink-400 break-all mt-1">{raw}</p>
          </div>
        </div>
      </SheetBody>
      <div className="px-5 py-4 border-t border-surface-200 shrink-0">
        <button onClick={onRetry} className="w-full btn-primary py-4 text-base">Intentar de nuevo</button>
      </div>
    </BottomSheet>
  )
}
