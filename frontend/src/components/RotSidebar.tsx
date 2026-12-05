import { Clock3, Send } from 'lucide-react'
import type { RotNudge } from '../api/client'
import { Avatar } from './Avatar'

export interface RotSidebarProps {
  nudges: RotNudge[]
  onOpenProfile?: (userId: string) => void
  onMessageUser?: (userId: string) => void
}

export function RotSidebar({ nudges, onOpenProfile, onMessageUser }: RotSidebarProps) {
  return (
    <aside className="rounded-lg border border-[#e0dfdc] bg-white p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-semibold tracking-tight text-[#191919]">
          Fading Ties
        </h2>
        <Clock3 className="h-4 w-4 text-[#666666]" aria-hidden="true" />
      </div>

      <p className="mt-1 text-xs leading-snug text-[#666666]">
        Quiet connections lose pull over time unless they&apos;re blood family.
      </p>

      {nudges.length === 0 ? (
        <p className="mt-3 border-t border-[#e0dfdc]/70 pt-3 text-xs text-[#666666]">
          Your close circle is warm right now.
        </p>
      ) : (
        <ul className="mt-3 divide-y divide-[#e0dfdc]/70">
          {nudges.map((nudge) => (
            <li key={nudge.edge_id} className="py-3 first:pt-2 last:pb-0">
              <div className="flex items-start gap-2.5">
                <Avatar userId={nudge.user_id} name={nudge.name} size="sm" />
                <div className="min-w-0 flex-1">
                  {onOpenProfile ? (
                    <button
                      type="button"
                      onClick={() => onOpenProfile(nudge.user_id)}
                      className="cursor-pointer text-left text-sm font-semibold leading-tight text-[#191919] hover:text-[#0a66c2] hover:underline"
                    >
                      {nudge.name}
                    </button>
                  ) : (
                    <p className="text-sm font-semibold leading-tight text-[#191919]">
                      {nudge.name}
                    </p>
                  )}
                  <p className="truncate text-xs text-[#666666]">
                    {nudge.title}
                    {nudge.company ? ` · ${nudge.company}` : ''}
                  </p>
                  <p className="mt-1.5 text-xs leading-snug text-[#191919]/85">
                    {nudge.prompt}
                  </p>
                  <div className="mt-2">
                    <button
                      type="button"
                      onClick={() => {
                        if (onMessageUser) {
                          onMessageUser(nudge.user_id)
                        } else {
                          onOpenProfile?.(nudge.user_id)
                        }
                      }}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#0a66c2] px-3 py-1 text-xs font-semibold text-[#0a66c2] transition-colors hover:border-[#004182] hover:bg-[#0a66c2]/10 hover:text-[#004182]"
                    >
                      <Send className="h-3 w-3" aria-hidden="true" />
                      <span>Message</span>
                    </button>
                  </div>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
