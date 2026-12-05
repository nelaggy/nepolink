import {
  ArrowRight,
  ExternalLink,
  MessageSquareText,
  Send,
  Sparkles,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  executeHoneypotApproach,
  fetchAccounts,
  fetchHoneypotTargets,
  fetchInspectorLedger,
  type HoneypotApproachResponse,
  type HoneypotTarget,
  type InspectorLedgerResponse,
} from '../api/client'
import { Avatar, CompanyLogo } from '../components/Avatar'
import { MatchLedgerTable } from '../components/MatchLedgerTable'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'
import { getUserBannerGradient } from '../utils/avatars'
import {
  buildDefaultCoverInMail,
  getSwitchPersonaHint,
  PROSPECT_META,
} from '../utils/honeypot'

export interface HoneypotPageProps {
  refreshKey?: number
  onOpenProfile?: (userId: string) => void
  onMessageUser?: (
    userId: string,
    meta?: { name: string; title?: string; company?: string | null }
  ) => void
  onApproachResolved?: () => void
}

export function HoneypotPage({
  refreshKey = 0,
  onOpenProfile,
  onMessageUser,
  onApproachResolved,
}: HoneypotPageProps) {
  const { activeAccount, accounts, refreshAccounts } = useAuth()
  const { isInspector } = useInspector()

  const [targets, setTargets] = useState<HoneypotTarget[]>([])
  const [activeIndex, setActiveIndex] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [approaching, setApproaching] = useState(false)
  const [coverDrafts, setCoverDrafts] = useState<Record<string, string>>({})
  const [lastOutcome, setLastOutcome] = useState<HoneypotApproachResponse | null>(null)
  const [lastOutcomeTarget, setLastOutcomeTarget] = useState<HoneypotTarget | null>(null)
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
    setLastOutcomeTarget(null)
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

  if (!activeAccount?.is_operative) {
    return null
  }

  const currentDraft = currentTarget
    ? (coverDrafts[currentTarget.executive_id] ?? buildDefaultCoverInMail(currentTarget))
    : ''

  async function handleApproach(target: HoneypotTarget) {
    if (!operativeId) return
    setApproaching(true)
    setError(null)
    try {
      const message = (
        coverDrafts[target.executive_id] ?? buildDefaultCoverInMail(target)
      ).trim()
      const outcome = await executeHoneypotApproach(
        {
          operative_id: operativeId,
          executive_id: target.executive_id,
          ...(message ? { message } : {}),
        },
        isInspector
      )
      setLastOutcome(outcome)
      setLastOutcomeTarget(target)
      onApproachResolved?.()
      await Promise.all([loadHoneypotData(), refreshAccounts()])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approach failed')
    } finally {
      setApproaching(false)
    }
  }

  function handlePass() {
    setLastOutcome(null)
    setLastOutcomeTarget(null)
    if (targets.length > 1) {
      setActiveIndex((prev) => (prev + 1) % targets.length)
    }
  }

  function handleSelectTarget(index: number) {
    setLastOutcome(null)
    setLastOutcomeTarget(null)
    setActiveIndex(index)
  }

  const outcomeTarget = lastOutcomeTarget ?? currentTarget
  const outcomeTone =
    lastOutcome?.outcome === 'burned'
      ? 'border-rose-200 bg-rose-50/80 text-rose-950'
      : lastOutcome?.outcome === 'rebuffed'
        ? 'border-[#f8c77e] bg-[#fdf8ef] text-[#191919]'
        : 'border-[#057642]/30 bg-[#057642]/5 text-[#191919]'

  return (
    <div className="space-y-4">
      <div className="overflow-hidden rounded-lg border border-[#e0dfdc] bg-white">
        {/* Subtle LinkedIn Premium gold accent strip */}
        <div
          className="h-1 w-full bg-gradient-to-r from-[#915907] via-[#f8c77e] to-[#915907]"
          aria-hidden="true"
        />

        {/* Sales Navigator / Premium Targets Top Strip */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e8e6e1] px-5 py-3">
          <div className="flex items-center gap-2.5">
            <span
              className="flex h-6 w-6 shrink-0 items-center justify-center rounded-[4px] bg-[#f8c77e] text-[#915907]"
              aria-hidden="true"
            >
              <Sparkles className="h-3.5 w-3.5" />
            </span>
            <div className="flex flex-wrap items-baseline gap-x-2">
              <h2 className="text-[15px] font-semibold tracking-tight text-[#191919]">
                Premium Targets
              </h2>
              <span className="text-xs text-[#666666]">
                Sales Navigator · Cover persona: {activeAccount.name} ({activeAccount.title})
              </span>
            </div>
          </div>

          {targets.length > 0 && (
            <span className="text-xs font-medium tabular-nums text-[#666666]">
              Target {currentIndex + 1} of {targets.length}
            </span>
          )}
        </div>

        {loading && targets.length === 0 ? (
          <div className="p-10 text-center text-sm text-[#666666]">
            Finding industry-matched executive prospects…
          </div>
        ) : error && targets.length === 0 ? (
          <div className="m-5 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            {error}
          </div>
        ) : currentTarget ? (
          <div className="grid grid-cols-1 lg:grid-cols-[340px_minmax(0,1fr)]">
            {/* Left Pane: Suggested Targets Master List */}
            <aside
              aria-label="Suggested Targets"
              className="flex flex-col border-b border-[#e0dfdc] lg:border-r lg:border-b-0"
            >
              <div className="border-b border-[#e8e6e1] px-4 py-3">
                <h3 className="text-sm font-semibold text-[#191919]">Suggested Targets</h3>
                <p className="mt-0.5 text-xs text-[#666666]">
                  Executive prospects matched to your cover industry.
                </p>
              </div>

              <ul className="max-h-[320px] divide-y divide-[#e8e6e1] overflow-y-auto lg:max-h-[720px]">
                {targets.map((target, index) => {
                  const isSelected = index === currentIndex
                  const prospectMeta = PROSPECT_META[target.prospect]
                  return (
                    <li key={target.executive_id}>
                      <button
                        type="button"
                        onClick={() => handleSelectTarget(index)}
                        aria-current={isSelected ? 'true' : undefined}
                        className={`flex w-full cursor-pointer items-start gap-3 border-l-2 px-4 py-3.5 text-left transition-colors ${
                          isSelected
                            ? 'border-l-[#0a66c2] bg-[#edf3f8]'
                            : 'border-l-transparent bg-white hover:bg-[#f4f2ee]/65'
                        }`}
                      >
                        <Avatar
                          userId={target.executive_id}
                          name={target.name}
                          size="md"
                          className="mt-0.5"
                        />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold leading-snug text-[#0a66c2]">
                            {target.name}
                          </p>
                          <p className="mt-0.5 truncate text-xs font-medium text-[#191919]">
                            {target.title}
                          </p>
                          <p className="truncate text-xs text-[#666666]">
                            {target.company_name} · {target.industry}
                          </p>
                          <div className="mt-1.5 flex items-center gap-1.5 text-[11px] font-medium">
                            <span
                              className={`h-1.5 w-1.5 rounded-full ${prospectMeta.dotClass}`}
                              aria-hidden="true"
                            />
                            <span className={prospectMeta.textClass}>
                              {prospectMeta.label}
                            </span>
                          </div>
                        </div>
                      </button>
                    </li>
                  )
                })}
              </ul>
            </aside>

            {/* Right Pane: LinkedIn Profile-Style Target Detail */}
            <section className="max-h-[760px] overflow-y-auto bg-white">
              {/* Cover Banner */}
              <div
                className="h-24 w-full sm:h-28"
                style={{
                  background: getUserBannerGradient(
                    currentTarget.executive_id,
                    currentTarget.name
                  ),
                }}
                aria-hidden="true"
              />

              <div className="px-6 pb-6">
                {/* Overlapping Avatar + Top-Right Profile CTA */}
                <div className="-mt-12 mb-3 flex flex-wrap items-end justify-between gap-3">
                  <Avatar
                    userId={currentTarget.executive_id}
                    name={currentTarget.name}
                    size="xl"
                    ring
                    className="ring-4 ring-white"
                  />

                  <div className="flex items-center gap-2.5 pt-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          PROSPECT_META[currentTarget.prospect].dotClass
                        }`}
                        aria-hidden="true"
                      />
                      <span className={PROSPECT_META[currentTarget.prospect].textClass}>
                        {PROSPECT_META[currentTarget.prospect].label}
                      </span>
                    </span>

                    {onOpenProfile && (
                      <button
                        type="button"
                        onClick={() => onOpenProfile(currentTarget.executive_id)}
                        className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#666666] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#191919] transition-colors hover:border-[#191919] hover:bg-[#f4f2ee]"
                      >
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>View Full Profile</span>
                      </button>
                    )}
                  </div>
                </div>

                {/* Target Identity */}
                <div>
                  <h3 className="text-xl font-semibold tracking-tight text-[#191919]">
                    {currentTarget.name}
                  </h3>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-[#191919]">
                    <span>{currentTarget.title}</span>
                    <span className="text-[#666666]" aria-hidden="true">
                      ·
                    </span>
                    <span className="inline-flex items-center gap-1.5 font-medium">
                      <CompanyLogo company={currentTarget.company_name} size="xs" />
                      <span>{currentTarget.company_name}</span>
                    </span>
                    <span className="text-xs text-[#666666]">
                      ({currentTarget.industry})
                    </span>
                  </div>
                </div>

                {/* Inspector Mode: Clean Dark-Slate Monospace Elo Telemetry Bar */}
                {isInspector && currentTarget.operative_elo !== undefined && (
                  <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-md border border-slate-700 bg-slate-900 px-3.5 py-2.5 font-mono text-xs tabular-nums text-slate-200">
                    <span className="text-emerald-300">
                      Op Elo {currentTarget.operative_elo.toFixed(1)}
                    </span>
                    <span className="text-slate-500" aria-hidden="true">
                      vs
                    </span>
                    <span className="text-slate-100">
                      Target Elo {(currentTarget.target_elo ?? 0).toFixed(1)}
                    </span>
                    <span className="text-slate-600" aria-hidden="true">
                      |
                    </span>
                    <span className="text-sky-300">
                      E_o = {((currentTarget.expected_win_prob ?? 0) * 100).toFixed(1)}%
                    </span>
                    <span className="text-slate-600" aria-hidden="true">
                      |
                    </span>
                    <span className="text-amber-300">
                      K = {(currentTarget.k_stakes ?? 0).toFixed(0)}
                    </span>
                    <span className="text-slate-600" aria-hidden="true">
                      |
                    </span>
                    <span className="text-slate-300">
                      approach_difficulty {(currentTarget.approach_difficulty_score ?? 0).toFixed(2)}
                    </span>
                  </div>
                )}

                {error && (
                  <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800">
                    {error}
                  </div>
                )}

                {/* Executive Intelligence Section */}
                <div className="mt-5 border-t border-[#e8e6e1] pt-4">
                  <h4 className="text-sm font-semibold text-[#191919]">
                    Executive Intelligence
                  </h4>
                  <p className="mt-1.5 text-sm leading-relaxed text-[#191919]/90">
                    {currentTarget.dossier_summary}
                  </p>
                  {currentTarget.dossier_bullets.length > 0 && (
                    <ul className="mt-3 space-y-1.5">
                      {currentTarget.dossier_bullets.map((bullet) => (
                        <li
                          key={bullet}
                          className="flex items-start gap-2.5 text-[13px] leading-relaxed text-[#444444]"
                        >
                          <span
                            className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#915907]"
                            aria-hidden="true"
                          />
                          <span>{bullet}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Cover InMail Composer */}
                <div className="mt-5 border-t border-[#e8e6e1] pt-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <label
                      htmlFor="cover-inmail-input"
                      className="text-sm font-semibold text-[#191919]"
                    >
                      Cover InMail
                    </label>
                    <span className="text-xs text-[#666666]">
                      Delivered to {currentTarget.name}&apos;s LinkedIn Messaging
                    </span>
                  </div>

                  <textarea
                    id="cover-inmail-input"
                    rows={3}
                    value={currentDraft}
                    onChange={(e) =>
                      setCoverDrafts((prev) => ({
                        ...prev,
                        [currentTarget.executive_id]: e.target.value,
                      }))
                    }
                    placeholder={`Write a cover opener to ${currentTarget.name}...`}
                    className="mt-2 w-full resize-none rounded-md border border-[#e0dfdc] bg-[#f4f2ee]/60 px-3 py-2 text-sm leading-relaxed text-[#191919] placeholder:text-[#666666] focus:border-[#0a66c2] focus:bg-white focus:outline-none"
                  />

                  <div className="mt-3.5 flex flex-wrap items-center gap-2.5">
                    <button
                      type="button"
                      disabled={approaching}
                      onClick={() => void handleApproach(currentTarget)}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#0a66c2] px-5 py-2 text-sm font-semibold text-white transition-colors hover:bg-[#004182] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{approaching ? 'Sending…' : 'Approach'}</span>
                    </button>

                    <button
                      type="button"
                      disabled={approaching}
                      onClick={handlePass}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#666666]/50 bg-white px-4 py-2 text-sm font-semibold text-[#666666] transition-colors hover:border-[#191919] hover:bg-[#f4f2ee] hover:text-[#191919] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <span>Pass</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>

                {/* Live Approach Outcome + Messaging Handoff */}
                {lastOutcome && outcomeTarget && (
                  <div
                    role="status"
                    className={`mt-4 rounded-lg border px-4 py-3.5 text-sm ${outcomeTone}`}
                  >
                    <p className="font-medium leading-relaxed">{lastOutcome.outcome_text}</p>

                    {isInspector && lastOutcome.elo_delta_op !== undefined && (
                      <p className="mt-2 rounded bg-slate-900 px-3 py-1.5 font-mono text-xs tabular-nums text-emerald-300">
                        outcome: {lastOutcome.outcome} · K = {(lastOutcome.k_used ?? 0).toFixed(1)} · Op Δ{' '}
                        {lastOutcome.elo_delta_op >= 0 ? '+' : ''}
                        {lastOutcome.elo_delta_op.toFixed(1)} →{' '}
                        {(lastOutcome.operative_elo_after ?? 0).toFixed(1)} · Exec Δ{' '}
                        {(lastOutcome.elo_delta_exec ?? 0) >= 0 ? '+' : ''}
                        {(lastOutcome.elo_delta_exec ?? 0).toFixed(1)} →{' '}
                        {(lastOutcome.executive_elo_after ?? 0).toFixed(1)}
                      </p>
                    )}

                    <div className="mt-3 flex flex-wrap items-center gap-3">
                      {onMessageUser && (
                        <button
                          type="button"
                          onClick={() =>
                            onMessageUser(outcomeTarget.executive_id, {
                              name: outcomeTarget.name,
                              title: outcomeTarget.title,
                              company: outcomeTarget.company_name,
                            })
                          }
                          className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#0a66c2] px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#004182]"
                        >
                          <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Open in Messaging</span>
                        </button>
                      )}
                      <span className="text-xs text-[#666666]">
                        {getSwitchPersonaHint(outcomeTarget.name)}
                      </span>
                    </div>
                  </div>
                )}
              </div>
            </section>
          </div>
        ) : (
          <div className="p-10 text-center text-sm text-[#666666]">
            No compatible targets available under your current cover.
          </div>
        )}
      </div>

      {isInspector && ledger && (
        <MatchLedgerTable entries={ledger.entries} userNames={allNames} />
      )}
    </div>
  )
}
