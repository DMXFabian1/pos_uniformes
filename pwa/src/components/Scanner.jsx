/**
 * Camara para escanear QR (etiquetas y tarjeta de la clienta).
 *
 * Camara y lector propios (antes html5-qrcode):
 * - getUserMedia + <video> a pantalla completa (object-cover).
 * - Se lee SOLO el area del marco y a la resolucion real del video
 *   (services/encuadre), con BarcodeDetector nativo si existe y si no con
 *   zxing-wasm (lib/lectorQr), mucho mas rapido en iPhone.
 * - `active=false` NO apaga la camara: solo deja de leer. Asi, al cerrar la
 *   ficha de un producto la siguiente lectura es inmediata (no hay que prender
 *   y enfocar desde cero). Se apaga al desmontar (cambiar de pestaña).
 * - Pitido que si suena en iPhone (lib/pitido), destello y vibracion (Android).
 * - Zoom 1x/2x/3x relativo al lente principal, linterna, pista de enfoque.
 */
import { useEffect, useRef, useState } from 'react'
import { recorteDelMarco, tamañoDeLectura } from '../services/encuadre'
import { leerQr, prepararLector } from '../lib/lectorQr'
import { pitido, instalarDesbloqueoAudio } from '../lib/pitido'

instalarDesbloqueoAudio()
prepararLector()

// Tamaño del marco guia en pantalla (px CSS). Es el area que se lee.
const MARCO = { w: 260, h: 160 }

// Pausa entre lecturas: lo bastante corta para sentirse inmediato y sin
// calentar el telefono.
const PAUSA_LECTURA_MS = 60

// iPhone con 2 o 3 lentes: Safari abre la camara "virtual" en el gran angular
// (zoom 1 = 0.5x de la app Camara), que se ve chiquito y borroso de cerca.
// zoom 2 equivale al lente principal (el 1x de la app Camara).
// Si el nombre no lo dice (cambia segun el idioma del iPhone), se cuenta cuantas
// camaras expone Safari: con 3 o mas (frontal + 2 traseras) es de varios lentes.
async function esCamaraMultiLente(track) {
  const label = (track?.label ?? '').toLowerCase()
  if (/triple|dual|dos lentes|doble/.test(label)) return true
  if (!/iphone|ipad/i.test(navigator.userAgent)) return false
  try {
    const camaras = (await navigator.mediaDevices.enumerateDevices())
      .filter(d => d.kind === 'videoinput')
    return camaras.length >= 3
  } catch { return false }
}

// Si en unos segundos no lee nada, casi siempre es que el telefono esta tan
// cerca que el lente no alcanza a enfocar: se sugiere alejarlo un poco.
const PISTA_ENFOQUE_MS = 3500

function isPermissionError(e) {
  const msg = (e?.message ?? e?.toString() ?? '').toLowerCase()
  return (
    e?.name === 'NotAllowedError' ||
    e?.name === 'PermissionDeniedError' ||
    msg.includes('permission') ||
    msg.includes('notallowed') ||
    msg.includes('denied')
  )
}

/**
 * `repeatGuard` (opcional, de services/conteo.crearGuardiaRepeticion): cuando
 * se pasa, la misma etiqueta solo dispara una vez hasta que sale del cuadro
 * (para contar pieza por pieza).
 */
