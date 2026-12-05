import { useState } from 'react'
import {
  getCompanyBadge,
  getUserFallbackColors,
  getUserInitials,
  getUserPortraitUrl,
} from '../utils/avatars'

export type AvatarSize = 'xs' | 'sm' | 'md' | 'lg' | 'xl'

export interface AvatarProps {
  userId: string
  name: string
  size?: AvatarSize
  className?: string
  ring?: boolean
  online?: boolean
}

const SIZE_CLASSES: Record<AvatarSize, string> = {
  xs: 'h-6 w-6 text-[10px]',
  sm: 'h-9 w-9 text-xs',
  md: 'h-12 w-12 text-sm',
  lg: 'h-16 w-16 text-lg',
  xl: 'h-24 w-24 text-2xl',
}

const ONLINE_DOT_CLASSES: Record<AvatarSize, string> = {
  xs: 'h-2 w-2 border',
  sm: 'h-2.5 w-2.5 border-[1.5px]',
  md: 'h-3 w-3 border-2',
  lg: 'h-3.5 w-3.5 border-2',
  xl: 'h-4 w-4 border-2',
}

export function Avatar({
  userId,
  name,
  size = 'md',
  className = '',
  ring = false,
  online = false,
}: AvatarProps) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null)
  const portraitUrl = getUserPortraitUrl(userId, name)
  const imgFailed = failedUrl === portraitUrl
  const initials = getUserInitials(name)
  const palette = getUserFallbackColors(userId, name)

  return (
    <span
      className={`relative inline-flex shrink-0 select-none items-center justify-center rounded-full ${
        ring ? 'ring-2 ring-white' : ''
      } ${className}`}
    >
      {!imgFailed ? (
        <img
          src={portraitUrl}
          alt={name}
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => setFailedUrl(portraitUrl)}
          style={{ backgroundColor: palette.bg }}
          className={`${SIZE_CLASSES[size]} rounded-full object-cover object-center`}
        />
      ) : (
        <span
          role="img"
          aria-label={name}
          style={{
            backgroundColor: palette.bg,
            color: palette.text,
          }}
          className={`${SIZE_CLASSES[size]} inline-flex items-center justify-center rounded-full font-semibold tracking-tight`}
        >
          {initials}
        </span>
      )}

      {online && (
        <span
          aria-hidden="true"
          className={`absolute bottom-0 right-0 rounded-full border-white bg-[#057642] ${ONLINE_DOT_CLASSES[size]}`}
        />
      )}
    </span>
  )
}

export type CompanyLogoSize = 'xs' | 'sm' | 'md' | 'lg'

export interface CompanyLogoProps {
  company?: string | null
  size?: CompanyLogoSize
  className?: string
}

const COMPANY_SIZE_CLASSES: Record<CompanyLogoSize, string> = {
  xs: 'h-5 w-5 text-[9px] rounded-[3px]',
  sm: 'h-8 w-8 text-[11px] rounded',
  md: 'h-11 w-11 text-xs rounded',
  lg: 'h-14 w-14 text-sm rounded-md',
}

export function CompanyLogo({ company, size = 'md', className = '' }: CompanyLogoProps) {
  const badge = getCompanyBadge(company)
  return (
    <span
      title={badge.name}
      aria-label={badge.name}
      className={`inline-flex shrink-0 select-none items-center justify-center font-bold tracking-tight ${badge.bgClass} ${badge.textClass} ${COMPANY_SIZE_CLASSES[size]} ${className}`}
    >
      {badge.monogram}
    </span>
  )
}
