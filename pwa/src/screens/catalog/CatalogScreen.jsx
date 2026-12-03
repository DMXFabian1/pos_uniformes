/**
 * Pantalla Catalogo. Arriba, buscador y pestañas Explorar / Favoritos.
 *   - Explorar: escuelas recientes y el flujo
 *     Uniformes/Basicos -> nivel -> escuela -> prendas (useGuidedCatalog).
 *   - Favoritos: prendas marcadas con ♥ por la vendedora.
 * Escribir en el buscador muestra resultados en cualquier pestaña.
 * Tocar una talla la agrega al presupuesto (useAddToCart, con "Deshacer").
 */
import { useRef, useState } from 'react'
import Spinner from '../../components/Spinner'
import SearchInput from '../../components/SearchInput'
import { useAddToCart } from '../../hooks/useAddToCart'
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
  const addToCart = useAddToCart()

  // Marca verde "✓" un momento sobre la talla recien agregada.
  const [addedSku, setAddedSku] = useState(null)
  const flashTimer = useRef(null)

  function handleAdd(variante, nombre) {
    addToCart(variante, nombre)
    setAddedSku(variante.sku)
    clearTimeout(flashTimer.current)
    flashTimer.current = setTimeout(() => setAddedSku(null), ADDED_FLASH_MS)
  }

  const addProps = { favorites, onAdd: handleAdd, addedSku }
  const searching = quickQ.trim().length > 0
  const { step, options, nivel } = guided

  return (
    <div className="flex flex-col h-full bg-surface-50">
      <div className="bg-surface-0 px-4 pt-3 pb-3 border-b border-surface-200 space-y-3 shrink-0">
        <SearchInput
          value={quickQ}
          onChange={setQuickQ}
          onClear={() => setQuickQ('')}
          placeholder="Buscar prenda, escuela o talla…"
        />
        {!searching && (
          <div className="flex gap-1 bg-surface-100 rounded-2xl p-1">
            <TabButton active={tab === 'guided'} onClick={() => setTab('guided')}>Explorar</TabButton>
            <TabButton active={tab === 'favorites'} onClick={() => setTab('favorites')}>
              ♥ Favoritos
              {favorites.keys.size > 0 && (
                <span className="ml-1.5 text-[11px] px-1.5 py-0.5 rounded-full font-bold bg-brand-100 text-brand-700">
                  {favorites.keys.size}
                </span>
              )}
            </TabButton>
          </div>
        )}
      </div>

      {searching && <QuickSearchResults query={quickQ} {...addProps} />}

      {!searching && tab === 'favorites' && <FavoritesTab {...addProps} />}

      {!searching && tab === 'guided' && (
        <>
          <Breadcrumbs crumbs={guided.crumbs} onBack={guided.goBack} />

          {step === 'mode' && guided.loadingOptions && <Spinner className="flex-1" />}
          {step === 'mode' && !guided.loadingOptions && (
            <ModePicker
              options={options}
              recentSchools={guided.recentSchools}
              onSelect={guided.setMode}
              onPickRecent={guided.goToSchool}
            />
          )}

          {step === 'nivel' && options && (
            <StepList
              title="¿Qué nivel?"
              items={options.niveles}
              onSelect={n => guided.setNivelId(n.id)}
              badgeFn={n => plural(n.escuelas.length, 'escuela')}
            />
          )}

          {step === 'escuela' && nivel && (
            <StepList title={`¿Qué escuela? · ${nivel.nombre}`} items={nivel.escuelas} onSelect={guided.pickEscuela} />
          )}

          {step === 'products' && <GuidedProducts guided={guided} {...addProps} />}
        </>
      )}
    </div>
  )
}

function TabButton({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      className={`flex-1 py-2.5 rounded-xl text-[15px] font-bold transition-all
        ${active ? 'bg-surface-0 text-ink-900 shadow-card' : 'text-ink-400'}`}
    >
      {children}
    </button>
  )
}
