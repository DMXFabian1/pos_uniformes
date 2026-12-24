/**
 * Cuentas del encuadre de la camara (sin DOM, con pruebas).
 *
 * El <video> se pinta con object-fit: cover: se agranda hasta cubrir el hueco
 * y se recorta lo que sobra. Aqui se traduce el marco guia (en px de pantalla,
 * centrado en el hueco) a pixeles del video real, para leer SOLO esa parte y
 * a su resolucion completa (no una copia achicada).
 */

/**
 * @param {object} p
 * @param {number} p.vw, p.vh  tamaño real del video (videoWidth/videoHeight)
 * @param {number} p.cw, p.ch  tamaño del hueco en pantalla
 * @param {number} p.mw, p.mh  tamaño del marco guia en pantalla
 * @param {number} [p.holgura=1.35] cuanto se lee de mas alrededor del marco
 *   (la gente no centra perfecto)
 * @returns {{sx:number, sy:number, sw:number, sh:number} | null}
 */
export function recorteDelMarco({ vw, vh, cw, ch, mw, mh, holgura = 1.35 }) {
  if (!(vw > 0 && vh > 0 && cw > 0 && ch > 0)) return null
  const escala = Math.max(cw / vw, ch / vh) // px de pantalla por px de video
  const sw = Math.min(vw, Math.round((mw * holgura) / escala))
  const sh = Math.min(vh, Math.round((mh * holgura) / escala))
  return {
    sx: Math.round((vw - sw) / 2),
    sy: Math.round((vh - sh) / 2),
    sw,
    sh,
  }
}

/**
 * Tamaño al que se copia el recorte para leerlo: el mismo, salvo que pase de
 * `max` px por lado (leer imagenes enormes solo hace mas lenta cada vuelta).
 */
export function tamañoDeLectura({ sw, sh }, max = 720) {
  const f = Math.min(1, max / Math.max(sw, sh))
  return { w: Math.round(sw * f), h: Math.round(sh * f) }
}
