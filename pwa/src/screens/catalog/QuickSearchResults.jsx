import { useEffect, useState } from 'react'
import { catalogApi } from '../../api/catalog'
import { ListSkeleton } from '../../components/Skeleton'
import EmptyState from '../../components/EmptyState'
import { useDebouncedValue } from '../../hooks/useDebouncedValue'
import FamilyList from './FamilyList'

/** Resultados de la busqueda rapida (Meilisearch via /api/v1/search). */
export default function QuickSearchResults({ query, favorites, onAdd, addedSku }) {
  const debounced = useDebouncedValue(query.trim(), 250)
  const [results, setResults] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!debounced) { setResults(null); return }
    let alive = true
    setLoading(true)
    catalogApi.quickSearch(debounced)
      .then(data => { if (alive) setResults(data?.families ?? []) })
      .catch(() => { if (alive) setResults(null) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [debounced])

  return (
    <div className="flex-1 overflow-y-auto overscroll-contain px-4 pt-3 pb-28 space-y-3">
      {loading && <ListSkeleton count={3} />}
      {!loading && results?.length === 0 && (
        <EmptyState icon="search" className="py-16" message={`No encontré “${query}”. Prueba con otra palabra.`} />
      )}
      {!loading && results && (
        <FamilyList families={results} favorites={favorites} onAdd={onAdd} addedSku={addedSku} />
      )}
    </div>
  )
}
