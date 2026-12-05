import { ArrowLeft, Check, MessageSquareText, Send, ShieldCheck, Sparkles, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import {
  confirmFamilyClaim,
  executeHoneypotApproach,
  fetchHoneypotTargetForExecutive,
  fetchProfile,
  type FamilyConfirmResponse,
  type HoneypotApproachResponse,
  type HoneypotTarget,
  type ProfileResponse,
} from '../api/client'
import { Avatar, CompanyLogo } from '../components/Avatar'
import { CertifiedNepoBadge } from '../components/CertifiedNepoBadge'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'
import { getUserBannerGradient } from '../utils/avatars'
import {
  buildDefaultCoverInMail,
  getSwitchPersonaHint,
  PROSPECT_META,
} from '../utils/honeypot'

export interface ProfilePageProps {
  profileId?: string
  refreshKey?: number
  onBackToOwnProfile?: () => void
  onOpenProfile?: (userId: string) => void
  onMessageUser?: (
    userId: string,
    meta?: { name: string; title?: string; company?: string | null },
    draft?: string
  ) => void
  onApproachResolved?: () => void
}

function formatFamFactor(factor: number): string {
  const scaled = Math.round(factor * 100)
  if (Math.abs(factor * 100 - scaled) < 1e-6) {
    return factor.toFixed(2)
  }
  return String(Number(factor.toFixed(4)))
}

export function ProfilePage({
  profileId,
  refreshKey = 0,
  onBackToOwnProfile,
  onOpenProfile,
  onMessageUser,
  onApproachResolved,
}: ProfilePageProps) {
  const { activeAccount, activeAccountId, refreshAccounts } = useAuth()
  const { isInspector } = useInspector()
  const targetId = profileId ?? activeAccountId
  const isOperativeViewingOther =
    Boolean(activeAccount?.is_operative) && targetId !== activeAccountId

  const [profile, setProfile] = useState<ProfileResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [submittingEdgeId, setSubmittingEdgeId] = useState<string | null>(null)
  const [lastClaimOutcome, setLastClaimOutcome] = useState<FamilyConfirmResponse | null>(null)

  const [honeypotTarget, setHoneypotTarget] = useState<HoneypotTarget | null>(null)
  const [approaching, setApproaching] = useState(false)
  const [approachError, setApproachError] = useState<string | null>(null)
  const [approachOutcome, setApproachOutcome] = useState<HoneypotApproachResponse | null>(null)

  const loadProfile = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await fetchProfile(targetId, activeAccountId, isInspector)
      setProfile(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load profile')
    } finally {
      setLoading(false)
    }
  }, [targetId, activeAccountId, isInspector])

  const loadHoneypotTarget = useCallback(async () => {
    if (!isOperativeViewingOther) {
      setHoneypotTarget(null)
      return
    }
    try {
      const data = await fetchHoneypotTargetForExecutive(
        activeAccountId,
        targetId,
        isInspector
      )
      setHoneypotTarget(data)
    } catch {
      setHoneypotTarget(null)
    }
  }, [isOperativeViewingOther, activeAccountId, targetId, isInspector])

  useEffect(() => {
    setLastClaimOutcome(null)
    void loadProfile()
  }, [loadProfile, refreshKey])

  useEffect(() => {
    setApproachOutcome(null)
    setApproachError(null)
  }, [activeAccountId, targetId, refreshKey])

  useEffect(() => {
    void loadHoneypotTarget()
  }, [loadHoneypotTarget, refreshKey])

  async function handleApproachFromProfile() {
    if (!isOperativeViewingOther || !honeypotTarget) return
    setApproaching(true)
    setApproachError(null)
    try {
      const outcome = await executeHoneypotApproach(
        {
          operative_id: activeAccountId,
          executive_id: honeypotTarget.executive_id,
          message: buildDefaultCoverInMail(honeypotTarget),
        },
        isInspector
      )
      setApproachOutcome(outcome)
      onApproachResolved?.()
      await Promise.all([loadHoneypotTarget(), refreshAccounts()])
    } catch (err) {
      setApproachError(err instanceof Error ? err.message : 'Approach failed')
    } finally {
      setApproaching(false)
    }
  }

  async function handleFamilyDecision(edgeId: string, confirm: boolean) {
    setSubmittingEdgeId(edgeId)
    try {
      const res = await confirmFamilyClaim(
        {
          user_id: activeAccountId,
          edge_id: edgeId,
          confirm,
        },
        isInspector
      )
      setLastClaimOutcome(res)
      await Promise.all([loadProfile(), refreshAccounts()])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update family claim')
    } finally {
      setSubmittingEdgeId(null)
    }
  }

  if (loading && !profile) {
    return (
      <div className="mx-auto max-w-[820px] rounded-lg border border-[#e0dfdc] bg-white p-8 text-center text-sm text-[#666666]">
        Loading relationship dossier…
      </div>
    )
  }

  if (error && !profile) {
    return (
      <div className="mx-auto max-w-[820px] rounded-lg border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error}
      </div>
    )
  }

  if (!profile) return null

  const viewingSomeoneElse = profile.id !== activeAccountId

  return (
    <div className="mx-auto max-w-[820px] space-y-4">
      {/* Authentic LinkedIn Profile Hero Card */}
      <section className="overflow-hidden rounded-lg border border-[#e0dfdc] bg-white">
        <div
          className="h-40 w-full sm:h-48"
          style={{ background: getUserBannerGradient(profile.id, profile.name) }}
          aria-hidden="true"
        />

        <div className="px-6 pb-6">
          <div className="-mt-16 mb-3 flex items-end justify-between gap-4">
            <Avatar
              userId={profile.id}
              name={profile.name}
              size="xl"
              ring
              className="ring-4 ring-white"
            />
          </div>

          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-2xl font-semibold tracking-tight text-[#191919]">
                  {profile.name}
                </h2>
                {profile.certified_nepo && <CertifiedNepoBadge />}
              </div>

              <p className="mt-1 text-[15px] leading-snug text-[#191919]">
                {profile.title}
                {profile.company_name ? ` at ${profile.company_name}` : ''}
              </p>

              <p className="mt-1.5 text-xs text-[#666666]">
                Pure relationship graph. Nothing else matters here.
              </p>
            </div>

            {profile.company_name && (
              <div className="flex items-center gap-2 pt-1">
                <CompanyLogo company={profile.company_name} size="xs" />
                <span className="text-sm font-semibold text-[#191919]">
                  {profile.company_name}
                </span>
              </div>
            )}
          </div>

          {/* LinkedIn Action Buttons */}
          {viewingSomeoneElse && (
            <div className="mt-4 flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={() =>
                  onMessageUser?.(profile.id, {
                    name: profile.name,
                    title: profile.title,
                    company: profile.company_name,
                  })
                }
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#0a66c2] px-4 py-1.5 text-sm font-semibold text-white transition-colors hover:bg-[#004182]"
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Message</span>
              </button>

              {onBackToOwnProfile && (
                <button
                  type="button"
                  onClick={onBackToOwnProfile}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#666666] bg-white px-4 py-1.5 text-sm font-semibold text-[#191919] transition-colors hover:border-[#191919] hover:bg-[#f4f2ee]"
                >
                  <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Back to my profile</span>
                </button>
              )}
            </div>
          )}

          {/* Inspector Mode Telemetry Strip */}
          {isInspector && profile.nepo_score !== undefined && (
            <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-1.5 rounded-md border border-slate-700 bg-slate-900 px-3.5 py-2.5 font-mono text-xs text-slate-200">
              <span className="text-emerald-300">
                NepoScore {profile.nepo_score.toFixed(1)}
              </span>
              {profile.global_rank !== undefined && (
                <span className="text-sky-300">Global Rank #{profile.global_rank}</span>
              )}
              {profile.within_company_influence !== null &&
                profile.within_company_influence !== undefined && (
                  <span className="text-amber-300">
                    Within-Company PR {profile.within_company_influence.toFixed(2)}
                  </span>
                )}
            </div>
          )}
        </div>
      </section>

      {/* Operative-only LinkedIn Premium gold Sales Navigator brief */}
      {isOperativeViewingOther && honeypotTarget && (
        <section
          aria-label="Premium Target Brief"
          className="overflow-hidden rounded-lg border border-[#e0dfdc] bg-white"
        >
          <div
            className="h-1 w-full bg-gradient-to-r from-[#915907] via-[#f8c77e] to-[#915907]"
            aria-hidden="true"
          />
          <div className="px-6 py-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className="flex h-5 w-5 shrink-0 items-center justify-center rounded-[3px] bg-[#f8c77e] text-[#915907]"
                  aria-hidden="true"
                >
                  <Sparkles className="h-3 w-3" />
                </span>
                <h3 className="text-[15px] font-semibold text-[#191919]">
                  Premium Target Brief
                </h3>
                <span className="text-xs text-[#666666]">· Private to you</span>
              </div>

              <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
                <span
                  className={`h-2 w-2 rounded-full ${
                    PROSPECT_META[honeypotTarget.prospect].dotClass
                  }`}
                  aria-hidden="true"
                />
                <span className={PROSPECT_META[honeypotTarget.prospect].textClass}>
                  {PROSPECT_META[honeypotTarget.prospect].label}
                </span>
              </span>
            </div>

            <p className="mt-2.5 text-sm leading-relaxed text-[#191919]/90">
              {honeypotTarget.dossier_summary}
            </p>

            {honeypotTarget.dossier_bullets.length > 0 && (
              <ul className="mt-2.5 space-y-1.5">
                {honeypotTarget.dossier_bullets.map((bullet) => (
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

            {isInspector && honeypotTarget.operative_elo !== undefined && (
              <div className="mt-3.5 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-md border border-slate-700 bg-slate-900 px-3.5 py-2 font-mono text-xs tabular-nums text-slate-200">
                <span className="text-emerald-300">
                  Op Elo {honeypotTarget.operative_elo.toFixed(1)}
                </span>
                <span className="text-slate-500" aria-hidden="true">
                  vs
                </span>
                <span className="text-slate-100">
                  Target Elo {(honeypotTarget.target_elo ?? 0).toFixed(1)}
                </span>
                <span className="text-slate-600" aria-hidden="true">
                  |
                </span>
                <span className="text-sky-300">
                  E_o = {((honeypotTarget.expected_win_prob ?? 0) * 100).toFixed(1)}%
                </span>
                <span className="text-slate-600" aria-hidden="true">
                  |
                </span>
                <span className="text-amber-300">
                  K = {(honeypotTarget.k_stakes ?? 0).toFixed(0)}
                </span>
              </div>
            )}

            {approachError && (
              <p className="mt-3 text-xs text-rose-700" role="alert">
                {approachError}
              </p>
            )}

            <div className="mt-4 flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={approaching}
                onClick={() => void handleApproachFromProfile()}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#0a66c2] px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#004182] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{approaching ? 'Sending…' : 'Approach'}</span>
              </button>

              {approachOutcome && onMessageUser && (
                <button
                  type="button"
                  onClick={() =>
                    onMessageUser(profile.id, {
                      name: profile.name,
                      title: profile.title,
                      company: profile.company_name,
                    })
                  }
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#0a66c2] bg-white px-4 py-1.5 text-xs font-semibold text-[#0a66c2] transition-colors hover:bg-[#0a66c2]/10"
                >
                  <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Open in Messaging</span>
                </button>
              )}
            </div>

            {approachOutcome && (
              <div
                role="status"
                className={`mt-3.5 rounded-md border px-3.5 py-2.5 text-xs ${
                  approachOutcome.outcome === 'burned'
                    ? 'border-rose-200 bg-rose-50/80 text-rose-950'
                    : approachOutcome.outcome === 'rebuffed'
                      ? 'border-[#f8c77e] bg-[#fdf8ef] text-[#191919]'
                      : 'border-[#057642]/30 bg-[#057642]/5 text-[#191919]'
                }`}
              >
                <p className="font-medium leading-relaxed">{approachOutcome.outcome_text}</p>
                {isInspector && approachOutcome.elo_delta_op !== undefined && (
                  <p className="mt-1.5 rounded bg-slate-900 px-2.5 py-1 font-mono text-[11px] tabular-nums text-emerald-300">
                    outcome: {approachOutcome.outcome} · K ={' '}
                    {(approachOutcome.k_used ?? 0).toFixed(1)} · Op Δ{' '}
                    {approachOutcome.elo_delta_op >= 0 ? '+' : ''}
                    {approachOutcome.elo_delta_op.toFixed(1)} →{' '}
                    {(approachOutcome.operative_elo_after ?? 0).toFixed(1)}
                  </p>
                )}
                <p className="mt-1.5 text-[11px] text-[#666666]">
                  {getSwitchPersonaHint(profile.name)}
                </p>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Inspector Mode family claim delta feedback */}
      {isInspector && lastClaimOutcome && lastClaimOutcome.nepo_score_after !== undefined && (
        <div className="rounded-lg border border-emerald-500/40 bg-slate-900 px-4 py-3 font-mono text-xs text-emerald-300">
          Claim resolved ({lastClaimOutcome.family_status}): fam_factor{' '}
          {formatFamFactor(lastClaimOutcome.fam_factor_before ?? 1)} →{' '}
          {formatFamFactor(lastClaimOutcome.fam_factor_after ?? 1)} · NepoScore{' '}
          {(lastClaimOutcome.nepo_score_before ?? 0).toFixed(1)} →{' '}
          {lastClaimOutcome.nepo_score_after.toFixed(1)} (Δ{' '}
          {(lastClaimOutcome.nepo_score_delta ?? 0) >= 0 ? '+' : ''}
          {(lastClaimOutcome.nepo_score_delta ?? 0).toFixed(1)})
        </div>
      )}

      {/* Pending Family Claims (own profile only) */}
      {!viewingSomeoneElse && profile.pending_family_claims.length > 0 && (
        <section className="overflow-hidden rounded-lg border border-[#e0dfdc] bg-white">
          <div className="border-b border-[#e8e6e1] px-6 py-4">
            <h3 className="text-base font-semibold text-[#191919]">
              Family confirmation requests
            </h3>
            <p className="mt-0.5 text-xs text-[#666666]">
              Mutual confirmation is required before a family tie becomes official.
            </p>
          </div>

          <ul className="divide-y divide-[#e8e6e1]">
            {profile.pending_family_claims.map((claim) => {
              const busy = submittingEdgeId === claim.edge_id
              return (
                <li
                  key={claim.edge_id}
                  className="flex flex-wrap items-center justify-between gap-4 px-6 py-4"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <Avatar
                      userId={claim.claimant_id}
                      name={claim.claimant_name}
                      size="md"
                    />
                    <div className="min-w-0">
                      {onOpenProfile ? (
                        <button
                          type="button"
                          onClick={() => onOpenProfile(claim.claimant_id)}
                          className="cursor-pointer text-left text-sm font-semibold text-[#191919] hover:text-[#0a66c2] hover:underline"
                        >
                          {claim.claimant_name}
                        </button>
                      ) : (
                        <p className="text-sm font-semibold text-[#191919]">
                          {claim.claimant_name}
                        </p>
                      )}
                      <p className="truncate text-xs text-[#666666]">
                        {claim.claimant_title}
                      </p>
                      <p className="mt-0.5 text-xs font-medium text-[#8a4b08]">
                        {claim.relationship_label}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleFamilyDecision(claim.edge_id, false)}
                      className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#666666]/50 bg-white px-4 py-1.5 text-xs font-semibold text-[#666666] transition-colors hover:border-[#191919] hover:bg-[#f4f2ee] hover:text-[#191919] disabled:opacity-50"
                    >
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Deny</span>
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleFamilyDecision(claim.edge_id, true)}
                      className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-[#0a66c2] px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#004182] disabled:opacity-50"
                    >
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Confirm</span>
                    </button>
                  </div>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {/* Connections / Inner Circle Card */}
      <section className="overflow-hidden rounded-lg border border-[#e0dfdc] bg-white">
        <div className="border-b border-[#e8e6e1] px-6 py-4">
          <h3 className="text-base font-semibold text-[#191919]">
            Connections &amp; Inner Circle
          </h3>
        </div>

        {profile.connections.length === 0 ? (
          <p className="px-6 py-6 text-sm text-[#666666]">No documented connections yet.</p>
        ) : (
          <ul className="divide-y divide-[#e8e6e1]">
            {profile.connections.map((conn) => (
              <li
                key={conn.edge_id}
                className="flex flex-wrap items-center justify-between gap-3 px-6 py-3.5"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <button
                    type="button"
                    onClick={() => onOpenProfile?.(conn.user_id)}
                    className="shrink-0 cursor-pointer rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0a66c2]"
                    aria-label={`View ${conn.name}'s profile`}
                  >
                    <Avatar userId={conn.user_id} name={conn.name} size="md" />
                  </button>

                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      {onOpenProfile ? (
                        <button
                          type="button"
                          onClick={() => onOpenProfile(conn.user_id)}
                          className="cursor-pointer text-left text-sm font-semibold text-[#191919] hover:text-[#0a66c2] hover:underline"
                        >
                          {conn.name}
                        </button>
                      ) : (
                        <span className="text-sm font-semibold text-[#191919]">
                          {conn.name}
                        </span>
                      )}
                      {conn.certified_nepo && (
                        <ShieldCheck
                          className="h-3.5 w-3.5 shrink-0 fill-amber-100 text-[#b45309]"
                          aria-label="Verified family network"
                        />
                      )}
                    </div>

                    <p className="truncate text-xs text-[#666666]">
                      {conn.title}
                      {conn.company_name ? ` · ${conn.company_name}` : ''}
                    </p>

                    <p className="mt-0.5 text-xs text-[#666666]">
                      <span>{conn.relationship_label}</span>
                      {conn.is_rotting && (
                        <span className="text-[#8a4b08]"> · fading tie</span>
                      )}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  {isInspector && conn.edge_strength !== undefined && (
                    <span className="rounded bg-slate-900 px-2 py-1 font-mono text-[11px] text-emerald-300">
                      w(i,j) = {conn.edge_strength.toFixed(2)} · fam ={' '}
                      {formatFamFactor(conn.fam_factor ?? 1)}
                    </span>
                  )}

                  {conn.user_id !== activeAccountId && (
                    <button
                      type="button"
                      onClick={() =>
                        onMessageUser?.(conn.user_id, {
                          name: conn.name,
                          title: conn.title,
                          company: conn.company_name,
                        })
                      }
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#666666] bg-white px-3.5 py-1 text-xs font-semibold text-[#191919] transition-colors hover:border-[#191919] hover:bg-[#f4f2ee]"
                    >
                      <Send className="h-3 w-3" aria-hidden="true" />
                      <span>Message</span>
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Explicitly NO Skills & NO Endorsements */}
      <p className="py-1 text-center text-xs text-[#666666]">
        Skills &amp; Endorsements are disabled on NepoLink.
      </p>
    </div>
  )
}
