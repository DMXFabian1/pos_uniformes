/**
 * Contar (inicio): lo tuyo a medias primero, luego lo que toca, y abajo
 * todas las escuelas y los básicos con buscador. Al tocar una se abre (o se
 * sigue) su hoja en /contar/:id. Sin papel: se captura aquí mientras se cuenta.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { conteosApi } from '../../api/conteos'
import PullToRefresh from '../../components/PullToRefresh'
import SearchInput from '../../components/SearchInput'
import { ListSkeleton } from '../../components/Skeleton'
import { useToast } from '../../components/Toast'
import { useConfirm } from '../../components/ConfirmModal'
import { useSession } from '../../context/SessionContext'
import {
  agruparEscuelas, contadaHacePoco, filtrarBasicos, porcentaje, queSeCuenta, separarAbiertas,
} from '../../services/conteo'
import BarraAvance from './BarraAvance'
import ElegirPrendaSheet from './ElegirPrendaSheet'
import { GrupoTitulo, Renglon } from './ListaParaContar'

export default function ConteosScreen() {
  const [datos, setDatos] = useState(null)
  const [fallo, setFallo] = useState(false)
  const [tab, setTab] = useState('escuelas')
  const [busqueda, setBusqueda] = useState('')
  const [verTodas, setVerTodas] = useState(false)
  const [basicoAbierto, setBasicoAbierto] = useState(null)
  const [abriendo, setAbriendo] = useState(false)
  const navigate = useNavigate()
  const { show } = useToast()
  const { confirm } = useConfirm()
  const { session } = useSession()

  const cargar = useCallback(async () => {
    try {
      setDatos(await conteosApi.inicio())
      setFallo(false)
    } catch {
      setFallo(true)
    }
  }, [])

  useEffect(() => { cargar() }, [cargar])

  const enTienda = datos?.modo !== 'casa'
  const { mias, otras } = useMemo(() => separarAbiertas(datos?.abiertas ?? [], session?.employee_name), [datos, session])
  const escuelas = useMemo(
    () => agruparEscuelas(datos?.escuelas ?? [], { busqueda, verTodas }), [datos, busqueda, verTodas])
  const basicos = useMemo(() => filtrarBasicos(datos?.basicos ?? [], busqueda), [datos, busqueda])

  async function empezar({ escuela = null, tipoPieza = '', prenda = '', ultimo, enProceso }) {
    setBasicoAbierto(null)
    const que = queSeCuenta({ escuela, tipoPieza, prenda })
    if (enProceso) {
      const ok = await confirm({
        title: `${que}: la está contando ${enProceso.quien}`,
        message: '¿Le ayudas? Entras a la misma hoja y lo que anotes queda a tu nombre.',
        confirmLabel: 'Sí, ayudar', cancelLabel: 'No',
      })
      if (ok) navigate(`/contar/${enProceso.jornada_id}`)
      return
    }
    const ok = await confirm({
      title: `¿Empezar a contar ${que}?`,
      message: contadaHacePoco(ultimo)
        ? `Ojo: ya se contó ${ultimo.texto}. Si no hace falta, mejor cuenta otra.`
        : 'Cuenta en el piso y ve anotando aquí. Todo se guarda solo.',
      confirmLabel: 'Empezar', cancelLabel: 'Cancelar',
    })
    if (!ok) return
    setAbriendo(true)
    try {
      const hoja = await conteosApi.abrir({ escuelaId: escuela?.escuela_id ?? null, tipoPieza, prenda })
      if (hoja.en_proceso) show(`Ya la estaba contando ${hoja.en_proceso.quien}. Sigues en su misma hoja.`, { type: 'info', duration: 4000 })
      navigate(`/contar/${hoja.jornada.id}`)
    } catch (e) {
      show(e.message || 'No se pudo empezar el conteo.', { type: 'error' })
    } finally {
      setAbriendo(false)
    }
  }

  function tocarBasico(b) {
    if ((b.prendas ?? []).length > 1) setBasicoAbierto(b)
    else empezar({ tipoPieza: b.tipo_pieza, ultimo: b.ultimo, enProceso: b.en_proceso })
  }

  return (
    <PullToRefresh onRefresh={cargar} className="h-full px-4 pt-4 pb-8">
      <section className="rounded-[24px] bg-gradient-to-br from-brand-500 to-brand-700 text-white px-5 py-4 shadow-card">
        <p className="text-xl font-black tracking-tight">Contar inventario</p>
        <p className="text-white/85 text-sm mt-0.5 leading-snug">
          Sin papel: cuenta en el piso y anota aquí. Se guarda solo, prenda por prenda.
        </p>
      </section>

      {!datos && !fallo && <div className="mt-4"><ListSkeleton count={3} /></div>}

      {fallo && !datos && (
        <div className="card p-6 text-center mt-4">
          <div className="text-4xl mb-2">📡</div>
          <p className="font-bold text-ink-900">No se pudo cargar</p>
          <p className="text-sm text-ink-500 mt-1">Revisa el WiFi y jala hacia abajo para reintentar.</p>
        </div>
      )}

      {datos && !enTienda && (
        <div className="mt-4 bg-warning-50 border border-warning-100 rounded-2xl p-4 text-warning-600 text-sm font-semibold">
          Estás fuera de la tienda: puedes ver, pero para contar tienes que estar conectada al WiFi de la tienda.
        </div>
      )}

      {mias.length > 0 && (
        <>
          <GrupoTitulo>Sigue donde te quedaste</GrupoTitulo>
          <div className="space-y-3">
            {mias.map(j => <TarjetaAMedias key={j.id} jornada={j} onSeguir={() => navigate(`/contar/${j.id}`)} />)}
          </div>
        </>
      )}

      {otras.length > 0 && (
        <>
          <GrupoTitulo>Tus compañeras están contando</GrupoTitulo>
          <div className="space-y-2">
            {otras.map(j => (
              <Renglon
                key={j.id}
                titulo={j.titulo}
                enProceso={{ quien: j.empleada_nombre || j.empleada_code, hoja: `${porcentaje(j.avance)}%` }}
                onClick={() => empezar({ escuela: { nombre: j.titulo }, enProceso: { quien: j.empleada_nombre || j.empleada_code, jornada_id: j.id } })}
              />
            ))}
          </div>
        </>
      )}

      {datos && (
        <>
          <div className="mt-6 flex bg-surface-100 border border-surface-200 rounded-2xl p-1">
            {[['escuelas', 'Escuelas'], ['basicos', 'Básicos']].map(([k, label]) => (
              <button
                key={k}
                onClick={() => setTab(k)}
                className={`flex-1 py-2.5 rounded-xl text-[15px] font-bold transition-colors ${tab === k ? 'bg-surface-0 text-brand-700 shadow-sm' : 'text-ink-500'}`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="mt-3">
            <SearchInput
              value={busqueda}
              onChange={setBusqueda}
              onClear={() => setBusqueda('')}
              placeholder={tab === 'escuelas' ? 'Buscar escuela…' : 'Buscar prenda…'}
            />
          </div>

          {tab === 'escuelas' && (
            <>
              {escuelas.grupos.map(g => (
                <div key={g.clave}>
                  <GrupoTitulo cuantos={g.escuelas.length}>{g.titulo}</GrupoTitulo>
                  <div className="space-y-2">
                    {g.escuelas.map(e => (
                      <Renglon
                        key={e.escuela_id}
                        titulo={e.nombre}
                        ultimo={e.ultimo}
                        toca={e.toca}
                        enProceso={e.en_proceso}
                        disabled={abriendo || (!enTienda && !e.en_proceso)}
                        onClick={() => empezar({ escuela: e, ultimo: e.ultimo, enProceso: e.en_proceso })}
                      />
                    ))}
                  </div>
                </div>
              ))}
              {escuelas.grupos.length === 0 && (
                <p className="text-center text-ink-400 text-sm mt-6">Ninguna escuela con ese nombre.</p>
              )}
              {!busqueda && (escuelas.ocultas > 0 || verTodas) && (
                <button onClick={() => setVerTodas(v => !v)} className="btn-ghost w-full py-3 mt-3 text-[15px]">
                  {verTodas ? 'Ocultar las contadas hace poco' : `Ver las ${escuelas.ocultas} contadas hace poco`}
                </button>
              )}
            </>
          )}

          {tab === 'basicos' && (
            <div className="space-y-2 mt-4">
              {basicos.map(b => (
                <Renglon
                  key={b.tipo_pieza}
                  titulo={b.tipo_pieza}
                  ultimo={b.ultimo}
                  enProceso={b.en_proceso}
                  disabled={abriendo || (!enTienda && !b.en_proceso)}
                  onClick={() => tocarBasico(b)}
                />
              ))}
              {basicos.length === 0 && <p className="text-center text-ink-400 text-sm mt-6">Nada con ese nombre.</p>}
            </div>
          )}
        </>
      )}

      {basicoAbierto && (
        <ElegirPrendaSheet basico={basicoAbierto} onElegir={empezar} onClose={() => setBasicoAbierto(null)} />
      )}
    </PullToRefresh>
  )
}

function TarjetaAMedias({ jornada, onSeguir }) {
  const a = jornada.avance
  return (
    <div className="card p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-extrabold text-ink-900 text-lg leading-snug">{jornada.titulo}</p>
          <p className="text-sm text-ink-400 mt-0.5">Empezaste {jornada.cuando} · {a.prendas_hechas} de {a.prendas_total} prendas</p>
        </div>
        <span className="text-brand-700 font-black text-lg shrink-0">{porcentaje(a)}%</span>
      </div>
      <div className="mt-3"><BarraAvance avance={a} /></div>
      <button onClick={onSeguir} className="btn-primary w-full py-3.5 text-base mt-4">Seguir contando</button>
    </div>
  )
}
