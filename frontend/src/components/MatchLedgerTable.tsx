import type { MatchEvent } from '../api/client'
import { useInspector } from '../context/InspectorContext'

interface MatchLedgerTableProps {
  entries: MatchEvent[]
  userNames?: Record<string, string>
}

const OUTCOME_STYLE: Record<MatchEvent['outcome'], string> = {
  attention_won: 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300',
  rebuffed: 'border-amber-500/35 bg-amber-500/10 text-amber-300',
  burned: 'border-rose-500/35 bg-rose-500/10 text-rose-300',
}

export function MatchLedgerTable({ entries, userNames = {} }: MatchLedgerTableProps) {
  const { isInspector } = useInspector()

  if (!isInspector) {
    return null
  }

  return (
    <section className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900 text-slate-100">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-5 py-3.5">
        <div>
          <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-emerald-300">
            Match Ledger
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Canonical zero-sum Elo record (R_0 = 1500, stakes-scaled K)
          </p>
        </div>
        <span className="font-mono text-xs tabular-nums text-slate-400">
          {entries.length} recorded {entries.length === 1 ? 'match' : 'matches'}
        </span>
      </div>

      <div className="overflow-x-auto bg-slate-950/60 px-5 py-3">
        <table className="w-full border-collapse text-left font-mono text-xs tabular-nums">
          <thead>
            <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-500">
              <th className="py-2 pr-3 font-medium">Match</th>
              <th className="py-2 pr-3 font-medium">Operative</th>
              <th className="py-2 pr-3 font-medium">Executive</th>
              <th className="py-2 pr-3 font-medium">Outcome</th>
              <th className="py-2 pr-3 text-right font-medium">K</th>
              <th className="py-2 pr-3 text-right font-medium">Operative Rating</th>
              <th className="py-2 text-right font-medium">Executive Rating</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/80">
            {entries.slice(0, 25).map((entry) => {
              const opLabel = userNames[entry.operative_id] ?? entry.operative_id
              const execLabel = userNames[entry.executive_id] ?? entry.executive_id
              return (
                <tr key={entry.match_id} className="transition-colors hover:bg-slate-800/40">
                  <td className="py-2.5 pr-3 text-slate-400">{entry.match_id}</td>
                  <td className="py-2.5 pr-3 text-slate-200">{opLabel}</td>
                  <td className="py-2.5 pr-3 text-slate-200">{execLabel}</td>
                  <td className="py-2.5 pr-3">
                    <span
                      className={`inline-block rounded border px-1.5 py-0.5 text-[11px] ${OUTCOME_STYLE[entry.outcome]}`}
                    >
                      {entry.outcome}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-right text-amber-300">
                    {entry.k_used.toFixed(1)}
                  </td>
                  <td className="py-2.5 pr-3 text-right text-slate-300">
                    {entry.r_op_before.toFixed(1)} →{' '}
                    <span
                      className={
                        entry.r_op_after >= entry.r_op_before
                          ? 'text-emerald-300'
                          : 'text-rose-300'
                      }
                    >
                      {entry.r_op_after.toFixed(1)}
                    </span>
                  </td>
                  <td className="py-2.5 text-right text-slate-300">
                    {entry.r_exec_before.toFixed(1)} →{' '}
                    <span
                      className={
                        entry.r_exec_after >= entry.r_exec_before
                          ? 'text-emerald-300'
                          : 'text-rose-300'
                      }
                    >
                      {entry.r_exec_after.toFixed(1)}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
