/**
 * Mis ventas: cuanto lleva hoy la vendedora (monto, tickets, prendas) y
 * debajo sus tickets confirmados con detalle al tocarlos.
 */
import { useCallback, useEffect, useState } from 'react'
import { salesApi } from '../../api/sales'
import PullToRefresh from '../../components/PullToRefresh'
import { ListSkeleton } from '../../components/Skeleton'
import { formatMoney, formatDateTime } from '../../services/format'
import TicketDetailSheet from './TicketDetailSheet'

export default function SalesScreen() {
  const [summary, setSummary] = useState(null)
  const [tickets, setTickets] = useState([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [detail, setDetail] = useState(null)
  const [loadingDetail, setLoadingDetail] = useState(false)

  const load = useCallback(async () => {
    const [s, t] = await Promise.allSettled([salesApi.today(), salesApi.list()])
    if (s.status === 'fulfilled') setSummary(s.value)
    if (t.status === 'fulfilled') setTickets(t.value)
    setFailed(s.status === 'rejected' && t.status === 'rejected')
    setLoading(false)
  }, [])

  useEffect(() => { load() }, [load])

  async function openDetail(id) {
    setLoadingDetail(true)
    const t = await salesApi.get(id).catch(() => null)
    setDetail(t)
    setLoadingDetail(false)
  }
  const closeDetail = () => { setDetail(null); setLoadingDetail(false) }

  return (
    <PullToRefresh onRefresh={load} className="h-full px-4 pt-4 pb-8">
      {loading && <ListSkeleton count={2} />}

      {!loading && failed && (
        <div className="card p-6 text-center">
          <div className="text-4xl mb-2">📡</div>
          <p className="font-bold text-ink-900">No se pudieron cargar tus ventas</p>
          <p className="text-sm text-ink-500 mt-1">Revisa la conexión y jala hacia abajo para reintentar.</p>
        </div>
      )}

      {!loading && summary && (
        <section className="rounded-[28px] bg-gradient-to-br from-brand-500 to-brand-700 text-white p-6 shadow-card">
          <p className="text-white/80 font-semibold">Hoy llevas</p>
          <p className="text-[44px] leading-none font-black tracking-tight mt-1">${formatMoney(summary.monto_total)}</p>
          <div className="grid grid-cols-2 gap-3 mt-5">
            <Stat value={summary.total_tickets} label="tickets" />
            <Stat value={summary.total_ventas} label="prendas" />
          </div>
          {summary.total_tickets === 0 && (
            <p className="text-white/80 text-sm mt-4">
              Aún no hay ventas confirmadas hoy. Aparecen aquí cuando caja cobra tus presupuestos. 💪
            </p>
          )}
        </section>
      )}

      {!loading && !failed && (
        <section className="mt-7">
          <h3 className="px-1 text-sm font-bold text-ink-500 uppercase tracking-wide mb-3">Mis tickets</h3>
          {tickets.length === 0 ? (
            <p className="text-center text-ink-400 py-8">Todavía no tienes tickets.</p>
          ) : (
            <div className="card overflow-hidden divide-y divide-surface-200">
              {tickets.map(t => (
                <button
                  key={t.id}
                  onClick={() => openDetail(t.id)}
                  className="w-full flex items-center justify-between px-4 py-4 text-left active:bg-surface-100"
                >
                  <div>
                    <p className="font-bold text-ink-900">{t.folio}</p>
                    <p className="text-sm text-ink-400 mt-0.5">{formatDateTime(t.confirmada_at ?? t.created_at)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <p className="font-extrabold text-ink-900">${formatMoney(t.total)}</p>
                    <svg className="w-5 h-5 text-ink-300" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" /></svg>
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {(detail || loadingDetail) && <TicketDetailSheet ticket={detail} loading={loadingDetail} onClose={closeDetail} />}
    </PullToRefresh>
  )
}

function Stat({ value, label }) {
  return (
    <div className="bg-white/15 rounded-2xl px-4 py-3">
      <p className="text-3xl font-black">{value}</p>
      <p className="text-white/80 text-sm font-semibold">{label}</p>
    </div>
  )
}
