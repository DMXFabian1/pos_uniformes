import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { authApi } from '../api/auth'
import { useSession } from '../context/SessionContext'
import PinKeypad from '../components/PinKeypad'
import Spinner from '../components/Spinner'
import { firstName } from '../services/format'
import Avatar from '../components/Avatar'
import { KEYS, readItem, writeItem } from '../lib/storage'

/** Login de empleada: elegir nombre y teclear PIN (recuerda la ultima usada). */
export default function LoginScreen() {
  const [employees, setEmployees] = useState([])
  const [selected, setSelected]   = useState(null)
  const [pin, setPin]             = useState('')
  const [error, setError]         = useState('')
  const [loading, setLoading]     = useState(false)
  const [fetching, setFetching]   = useState(true)
  const { login, deviceId }       = useSession()
  const navigate                  = useNavigate()

  useEffect(() => {
    authApi.getEmployees()
      .then(data => {
        setEmployees(data)
        const lastId = readItem(KEYS.lastEmployeeId)
        if (lastId) {
          const last = data.find(e => String(e.id) === lastId && e.tiene_pin)
          if (last) setSelected(last)
        }
      })
      .catch(() => setError('No hay conexión con la computadora de la tienda. Revisa que esté prendida y que estés en el Wi-Fi.'))
      .finally(() => setFetching(false))
  }, [])

  async function handleLogin() {
    if (!selected || pin.length < 4) return
    setLoading(true)
    setError('')
    try {
      const data = await authApi.login(selected.id, pin, deviceId)
      writeItem(KEYS.lastEmployeeId, String(selected.id))
      login(data)
      navigate('/scanner', { replace: true })
    } catch (e) {
      // El servidor manda 401 tanto para PIN incorrecto como para "sin PIN";
      // solo el primero se reescribe en tono amable.
      setError(e.message === 'PIN incorrecto.' ? 'Ese PIN no es correcto. Intenta otra vez.' : (e.message ?? 'No se pudo entrar.'))
      setPin('')
    } finally {
      setLoading(false)
    }
  }

  if (fetching) return (
    <div className="min-h-[100dvh] flex flex-col items-center justify-center bg-surface-50">
      <Spinner size="lg" />
      <p className="mt-4 text-ink-400">Conectando con la tienda…</p>
    </div>
  )

  const withPin = employees.filter(e => e.tiene_pin)

  return (
    <div className="min-h-[100dvh] bg-surface-50 flex flex-col safe-area-top">
      <div className="px-6 pt-12 pb-6 text-center">
        <div className="text-5xl mb-3">👋</div>
        <h1 className="text-ink-900 text-2xl font-black">
          {selected ? `¡Hola, ${firstName(selected.nombre_visible)}!` : '¿Quién eres?'}
        </h1>
        <p className="text-ink-500 mt-1">
          {selected ? 'Escribe tu PIN para entrar' : 'Toca tu nombre para empezar'}
        </p>
      </div>

      <div className="flex-1 px-5 pb-8 overflow-auto">
        {error && (
          <div className="mb-5 bg-danger-50 border border-danger-100 text-danger-500 rounded-2xl px-4 py-3 text-center font-semibold">
            {error}
          </div>
        )}

        {!selected ? (
          withPin.length === 0 ? (
            !error && <p className="text-center text-ink-400 py-8">No hay vendedoras con PIN. Pídele a la encargada que te asigne uno.</p>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              {withPin.map(emp => (
                <button
                  key={emp.id}
                  onClick={() => { setSelected(emp); setPin(''); setError('') }}
                  className="card flex flex-col items-center gap-2.5 px-3 py-5 active:scale-[0.97] active:bg-brand-50 transition-all"
                >
                  <Avatar name={emp.nombre_visible} size="lg" />
                  <span className="font-bold text-ink-900 text-center leading-tight">{emp.nombre_visible}</span>
                </button>
              ))}
            </div>
          )
        ) : (
          <>
            <div className="flex flex-col items-center mb-6">
              <Avatar name={selected.nombre_visible} size="lg" />
              <button
                onClick={() => { setSelected(null); setPin(''); setError('') }}
                className="mt-3 text-brand-600 font-bold px-4 py-2 rounded-xl active:bg-brand-50"
              >
                No soy yo
              </button>
            </div>
            <PinKeypad value={pin} onChange={setPin} onSubmit={handleLogin} loading={loading} />
          </>
        )}
      </div>
    </div>
  )
}
