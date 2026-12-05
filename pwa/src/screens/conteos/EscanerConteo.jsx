/**
 * Contar escaneando (ayuda, no el camino principal: no todo trae etiqueta).
 * Cada etiqueta que pasa por la cámara suma 1 a su talla en la hoja abierta.
 * La misma etiqueta no cuenta dos veces hasta que sale del cuadro.
 */
import { useMemo, useRef, useState } from 'react'
import Scanner from '../../components/Scanner'
import { catalogApi } from '../../api/catalog'
import { crearGuardiaRepeticion } from '../../services/conteo'

const MAX_LECTURAS = 6

export default function EscanerConteo({ indice, sumarA, onCerrar }) {
  const guardia = useMemo(() => crearGuardiaRepeticion(), [])
  const cache = useRef(new Map())          // código → variante_id (o null si no existe)
  const [lecturas, setLecturas] = useState([])
  const [aviso, setAviso] = useState(null)
  const [total, setTotal] = useState(0)

  async function alLeer(codigo) {
    let vid = cache.current.get(codigo)
    if (vid === undefined) {
      try {
        const v = await catalogApi.bySku(codigo)
        vid = Number(v.id)
      } catch (e) {
        vid = e.status === 404 ? null : undefined
        if (vid === undefined) {
          setAviso({ tipo: 'error', texto: 'Sin conexión: no se pudo leer. Anótala a mano.' })
          return
        }
      }
      cache.current.set(codigo, vid)
    }
    const ubic = vid != null ? indice.get(vid) : null
    if (!ubic) {
      if (navigator.vibrate) navigator.vibrate([80, 60, 80])
      setAviso({ tipo: 'error', texto: vid == null ? 'No conozco esa etiqueta.' : 'Esa pieza no es de este conteo. Apártala.' })
      return
    }
    const { despues } = sumarA(vid, 1)
    setAviso(null)
    setTotal(n => n + 1)
    setLecturas(l => [{ id: Date.now() + Math.random(), vid, ...ubic, despues }, ...l].slice(0, MAX_LECTURAS))
  }

  function deshacer() {
    const [ultima, ...resto] = lecturas
    if (!ultima) return
    sumarA(ultima.vid, -1)
    setTotal(n => Math.max(0, n - 1))
    setLecturas(resto)
  }

  const ultima = lecturas[0]

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-ink-900">
      <div className="relative flex-1 min-h-0">
        <Scanner onScan={alLeer} active repeatGuard={guardia} />
        <button
          onClick={onCerrar}
          className="absolute top-4 left-4 bg-ink-900/70 backdrop-blur text-white font-bold px-4 py-2.5 rounded-full active:scale-95"
        >
          ✓ Listo
        </button>
        <span className="absolute top-5 right-4 text-white/80 text-sm font-semibold bg-ink-900/60 px-3 py-1.5 rounded-full">
          {total} {total === 1 ? 'pieza' : 'piezas'}
        </span>
      </div>

      <div className="bg-surface-0 rounded-t-[28px] px-5 pt-5 pb-6 safe-area-bottom shrink-0 min-h-[220px]">
        {aviso && (
          <div className="bg-danger-50 border border-danger-100 text-danger-600 rounded-2xl px-4 py-3 font-semibold mb-3">
            {aviso.texto}
          </div>
        )}
        {ultima ? (
          <div className="flex items-center gap-3">
            <div className="flex-1 min-w-0">
              <p className="text-sm text-ink-400 truncate">{ultima.prenda}</p>
              <p className="text-2xl font-black text-ink-900">Talla {ultima.talla}</p>
            </div>
            <div className="text-right shrink-0">
              <p className="text-xs text-ink-400">van</p>
              <p className="text-4xl font-black text-brand-700 leading-none">{ultima.despues}</p>
            </div>
          </div>
        ) : (
          !aviso && <p className="text-ink-500 text-center py-4">Pasa la etiqueta de cada pieza frente a la cámara, una por una.</p>
        )}
        {lecturas.length > 1 && (
          <div className="mt-3 space-y-1">
            {lecturas.slice(1).map(l => (
              <p key={l.id} className="text-sm text-ink-400 truncate">{l.prenda} · {l.talla} → {l.despues}</p>
            ))}
          </div>
        )}
        <div className="flex gap-3 mt-4">
          <button onClick={deshacer} disabled={!ultima} className="btn-secondary flex-1 py-3.5 text-base disabled:opacity-40">
            Deshacer la última
          </button>
          <button onClick={onCerrar} className="btn-primary flex-1 py-3.5 text-base">Listo</button>
        </div>
      </div>
    </div>
  )
}
