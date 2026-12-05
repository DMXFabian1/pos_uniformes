/**
 * Contar desde el celular: la misma API que usa la Libreta
 * (`pos_uniformes/api/routers/conteos_movil.py`). No viaja el stock del
 * sistema y nada toca el inventario hasta que el dueño revise.
 */
import { api } from './client'

const BASE = '/api/v1/movil/conteos'

export const conteosApi = {
  /** { modo: 'tienda'|'casa', abiertas, escuelas, basicos } */
  inicio: () => api.get(BASE),
  /** Abre (o devuelve la que ya está abierta, con `en_proceso`) y regresa la hoja. */
  abrir: ({ escuelaId = null, tipoPieza = '', prenda = '' }) =>
    api.post(BASE, { escuela_id: escuelaId, tipo_pieza: tipoPieza, prenda }),
  hoja: (id) => api.get(`${BASE}/${id}`),
  /** items: [{ variante_id, fisico }] — fisico null = «no la conté». */
  guardar: (id, items, { reemplazar = false } = {}) =>
    api.post(`${BASE}/${id}/tallas`, { items, reemplazar }),
  terminar: (id) => api.post(`${BASE}/${id}/terminar`, {}),
}
