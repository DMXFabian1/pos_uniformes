import { porcentaje } from '../../services/conteo'

/** Barra de avance de un conteo (tallas capturadas / total). */
export default function BarraAvance({ avance, claro = false }) {
  const pct = porcentaje(avance)
  return (
    <div className={`h-2.5 rounded-full overflow-hidden ${claro ? 'bg-white/25' : 'bg-surface-200'}`}>
      <div
        className={`h-full rounded-full transition-[width] duration-500 ${claro ? 'bg-white' : pct === 100 ? 'bg-success-500' : 'bg-brand-500'}`}
        style={{ width: `${pct}%` }}
      />
    </div>
  )
}
