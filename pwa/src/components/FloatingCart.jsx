import { useLocation, useNavigate } from 'react-router-dom'
import { useCart } from '../context/CartContext'
import { formatMoney } from '../services/format'

// En estas rutas el boton estorba (ya estas en el presupuesto o en la camara).
const HIDDEN_ON = ['/quotes/current', '/scanner']

/** Boton flotante "Ver presupuesto (n) $total" sobre la barra inferior. */
export default function FloatingCart() {
  const { lines, total } = useCart()
  const navigate = useNavigate()
  const { pathname } = useLocation()

  if (lines.length === 0 || HIDDEN_ON.includes(pathname)) return null

  return (
    <div className="fixed bottom-16 left-0 right-0 z-30 px-4 pb-2 safe-area-bottom">
      <button
        onClick={() => navigate('/quotes/current')}
        className="w-full bg-brand-600 text-white rounded-2xl px-5 py-3.5
          flex items-center justify-between shadow-float active:bg-brand-700 active:scale-[0.98] transition-all"
      >
        <span className="font-semibold">Ver presupuesto ({lines.length})</span>
        <span className="font-bold text-lg">${formatMoney(total)}</span>
      </button>
    </div>
  )
}
