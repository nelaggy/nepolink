import { Building2, Handshake } from 'lucide-react'
import { useEffect, useState } from 'react'
import { fetchJobs, type JobsResponse } from '../api/client'
import { InspectorPill } from '../components/InspectorPill'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

interface JobsPageProps {
  refreshKey?: number
}

export function JobsPage({ refreshKey = 0 }: JobsPageProps) {
  const { activeAccountId } = useAuth()
  const { isInspector } = useInspector()
  const [jobsData, setJobsData] = useState<JobsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    fetchJobs(activeAccountId, isInspector)
      .then((data) => {
        if (!cancelled) {
          setJobsData(data)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Unable to load open roles')
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [activeAccountId, isInspector, refreshKey])

  if (loading && !jobsData) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Checking who you know inside hiring teams…
      </div>
    )
  }

  if (error && !jobsData) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error}
      </div>
    )
  }

  const jobs = jobsData?.jobs ?? []

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">Recommended Roles</h2>
        <p className="text-xs text-slate-500">
          Ordered strictly by who can walk your name into the room. No skills required.
        </p>
      </div>

      <div className="space-y-4">
        {jobs.map((job) => (
          <article
            key={job.id}
            className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-slate-900">{job.title}</h3>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                  <span className="inline-flex items-center gap-1 font-medium text-slate-800">
                    <Building2 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                    {job.company_name}
                  </span>
                  <span>·</span>
                  <span>
                    {job.department} / {job.team}
                  </span>
                  <span>·</span>
                  <span>Hiring Manager: {job.hiring_manager_name}</span>
                </div>
              </div>

              {isInspector && job.nepo_fit !== undefined && (
                <div className="flex flex-wrap items-center gap-2">
                  {job.nepo_fit > 0 ? (
                    <InspectorPill>
                      nepo_fit = {job.nepo_fit.toFixed(2)} (anchor{' '}
                      {(job.anchor_term ?? 0).toFixed(2)} + sponsors{' '}
                      {(job.sponsor_term ?? 0).toFixed(2)})
                    </InspectorPill>
                  ) : (
                    <InspectorPill tone="amber">no insider pull (0.00)</InspectorPill>
                  )}
                  <InspectorPill tone="sky">
                    {job.org_distance !== null && job.org_distance !== undefined
                      ? `org distance: ${job.org_distance}`
                      : 'org distance: none'}
                  </InspectorPill>
                </div>
              )}
            </div>

            <div className="mt-4 flex items-start gap-2.5 rounded-lg border border-amber-200/80 bg-amber-50/60 px-3.5 py-3 text-sm font-medium text-slate-900">
              <Handshake className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
              <p>{job.narration}</p>
            </div>

            <p className="mt-3 text-sm text-slate-600">{job.description}</p>

            {isInspector && (job.anchor_user || (job.sponsors && job.sponsors.length > 0)) && (
              <div className="mt-4 rounded-lg border border-slate-700 bg-slate-900 p-3 font-mono text-xs text-slate-200">
                {job.anchor_user && (
                  <div>
                    <span className="text-emerald-300">top insider:</span> {job.anchor_user.name} (
                    {job.anchor_user.title}) · w={job.anchor_user.edge_strength.toFixed(2)} ·
                    influence={job.anchor_user.within_company_influence.toFixed(2)}
                  </div>
                )}
                {job.sponsors && job.sponsors.length > 0 && (
                  <div className="mt-1">
                    <span className="text-sky-300">vouching network:</span>{' '}
                    {job.sponsors
                      .map(
                        (s) =>
                          `${s.name} (w=${s.edge_strength.toFixed(2)}, pr=${s.within_company_influence.toFixed(2)})`
                      )
                      .join(', ')}
                  </div>
                )}
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  )
}
