/**
 * Fila horizontal de chips de un solo valor. Tocar el activo lo desactiva.
 * `options` puede ser una lista de strings o de objetos { id, nombre }.
 * Con `allLabel` se agrega al inicio un chip "Todas" que limpia el filtro.
 */
export default function FilterChips({ options, selected, onSelect, labelFn, allLabel }) {
  if (!options || options.length === 0) return null
  return (
    <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-none">
      {allLabel && (
        <Chip active={selected == null} onClick={() => onSelect(null)}>{allLabel}</Chip>
      )}
      {options.map(opt => {
        const key = typeof opt === 'object' ? opt.id : opt
        const label = typeof opt === 'object' ? opt.nombre : (labelFn?.(opt) ?? opt)
        const active = selected === key
        return (
          <Chip key={key} active={active} onClick={() => onSelect(active ? null : key)}>{label}</Chip>
        )
      })}
    </div>
  )
}

function Chip({ active, onClick, children }) {
  return (
    <button onClick={onClick} className={`chip touch-target ${active ? 'chip-active' : 'chip-inactive'}`}>
      {children}
    </button>
  )
}
