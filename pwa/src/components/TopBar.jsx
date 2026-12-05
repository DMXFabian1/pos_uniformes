import { useCart } from '../context/CartContext'
import { useConfirm } from './ConfirmModal'
import { firstName, greeting } from '../services/format'
import Avatar from './Avatar'
import { Icon } from './icons'

/**
 * Barra superior: saludo a la empleada y, si hay, el cliente que se esta
 * atendiendo (con ✕ para quitarla). Tocar el avatar cambia de empleada.
 */
export default function TopBar({ session, onLogout }) {
  const { client, setClient, lines, clear } = useCart()
  const { confirm } = useConfirm()

  async function handleSwitch() {
    const ok = await confirm({
      title: '¿Cambiar de vendedora?',
      message: lines.length > 0
        ? `Se borrará el presupuesto en curso (${lines.length} ${lines.length === 1 ? 'prenda' : 'prendas'}). Si lo necesitas, guárdalo antes.`
        : 'Vas a regresar a la pantalla de inicio de sesión.',
      confirmLabel: 'Sí, cambiar',
      cancelLabel: 'Seguir aquí',
    })
    // El carrito no debe pasar a la siguiente vendedora: se acreditaria mal.
    if (ok) { clear(); onLogout() }
  }

  return (
    <header className="bg-surface-0 border-b border-surface-200 px-4 pt-3 pb-3 safe-area-top shrink-0">
      <div className="flex items-center gap-3">
        <button onClick={handleSwitch} aria-label="Cambiar de vendedora" className="rounded-full active:scale-95 transition-transform">
          <Avatar name={session.employee_name} size="sm" />
        </button>
        <div className="flex-1 min-w-0 leading-tight">
          <p className="text-xs text-ink-400">{greeting()},</p>
          <p className="font-bold text-ink-900 truncate">{firstName(session.employee_name)} 👋</p>
        </div>
      </div>

      {client && (
        <div className="mt-3 flex items-center gap-2 bg-brand-50 border border-brand-200 rounded-2xl pl-3 pr-1 py-1">
          <span className="text-lg">👤</span>
          <div className="flex-1 min-w-0 leading-tight">
            <p className="text-[11px] text-brand-700 font-semibold uppercase tracking-wide">Atendiendo a</p>
            <p className="text-sm text-ink-900 font-bold truncate">{client.nombre}</p>
          </div>
          <button
            onClick={() => setClient(null)}
            aria-label="Quitar cliente"
            className="w-10 h-10 rounded-xl flex items-center justify-center text-brand-700 active:bg-brand-100"
          >
            <Icon name="close" strokeWidth={2} className="w-5 h-5" />
          </button>
        </div>
      )}
    </header>
  )
}
