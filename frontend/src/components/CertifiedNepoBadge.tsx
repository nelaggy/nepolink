import { Award } from 'lucide-react'

interface CertifiedNepoBadgeProps {
  compact?: boolean
}

export function CertifiedNepoBadge({ compact = false }: CertifiedNepoBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border border-amber-400/90 bg-gradient-to-r from-amber-50 via-yellow-50 to-rose-50 font-semibold text-rose-900 shadow-xs ${
        compact ? 'px-2 py-0.5 text-[11px]' : 'px-2.5 py-1 text-xs'
      }`}
      title="Mutually verified family connection"
    >
      <Award className={compact ? 'h-3 w-3 text-amber-600' : 'h-3.5 w-3.5 text-amber-600'} aria-hidden="true" />
      <span>Certified Nepo</span>
    </span>
  )
}
