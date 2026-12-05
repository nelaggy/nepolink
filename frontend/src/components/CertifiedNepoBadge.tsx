import { ShieldCheck } from 'lucide-react'

export interface CertifiedNepoBadgeProps {
  compact?: boolean
  className?: string
}

export function CertifiedNepoBadge({
  compact = false,
  className = '',
}: CertifiedNepoBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 font-medium text-[#8a4b08] ${
        compact ? 'text-[11px]' : 'text-xs'
      } ${className}`}
      title="Mutually verified family connection"
    >
      <ShieldCheck
        className={`${compact ? 'h-3.5 w-3.5' : 'h-4 w-4'} shrink-0 fill-amber-100 text-[#b45309]`}
        aria-hidden="true"
      />
      <span>Certified Nepo</span>
    </span>
  )
}