export default function Scanner({ onScan, active = true, repeatGuard = null }) {
  const videoRef    = useRef(null)
  const marcoRef    = useRef(null)
  const trackRef    = useRef(null)
  const onScanRef   = useRef(onScan)
  const guardRef    = useRef(repeatGuard)
  const activeRef   = useRef(active)
  const pistaTimer  = useRef(null)
  const [flash,     setFlash]     = useState(false)
  const [ready,     setReady]     = useState(false) // pulso "listo" al reactivar
  const [torch,     setTorch]     = useState(false)
  const [hasTorch,  setHasTorch]  = useState(false)
  const [camError,  setCamError]  = useState(null)
  const [retryKey,  setRetryKey]  = useState(0)
  const [zoom,      setZoom]      = useState(1)
  const [zoomRange, setZoomRange] = useState(null)
  const [zoomBase,  setZoomBase]  = useState(1) // zoom que equivale a "1x"
  const [pista,     setPista]     = useState(false) // "aleja un poco el telefono"
  onScanRef.current = onScan
  guardRef.current = repeatGuard
  activeRef.current = active

  function armarPista() {
    setPista(false)
    clearTimeout(pistaTimer.current)
    pistaTimer.current = setTimeout(() => {
      if (activeRef.current) setPista(true)
    }, PISTA_ENFOQUE_MS)
  }

  // Linterna
  useEffect(() => {
    const track = trackRef.current
    if (!track?.applyConstraints || !hasTorch) return
    track.applyConstraints({ advanced: [{ torch }] }).catch(() => {})
  }, [torch, hasTorch])

  // Zoom
  useEffect(() => {
    const track = trackRef.current
    if (!track?.applyConstraints || !zoomRange) return
    track.applyConstraints({ advanced: [{ zoom }] }).catch(() => {})
  }, [zoom, zoomRange])

  // Pausa / reanuda la lectura (la camara sigue prendida)
  const prevActiveRef = useRef(active)
  useEffect(() => {
    if (active && !prevActiveRef.current) {
      setReady(true)
      setTimeout(() => setReady(false), 700)
      guardRef.current?.sinCodigo?.()
    }
    if (active) armarPista()
    else { clearTimeout(pistaTimer.current); setPista(false) }
    prevActiveRef.current = active
  }, [active])

  // Camara: se prende al montar y se apaga al desmontar
  useEffect(() => {
    setCamError(null)
    let alive  = true
    let stream = null
    let timer  = null
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d', { willReadFrequently: true })

    async function prender() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: {
            facingMode: { ideal: 'environment' },
            width:  { ideal: 1920 },
            height: { ideal: 1080 },
          },
        })
      } catch (e) {
        if (alive) setCamError(isPermissionError(e) ? 'denied' : 'unavailable')
        return
      }
      if (!alive) { stream.getTracks().forEach(t => t.stop()); return }

      const video = videoRef.current
      if (!video) { stream.getTracks().forEach(t => t.stop()); if (alive) setRetryKey(k => k + 1); return }
      video.srcObject = stream
      await video.play().catch(() => {})

      const track = stream.getVideoTracks()[0]
      trackRef.current = track
      // Si iOS apaga la camara (app en segundo plano), se vuelve a prender.
      track.addEventListener('ended', () => { if (alive) setRetryKey(k => k + 1) })

      try {
        const caps = track.getCapabilities?.()
        if (caps?.zoom) {
          const multi = await esCamaraMultiLente(track)
          const base = multi && caps.zoom.max >= 2 ? 2 : Math.max(1, caps.zoom.min)
          await track.applyConstraints({ advanced: [{ zoom: base }] }).catch(() => {})
          if (!alive) return
          setZoomBase(base)
          setZoom(base)
          setZoomRange({ min: caps.zoom.min, max: caps.zoom.max })
        }
        if (caps?.torch && alive) setHasTorch(true)
        // Enfoque continuo: en iPhone solo agarra con el video ya corriendo,
        // asi que se pide ahora y otra vez un momento despues.
        const enfocar = () => alive && track.applyConstraints({ advanced: [{ focusMode: 'continuous' }] }).catch(() => {})
        await enfocar()
        setTimeout(enfocar, 1500)
      } catch { /* sin zoom/linterna no pasa nada */ }

      if (activeRef.current) armarPista()
      vuelta()
    }

    async function vuelta() {
      if (!alive) return
      const video = videoRef.current
      const hueco = marcoRef.current
      if (activeRef.current && video && hueco && video.readyState >= 2) {
        const r = recorteDelMarco({
          vw: video.videoWidth, vh: video.videoHeight,
          cw: hueco.clientWidth, ch: hueco.clientHeight,
          mw: MARCO.w, mh: MARCO.h,
        })
        if (r) {
          const { w, h } = tamañoDeLectura(r)
          if (canvas.width !== w) canvas.width = w
          if (canvas.height !== h) canvas.height = h
          ctx.drawImage(video, r.sx, r.sy, r.sw, r.sh, 0, 0, w, h)
          let codigo = null
          try { codigo = await leerQr(canvas) } catch { /* lector no listo */ }
          if (alive && activeRef.current) {
            if (!codigo) guardRef.current?.sinCodigo()
            else if (!guardRef.current || guardRef.current.leido(codigo)) {
              armarPista()
              pitido()
              if (navigator.vibrate) navigator.vibrate(55)
              setFlash(true)
              setTimeout(() => setFlash(false), 280)
              onScanRef.current(codigo)
            }
          }
        }
      }
      timer = setTimeout(vuelta, PAUSA_LECTURA_MS)
    }

    prender()

    return () => {
      alive = false
      clearTimeout(timer)
      clearTimeout(pistaTimer.current)
      setPista(false)
      setTorch(false)
      setHasTorch(false)
      setZoomRange(null)
      trackRef.current = null
      stream?.getTracks().forEach(t => t.stop())
      if (videoRef.current) videoRef.current.srcObject = null
    }
  }, [retryKey])

  // Atajos de zoom relativos al lente principal: 1x, 2x, 3x (los que quepan)
  const pasosZoom = zoomRange
    ? [1, 2, 3].map(n => n * zoomBase).filter(z => z <= zoomRange.max + 0.01)
    : []

  // ── Error ──
  if (camError) {
    const isDenied = camError === 'denied'
    return (
      <div className="w-full h-full bg-gray-950 flex flex-col items-center justify-center px-8 text-center gap-5">
        <div className="w-16 h-16 rounded-full bg-red-500/10 flex items-center justify-center text-4xl">
          {isDenied ? '🚫' : '📷'}
        </div>
        <div>
          <p className="text-white font-semibold text-lg mb-1">
            {isDenied ? 'Cámara bloqueada' : 'Cámara no disponible'}
          </p>
          <p className="text-white/50 text-sm leading-relaxed">
            {isDenied
              ? 'Esta app necesita acceso a la cámara para escanear códigos.'
              : 'No se pudo acceder a la cámara. Verifica que ninguna otra app la esté usando.'}
          </p>
        </div>
        {isDenied && (
          <div className="bg-white/5 rounded-2xl px-5 py-4 text-left w-full">
            <p className="text-white/70 text-xs font-semibold uppercase tracking-wide mb-2">Cómo activarla en iPhone</p>
            <ol className="text-white/50 text-sm space-y-1 list-decimal list-inside">
              <li>Abre <span className="text-white/70">Ajustes</span></li>
              <li>Baja hasta <span className="text-white/70">Safari</span></li>
              <li>Toca <span className="text-white/70">Cámara → Permitir</span></li>
              <li>Vuelve aquí y recarga la página</li>
            </ol>
          </div>
        )}
        <button onClick={() => setRetryKey(k => k + 1)} className="bg-brand-700 text-white font-semibold px-8 py-3 rounded-xl active:bg-brand-800">
          Intentar de nuevo
        </button>
      </div>
    )
  }

  // ── Vista normal ──
  return (
    <div ref={marcoRef} className="relative w-full h-full overflow-hidden bg-black">
      {/* Video a pantalla completa (object-cover); services/encuadre traduce
          el marco a pixeles del video para leer solo esa parte */}
      <video
        ref={videoRef}
        playsInline
        muted
        autoPlay
        className="absolute inset-0 w-full h-full object-cover"
      />

      {/* Flash */}
      <div className={`absolute inset-0 pointer-events-none transition-opacity duration-200
        ${flash ? 'opacity-100' : 'opacity-0'}`}
        style={{ background: 'radial-gradient(circle, rgba(168,79,45,0.3) 0%, transparent 70%)' }} />

      {/* Viñeta oscura alrededor del area de escaneo */}
      <div className="absolute inset-0 pointer-events-none"
        style={{ background: 'radial-gradient(ellipse 60% 32% at center, transparent 0%, rgba(0,0,0,0.5) 100%)' }} />

      {/* Marco guia (mismo tamaño que el area real de lectura) */}
      <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
        <div className="relative" style={{ width: MARCO.w, height: MARCO.h }}>
          {[
            'top-0 left-0 border-t-[3px] border-l-[3px] rounded-tl-xl',
            'top-0 right-0 border-t-[3px] border-r-[3px] rounded-tr-xl',
            'bottom-0 left-0 border-b-[3px] border-l-[3px] rounded-bl-xl',
            'bottom-0 right-0 border-b-[3px] border-r-[3px] rounded-br-xl',
          ].map((cls, i) => (
            <span key={i} className={`absolute w-8 h-8 ${cls} transition-all duration-300
              ${ready ? 'border-brand-400 shadow-[0_0_12px_rgba(168,79,45,0.5)]' : flash ? 'border-brand-400' : 'border-white/90'}`} />
          ))}
          {/* Linea de escaneo */}
          <div className="absolute left-4 right-4 h-[2px] animate-scan rounded-full"
            style={{ background: 'linear-gradient(90deg, transparent 0%, rgba(168,79,45,0.8) 30%, rgba(168,79,45,0.8) 70%, transparent 100%)' }} />
        </div>
      </div>

      {/* Pista de enfoque, justo arriba del marco */}
      <div
        className={`absolute left-0 right-0 flex justify-center pointer-events-none transition-opacity duration-300
          ${pista ? 'opacity-100' : 'opacity-0'}`}
        style={{ top: `calc(50% - ${MARCO.h / 2 + 52}px)` }}
      >
        <p className="text-white text-sm font-semibold bg-black/55 backdrop-blur-md px-4 py-2 rounded-full">
          ¿No enfoca? Aleja un poco el teléfono
        </p>
      </div>

      {/* Controles justo debajo del marco: zoom y linterna.
          Van aqui (y no en las esquinas) para no taparse con los botones
          que cada pantalla pone arriba y abajo. */}
      {(pasosZoom.length > 1 || hasTorch) && (
        <div
          className="absolute left-0 right-0 flex items-center justify-center gap-3"
          style={{ top: `calc(50% + ${MARCO.h / 2 + 18}px)` }}
        >
          {pasosZoom.length > 1 && (
            <div className="flex items-center gap-1 bg-black/45 backdrop-blur-md rounded-full p-1">
              {pasosZoom.map((z, i) => {
                const activo = Math.abs(zoom - z) < 0.05
                return (
                  <button
                    key={z}
                    onClick={() => setZoom(z)}
                    className={`min-w-[40px] h-9 px-2 rounded-full text-sm font-bold tabular-nums transition-all active:scale-90
                      ${activo ? 'bg-white text-ink-900' : 'text-white/80'}`}
                  >
                    {i + 1}x
                  </button>
                )
              })}
            </div>
          )}
          {hasTorch && (
            <button
              onClick={() => setTorch(t => !t)}
              aria-label={torch ? 'Apagar linterna' : 'Encender linterna'}
              className={`w-11 h-11 rounded-full flex items-center justify-center
                transition-all active:scale-90 backdrop-blur-md
                ${torch
                  ? 'bg-brand-400 text-white shadow-[0_0_16px_rgba(168,79,45,0.4)]'
                  : 'bg-black/45 text-white/80'}`}
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 18v-5.25m0 0a6.01 6.01 0 001.5-.189m-1.5.189a6.01 6.01 0 01-1.5-.189m3.75 7.478a12.06 12.06 0 01-4.5 0m3.75 2.383a14.406 14.406 0 01-3 0M14.25 18v-.192c0-.983.658-1.823 1.508-2.316a7.5 7.5 0 10-7.517 0c.85.493 1.509 1.333 1.509 2.316V18" />
              </svg>
            </button>
          )}
        </div>
      )}
    </div>
  )
}
