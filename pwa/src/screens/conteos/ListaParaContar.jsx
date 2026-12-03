/**
 * Renglones de lo que se puede contar (escuelas o básicos): nombre grande,
 * cuándo se contó, y una etiqueta si toca o si alguien la está contando.
 */
import { Icon } from '../../components/icons'

export function Renglon({ titulo, ultimo, toca, enProceso, onClick, disabled }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className="w-full flex items-center gap-3 text-left bg-surface-0 border border-surface-200 rounded-2xl px-4 py-3.5 min-h-[64px] active:bg-surface-100 disabled:opacity-60 transition-colors"
    >
      <div className="flex-1 min-w-0">
        <p className="font-bold text-ink-900 text-[16px] leading-snug">{titulo}</p>
        {enProceso
          ? <p className="text-sm text-brand-700 font-semibold mt-0.5">Contando ahora · {enProceso.quien}{enProceso.hoja ? ` · ${enProceso.hoja}` : ''}</p>
          : ultimo?.texto && <p className="text-sm text-ink-400 mt-0.5">{ultimo.texto}</p>}
      </div>
      {toca && !enProceso && (
        <span className="shrink-0 bg-warning-50 text-warning-500 border border-warning-100 text-xs font-bold px-2.5 py-1 rounded-full">Toca</span>
      )}
      <Icon name="chevronRight" strokeWidth={2} className="w-5 h-5 text-ink-300 shrink-0" />
    </button>
  )
}

export function GrupoTitulo({ children, cuantos }) {
  return (
    <p className="text-xs font-bold uppercase tracking-wide text-ink-400 mt-5 mb-2 px-1">
      {children}{cuantos != null && <span className="text-ink-300"> · {cuantos}</span>}
    </p>
  )
}
