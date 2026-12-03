import { useLocation, useNavigate } from 'react-router-dom'
import { useCart } from '../context/CartContext'
import { formatMoney, plural } from '../services/format'

// En estas rutas el boton estorba (ya estas en el presupuesto o en la camara).
const HIDDEN_ON = ['/quote', '/scanner']

/** ¿Se esta mostrando la barra? (el aviso de Toast se acomoda encima). */
export function cartBarVisible(lines, pathname) {
  // Al contar inventario el presupuesto no estorba.
  return lines.length > 0 && !HIDDEN_ON.includes(pathname) && !pathname.startsWith('/contar')
}

/** Barra flotante "3 prendas · $450.00  Ver presupuesto ›" sobre la navegacion. */
export default function FloatingCart() {
  const { lines, total } = useCart()
  const navigate = useNavigate()
  const { pathname } = useLocation()

  if (!cartBarVisible(lines, pathname)) return null
  const pieces = lines.reduce((n, l) => n + l.cantidad, 0)

  return (
    <div className="fixed bottom-[76px] left-0 right-0 z-30 px-3 safe-area-bottom animate-slide-up">
      <button
        onClick={() => navigate('/quote')}
        className="w-full bg-brand-600 text-white rounded-2xl pl-5 pr-4 py-3
          flex items-center justify-between shadow-float active:bg-brand-700 active:scale-[0.98] transition-all"
      >
        <span className="text-left leading-tight">
          <span className="block text-xs text-white/75 font-medium">{plural(pieces, 'prenda')}</span>
          <span className="block text-xl font-extrabold">${formatMoney(total)}</span>
        </span>
        <span className="flex items-center gap-1 font-bold">
          Ver presupuesto
          <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={2.5} viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" /></svg>
        </span>
      </button>
    </div>
  )
}
