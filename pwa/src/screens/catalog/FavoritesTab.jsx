import { useEffect, useState } from 'react'
import { catalogApi } from '../../api/catalog'
import { ListSkeleton } from '../../components/Skeleton'
import EmptyState from '../../components/EmptyState'
import { selectFavoriteFamilies } from '../../services/catalog'
import FamilyList from './FamilyList'

/** Pestaña Favoritos: trae Basicos + Uniformes y deja solo las familias marcadas. */
export default function FavoritesTab({ favorites, onAdd, addedSku }) {
  const [families, setFamilies] = useState(null)
  const [loading, setLoading] = useState(false)
  const favKeys = favorites.keys

  useEffect(() => {
    if (favKeys.size === 0) { setFamilies([]); return }
    let alive = true
    setLoading(true)
    Promise.all([
      catalogApi.guidedProducts({ mode: 'basics' }).catch(() => ({ families: [] })),
      catalogApi.guidedProducts({ mode: 'school' }).catch(() => ({ families: [] })),
    ])
      .then(([basics, school]) => {
        if (alive) setFamilies(selectFavoriteFamilies([basics.families, school.families], favKeys))
      })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [favKeys])

  if (loading) return <div className="flex-1 p-4"><ListSkeleton count={3} /></div>

  if (!families || families.length === 0) {
    return (
      <EmptyState
        icon="heart"
        size="lg"
        className="flex-1 px-8"
        title="Aún no tienes favoritos"
        message="Toca el ♥ de las prendas que más vendes para tenerlas aquí a la mano."
      />
    )
  }

  return (
    <div className="flex-1 overflow-y-auto overscroll-contain px-4 pt-3 pb-28 space-y-3">
      <FamilyList families={families} favorites={favorites} onAdd={onAdd} addedSku={addedSku} />
    </div>
  )
}
