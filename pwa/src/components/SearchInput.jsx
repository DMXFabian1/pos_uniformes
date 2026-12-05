import { Icon } from './icons'

/** Campo de busqueda con lupa y boton opcional para limpiar. */
export default function SearchInput({ value, onChange, onClear, placeholder = 'Buscar...', autoFocus = false }) {
  return (
    <div className="relative">
      <input
        type="search"
        value={value}
        onChange={e => onChange(e.target.value)}
        placeholder={placeholder}
        className="input-field pl-10"
        autoFocus={autoFocus}
      />
      <Icon name="search" strokeWidth={2} className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-300" />
      {value && onClear && (
        <button
          onClick={onClear}
          aria-label="Limpiar busqueda"
          className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-300 active:text-ink-700 w-6 h-6 flex items-center justify-center"
        >
          <Icon name="close" strokeWidth={2} className="w-4 h-4" />
        </button>
      )}
    </div>
  )
}
