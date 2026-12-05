/**
 * Básicos: «¿Todas las de Pantalón o solo una prenda?» — como el tercer
 * combo del kiosko.
 */
import Hoja from './Hoja'
import { Renglon } from './ListaParaContar'

export default function ElegirPrendaSheet({ basico, onElegir, onClose }) {
  return (
    <Hoja onClose={onClose}>
      <p className="text-xl font-extrabold text-ink-900">{basico.tipo_pieza}</p>
      <p className="text-sm text-ink-500 mt-1 mb-4">¿Cuentas todas o solo una prenda?</p>
      <div className="space-y-2">
        <Renglon
          titulo={`Todas las de ${basico.tipo_pieza}`}
          ultimo={basico.ultimo}
          enProceso={basico.en_proceso}
          onClick={() => onElegir({ tipoPieza: basico.tipo_pieza, prenda: '', ultimo: basico.ultimo, enProceso: basico.en_proceso })}
        />
        {(basico.prendas ?? []).map(p => (
          <Renglon
            key={p.nombre}
            titulo={p.corto}
            ultimo={p.ultimo}
            enProceso={p.en_proceso}
            onClick={() => onElegir({ tipoPieza: basico.tipo_pieza, prenda: p.nombre, ultimo: p.ultimo, enProceso: p.en_proceso })}
          />
        ))}
      </div>
      <button onClick={onClose} className="btn-secondary w-full py-4 text-base mt-5">Cancelar</button>
    </Hoja>
  )
}
