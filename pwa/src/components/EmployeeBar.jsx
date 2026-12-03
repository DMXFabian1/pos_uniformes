import { initials } from '../services/format'

/** Barra superior con la empleada activa y el boton para cambiar de usuaria. */
export default function EmployeeBar({ session, onLogout }) {
  return (
    <div className="bg-brand-700 text-white flex items-center justify-between px-4 py-2.5 text-sm">
      <div className="flex items-center gap-2.5">
        <div className="w-7 h-7 rounded-full bg-white/20 flex items-center justify-center text-xs font-bold">
          {initials(session.employee_name)}
        </div>
        <span className="font-medium">{session.employee_name}</span>
      </div>
      <button onClick={onLogout} className="text-white/60 text-xs font-medium active:text-white px-2 py-1 -mr-2 rounded-lg active:bg-white/10 transition-colors">
        Cambiar
      </button>
    </div>
  )
}
