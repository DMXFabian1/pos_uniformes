/**
 * La hoja de conteo en el celular: una prenda a la vez, cada talla con − y +,
 * y abajo «Anterior / Siguiente» al alcance del pulgar. Se guarda sola.
 * Al terminar queda pendiente de que el dueño revise; nada toca el inventario.
 */
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useConteoHoja } from '../../hooks/useConteoHoja'
import { useConfirm } from '../../components/ConfirmModal'
import { useToast } from '../../components/Toast'
import { ListSkeleton } from '../../components/Skeleton'
import { Icon } from '../../components/icons'
import { piezasDePrenda, prendaCompleta, primeraPendiente, resumenParaTerminar } from '../../services/conteo'
import BarraAvance from './BarraAvance'
import TallaFila from './TallaFila'
import ConflictoSheet from './ConflictoSheet'
import EscanerConteo from './EscanerConteo'
import Hoja from './Hoja'

export default function HojaScreen() {
  const { id } = useParams()
  // Otra jornada = hoja nueva desde cero (sin arrastrar la prenda en la que ibas).
  return <HojaDeConteo key={id} jornadaId={Number(id)} />
}

function HojaDeConteo({ jornadaId }) {
  const h = useConteoHoja(jornadaId)
  const [actual, setActual] = useState(null)
  const [escaneando, setEscaneando] = useState(false)
  const [terminada, setTerminada] = useState(null)
  const [ocupada, setOcupada] = useState(false)
  const navigate = useNavigate()
  const { confirm } = useConfirm()
  const { show } = useToast()
  const tiraRef = useRef(null)

  // Al abrir, ir a la primera prenda que falta («sigue donde te quedaste»).
  useEffect(() => {
    if (h.hoja && actual === null) setActual(primeraPendiente(h.hoja, h.captura))
  }, [h.hoja]) // eslint-disable-line react-hooks/exhaustive-deps

  // La tira de prendas sigue a la prenda actual.
  useEffect(() => {
    tiraRef.current?.querySelector(`[data-n="${actual}"]`)?.scrollIntoView({ inline: 'center', block: 'nearest', behavior: 'smooth' })
  }, [actual])

  if (h.cargando && !h.hoja) return <div className="p-4"><ListSkeleton count={3} /></div>

  if (h.errorCarga && !h.hoja) {
    return (
      <div className="p-4">
        <div className="card p-6 text-center">
          <div className="text-4xl mb-2">📡</div>
          <p className="font-bold text-ink-900">No se pudo abrir este conteo</p>
          <p className="text-sm text-ink-500 mt-1">{h.errorCarga.message}</p>
          <div className="flex gap-3 mt-5">
            <button onClick={() => navigate('/contar')} className="btn-secondary flex-1 py-3">Volver</button>
            <button onClick={h.recargar} className="btn-primary flex-1 py-3">Reintentar</button>
          </div>
        </div>
      </div>
    )
  }

  const prendas = h.hoja.prendas
  const prenda = prendas.find(p => p.numero === actual) ?? prendas[0]
  const idx = prendas.indexOf(prenda)
  const esUltima = idx === prendas.length - 1
  const estado = h.estados[prenda?.numero]
  const hayError = Object.values(h.estados).includes('error')

  async function salir() {
    const ok = await h.subirTodo()
    if (!ok) {
      const seguir = await confirm({
        title: 'Hay prendas sin subir',
        message: 'Parece que no hay WiFi. Lo que anotaste se queda guardado en este teléfono y se sube cuando vuelvas a abrir este conteo.',
        confirmLabel: 'Salir así', cancelLabel: 'Quedarme',
      })
      if (!seguir) return
    }
    navigate('/contar')
  }

  async function terminar() {
    setOcupada(true)
    try {
      if (!(await h.subirTodo())) {
        show('Primero tiene que subir todo. Revisa el WiFi y vuelve a intentar.', { type: 'error', duration: 4000 })
        return
      }
      const { faltan, nombres } = resumenParaTerminar(h.hoja, h.captura)
      const ok = await confirm({
        title: '¿Terminar el conteo?',
        message: (faltan
          ? `Hay ${faltan} ${faltan === 1 ? 'prenda' : 'prendas'} con tallas vacías (${nombres.join(', ')}${faltan > nombres.length ? '…' : ''}). Las vacías no se tocan. `
          : '¡Contaste todo! ') + 'Queda pendiente de revisión; el inventario no cambia hasta que se aplique.',
        confirmLabel: 'Terminar', cancelLabel: 'Seguir contando',
      })
      if (!ok) return
      setTerminada(await h.terminar())
    } catch (e) {
      show(e.message || 'No se pudo terminar.', { type: 'error' })
    } finally {
      setOcupada(false)
    }
  }

  function ponerCeroEnVacias() {
    for (const t of prenda.tallas) {
      const v = h.captura[t.variante_id]
      if (v === null || v === undefined) h.poner(t.variante_id, 0)
    }
  }
  const vacias = prenda.tallas.filter(t => h.captura[t.variante_id] == null).length

  return (
    <div className="flex flex-col h-full">
      {/* Cabecera: título, avance y las prendas para brincar */}
      <div className="bg-surface-0 border-b border-surface-200 px-4 pt-3 pb-3 shrink-0">
        <div className="flex items-center gap-2">
          <button onClick={salir} aria-label="Volver a Contar" className="w-10 h-10 -ml-2 rounded-xl flex items-center justify-center text-ink-700 active:bg-surface-100">
            <Icon name="chevronLeft" strokeWidth={2.2} className="w-6 h-6" />
          </button>
          <div className="flex-1 min-w-0">
            <p className="font-extrabold text-ink-900 truncate leading-tight">{h.hoja.jornada.titulo}</p>
            <p className="text-xs text-ink-400">
              {h.avance.prendas_hechas} de {h.avance.prendas_total} prendas · {h.avance.tallas_hechas} de {h.avance.tallas_total} tallas
            </p>
          </div>
          <button
            onClick={() => setEscaneando(true)}
            className="shrink-0 flex items-center gap-1.5 bg-brand-100 text-brand-700 font-bold text-sm px-3 py-2 rounded-xl active:bg-brand-150"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" d="M3 7V5a2 2 0 012-2h2M17 3h2a2 2 0 012 2v2M21 17v2a2 2 0 01-2 2h-2M7 21H5a2 2 0 01-2-2v-2M7 12h10" />
            </svg>
            Escanear
          </button>
        </div>
        <div className="mt-2.5"><BarraAvance avance={h.avance} /></div>
        <div ref={tiraRef} className="flex gap-1.5 overflow-x-auto scrollbar-none mt-3 -mx-1 px-1">
          {prendas.map(p => {
            const completa = prendaCompleta(p, h.captura)
            const activa = p.numero === prenda.numero
            return (
              <button
                key={p.numero}
                data-n={p.numero}
                onClick={() => setActual(p.numero)}
                aria-label={`Prenda ${p.numero}: ${p.nombre}`}
                className={`shrink-0 min-w-[40px] h-10 px-2 rounded-xl text-sm font-bold border-2 transition-colors
                  ${activa ? 'border-brand-600 bg-brand-600 text-white'
                    : completa ? 'border-success-100 bg-success-50 text-success-500'
                    : 'border-surface-300 bg-surface-0 text-ink-500'}`}
              >
                {completa && !activa ? '✓' : p.numero}
              </button>
            )
          })}
        </div>
      </div>

      {/* La prenda actual */}
      <div className="flex-1 overflow-y-auto overscroll-contain px-4 pt-4 pb-6">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div className="min-w-0">
            <p className="text-xs font-bold uppercase tracking-wide text-ink-400">Prenda {prenda.numero} de {prendas.length}</p>
            <p className="text-[22px] font-black text-ink-900 leading-tight mt-0.5">{prenda.nombre}</p>
            {prenda.tipo_pieza && !prenda.nombre.toLowerCase().includes(prenda.tipo_pieza.toLowerCase()) && (
              <p className="text-sm text-ink-400">{prenda.tipo_pieza}</p>
            )}
          </div>
          <div className="text-right shrink-0">
            <p className="text-3xl font-black text-brand-700 leading-none">{piezasDePrenda(prenda, h.captura)}</p>
            <p className="text-xs text-ink-400">piezas</p>
          </div>
        </div>

        <div className="space-y-2">
          {prenda.tallas.map(t => (
            <TallaFila
              key={t.variante_id}
              talla={t}
              valor={h.captura[t.variante_id]}
              onPoner={v => h.poner(t.variante_id, v)}
              onSumar={d => h.sumarA(t.variante_id, d)}
              deshabilitada={!!terminada}
            />
          ))}
        </div>

        <div className="flex items-center justify-between mt-4 min-h-[40px]">
          <EstadoGuardado estado={estado} onReintentar={() => h.guardarPrenda(prenda.numero)} />
          {vacias > 0 && vacias < prenda.tallas.length && (
            <button onClick={ponerCeroEnVacias} className="btn-ghost text-sm px-3 py-2">No hay de las demás (0)</button>
          )}
        </div>

        {hayError && (
          <p className="text-xs text-ink-400 mt-2">
            Sin WiFi lo anotado se queda en este teléfono y se sube solo después. No pierdes nada.
          </p>
        )}

        {!esUltima && (
          <button onClick={terminar} disabled={ocupada} className="w-full text-center text-sm text-ink-400 font-semibold py-3 mt-6 active:text-ink-700">
            ¿Ya acabaste? Terminar conteo
          </button>
        )}
      </div>

      {/* Pulgar: anterior / siguiente / terminar */}
      <div className="bg-surface-0 border-t border-surface-200 px-4 py-3 flex gap-3 shrink-0">
        <button
          onClick={() => setActual(prendas[idx - 1].numero)}
          disabled={idx === 0}
          className="btn-secondary flex-1 py-4 text-base disabled:opacity-40"
        >
          ‹ Anterior
        </button>
        {esUltima ? (
          <button onClick={terminar} disabled={ocupada} className="btn-primary flex-[1.6] py-4 text-base disabled:opacity-60">
            {ocupada ? 'Subiendo…' : 'Terminar conteo'}
          </button>
        ) : (
          <button onClick={() => setActual(prendas[idx + 1].numero)} className="btn-primary flex-[1.6] py-4 text-base">
            Siguiente ›
          </button>
        )}
      </div>

      {escaneando && (
        <EscanerConteo
          indice={h.indice}
          sumarA={(vid, d) => {
            const r = h.sumarA(vid, d)
            const ubic = h.indice.get(Number(vid))
            if (ubic) setActual(ubic.numero)
            return r
          }}
          onCerrar={() => setEscaneando(false)}
        />
      )}

      {h.conflicto && !escaneando && (
        <ConflictoSheet conflicto={h.conflicto} onMio={h.quedarmeConLoMio} onDeElla={h.dejarLoDeElla} />
      )}

      {terminada && (
        <Hoja>
          <div className="text-center">
            <div className="text-5xl mb-3">🎉</div>
            <p className="text-2xl font-black text-ink-900">¡Conteo terminado!</p>
            <p className="text-ink-500 mt-2">{terminada.mensaje}</p>
            <button onClick={() => navigate('/contar')} className="btn-primary w-full py-4 text-base mt-6">Volver a Contar</button>
          </div>
        </Hoja>
      )}
    </div>
  )
}

function EstadoGuardado({ estado, onReintentar }) {
  if (estado === 'guardando' || estado === 'sucia') return <span className="text-sm text-ink-400">Guardando…</span>
  if (estado === 'ok') return <span className="text-sm text-success-500 font-semibold">✓ Guardado</span>
  if (estado === 'error') {
    return (
      <button onClick={onReintentar} className="text-sm text-danger-500 font-semibold underline underline-offset-2">
        Sin subir (está en el teléfono) · Reintentar
      </button>
    )
  }
  return <span />
}
