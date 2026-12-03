/**
 * Confirmacion despues de "Mandar a caja": folio en grande para que la
 * cliente lo diga en caja. Si solo se guardo, lo explica sin alarmar.
 */
export default function SentSheet({ result, onClose }) {
  const sent = result.status === 'sent'
  return (
    <div className="fixed inset-0 z-50 flex items-end animate-fade-in">
      <div className="absolute inset-0 bg-ink-900/45 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative w-full bg-surface-0 rounded-t-[32px] px-6 pt-8 pb-8 safe-area-bottom shadow-float animate-slide-up text-center">
        <div className={`w-20 h-20 mx-auto rounded-full flex items-center justify-center text-4xl mb-4
          ${sent ? 'bg-success-50 border-2 border-success-100' : 'bg-warning-50 border-2 border-warning-100'}`}>
          {sent ? '✅' : '💾'}
        </div>
        <h3 className="text-2xl font-extrabold text-ink-900">
          {sent ? '¡Listo! Ya está en caja' : 'Se guardó, falta mandarlo'}
        </h3>
        <p className="text-ink-500 mt-2">
          {sent
            ? 'Dile a tu cliente que pase a caja con este folio:'
            : 'No hubo conexión con caja. Lo encuentras abajo en "Guardados" para mandarlo después.'}
        </p>
        <p className="mt-5 inline-block bg-surface-100 border-2 border-dashed border-surface-300 rounded-2xl px-6 py-3 text-3xl font-black tracking-wider text-ink-900">
          {result.quote.folio}
        </p>
        <button onClick={onClose} className="mt-7 w-full btn-primary py-4 text-lg">
          Empezar otro presupuesto
        </button>
      </div>
    </div>
  )
}
