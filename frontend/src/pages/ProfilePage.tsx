import { Award, Check, UserPlus, Users, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import {
  confirmFamilyClaim,
  fetchProfile,
  type FamilyConfirmResponse,
  type ProfileResponse,
} from '../api/client'
import { CertifiedNepoBadge } from '../components/CertifiedNepoBadge'
import { InspectorPill } from '../components/InspectorPill'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

interface ProfilePageProps {
  profileId?: string
  refreshKey?: number
  onBackToOwnProfile?: () => void
  onOpenProfile?: (userId: string) => void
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
}: ProfilePageProps) {
  const { activeAccountId, refreshAccounts } = useAuth()
  const { isInspector } = useInspector()
  const targetId = profileId ?? activeAccountId

  const [profile, setProfile] = useState<ProfileResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [submittingEdgeId, setSubmittingEdgeId] = useState<string | null>(null)
  const [lastClaimOutcome, setLastClaimOutcome] = useState<FamilyConfirmResponse | null>(null)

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

  useEffect(() => {
    setLastClaimOutcome(null)
    void loadProfile()
  }, [loadProfile, refreshKey])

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
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading relationship dossier…
      </div>
    )
  }

  if (error && !profile) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error}
      </div>
    )
  }

  if (!profile) return null

  const viewingSomeoneElse = profile.id !== activeAccountId

  return (
    <div className="space-y-6">
      {viewingSomeoneElse && onBackToOwnProfile && (
        <div>
          <button
            type="button"
            onClick={onBackToOwnProfile}
            className="text-xs font-medium text-slate-600 hover:text-slate-900 hover:underline"
          >
            ← Back to my profile
          </button>
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-semibold text-slate-900">{profile.name}</h2>
              {profile.certified_nepo && <CertifiedNepoBadge />}
            </div>
            <p className="mt-1 text-sm text-slate-600">
              {profile.title}
              {profile.company_name ? ` · ${profile.company_name}` : ''}
            </p>
            <p className="mt-2 text-xs text-slate-500">
              Pure relationship graph. Nothing else matters here.
            </p>
          </div>

          {isInspector && profile.nepo_score !== undefined && (
            <div className="flex flex-wrap items-center gap-2">
              <InspectorPill>NepoScore {profile.nepo_score.toFixed(1)}</InspectorPill>
              {profile.global_rank !== undefined && (
                <InspectorPill tone="sky">Global Rank #{profile.global_rank}</InspectorPill>
              )}
              {profile.within_company_influence !== null &&
                profile.within_company_influence !== undefined && (
                  <InspectorPill tone="amber">
                    Within-Company PR {profile.within_company_influence.toFixed(2)}
                  </InspectorPill>
                )}
            </div>
          )}
        </div>
      </section>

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

      {profile.pending_family_claims.length > 0 && (
        <section className="rounded-xl border border-amber-300/80 bg-amber-50/60 p-5 shadow-xs">
          <div className="flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-amber-700" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-slate-900">
              Pending Family Claims
            </h3>
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Mutual confirmation is required before a family tie becomes official.
          </p>

          <ul className="mt-4 space-y-3">
            {profile.pending_family_claims.map((claim) => {
              const busy = submittingEdgeId === claim.edge_id
              return (
                <li
                  key={claim.edge_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-white p-4"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">
                        {claim.claimant_name}
                      </span>
                      <span className="rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-900">
                        {claim.relationship_label}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">{claim.claimant_title}</p>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleFamilyDecision(claim.edge_id, true)}
                      className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                    >
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Confirm</span>
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleFamilyDecision(claim.edge_id, false)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Deny</span>
                    </button>
                  </div>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex items-center gap-2">
          <Users className="h-4 w-4 text-slate-700" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-slate-900">Connections</h3>
        </div>

        {profile.connections.length === 0 ? (
          <p className="mt-4 text-sm text-slate-500">No documented connections yet.</p>
        ) : (
          <ul className="mt-4 divide-y divide-slate-100">
            {profile.connections.map((conn) => (
              <li
                key={conn.edge_id}
                className="flex flex-wrap items-center justify-between gap-3 py-3.5 first:pt-0 last:pb-0"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    {onOpenProfile ? (
                      <button
                        type="button"
                        onClick={() => onOpenProfile(conn.user_id)}
                        className="text-sm font-semibold text-slate-900 hover:underline"
                      >
                        {conn.name}
                      </button>
                    ) : (
                      <span className="text-sm font-semibold text-slate-900">{conn.name}</span>
                    )}
                    {conn.certified_nepo && (
                      <Award
                        className="h-3.5 w-3.5 text-amber-600"
                        aria-label="Verified family network"
                      />
                    )}
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {conn.relationship_label}
                    </span>
                    {conn.is_rotting && (
                      <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                        fading
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {conn.title}
                    {conn.company_name ? ` · ${conn.company_name}` : ''}
                  </p>
                </div>

                {isInspector && conn.edge_strength !== undefined && (
                  <InspectorPill>
                    w(i,j) = {conn.edge_strength.toFixed(2)} · fam_factor ={' '}
                    {formatFamFactor(conn.fam_factor ?? 1)}
                  </InspectorPill>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
