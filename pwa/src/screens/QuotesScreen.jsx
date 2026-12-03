import { useState, useEffect, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { quotesApi } from '../api/quotes'
import { useCart } from '../context/CartContext'
import { useConfirm } from '../components/ConfirmModal'
import { useToast } from '../components/Toast'
import { ListSkeleton } from '../components/Skeleton'
import PullToRefresh from '../components/PullToRefresh'
import EmptyState from '../components/EmptyState'
import ScreenHeader from '../components/ScreenHeader'
import { Icon } from '../components/icons'
import { formatMoney, plural } from '../services/format'

/** Borradores de presupuesto de la empleada: mandarlos a caja o cancelarlos. */

export default function QuotesScreen() {
  const [quotes, setQuotes] = useState([])
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId]   = useState(null)
  const { lines }             = useCart()
  const navigate              = useNavigate()
  const { confirm }           = useConfirm()
  const { show: toast }       = useToast()

  const loadQuotes = useCallback(() => {
    return quotesApi.list()
      .then(setQuotes)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { loadQuotes() }, [loadQuotes])

  // Antes un fallo de red aqui quedaba como promesa rechazada sin aviso:
  // la vendedora creia que el presupuesto ya estaba en caja.
  async function runAction(id, action, successMessage, toastOpts) {
    setBusyId(id)
    try {
      await action(id)
      setQuotes(q => q.filter(p => p.id !== id))
      toast(successMessage, toastOpts)
    } catch (err) {
      toast(err.message ?? 'No se pudo completar la accion.', { type: 'error', duration: 3500 })
    } finally {
      setBusyId(null)
    }
  }

  function markReady(id, e) {
    e.stopPropagation()
    return runAction(id, quotesApi.markReady, 'Presupuesto enviado a caja')
  }

  async function cancel(id, e) {
    e.stopPropagation()
    const ok = await confirm({
      title: 'Cancelar presupuesto',
      message: 'Se eliminara este presupuesto del servidor. Esta accion no se puede deshacer.',
      confirmLabel: 'Cancelar presupuesto',
      cancelLabel: 'Volver',
      danger: true,
    })
    if (!ok) return
    return runAction(id, quotesApi.cancel, 'Presupuesto cancelado', { type: 'info' })
  }

  return (
    <div className="flex flex-col h-full bg-surface-50">
      <ScreenHeader title="Mis presupuestos" subtitle="Borradores activos en el servidor" />

      <PullToRefresh onRefresh={loadQuotes} className="flex-1 px-4 py-4 space-y-3">
        {lines.length > 0 && (
          <button
            onClick={() => navigate('/quotes/current')}
            className="w-full bg-brand-600 text-white rounded-2xl p-5 text-left shadow-card active:scale-[0.98] transition-all"
          >
            <div className="flex items-center justify-between">
              <div>
                <p className="font-bold">Presupuesto en curso</p>
                <p className="text-sm text-white/70 mt-0.5">{plural(lines.length, 'producto')}</p>
              </div>
              <Icon name="chevronRight" strokeWidth={2} className="w-5 h-5 text-white/60" />
            </div>
          </button>
        )}

        {loading && <ListSkeleton count={3} />}

        {!loading && quotes.length === 0 && lines.length === 0 && (
          <EmptyState
            icon="document"
            size="lg"
            className="py-16"
            title="Sin borradores activos"
            message="Empieza uno desde el catalogo"
          />
        )}

        {!loading && quotes.map(q => (
          <div key={q.id} className="card p-5">
            <div className="flex items-start justify-between mb-3">
              <div>
                <p className="font-bold text-ink-900 text-sm">{q.folio}</p>
                {q.cliente_nombre && <p className="text-xs text-ink-500 mt-0.5">Cliente: {q.cliente_nombre}</p>}
                <p className="text-xs text-ink-400 mt-0.5">{plural(q.total_lineas, 'linea')}</p>
              </div>
              <p className="font-bold text-brand-600 text-lg">
                ${formatMoney(q.total)}
              </p>
            </div>
            <div className="flex gap-2.5 mt-4">
              <button
                onClick={(e) => markReady(q.id, e)}
                disabled={busyId === q.id}
                className="flex-1 bg-success-500 text-white text-sm font-semibold py-3 rounded-xl active:bg-success-600 active:scale-[0.98] transition-all touch-target disabled:opacity-40"
              >
                Listo para caja
              </button>
              <button
                onClick={(e) => cancel(q.id, e)}
                disabled={busyId === q.id}
                className="btn-secondary px-4 py-3 text-sm disabled:opacity-40"
              >
                Cancelar
              </button>
            </div>
          </div>
        ))}
      </PullToRefresh>
    </div>
  )
}
