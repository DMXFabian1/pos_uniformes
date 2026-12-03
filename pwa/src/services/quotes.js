/**
 * "Mandar a caja" en un solo paso: crea el presupuesto y lo marca listo.
 *
 * Resultados:
 *   { status: 'sent',  quote }            creado y en caja
 *   { status: 'saved', quote, error }     creado como borrador, pero no se pudo
 *                                         mandar (queda en "Guardados")
 * Si ni siquiera se pudo crear, lanza el error original (no se guardo nada).
 *
 * `api` se inyecta para probar sin red: { create(body), markReady(id) }.
 */
export async function sendQuoteToCashier(api, payload) {
  const quote = await api.create(payload)
  try {
    const ready = await api.markReady(quote.id)
    return { status: 'sent', quote: { ...quote, ...(ready ?? {}) } }
  } catch (error) {
    return { status: 'saved', quote, error }
  }
}
