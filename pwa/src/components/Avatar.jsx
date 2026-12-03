import { initials, avatarColorIndex } from '../services/format'

const BG = ['bg-avatar-0', 'bg-avatar-1', 'bg-avatar-2', 'bg-avatar-3', 'bg-avatar-4', 'bg-avatar-5']
const SIZES = { sm: 'w-9 h-9 text-xs', md: 'w-12 h-12 text-base', lg: 'w-16 h-16 text-xl' }

/** Circulo con iniciales y un color estable por persona. */
export default function Avatar({ name, size = 'md', className = '' }) {
  return (
    <div className={`${SIZES[size]} ${BG[avatarColorIndex(name)]} rounded-full flex items-center justify-center font-bold text-ink-700 shrink-0 ${className}`}>
      {initials(name)}
    </div>
  )
}
