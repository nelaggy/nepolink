import { ArrowRight, ChevronRight, Crosshair, Flame, ShieldAlert } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  executeHoneypotApproach,
  fetchAccounts,
  fetchHoneypotTargets,
  fetchInspectorLedger,
  type ApproachProspect,
  type HoneypotApproachResponse,
  type HoneypotTarget,
  type InspectorLedgerResponse,
} from '../api/client'
import { Avatar, CompanyLogo } from '../components/Avatar'
import { MatchLedgerTable } from '../components/MatchLedgerTable'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

interface HoneypotPageProps {
  refreshKey?: number
}

const PROSPECT_LABEL: Record<ApproachProspect, string> = {
  promising: 'Promising',
  delicate: 'Delicate',
  difficult: 'Difficult',
  burned: 'Burned',
}

const PROSPECT_STYLE: Record<ApproachProspect, string> = {
  promising: 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300',
  delicate: 'border-amber-500/35 bg-amber-500/10 text-amber-300',
  difficult: 'border-orange-500/35 bg-orange-500/10 text-orange-300',
  burned: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
}

export function HoneypotPage({ refreshKey = 0 }: HoneypotPageProps) {
  const { activeAccount, accounts, refreshAccounts } = useAuth()
  const { isInspector } = useInspector()

  const [targets, setTargets] = useState<HoneypotTarget[]>([])
  const [activeIndex, setActiveIndex] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [approaching, setApproaching] = useState(false)
  const [lastOutcome, setLastOutcome] = useState<HoneypotApproachResponse | null>(null)
  const [ledger, setLedger] = useState<InspectorLedgerResponse | null>(null)
  const [fetchedAccountNames, setFetchedAccountNames] = useState<Record<string, string>>({})

  const operativeId = activeAccount?.is_operative ? activeAccount.id : null

  const loadHoneypotData = useCallback(async () => {
    if (!operativeId) return
    setLoading(true)
    setError(null)
    try {
      const targetPromise = fetchHoneypotTargets(operativeId, isInspector)
      const ledgerPromise = isInspector ? fetchInspectorLedger() : Promise.resolve(null)
      const namesPromise = isInspector
        ? fetchAccounts(true, true).catch(() => null)
        : Promise.resolve(null)

      const [targetsRes, ledgerRes, allAccs] = await Promise.all([
        targetPromise,
        ledgerPromise,
        namesPromise,
      ])

      setTargets(targetsRes.targets)
      setActiveIndex((prev) => (prev < targetsRes.targets.length ? prev : 0))
      setLedger(ledgerRes)

      const fetched: Record<string, string> = {}
      if (allAccs) {
        for (const acc of allAccs.accounts) {
          fetched[acc.id] = acc.name
        }
      }
      setFetchedAccountNames(fetched)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load targets')
    } finally {
      setLoading(false)
    }
  }, [operativeId, isInspector])

  useEffect(() => {
    setLastOutcome(null)
  }, [operativeId, refreshKey])

  useEffect(() => {
    void loadHoneypotData()
  }, [loadHoneypotData, refreshKey])

  const allNames = useMemo(() => {
    const nameMap: Record<string, string> = {}
    for (const acc of accounts) {
      nameMap[acc.id] = acc.name
    }
    for (const [id, name] of Object.entries(fetchedAccountNames)) {
      nameMap[id] = name
    }
    for (const t of targets) {
      nameMap[t.executive_id] = t.name
    }
    return nameMap
  }, [accounts, fetchedAccountNames, targets])

  const currentIndex = targets.length > 0 ? activeIndex % targets.length : 0

  const currentTarget = useMemo(
    () => (targets.length > 0 ? targets[currentIndex] : null),
    [targets, currentIndex]
  )

  const queuedTargets = useMemo(() => {
    if (targets.length <= 1) return []
    const items: Array<{ target: HoneypotTarget; index: number }> = []
    for (let offset = 1; offset < targets.length; offset += 1) {
      const idx = (currentIndex + offset) % targets.length
      items.push({ target: targets[idx], index: idx })
    }
    return items
  }, [targets, currentIndex])

  if (!activeAccount?.is_operative) {
    return null
  }

  async function handleApproach(target: HoneypotTarget) {
    if (!operativeId) return
    setApproaching(true)
    setError(null)
    try {
      const outcome = await executeHoneypotApproach(
        {
          operative_id: operativeId,
          executive_id: target.executive_id,
        },
        isInspector
      )
      setLastOutcome(outcome)
      await Promise.all([loadHoneypotData(), refreshAccounts()])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approach failed')
    } finally {
      setApproaching(false)
    }
  }

  function handlePass() {
    setLastOutcome(null)
    if (targets.length > 1) {
      setActiveIndex((prev) => (prev + 1) % targets.length)
    }
  }

  function handleSelectQueuedTarget(index: number) {
    setLastOutcome(null)
    setActiveIndex(index)
  }

  return (
    <div className="space-y-4">
      <section className="overflow-hidden rounded-lg border border-slate-800 bg-slate-950 text-slate-100">
        {/* Top Recruiter / Sales Navigator editorial header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900/90 px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-rose-500/30 bg-rose-500/10 text-rose-400">
              <ShieldAlert className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-base font-semibold tracking-tight text-white">
                Executive Briefings
              </h2>
              <p className="text-xs text-slate-400">
                Curated industry-matched introductions for {activeAccount.name} ({activeAccount.title})
              </p>
            </div>
          </div>

          {targets.length > 0 && (
            <span className="text-xs font-medium tabular-nums text-slate-400">
              Target {currentIndex + 1} of {targets.length}
            </span>
          )}
        </div>

        <div className="p-5">
          {loading && targets.length === 0 ? (
            <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
              Scanning compatible executive briefings…
            </div>
          ) : error ? (
            <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 p-4 text-sm text-rose-200">
              {error}
            </div>
          ) : currentTarget ? (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_272px]">
              {/* Left / Main Dossier Panel */}
              <div className="space-y-4">
                <article className="rounded-lg border border-slate-800 bg-slate-900 p-6">
                  {/* Executive Identity */}
                  <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
                    <Avatar
                      userId={currentTarget.executive_id}
                      name={currentTarget.name}
                      size="xl"
                      ring
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-xl font-semibold tracking-tight text-white">
                          {currentTarget.name}
                        </h3>
                        <span
                          className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${
                            PROSPECT_STYLE[currentTarget.prospect]
                          }`}
                        >
                          {PROSPECT_LABEL[currentTarget.prospect]}
                        </span>
                      </div>

                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-slate-300">
                        <CompanyLogo company={currentTarget.company_name} size="xs" />
                        <span>
                          {currentTarget.title} · {currentTarget.company_name}
                        </span>
                        <span className="text-slate-500">({currentTarget.industry})</span>
                      </div>

                      <p className="mt-4 text-sm leading-relaxed text-slate-200">
                        {currentTarget.dossier_summary}
                      </p>
                    </div>
                  </div>

                  {/* Inspector Mode: Clean Monospace Elo Telemetry Bar */}
                  {isInspector && currentTarget.operative_elo !== undefined && (
                    <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 rounded-md border border-slate-800 bg-slate-950 px-4 py-2.5 font-mono text-xs tabular-nums">
                      <span className="text-emerald-300">
                        Op Elo {currentTarget.operative_elo.toFixed(1)}
                      </span>
                      <span className="text-slate-600" aria-hidden="true">
                        vs
                      </span>
                      <span className="text-slate-200">
                        Target Elo {(currentTarget.target_elo ?? 0).toFixed(1)}
                      </span>
                      <span className="text-slate-700" aria-hidden="true">
                        |
                      </span>
                      <span className="text-sky-300">
                        E_o = {((currentTarget.expected_win_prob ?? 0) * 100).toFixed(1)}%
                      </span>
                      <span className="text-slate-700" aria-hidden="true">
                        |
                      </span>
                      <span className="text-amber-300">
                        K = {(currentTarget.k_stakes ?? 0).toFixed(0)}
                      </span>
                      <span className="text-slate-700" aria-hidden="true">
                        |
                      </span>
                      <span className="text-slate-400">
                        approach_difficulty {(currentTarget.approach_difficulty_score ?? 0).toFixed(2)}
                      </span>
                    </div>
                  )}

                  {/* Bulleted Intelligence Signals */}
                  {currentTarget.dossier_bullets.length > 0 && (
                    <div className="mt-5 border-t border-slate-800 pt-4">
                      <h4 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        Dossier Signals
                      </h4>
                      <ul className="mt-2.5 space-y-2">
                        {currentTarget.dossier_bullets.map((bullet) => (
                          <li
                            key={bullet}
                            className="flex items-start gap-2.5 text-[13px] leading-relaxed text-slate-300"
                          >
                            <span
                              className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-rose-400/80"
                              aria-hidden="true"
                            />
                            <span>{bullet}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Actions */}
                  <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-slate-800 pt-5">
                    <button
                      type="button"
                      disabled={approaching}
                      onClick={() => void handleApproach(currentTarget)}
                      className="inline-flex cursor-pointer items-center gap-2 rounded-full bg-rose-600 px-5 py-2 text-sm font-semibold text-white transition-colors hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Flame className="h-4 w-4" aria-hidden="true" />
                      <span>Approach</span>
                    </button>
                    <button
                      type="button"
                      disabled={approaching}
                      onClick={handlePass}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-slate-700 bg-transparent px-4 py-2 text-sm font-medium text-slate-200 transition-colors hover:border-slate-500 hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <span>Pass</span>
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                </article>

                {lastOutcome && (
                  <div
                    role="status"
                    className="rounded-lg border border-emerald-500/35 bg-emerald-950/40 px-4 py-3.5 text-sm text-emerald-100"
                  >
                    <p className="font-medium leading-relaxed">{lastOutcome.outcome_text}</p>
                    {isInspector && lastOutcome.elo_delta_op !== undefined && (
                      <p className="mt-1.5 font-mono text-xs tabular-nums text-emerald-300">
                        outcome: {lastOutcome.outcome} · K = {(lastOutcome.k_used ?? 0).toFixed(1)} · Op Δ{' '}
                        {lastOutcome.elo_delta_op >= 0 ? '+' : ''}
                        {lastOutcome.elo_delta_op.toFixed(1)} →{' '}
                        {(lastOutcome.operative_elo_after ?? 0).toFixed(1)} · Exec Δ{' '}
                        {(lastOutcome.elo_delta_exec ?? 0) >= 0 ? '+' : ''}
                        {(lastOutcome.elo_delta_exec ?? 0).toFixed(1)} →{' '}
                        {(lastOutcome.executive_elo_after ?? 0).toFixed(1)}
                      </p>
                    )}
                  </div>
                )}
              </div>

              {/* Right / Side Queue Preview */}
              <aside
                aria-label="Suggested target queue"
                className="flex flex-col rounded-lg border border-slate-800 bg-slate-900/70"
              >
                <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
                  <div className="flex items-center gap-2">
                    <Crosshair className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                      Up Next
                    </h4>
                  </div>
                  <span className="text-[11px] tabular-nums text-slate-500">
                    {queuedTargets.length} remaining
                  </span>
                </div>

                {queuedTargets.length === 0 ? (
                  <p className="px-4 py-6 text-center text-xs text-slate-500">
                    No other prospects in queue.
                  </p>
                ) : (
                  <ul className="divide-y divide-slate-800/80">
                    {queuedTargets.map(({ target, index }) => (
                      <li key={target.executive_id}>
                        <button
                          type="button"
                          onClick={() => handleSelectQueuedTarget(index)}
                          className="group flex w-full cursor-pointer items-center gap-2.5 px-3.5 py-3 text-left transition-colors hover:bg-slate-800/60"
                        >
                          <Avatar
                            userId={target.executive_id}
                            name={target.name}
                            size="sm"
                          />
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-[13px] font-medium text-slate-100 group-hover:text-white">
                              {target.name}
                            </p>
                            <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-slate-400">
                              <CompanyLogo company={target.company_name} size="xs" />
                              <span className="truncate">{target.company_name}</span>
                            </div>
                          </div>
                          <ChevronRight
                            className="h-4 w-4 shrink-0 text-slate-600 transition-colors group-hover:text-slate-300"
                            aria-hidden="true"
                          />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </aside>
            </div>
          ) : (
            <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
              No compatible targets available under your current cover.
            </div>
          )}
        </div>
      </section>

      {isInspector && ledger && (
        <MatchLedgerTable entries={ledger.entries} userNames={allNames} />
      )}
    </div>
  )
}
