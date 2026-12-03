/**
 * Pantalla Presupuesto: el presupuesto en curso arriba y, abajo, los
 * guardados que faltan por mandar a caja.
 * "Mandar a caja" guarda y manda en un solo toque (services/quotes).
 */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { quotesApi } from '../../api/quotes'
import { useCart } from '../../context/CartContext'
import { useConfirm } from '../../components/ConfirmModal'
import { useToast } from '../../components/Toast'
import PullToRefresh from '../../components/PullToRefresh'
import { formatMoney, plural } from '../../services/format'
import { toQuotePayload } from '../../services/cart'
import { sendQuoteToCashier } from '../../services/quotes'
import CartLine from './CartLine'
import SavedQuotes from './SavedQuotes'
import SentSheet from './SentSheet'

export default function QuoteScreen() {
  const { lines, client, total, updateQty, removeLine, clear } = useCart()
  const [saved, setSaved] = useState([])
  const [busy, setBusy] = useState(null)     // 'send' | 'save' | id de un guardado
  const [result, setResult] = useState(null) // resultado de mandar a caja
  const navigate = useNavigate()
  const { confirm } = useConfirm()
  const { show: toast } = useToast()

  const loadSaved = useCallback(
    () => quotesApi.list().then(setSaved).catch(() => {}),
    [],
  )
  useEffect(() => { loadSaved() }, [loadSaved])

  async function sendCurrent() {
    setBusy('send')
    try {
      const r = await sendQuoteToCashier(quotesApi, toQuotePayload(lines, client))
      clear()
      setResult(r)
      loadSaved()
    } catch (err) {
      toast(err.message ?? 'No se pudo guardar. Intenta de nuevo.', { type: 'error', duration: 4000 })
    } finally {
      setBusy(null)
    }
  }

  async function saveForLater() {
    setBusy('save')
    try {
      const q = await quotesApi.create(toQuotePayload(lines, client))
      clear()
      toast(`Guardado como ${q.folio}`)
      loadSaved()
    } catch (err) {
      toast(err.message ?? 'No se pudo guardar. Intenta de nuevo.', { type: 'error', duration: 4000 })
    } finally {
      setBusy(null)
    }
  }

  async function clearCurrent() {
    const ok = await confirm({
      title: '¿Borrar este presupuesto?',
      message: `Se quitan las ${plural(lines.length, 'línea', 'líneas')} y el cliente asignado.`,
      confirmLabel: 'Sí, borrar',
      cancelLabel: 'No',
      danger: true,
    })
    if (ok) clear()
  }

  async function runOnSaved(q, action, okMessage, toastOpts) {
    setBusy(q.id)
    try {
      await action(q.id)
      setSaved(list => list.filter(x => x.id !== q.id))
      toast(okMessage, toastOpts)
    } catch (err) {
      toast(err.message ?? 'No se pudo completar. Intenta de nuevo.', { type: 'error', duration: 4000 })
    } finally {
      setBusy(null)
    }
  }

  const sendSaved = q => runOnSaved(q, quotesApi.markReady, `${q.folio} ya está en caja`)

  async function cancelSaved(q) {
    const ok = await confirm({
      title: `¿Cancelar ${q.folio}?`,
      message: 'Se elimina del sistema y no se puede recuperar.',
      confirmLabel: 'Sí, cancelar',
      cancelLabel: 'No',
      danger: true,
    })
    if (ok) runOnSaved(q, quotesApi.cancel, 'Presupuesto cancelado', { type: 'info' })
  }

  const pieces = lines.reduce((n, l) => n + l.cantidad, 0)

  return (
    <PullToRefresh onRefresh={loadSaved} className="h-full px-4 pt-4 pb-8">
      {lines.length === 0 ? (
        <EmptyCurrent onBrowse={() => navigate('/catalog')} onScan={() => navigate('/scanner')} />
      ) : (
        <section>
          <div className="flex items-end justify-between px-1 mb-3">
            <div>
              <h2 className="text-2xl font-extrabold text-ink-900">Presupuesto</h2>
              <p className="text-sm text-ink-400">
                {plural(pieces, 'prenda')}{client ? ` · para ${client.nombre}` : ''}
              </p>
            </div>
            <button onClick={clearCurrent} className="text-danger-500 text-sm font-semibold px-3 py-2 rounded-xl active:bg-danger-50">
              Borrar todo
            </button>
          </div>

          <div className="card overflow-hidden divide-y divide-surface-200">
            {lines.map(l => (
              <CartLine
                key={l.sku}
                line={l}
                onQty={n => updateQty(l.sku, n)}
                onRemove={() => removeLine(l.sku)}
              />
            ))}
          </div>

          <button onClick={() => navigate('/catalog')} className="w-full mt-3 py-3 rounded-2xl border-2 border-dashed border-surface-300 text-brand-600 font-bold active:bg-brand-50">
            + Agregar más prendas
          </button>

          {!client && (
            <button onClick={() => navigate('/scanner')} className="w-full mt-2 py-3 rounded-2xl text-ink-500 text-sm font-semibold active:bg-surface-100">
              👤 ¿Tiene QR de cliente? Escanéalo
            </button>
          )}

          <div className="mt-5 card p-5">
            <div className="flex items-baseline justify-between">
              <span className="text-ink-500 font-semibold">Total</span>
              <span className="text-3xl font-black text-ink-900">${formatMoney(total)}</span>
            </div>
            <button
              onClick={sendCurrent}
              disabled={busy != null}
              className="mt-4 w-full bg-success-500 text-white text-lg font-extrabold py-4 rounded-2xl shadow-card active:bg-success-600 active:scale-[0.98] transition-all disabled:opacity-40"
            >
              {busy === 'send' ? 'Mandando…' : 'Mandar a caja →'}
            </button>
            <button
              onClick={saveForLater}
              disabled={busy != null}
              className="mt-2 w-full btn-ghost py-3 font-bold disabled:opacity-40"
            >
              {busy === 'save' ? 'Guardando…' : 'Guardar para después'}
            </button>
          </div>
        </section>
      )}

      <SavedQuotes quotes={saved} busyId={busy} onSend={sendSaved} onCancel={cancelSaved} />

      {result && <SentSheet result={result} onClose={() => setResult(null)} />}
    </PullToRefresh>
  )
}

function EmptyCurrent({ onBrowse, onScan }) {
  return (
    <div className="card p-6 text-center">
      <div className="text-5xl mb-3">🛍️</div>
      <p className="text-xl font-extrabold text-ink-900">Aún no hay prendas</p>
      <p className="text-ink-500 mt-1">Escanea una etiqueta o búscala en el catálogo.</p>
      <div className="grid grid-cols-2 gap-3 mt-5">
        <button onClick={onScan} className="btn-secondary py-3.5 font-bold">Escanear</button>
        <button onClick={onBrowse} className="btn-primary py-3.5">Ver catálogo</button>
      </div>
    </div>
  )
}
