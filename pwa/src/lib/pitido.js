/**
 * Pitido de lectura.
 *
 * En iPhone el telefono no vibra desde una pagina web, asi que el pitido es el
 * aviso principal. Safari deja mudo todo AudioContext que no se haya
 * "despertado" con un toque del usuario; antes se creaba uno nuevo en cada
 * lectura (fuera de un toque) y por eso no sonaba. Ahora hay uno solo y se
 * despierta con el primer toque en cualquier parte de la app.
 */
let ctx = null

function contexto() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext
    if (!AC) return null
    ctx = new AC()
  }
  return ctx
}

function despertar() {
  const c = contexto()
  if (!c) return
  if (c.state === 'suspended') c.resume().catch(() => {})
  // Un sonido vacio dentro del toque termina de desbloquearlo en iOS viejos.
  try {
    const b = c.createBuffer(1, 1, 22050)
    const s = c.createBufferSource()
    s.buffer = b
    s.connect(c.destination)
    s.start(0)
  } catch { /* nada */ }
}

let instalado = false
/** Escucha toques para despertar el audio (iOS lo pide en cada regreso a la app). */
export function instalarDesbloqueoAudio() {
  if (instalado || typeof window === 'undefined') return
  instalado = true
  const opts = { capture: true, passive: true }
  window.addEventListener('pointerdown', despertar, opts)
  window.addEventListener('touchend', despertar, opts)
}

export function pitido() {
  try {
    const c = contexto()
    if (!c) return
    if (c.state === 'suspended') c.resume().catch(() => {})
    const t = c.currentTime
    const osc = c.createOscillator()
    const gain = c.createGain()
    osc.connect(gain)
    gain.connect(c.destination)
    osc.type = 'sine'
    osc.frequency.setValueAtTime(1850, t)
    gain.gain.setValueAtTime(0.3, t)
    gain.gain.exponentialRampToValueAtTime(0.001, t + 0.12)
    osc.start(t)
    osc.stop(t + 0.12)
  } catch { /* sin sonido no pasa nada */ }
}
