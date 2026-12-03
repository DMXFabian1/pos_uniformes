import { useState, useEffect, useCallback } from 'react'
import { salesApi } from '../api/sales'
import { ListSkeleton } from '../components/Skeleton'
import PullToRefresh from '../components/PullToRefresh'
import EmptyState from '../components/EmptyState'
import ScreenHeader from '../components/ScreenHeader'
import { Icon } from '../components/icons'
import { formatMoney as fmt, formatDateTime as fmtDate } from '../services/format'

/** Ventas confirmadas atribuidas a la empleada, con detalle por ticket. */
export default function TicketsScreen() {
  const [tickets, setTickets]   = useState([])
  const [loading, setLoading]   = useState(true)
  const [detail, setDetail]     = useState(null)
  const [loadingDetail, setLD]  = useState(false)

  const loadTickets = useCallback(() => {
    return salesApi.list()
      .then(setTickets)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { loadTickets() }, [loadTickets])

  async function openDetail(id) {
    setLD(true)
    const t = await salesApi.get(id).catch(() => null)
    if (t) setDetail(t)
    setLD(false)
  }

  function closeDetail() {
    setDetail(null)
    setLD(false)
  }

  return (
    <div className="flex flex-col h-full bg-surface-50">
      <ScreenHeader title="Mis tickets" subtitle="Ventas confirmadas atribuidas a ti" />

      <PullToRefresh onRefresh={loadTickets} className="flex-1 px-4 py-4 space-y-2.5">
        {loading && <ListSkeleton count={4} />}

        {!loading && tickets.length === 0 && (
          <EmptyState icon="ticket" size="lg" className="py-16" title="Sin tickets registrados" />
        )}

        {!loading && tickets.map(t => (
          <button
            key={t.id}
            onClick={() => openDetail(t.id)}
            className="w-full card p-4 text-left active:shadow-card-hover active:scale-[0.99] transition-all touch-target"
          >
            <div className="flex items-center justify-between">
              <div>
                <p className="font-bold text-ink-900 text-sm">{t.folio}</p>
                <p className="text-xs text-ink-400 mt-0.5">{fmtDate(t.confirmada_at ?? t.created_at)}</p>
              </div>
              <p className="font-bold text-brand-600">${fmt(t.total)}</p>
            </div>
          </button>
        ))}
      </PullToRefresh>

      {(detail || loadingDetail) && (
        <div className="fixed inset-0 z-50 flex items-end animate-fade-in" onClick={closeDetail}>
          <div className="absolute inset-0 bg-ink-900/40 backdrop-blur-[2px]" />
          <div
            className="relative w-full bg-surface-0 rounded-t-3xl p-6 max-h-[80vh] overflow-y-auto shadow-float animate-slide-up"
            onClick={e => e.stopPropagation()}
          >
            {loadingDetail && <div className="py-8"><ListSkeleton count={2} /></div>}
            {detail && (
              <>
                <div className="flex items-start justify-between mb-5">
                  <div>
                    <p className="font-bold text-ink-900 text-lg">{detail.folio}</p>
                    {detail.cliente_nombre && <p className="text-sm text-ink-500 mt-0.5">Cliente: {detail.cliente_nombre}</p>}
                    <p className="text-xs text-ink-400 mt-0.5">{fmtDate(detail.confirmada_at)}</p>
                  </div>
                  <button onClick={closeDetail} className="text-ink-300 active:text-ink-700 w-10 h-10 flex items-center justify-center rounded-xl active:bg-surface-100 transition-colors touch-target">
                    <Icon name="close" strokeWidth={2} />
                  </button>
                </div>

                <div className="space-y-2 mb-5">
                  {detail.lineas.map(l => (
                    <div key={l.id} className="flex items-center justify-between bg-surface-100 rounded-xl px-4 py-3 border border-surface-200">
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-ink-900 truncate">{l.descripcion_snapshot ?? l.sku_snapshot}</p>
                        <p className="text-xs text-ink-400 mt-0.5">{l.cantidad} x ${fmt(l.precio_unitario)}</p>
                      </div>
                      <p className="font-semibold text-ink-900 ml-3">${fmt(l.subtotal_linea)}</p>
                    </div>
                  ))}
                </div>

                <div className="border-t border-surface-200 pt-4 space-y-2">
                  {Number(detail.descuento_monto) > 0 && (
                    <div className="flex justify-between text-sm text-ink-500">
                      <span>Descuento</span>
                      <span className="text-success-500 font-medium">-${fmt(detail.descuento_monto)}</span>
                    </div>
                  )}
                  <div className="flex justify-between font-bold text-lg">
                    <span className="text-ink-700">Total</span>
                    <span className="text-brand-600">${fmt(detail.total)}</span>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
