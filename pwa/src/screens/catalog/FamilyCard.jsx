import { useMemo } from 'react'
import { Icon } from '../../components/icons'
import { formatMoney } from '../../services/format'
import { groupVariantsByColor, isVisibleColor } from '../../services/catalog'

/**
 * Tarjeta de una familia de producto: nombre, precio "desde", corazon de
 * favorito y botones de talla agrupados por color. Tocar una talla la agrega.
 */
export default function FamilyCard({ family, onAdd, addedSku, isFav, onToggleFav }) {
  const byColor = useMemo(() => groupVariantsByColor(family.variantes), [family.variantes])
  const colors = Object.keys(byColor)

  return (
    <div className="card p-4">
      <div className="flex items-start justify-between mb-3">
        <div className="flex-1 min-w-0 pr-2">
          <p className="font-bold text-ink-900 leading-tight">{family.nombre_base}</p>
          {family.tipo_pieza && (
            <span className="inline-block mt-1.5 text-[11px] bg-surface-100 text-ink-500 px-2.5 py-0.5 rounded-lg border border-surface-200 font-medium">
              {family.tipo_pieza}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2.5 shrink-0">
          <div className="text-right">
            <p className="font-extrabold text-brand-600 text-lg">${formatMoney(family.precio_desde)}</p>
            {family.variantes.length > 1 && <p className="text-[10px] text-ink-400">desde</p>}
          </div>
          <button
            onClick={onToggleFav}
            className={`w-9 h-9 rounded-full flex items-center justify-center transition-all active:scale-90 touch-target
              ${isFav ? 'bg-brand-100 text-brand-600' : 'bg-surface-100 text-ink-300'}`}
            title={isFav ? 'Quitar de favoritos' : 'Agregar a favoritos'}
          >
            <Icon name="heart" strokeWidth={2} filled={isFav} />
          </button>
        </div>
      </div>

      <div className="space-y-2.5">
        {colors.map(color => (
          <div key={color} className="flex items-center gap-2.5">
            {isVisibleColor(color) && (
              <span className="text-[11px] text-ink-400 font-medium shrink-0 w-20 truncate" title={color}>
                {color}
              </span>
            )}
            <div className="flex gap-1.5 flex-wrap">
              {byColor[color].map(v => (
                <SizeButton key={v.sku} talla={v.talla} added={addedSku === v.sku} onClick={() => onAdd(v, family.nombre_base)} />
              ))}
            </div>
          </div>
        ))}
        {colors.length === 0 && (
          <p className="text-xs text-ink-400 text-center py-2">Sin variantes disponibles</p>
        )}
      </div>
    </div>
  )
}

function SizeButton({ talla, added, onClick }) {
  return (
    <button
      onClick={onClick}
      className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all duration-150 touch-target
        ${added
          ? 'bg-success-500 text-white scale-90'
          : 'bg-surface-100 text-ink-700 border border-surface-200 active:bg-brand-600 active:text-white active:border-brand-600 active:scale-95'
        }`}
    >
      {added ? '✓' : talla}
    </button>
  )
}
