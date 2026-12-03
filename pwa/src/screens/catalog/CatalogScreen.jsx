/**
 * Pantalla Catalogo. Dos pestañas:
 *   - Guiado: busqueda rapida arriba; si no hay texto, flujo
 *     Uniformes/Basicos -> nivel -> escuela -> productos (useGuidedCatalog).
 *   - Favoritos: familias marcadas con corazon por la empleada.
 * Tocar una talla la agrega al presupuesto en curso (CartContext).
 */
import { useRef, useState } from 'react'
import { useCart } from '../../context/CartContext'
import { useToast } from '../../components/Toast'
import Spinner from '../../components/Spinner'
import SearchInput from '../../components/SearchInput'
import { useFavorites } from '../../hooks/useFavorites'
import { useGuidedCatalog } from '../../hooks/useGuidedCatalog'
import { plural } from '../../services/format'
import Breadcrumbs from './Breadcrumbs'
import FavoritesTab from './FavoritesTab'
import GuidedProducts from './GuidedProducts'
import ModePicker from './ModePicker'
import QuickSearchResults from './QuickSearchResults'
import StepList from './StepList'

const ADDED_FLASH_MS = 900

export default function CatalogScreen() {
  const [tab, setTab] = useState('guided') // 'guided' | 'favorites'
  const [quickQ, setQuickQ] = useState('')
  const guided = useGuidedCatalog()
  const favorites = useFavorites()
  const { client, addLine } = useCart()
  const { show: toast } = useToast()

  // Marca verde "✓" un momento sobre la talla recien agregada.
  const [addedSku, setAddedSku] = useState(null)
  const flashTimer = useRef(null)

  function handleAdd(variante, nombre) {
    addLine(
      { sku: variante.sku, talla: variante.talla, color: variante.color, precio_venta: Number(variante.precio_venta) },
      { nombre },
    )
    setAddedSku(variante.sku)
    navigator.vibrate?.(40)
    toast(`${nombre} T${variante.talla} agregado`)
    clearTimeout(flashTimer.current)
    flashTimer.current = setTimeout(() => setAddedSku(null), ADDED_FLASH_MS)
  }

  function openFavorites() {
    setTab('favorites')
    guided.setMode(null)
  }

  const addProps = { favorites, onAdd: handleAdd, addedSku }
  const searching = quickQ.trim().length > 0
  const { step, options, nivel } = guided

  return (
    <div className="flex flex-col h-full bg-surface-50">
      <div className="bg-surface-0 px-4 pt-4 pb-3 border-b border-surface-200 space-y-2.5 shrink-0">
        {client && (
          <div className="flex items-center gap-2 bg-brand-50 border border-brand-200 rounded-xl px-3 py-2">
            <span className="text-brand-600 text-sm">👤</span>
            <span className="text-brand-800 text-sm font-medium flex-1 truncate">{client.nombre}</span>
          </div>
        )}
        <div className="flex gap-1 bg-surface-100 rounded-xl p-1 border border-surface-200">
          <TabButton active={tab === 'guided'} onClick={() => setTab('guided')}>Guiado</TabButton>
          <TabButton active={tab === 'favorites'} onClick={openFavorites}>
            Favoritos
            {favorites.keys.size > 0 && (
              <span className={`ml-1.5 text-[10px] px-1.5 py-0.5 rounded-full font-bold
                ${tab === 'favorites' ? 'bg-brand-100 text-brand-700' : 'bg-surface-200 text-ink-500'}`}>
                {favorites.keys.size}
              </span>
            )}
          </TabButton>
        </div>
      </div>

      {tab === 'favorites' && <FavoritesTab {...addProps} />}

      {tab === 'guided' && (
        <>
          <div className="bg-surface-0 px-4 py-2.5 border-b border-surface-200 shrink-0">
            <SearchInput
              value={quickQ}
              onChange={setQuickQ}
              onClear={() => setQuickQ('')}
              placeholder="Busqueda rapida..."
            />
          </div>

          {searching && <QuickSearchResults query={quickQ} {...addProps} />}

          {!searching && (
            <>
              <Breadcrumbs crumbs={guided.crumbs} />

              {step === 'mode' && guided.loadingOptions && <Spinner className="flex-1" />}
              {step === 'mode' && !guided.loadingOptions && (
                <ModePicker options={options} onSelect={guided.setMode} />
              )}

              {step === 'nivel' && options && (
                <StepSection title="Nivel educativo">
                  <StepList
                    items={options.niveles}
                    onSelect={n => guided.setNivelId(n.id)}
                    badgeFn={n => plural(n.escuelas.length, 'escuela')}
                  />
                </StepSection>
              )}

              {step === 'escuela' && nivel && (
                <StepSection title={`Escuela — ${nivel.nombre}`}>
                  <StepList items={nivel.escuelas} onSelect={e => guided.setEscuelaId(e.id)} />
                </StepSection>
              )}

              {step === 'products' && <GuidedProducts guided={guided} {...addProps} />}
            </>
          )}
        </>
      )}
    </div>
  )
}

function TabButton({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      className={`flex-1 py-2.5 rounded-lg text-sm font-semibold transition-all
        ${active ? 'bg-surface-0 text-ink-900 shadow-card' : 'text-ink-400'}`}
    >
      {children}
    </button>
  )
}

function StepSection({ title, children }) {
  return (
    <div className="flex-1 min-h-0 py-3">
      <p className="text-xs text-ink-400 uppercase tracking-wide font-semibold px-4 mb-3">{title}</p>
      {children}
    </div>
  )
}
