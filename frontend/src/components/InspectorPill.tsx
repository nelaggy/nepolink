import type { ReactNode } from 'react'
import { useInspector } from '../context/InspectorContext'

export interface InspectorPillProps {
  children: ReactNode
  tone?: 'emerald' | 'amber' | 'rose' | 'sky'
  className?: string
}

const TONE_CLASSES: Record<NonNullable<InspectorPillProps['tone']>, string> = {
  emerald: 'bg-slate-900 text-emerald-300',
  amber: 'bg-slate-900 text-amber-300',
  rose: 'bg-slate-900 text-rose-300',
  sky: 'bg-slate-900 text-sky-300',
}

export function InspectorPill({
  children,
  tone = 'emerald',
  className = '',
}: InspectorPillProps) {
  const { isInspector } = useInspector()

  if (!isInspector) {
    return null
  }

  return (
    <span
      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-[11px] font-medium leading-tight tracking-tight ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  )
}
