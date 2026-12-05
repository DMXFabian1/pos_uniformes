import { useState } from 'react'

/** Barra inferior de la camara: teclear un codigo a mano o ir al catalogo. */
export default function ScannerActions({ onSubmitCode, onGoToCatalog }) {
  const [manual, setManual] = useState(false)
  const [value, setValue] = useState('')

  function submit(e) {
    e.preventDefault()
    const code = value.trim()
    if (!code) return
    setManual(false)
    setValue('')
    onSubmitCode(code)
  }

  return (
    <div className="shrink-0 bg-ink-900 px-5 py-3 pb-5 border-t border-white/5">
      {manual ? (
        <form onSubmit={submit} className="flex gap-2">
          <input
            autoFocus
            type="text"
            value={value}
            onChange={e => setValue(e.target.value)}
            placeholder="Escribe el código…"
            className="flex-1 bg-white/10 text-white placeholder-white/30 rounded-2xl px-4 py-3.5 text-base outline-none border border-white/10 focus:border-brand-400"
          />
          <button type="submit" className="btn-primary px-5 py-3.5">Buscar</button>
          <button type="button" onClick={() => setManual(false)} aria-label="Cerrar" className="text-white/60 px-3 text-lg active:text-white">✕</button>
        </form>
      ) : (
        <div className="flex gap-2.5">
          <DarkButton onClick={() => setManual(true)}>⌨️ Escribir código</DarkButton>
          <DarkButton onClick={onGoToCatalog}>📚 Ir al catálogo</DarkButton>
        </div>
      )}
    </div>
  )
}

function DarkButton({ onClick, children }) {
  return (
    <button
      onClick={onClick}
      className="flex-1 bg-white/10 text-white py-4 rounded-2xl text-[15px] font-bold active:bg-white/20 border border-white/10"
    >
      {children}
    </button>
  )
}
