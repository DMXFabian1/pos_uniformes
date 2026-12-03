import { Icon } from '../../components/icons'

/** Primer paso del guiado: Uniformes Escolares o Basicos. */
export default function ModePicker({ options, onSelect }) {
  return (
    <div className="flex-1 flex flex-col items-center justify-center px-6 gap-4">
      <p className="text-ink-400 text-sm mb-2">Que tipo de productos?</p>
      <div className="w-full grid grid-cols-2 gap-4">
        <ModeButton
          icon="school"
          iconBox="bg-brand-50 border-brand-100 text-brand-500"
          label="Uniformes Escolares"
          hint={options && `${options.niveles.length} niveles`}
          onClick={() => onSelect('school')}
        />
        <ModeButton
          icon="box"
          iconBox="bg-surface-100 border-surface-200 text-ink-400"
          label="Basicos"
          hint={options && `${options.tipo_pieza_basics.length} tipos`}
          onClick={() => onSelect('basics')}
        />
      </div>
    </div>
  )
}

function ModeButton({ icon, iconBox, label, hint, onClick }) {
  return (
    <button
      onClick={onClick}
      className="flex flex-col items-center gap-3 card p-6
        active:border-brand-400 active:bg-brand-50 transition-all active:scale-[0.97]"
    >
      <div className={`w-14 h-14 rounded-2xl border flex items-center justify-center ${iconBox}`}>
        <Icon name={icon} className="w-7 h-7" />
      </div>
      <span className="font-bold text-ink-900 text-center text-sm leading-tight">{label}</span>
      {hint && <span className="text-xs text-ink-400">{hint}</span>}
    </button>
  )
}
