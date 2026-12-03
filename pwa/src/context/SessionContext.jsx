/**
 * Sesion de la empleada (token + identidad) persistida en localStorage.
 * El device_id sobrevive al logout para que la API reconozca el telefono.
 */
import { createContext, useContext, useState, useCallback } from 'react'
import { KEYS, readItem, writeItem, readJson, writeJson } from '../lib/storage'

const SessionContext = createContext(null)

function persist(session) {
  writeJson(KEYS.session, session)
  writeItem(KEYS.token, session?.token ?? null)
}

export function SessionProvider({ children }) {
  const [session, setSession] = useState(() => readJson(KEYS.session))

  const login = useCallback((data) => {
    const s = {
      token: data.token,
      device_id: data.device_id,
      employee_id: data.employee_id,
      employee_name: data.employee_name,
    }
    persist(s)
    writeItem(KEYS.deviceId, data.device_id)
    setSession(s)
  }, [])

  const logout = useCallback(() => {
    persist(null)
    setSession(null)
  }, [])

  const deviceId = readItem(KEYS.deviceId) ?? undefined

  return (
    <SessionContext.Provider value={{ session, login, logout, deviceId }}>
      {children}
    </SessionContext.Provider>
  )
}

export function useSession() {
  return useContext(SessionContext)
}
