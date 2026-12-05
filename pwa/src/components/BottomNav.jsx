import { NavLink } from 'react-router-dom'
import { useCart } from '../context/CartContext'

const TABS = [
  { to: '/scanner', label: 'Escanear',    icon: 'M3 7V5a2 2 0 012-2h2M17 3h2a2 2 0 012 2v2M21 17v2a2 2 0 01-2 2h-2M7 21H5a2 2 0 01-2-2v-2M7 12h10' },
  { to: '/catalog', label: 'Catálogo',    icon: 'M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z' },
  { to: '/contar',  label: 'Contar',      icon: 'M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4' },
  { to: '/quote',   label: 'Presupuesto', icon: 'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z', badge: true },
  { to: '/sales',   label: 'Mis ventas',  icon: 'M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z' },
]

/** Barra inferior: 5 pestañas grandes; la activa lleva fondo de color. */
export default function BottomNav() {
  const { lines } = useCart()
  const pieces = lines.reduce((n, l) => n + l.cantidad, 0)

  return (
    <nav className="fixed bottom-0 left-0 right-0 bg-surface-0 border-t border-surface-200 z-40 safe-area-bottom shadow-[0_-2px_12px_rgba(74,48,32,0.06)]">
      <div className="flex px-2 pt-1.5 pb-1.5 gap-1">
        {TABS.map(tab => (
          <NavLink
            key={tab.to}
            to={tab.to}
            className={({ isActive }) =>
              `flex-1 flex flex-col items-center justify-center gap-0.5 py-1.5 rounded-2xl text-[11px] font-bold transition-colors
               ${isActive ? 'bg-brand-100 text-brand-700' : 'text-ink-400 active:bg-surface-100'}`
            }
          >
            <span className="relative">
              <svg className="w-7 h-7" fill="none" stroke="currentColor" strokeWidth={1.9} viewBox="0 0 24 24" aria-hidden="true">
                <path strokeLinecap="round" strokeLinejoin="round" d={tab.icon} />
              </svg>
              {tab.badge && pieces > 0 && (
                <span className="absolute -top-1.5 -right-3 bg-brand-600 text-white text-[11px] font-bold rounded-full min-w-[20px] h-[20px] flex items-center justify-center px-1 ring-2 ring-surface-0">
                  {pieces}
                </span>
              )}
            </span>
            <span>{tab.label}</span>
          </NavLink>
        ))}
      </div>
    </nav>
  )
}
