/**
 * Favoritos de la empleada (familias marcadas con corazon).
 * Actualizacion optimista: se marca al instante, se confirma con lo que
 * responda el servidor y se revierte si la llamada falla.
 */
import { useCallback, useEffect, useState } from 'react'
import { favoritesApi } from '../api/favorites'
import { toggleInSet } from '../services/catalog'

export function useFavorites() {
  const [keys, setKeys] = useState(() => new Set())
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    favoritesApi.list()
      .then(data => setKeys(new Set(data.product_keys ?? [])))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const toggle = useCallback(async (productKey) => {
    setKeys(prev => toggleInSet(prev, productKey))
    try {
      const res = await favoritesApi.toggle(productKey)
      setKeys(prev => toggleInSet(prev, productKey, res.active))
    } catch {
      setKeys(prev => toggleInSet(prev, productKey))
    }
  }, [])

  const isFav = useCallback((key) => keys.has(key), [keys])

  return { keys, loading, toggle, isFav }
}
