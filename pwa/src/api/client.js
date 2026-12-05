/**
 * Cliente HTTP base para la API del POS (FastAPI en la PC principal).
 * Adjunta el token de la empleada y normaliza los errores:
 * cada error lanzado trae `message`, `code` y `status`.
 * Si no hay red, `status` es 0 y `code` es 'sin_conexion'.
 */
import { KEYS, readItem } from '../lib/storage'

const BASE_URL = import.meta.env.VITE_API_URL ?? ''

function getToken() {
  return readItem(KEYS.token)
}

async function request(path, options = {}) {
  const token = getToken()
  const headers = { 'Content-Type': 'application/json', ...options.headers }
  if (token) headers['Authorization'] = `Bearer ${token}`

  let res
  try {
    res = await fetch(`${BASE_URL}${path}`, { ...options, headers })
  } catch {
    const err = new Error('Sin conexión con la computadora de la tienda.')
    err.code = 'sin_conexion'
    err.status = 0
    throw err
  }

  if (res.status === 204) return null

  const data = await res.json().catch(() => null)

  if (!res.ok) {
    // FastAPI manda los errores de HTTPException dentro de `detail`.
    const info = data?.error ?? data?.detail?.error
    const message = info?.message ?? `Error ${res.status}`
    const code = info?.code ?? 'error_desconocido'
    const err = new Error(message)
    err.code = code
    err.status = res.status
    throw err
  }

  return data
}

export const api = {
  get:    (path, opts) => request(path, { method: 'GET', ...opts }),
  post:   (path, body, opts) => request(path, { method: 'POST', body: JSON.stringify(body), ...opts }),
  put:    (path, body, opts) => request(path, { method: 'PUT', body: JSON.stringify(body), ...opts }),
  delete: (path, opts) => request(path, { method: 'DELETE', ...opts }),
}
