import { useState, useEffect, useCallback } from 'react'
import { salesApi } from '../api/sales'
import { ListSkeleton } from '../components/Skeleton'
import PullToRefresh from '../components/PullToRefresh'
import EmptyState from '../components/EmptyState'
import ScreenHeader from '../components/ScreenHeader'
import { formatMoney } from '../services/format'

/** Resumen del dia de la empleada: monto, tickets y piezas confirmadas en caja. */
export default function SalesScreen() {
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)

  const loadSales = useCallback(() => {
    return salesApi.today()
      .then(setSummary)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { loadSales() }, [loadSales])

  if (loading) return (
    <div className="flex flex-col h-full bg-surface-50 p-4">
      <ListSkeleton count={2} />
    </div>
  )

  return (
    <div className="flex flex-col h-full bg-surface-50">
      <ScreenHeader title="Mis ventas de hoy" subtitle={summary?.fecha ?? 'Hoy'} />

      <PullToRefresh onRefresh={loadSales} className="flex-1 px-4 py-5 space-y-4">
        {summary ? (
          <>
            <div className="bg-brand-600 rounded-3xl p-6 text-center shadow-card">
              <p className="text-white/70 text-sm mb-2">Total generado hoy</p>
              <p className="text-white text-4xl font-bold tracking-tight">
                ${formatMoney(summary.monto_total)}
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="card p-5 text-center">
                <p className="text-3xl font-bold text-ink-900">{summary.total_tickets}</p>
                <p className="text-xs text-ink-400 mt-1 font-medium">Tickets</p>
              </div>
              <div className="card p-5 text-center">
                <p className="text-3xl font-bold text-ink-900">{summary.total_ventas}</p>
                <p className="text-xs text-ink-400 mt-1 font-medium">Piezas</p>
              </div>
            </div>

            {summary.total_tickets === 0 && (
              <EmptyState
                icon="chart"
                className="py-8"
                title="Sin ventas registradas hoy"
                message="Aparecen cuando se confirman en caja"
              />
            )}
          </>
        ) : (
          <div className="text-center py-12">
            <p className="text-ink-400">No se pudo cargar el resumen</p>
          </div>
        )}
      </PullToRefresh>
    </div>
  )
}
