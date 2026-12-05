import type { MatchEvent } from '../api/client'
import { useInspector } from '../context/InspectorContext'

interface MatchLedgerTableProps {
  entries: MatchEvent[]
  userNames?: Record<string, string>
}

const OUTCOME_STYLE: Record<MatchEvent['outcome'], string> = {
  attention_won: 'bg-emerald-950 text-emerald-300 border-emerald-500/40',
  rebuffed: 'bg-amber-950 text-amber-300 border-amber-500/40',
  burned: 'bg-rose-950 text-rose-300 border-rose-500/40',
}

export function MatchLedgerTable({ entries, userNames = {} }: MatchLedgerTableProps) {
  const { isInspector } = useInspector()

  if (!isInspector) {
    return null
  }

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-900 p-5 text-slate-100 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="font-mono text-sm font-semibold uppercase tracking-wider text-emerald-300">
            Match Ledger
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Canonical zero-sum Elo record (R_0 = 1500, stakes-scaled K)
          </p>
        </div>
        <span className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 font-mono text-xs text-slate-300">
          {entries.length} recorded matches
        </span>
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full border-collapse text-left font-mono text-xs">
          <thead>
            <tr className="border-b border-slate-700 text-[11px] uppercase tracking-wider text-slate-400">
              <th className="py-2 pr-3">Match</th>
              <th className="py-2 pr-3">Operative</th>
              <th className="py-2 pr-3">Executive</th>
              <th className="py-2 pr-3">Outcome</th>
              <th className="py-2 pr-3 text-right">K</th>
              <th className="py-2 pr-3 text-right">Operative Rating</th>
              <th className="py-2 text-right">Executive Rating</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {entries.slice(0, 25).map((entry) => {
              const opLabel = userNames[entry.operative_id] ?? entry.operative_id
              const execLabel = userNames[entry.executive_id] ?? entry.executive_id
              return (
                <tr key={entry.match_id} className="hover:bg-slate-800/50">
                  <td className="py-2.5 pr-3 text-slate-300">{entry.match_id}</td>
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
                  <td className="py-2.5 pr-3 text-right text-slate-200">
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
                  <td className="py-2.5 text-right text-slate-200">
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
