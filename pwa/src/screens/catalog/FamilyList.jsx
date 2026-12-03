import FamilyCard from './FamilyCard'

/** Lista de FamilyCard conectada a favoritos. */
export default function FamilyList({ families, favorites, onAdd, addedSku }) {
  return families.map(family => (
    <FamilyCard
      key={family.key}
      family={family}
      onAdd={onAdd}
      addedSku={addedSku}
      isFav={favorites.isFav(family.key)}
      onToggleFav={() => favorites.toggle(family.key)}
    />
  ))
}
