/**
 * Avisos cortos abajo, encima del carrito flotante y la barra inferior.
 * show(mensaje, { type: success|error|info|warning, duration, action: { label, onClick } })
 * Con `action` (p. ej. "Deshacer") el aviso dura un poco mas y el boton es tocable.
 */
import { createContext, useContext, useState, useCallback, useEffect, useRef } from 'react'
import { useLocation } from 'react-router-dom'
import { useCart } from '../context/CartContext'
import { cartBarVisible } from './FloatingCart'

const ToastContext = createContext(null)

const STYLES = {
  success: 'bg-success-600 text-white',
  error: 'bg-danger-500 text-white',
  info: 'bg-ink-900 text-white',
  warning: 'bg-warning-500 text-white',
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const idRef = useRef(0)
  const { pathname } = useLocation()
  const { lines } = useCart()

  // "Deshacer" solo tiene sentido en la pantalla donde se agrego la prenda.
  useEffect(() => {
    setToasts(prev => prev.filter(t => !t.action))
  }, [pathname])

  const dismiss = useCallback((id) => {
    setToasts(prev => prev.map(t => (t.id === id ? { ...t, leaving: true } : t)))
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 250)
  }, [])

  const show = useCallback((message, { type = 'success', duration, action } = {}) => {
    const id = ++idRef.current
    // Solo un aviso con accion a la vez: el nuevo reemplaza al anterior.
    setToasts(prev => [...prev.filter(t => !(action && t.action)), { id, message, type, action, leaving: false }])
    setTimeout(() => dismiss(id), duration ?? (action ? 4000 : 2500))
    return id
  }, [dismiss])

  return (
    <ToastContext.Provider value={{ show, dismiss }}>
      {children}
      {/* Abajo, cerca del pulgar para "Deshacer"; encima del carrito si se ve. */}
      <div className={`fixed ${cartBarVisible(lines, pathname) ? 'bottom-[calc(env(safe-area-inset-bottom,0px)+156px)]' : 'bottom-[calc(env(safe-area-inset-bottom,0px)+84px)]'} left-3 right-3 z-[100] flex flex-col-reverse items-center gap-2 pointer-events-none`}>
        {toasts.map(t => (
          <div
            key={t.id}
            role="status"
            className={`flex items-center gap-3 pl-5 pr-2 py-2 min-h-[48px] rounded-2xl shadow-toast text-[15px] font-semibold
              max-w-[360px] w-full pointer-events-auto
              ${t.leaving ? 'animate-toast-out' : 'animate-toast-in'} ${STYLES[t.type] ?? STYLES.info}`}
          >
            <span className="flex-1 py-1">{t.message}</span>
            {t.action && (
              <button
                onClick={() => { t.action.onClick(); dismiss(t.id) }}
                className="shrink-0 bg-white/20 active:bg-white/35 rounded-xl px-4 py-2 text-sm font-bold"
              >
                {t.action.label}
              </button>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  return useContext(ToastContext)
}
