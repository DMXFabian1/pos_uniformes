/**
 * Pantalla Escanear (inicio de la app).
 * La camara lee un QR de cliente o un codigo de producto; services/scan.js
 * decide que es. Cliente -> se asigna al presupuesto y se abre el catalogo.
 * Producto -> hoja con cantidad para agregarlo al presupuesto.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Scanner from '../../components/Scanner'
import { useCart } from '../../context/CartContext'
import { useToast } from '../../components/Toast'
import { clientsApi } from '../../api/clients'
import { catalogApi } from '../../api/catalog'
import { resolveCode, historyEntry, pushHistory } from '../../services/scan'
import ScanHistory from './ScanHistory'
import ScannerActions from './ScannerActions'
import { ClientSheet, ProductSheet, UnknownCodeSheet } from './ResultSheets'

const CLIENT_AUTO_NAV_MS = 2000
const lookups = { findClient: clientsApi.byQr, findVariant: catalogApi.bySku }

export default function ScannerScreen() {
  // mode: 'idle' | 'loading' | 'client' | 'product' | 'error'
  const [mode, setMode] = useState('idle')
  const [result, setResult] = useState(null)
  const [qty, setQty] = useState(1)
  const [history, setHistory] = useState([])
  const { setClient, addLine } = useCart()
  const { show: toast } = useToast()
  const navigate = useNavigate()
  const processing = useRef(false)
  const autoTimer = useRef(null)

  useEffect(() => () => clearTimeout(autoTimer.current), [])

  const goToCatalogWith = useCallback((client) => {
    clearTimeout(autoTimer.current)
    setClient(client ? { id: client.id, nombre: client.nombre, codigo_cliente: client.codigo_cliente } : null)
    navigate('/catalog')
  }, [navigate, setClient])

  const processCode = useCallback(async (raw) => {
    if (processing.current) return
    processing.current = true
    setMode('loading')
    try {
      const r = await resolveCode(raw, lookups)
      setResult(r)
      setHistory(h => pushHistory(h, historyEntry(r, raw)))
      if (r.type === 'product') setQty(1)
      if (r.type === 'client') {
        autoTimer.current = setTimeout(() => goToCatalogWith(r.data), CLIENT_AUTO_NAV_MS)
      }
      setMode(r.type)
    } finally {
      processing.current = false
    }
  }, [goToCatalogWith])

  function reset() {
    clearTimeout(autoTimer.current)
    setMode('idle')
    setResult(null)
    processing.current = false
  }

  function addToCartAndReset() {
    const v = result.data
    const nombre = v.nombre ?? v.sku
    addLine({ sku: v.sku, talla: v.talla, color: v.color, precio_venta: Number(v.precio_venta) }, { nombre }, qty)
    toast(`${nombre} T${v.talla} agregado${qty > 1 ? ` (x${qty})` : ''}`)
    reset()
  }

  const idle = mode === 'idle'

  return (
    <div className="relative flex flex-col h-full bg-ink-900">
      <div className="flex-1 relative min-h-0">
        <Scanner onScan={processCode} active={idle} />

        {idle && <ScanHistory history={history} onPick={processCode} />}

        {idle && history.length === 0 && (
          <div className="absolute bottom-4 left-0 right-0 flex flex-col items-center pointer-events-none">
            <p className="text-white/40 text-xs tracking-wide">Apunta al QR del cliente o codigo del producto</p>
          </div>
        )}

        {mode === 'loading' && <LoadingBar />}
      </div>

      {idle && <ScannerActions onSubmitCode={processCode} onGoToCatalog={() => goToCatalogWith(null)} />}

      {mode === 'client' && (
        <ClientSheet
          client={result.data}
          autoSeconds={CLIENT_AUTO_NAV_MS / 1000}
          onCancel={reset}
          onConfirm={() => goToCatalogWith(result.data)}
        />
      )}

      {mode === 'product' && (
        <ProductSheet variant={result.data} qty={qty} onQtyChange={setQty} onCancel={reset} onAdd={addToCartAndReset} />
      )}

      {mode === 'error' && <UnknownCodeSheet raw={result.raw} onRetry={reset} />}
    </div>
  )
}

function LoadingBar() {
  return (
    <div className="absolute top-0 left-0 right-0">
      <div className="h-1 bg-white/10 overflow-hidden">
        <div className="h-full bg-brand-400 w-1/3 rounded-full" style={{ animation: 'loading 1s ease-in-out infinite' }} />
      </div>
      <div className="flex items-center justify-center mt-3">
        <span className="bg-ink-900/70 backdrop-blur-md text-white/80 text-xs px-4 py-2 rounded-full font-medium">
          Identificando...
        </span>
      </div>
    </div>
  )
}
