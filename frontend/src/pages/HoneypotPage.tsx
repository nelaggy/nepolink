import { ArrowRight, Flame, ShieldAlert, Sparkles } from 'lucide-react'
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
import { InspectorPill } from '../components/InspectorPill'
import { MatchLedgerTable } from '../components/MatchLedgerTable'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

interface HoneypotPageProps {
  refreshKey?: number
}

const PROSPECT_STYLE: Record<ApproachProspect, string> = {
  promising: 'border-emerald-400/50 bg-emerald-500/15 text-emerald-200',
  delicate: 'border-amber-400/50 bg-amber-500/15 text-amber-200',
  difficult: 'border-orange-400/50 bg-orange-500/15 text-orange-200',
  burned: 'border-rose-500/60 bg-rose-500/20 text-rose-200',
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

  const currentTarget = useMemo(
    () => (targets.length > 0 ? targets[activeIndex % targets.length] : null),
    [targets, activeIndex]
  )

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

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-950 via-slate-900 to-rose-950/60 p-6 text-slate-100 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-rose-500/20 text-rose-300">
              <ShieldAlert className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-lg font-semibold tracking-tight text-white">
                Executive Briefings
              </h2>
              <p className="text-xs text-slate-300">
                Curated industry-matched introductions for {activeAccount.name} ({activeAccount.title})
              </p>
            </div>
          </div>

          {targets.length > 0 && (
            <span className="rounded-full border border-slate-700 bg-slate-800/80 px-3 py-1 text-xs text-slate-300">
              Target {(activeIndex % targets.length) + 1} of {targets.length}
            </span>
          )}
        </div>

        {loading && targets.length === 0 ? (
          <div className="mt-6 rounded-xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
            Scanning compatible executive briefings…
          </div>
        ) : error ? (
          <div className="mt-6 rounded-xl border border-rose-500/40 bg-rose-950/50 p-4 text-sm text-rose-200">
            {error}
          </div>
        ) : currentTarget ? (
          <div className="mt-6 rounded-xl border border-slate-700/80 bg-slate-900/90 p-6 shadow-lg">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h3 className="text-xl font-semibold text-white">{currentTarget.name}</h3>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
                      PROSPECT_STYLE[currentTarget.prospect]
                    }`}
                  >
                    {currentTarget.prospect}
                  </span>
                </div>
                <p className="mt-1 text-sm text-slate-300">
                  {currentTarget.title} · {currentTarget.company_name} ({currentTarget.industry})
                </p>
              </div>

              {isInspector && currentTarget.operative_elo !== undefined && (
                <div className="flex flex-wrap items-center gap-2">
                  <InspectorPill>
                    Op Elo {currentTarget.operative_elo.toFixed(1)} vs Target Elo{' '}
                    {(currentTarget.target_elo ?? 0).toFixed(1)}
                  </InspectorPill>
                  <InspectorPill tone="sky">
                    E_o = {((currentTarget.expected_win_prob ?? 0) * 100).toFixed(1)}%
                  </InspectorPill>
                  <InspectorPill tone="amber">
                    K = {(currentTarget.k_stakes ?? 0).toFixed(0)} · difficulty{' '}
                    {(currentTarget.approach_difficulty_score ?? 0).toFixed(2)}
                  </InspectorPill>
                </div>
              )}
            </div>

            <p className="mt-4 text-sm leading-relaxed text-slate-200">
              {currentTarget.dossier_summary}
            </p>

            {currentTarget.dossier_bullets.length > 0 && (
              <ul className="mt-4 space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-4">
                {currentTarget.dossier_bullets.map((bullet) => (
                  <li
                    key={bullet}
                    className="flex items-start gap-2 text-xs leading-relaxed text-slate-300"
                  >
                    <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-300" aria-hidden="true" />
                    <span>{bullet}</span>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-6 flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={approaching}
                onClick={() => void handleApproach(currentTarget)}
                className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-rose-500 disabled:opacity-50"
              >
                <Flame className="h-4 w-4" aria-hidden="true" />
                <span>Approach</span>
              </button>
              <button
                type="button"
                disabled={approaching}
                onClick={handlePass}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-4 py-2.5 text-sm font-medium text-slate-200 transition-colors hover:bg-slate-700 disabled:opacity-50"
              >
                <span>Pass</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </div>
        ) : (
          <div className="mt-6 rounded-xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
            No compatible targets available under your current cover.
          </div>
        )}

        {lastOutcome && (
          <div
            role="status"
            className="mt-4 rounded-xl border border-emerald-500/40 bg-emerald-950/50 p-4 text-sm text-emerald-100"
          >
            <p className="font-medium">{lastOutcome.outcome_text}</p>
            {isInspector && lastOutcome.elo_delta_op !== undefined && (
              <p className="mt-1.5 font-mono text-xs text-emerald-300">
                outcome: {lastOutcome.outcome} · K = {(lastOutcome.k_used ?? 0).toFixed(1)} · Op
                Δ {lastOutcome.elo_delta_op >= 0 ? '+' : ''}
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

      {isInspector && ledger && (
        <MatchLedgerTable entries={ledger.entries} userNames={allNames} />
      )}
    </div>
  )
}
