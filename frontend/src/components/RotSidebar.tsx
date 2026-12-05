import { Clock3, MessageCircle } from 'lucide-react'
import type { RotNudge } from '../api/client'

interface RotSidebarProps {
  nudges: RotNudge[]
  onOpenProfile?: (userId: string) => void
}

export function RotSidebar({ nudges, onOpenProfile }: RotSidebarProps) {
  return (
    <aside className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Clock3 className="h-4 w-4 text-amber-600" aria-hidden="true" />
          <h2 className="text-sm font-semibold tracking-tight text-slate-900">
            Fading Ties
          </h2>
        </div>
        <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
          Keep warm
        </span>
      </div>

      <p className="mt-1.5 text-xs text-slate-500">
        Quiet connections lose pull over time unless they&apos;re blood family.
      </p>

      {nudges.length === 0 ? (
        <div className="mt-4 rounded-lg border border-dashed border-slate-200 bg-slate-50/70 p-4 text-xs text-slate-500">
          Your close circle is warm right now.
        </div>
      ) : (
        <ul className="mt-4 space-y-3">
          {nudges.map((nudge) => (
            <li
              key={nudge.edge_id}
              className="rounded-lg border border-amber-200/70 bg-amber-50/40 p-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  {onOpenProfile ? (
                    <button
                      type="button"
                      onClick={() => onOpenProfile(nudge.user_id)}
                      className="text-left text-sm font-semibold text-slate-900 hover:text-slate-700 hover:underline"
                    >
                      {nudge.name}
                    </button>
                  ) : (
                    <p className="text-sm font-semibold text-slate-900">{nudge.name}</p>
                  )}
                  <p className="text-xs text-slate-600">
                    {nudge.title}
                    {nudge.company ? ` · ${nudge.company}` : ''}
                  </p>
                </div>
                <MessageCircle className="h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-700">{nudge.prompt}</p>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
