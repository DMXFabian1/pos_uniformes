/**
 * Unico lugar que conoce las llaves de localStorage de la PWA.
 * Todo acceso va envuelto en try/catch: Safari en modo privado puede lanzar.
 */

export const KEYS = {
  session: 'pos_session',
  token: 'pos_token',
  deviceId: 'pos_device_id',
  lastEmployeeId: 'pos_last_employee_id',
  recentSchools: 'pos_recent_schools',
}

/** Borrador de un conteo: lo capturado que aún no sube (por jornada). */
export const conteoBorradorKey = (jornadaId) => `pos_conteo_${jornadaId}`

export function readItem(key) {
  try { return localStorage.getItem(key) } catch { return null }
}

export function writeItem(key, value) {
  try {
    if (value == null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch { /* sin almacenamiento: la sesion vive solo en memoria */ }
}

export function readJson(key) {
  const raw = readItem(key)
  if (!raw) return null
  try { return JSON.parse(raw) } catch { return null }
}

export function writeJson(key, value) {
  writeItem(key, value == null ? null : JSON.stringify(value))
}
