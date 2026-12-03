import { ListSkeleton } from '../../components/Skeleton'
import EmptyState from '../../components/EmptyState'
import { GENERO_LABEL, PRENDA_LABEL } from '../../services/catalog'
import FilterChips from './FilterChips'
import FamilyList from './FamilyList'

/** Ultimo paso del guiado: filtros (prenda, genero, pieza) + familias. */
export default function GuidedProducts({ guided, favorites, onAdd, addedSku }) {
  const { mode, products, options, filters, loadingProducts } = guided
  const isSchool = mode === 'school'
  const piezaOptions = isSchool ? products?.tipo_pieza_options : options?.tipo_pieza_basics

  const showPrenda = isSchool && products?.tipo_prenda_options?.length > 0
  const showGenero = isSchool && filters.tipoPrenda && products?.genero_options?.length > 1
  const showPieza = piezaOptions?.length > 0

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      {(showPrenda || showGenero || showPieza) && (
        <div className="bg-surface-0 border-b border-surface-200 px-4 py-2.5 shrink-0 space-y-2">
          {showPrenda && (
            <FilterChips
              options={products.tipo_prenda_options}
              selected={filters.tipoPrenda}
              onSelect={guided.setTipoPrenda}
              labelFn={v => PRENDA_LABEL[v] ?? v}
            />
          )}
          {showGenero && (
            <FilterChips
              options={products.genero_options}
              selected={filters.genero}
              onSelect={guided.setGenero}
              labelFn={v => GENERO_LABEL[v] ?? v}
            />
          )}
          {showPieza && (
            <FilterChips
              options={piezaOptions}
              selected={filters.tipoPiezaId}
              onSelect={guided.setTipoPiezaId}
              allLabel="Todas"
            />
          )}
        </div>
      )}

      <div className="flex-1 overflow-y-auto overscroll-contain px-4 pt-3 pb-28 space-y-3">
        {loadingProducts && <ListSkeleton count={3} />}

        {!loadingProducts && products?.families?.length === 0 && (
          <EmptyState
            icon="search"
            className="py-16"
            message={`No hay prendas con estos filtros.${isSchool && !filters.tipoPrenda ? ' Elige Oficial o Deportivo arriba.' : ''}`}
          />
        )}

        {!loadingProducts && products?.families && (
          <FamilyList families={products.families} favorites={favorites} onAdd={onAdd} addedSku={addedSku} />
        )}
      </div>
    </div>
  )
}
