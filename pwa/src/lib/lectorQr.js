/**
 * Lector de QR para la camara.
 *
 * - Si el navegador trae BarcodeDetector con QR (Chrome en Android), se usa:
 *   es nativo y lo mas rapido.
 * - Si no (Safari en iPhone), se usa zxing-wasm: el mismo lector de ZXing en
 *   C++ compilado a WebAssembly, mucho mas rapido y certero que la version en
 *   JavaScript que traia html5-qrcode. El .wasm va dentro de la app (no de un
 *   CDN) para que funcione sin internet y lo guarde el service worker.
 */
import { prepareZXingModule, readBarcodes } from 'zxing-wasm/reader'
import wasmUrl from 'zxing-wasm/reader/zxing_reader.wasm?url'

let nativo = null // BarcodeDetector | false (ya se reviso y no hay)
let zxingListo = null

async function detectorNativo() {
  if (nativo !== null) return nativo
  nativo = false
  try {
    if ('BarcodeDetector' in window) {
      const formatos = await window.BarcodeDetector.getSupportedFormats()
      if (formatos.includes('qr_code')) nativo = new window.BarcodeDetector({ formats: ['qr_code'] })
    }
  } catch { nativo = false }
  return nativo
}

/** Empieza a bajar/compilar el lector para que la primera lectura no espere. */
export function prepararLector() {
  if (!zxingListo) {
    zxingListo = detectorNativo().then(n => {
      if (n) return
      return prepareZXingModule({
        overrides: {
          locateFile: (path, prefix) => (path.endsWith('.wasm') ? wasmUrl : prefix + path),
        },
        fireImmediately: true,
      })
    })
    // Si falla (p. ej. sin red la primera vez), que el siguiente intento reintente.
    zxingListo.catch(() => { zxingListo = null })
  }
  return zxingListo
}

const OPCIONES_ZXING = {
  formats: ['QRCode'],
  tryHarder: true,
  tryInvert: false,
  maxNumberOfSymbols: 1,
}

/**
 * Lee un QR del canvas. Devuelve el texto o null si no hay.
 * @param {HTMLCanvasElement} canvas
 */
export async function leerQr(canvas) {
  await prepararLector()
  const n = await detectorNativo()
  if (n) {
    const r = await n.detect(canvas)
    return r[0]?.rawValue || null
  }
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  const img = ctx.getImageData(0, 0, canvas.width, canvas.height)
  const r = await readBarcodes(img, OPCIONES_ZXING)
  const ok = r.find(x => x.isValid && x.text)
  return ok ? ok.text : null
}
