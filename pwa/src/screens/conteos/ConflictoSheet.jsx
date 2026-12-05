/**
 * Mientras contabas, otra compañera anotó otro número en la misma talla.
 * No se pisa sin preguntar: se elige con un toque.
 */
import Hoja from './Hoja'

export default function ConflictoSheet({ conflicto, onMio, onDeElla }) {
  const { conflictos } = conflicto
  const quien = conflictos[0]?.quien || 'otra compañera'
  return (
    <Hoja>
      <div className="text-4xl mb-2">🤝</div>
      <p className="text-xl font-extrabold text-ink-900">{quien} también contó aquí</p>
      <p className="text-sm text-ink-500 mt-1 mb-4">Anotaron un número distinto al tuyo. ¿Cuál se queda?</p>
      <div className="space-y-2">
        {conflictos.map(c => (
          <div key={c.variante_id} className="flex items-center justify-between bg-surface-100 rounded-2xl px-4 py-3">
            <div className="min-w-0">
              <p className="font-bold text-ink-900 truncate">{c.producto} · {c.talla}</p>
              <p className="text-xs text-ink-400">{c.quien} {c.cuando}</p>
            </div>
            <p className="text-sm text-ink-700 shrink-0 ml-3">
              Ella <b className="text-lg">{c.fisico_suyo}</b> · Tú <b className="text-lg">{c.fisico_tuyo ?? '—'}</b>
            </p>
          </div>
        ))}
      </div>
      <div className="flex gap-3 mt-5">
        <button onClick={onDeElla} className="btn-secondary flex-1 py-4 text-base">Dejar el de {quien}</button>
        <button onClick={onMio} className="btn-primary flex-1 py-4 text-base">Poner el mío</button>
      </div>
      <p className="text-xs text-ink-400 text-center mt-3">Si no están seguras, vuelvan a contar juntas esa talla.</p>
    </Hoja>
  )
}
