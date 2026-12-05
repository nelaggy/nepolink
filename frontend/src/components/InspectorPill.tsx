import type { ReactNode } from 'react'
import { useInspector } from '../context/InspectorContext'

interface InspectorPillProps {
  children: ReactNode
  tone?: 'emerald' | 'amber' | 'rose' | 'sky'
  className?: string
}

const TONE_CLASSES: Record<NonNullable<InspectorPillProps['tone']>, string> = {
  emerald: 'border-emerald-500/45 bg-slate-900 text-emerald-300 shadow-[0_0_12px_rgba(16,185,129,0.18)]',
  amber: 'border-amber-500/45 bg-slate-900 text-amber-300 shadow-[0_0_12px_rgba(245,158,11,0.18)]',
  rose: 'border-rose-500/45 bg-slate-900 text-rose-300 shadow-[0_0_12px_rgba(244,63,94,0.18)]',
  sky: 'border-sky-500/45 bg-slate-900 text-sky-300 shadow-[0_0_12px_rgba(56,189,248,0.18)]',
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
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-xs font-medium tracking-tight ${TONE_CLASSES[tone]} ${className}`}
    >
      {children}
    </span>
  )
}
