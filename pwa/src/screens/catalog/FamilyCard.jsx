import { useMemo } from 'react'
import { Icon } from '../../components/icons'
import { formatMoney } from '../../services/format'
import { groupVariantsByColor, isVisibleColor, hasMixedPrices } from '../../services/catalog'

/**
 * Tarjeta de una prenda: nombre, precio, corazon de favorito y botones de
 * talla grandes agrupados por color. Tocar una talla la agrega.
 * Si las tallas cuestan distinto, cada boton muestra su precio.
 */
export default function FamilyCard({ family, onAdd, addedSku, isFav, onToggleFav }) {
  const byColor = useMemo(() => groupVariantsByColor(family.variantes), [family.variantes])
  const mixed = useMemo(() => hasMixedPrices(family.variantes), [family.variantes])
  const colors = Object.keys(byColor)

  return (
    <div className="card p-4">
      <div className="flex items-start gap-3 mb-3.5">
        <div className="flex-1 min-w-0">
          <p className="font-extrabold text-ink-900 text-[17px] leading-tight">{family.nombre_base}</p>
          <p className="mt-1 text-brand-600 font-extrabold text-lg">
            {mixed && <span className="text-xs text-ink-400 font-semibold mr-1">desde</span>}
            ${formatMoney(family.precio_desde)}
          </p>
        </div>
        <button
          onClick={onToggleFav}
          aria-label={isFav ? 'Quitar de favoritos' : 'Agregar a favoritos'}
          className={`w-11 h-11 rounded-full flex items-center justify-center transition-all active:scale-90 shrink-0
            ${isFav ? 'bg-brand-100 text-brand-600' : 'bg-surface-100 text-ink-300'}`}
        >
          <Icon name="heart" strokeWidth={2} filled={isFav} className="w-6 h-6" />
        </button>
      </div>

      <div className="space-y-3">
        {colors.map(color => (
          <div key={color}>
            {isVisibleColor(color) && colors.length > 1 && (
              <p className="text-xs text-ink-500 font-bold uppercase tracking-wide mb-1.5">{color}</p>
            )}
            {isVisibleColor(color) && colors.length === 1 && (
              <p className="text-xs text-ink-400 font-semibold mb-1.5">{color}</p>
            )}
            <div className="grid grid-cols-[repeat(auto-fill,minmax(60px,1fr))] gap-2">
              {byColor[color].map(v => (
                <SizeButton
                  key={v.sku}
                  talla={v.talla}
                  price={mixed ? v.precio_venta : null}
                  added={addedSku === v.sku}
                  onClick={() => onAdd(v, family.nombre_base)}
                />
              ))}
            </div>
          </div>
        ))}
        {colors.length === 0 && (
          <p className="text-sm text-ink-400 text-center py-2">Sin tallas disponibles</p>
        )}
      </div>
    </div>
  )
}

function SizeButton({ talla, price, added, onClick }) {
  return (
    <button
      onClick={onClick}
      className={`min-h-[52px] rounded-2xl flex flex-col items-center justify-center px-1 transition-all duration-150
        ${added
          ? 'bg-success-500 text-white scale-95'
          : 'bg-surface-100 text-ink-900 border border-surface-300 active:bg-brand-600 active:text-white active:border-brand-600 active:scale-95'
        }`}
    >
      <span className="text-base font-extrabold leading-none">{added ? '✓' : talla}</span>
      {price != null && !added && (
        <span className="text-[11px] font-semibold opacity-70 mt-1 leading-none">${Math.round(Number(price))}</span>
      )}
    </button>
  )
}
