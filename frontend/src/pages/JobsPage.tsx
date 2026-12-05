import { Briefcase, CheckCircle2, Send, Users } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { fetchJobs, type Job, type JobsResponse } from '../api/client'
import { CompanyLogo } from '../components/Avatar'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

export interface JobsPageProps {
  refreshKey?: number
  searchQuery?: string
  onMessageUser?: (
    userId: string,
    meta?: { name: string; title?: string; company?: string | null },
    draft?: string
  ) => void
  onOpenProfile?: (userId: string) => void
}

export function JobsPage({
  refreshKey = 0,
  searchQuery = '',
  onMessageUser,
  onOpenProfile,
}: JobsPageProps) {
  const { activeAccountId } = useAuth()
  const { isInspector } = useInspector()

  const [jobsData, setJobsData] = useState<JobsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const [appliedJobIds, setAppliedJobIds] = useState<Record<string, boolean>>({})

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

  // Clear applied state and selection when switching persona
  useEffect(() => {
    setSelectedJobId(null)
    setAppliedJobIds({})
  }, [activeAccountId])

  const filteredJobs = useMemo(() => {
    const list = jobsData?.jobs ?? []
    const q = searchQuery.trim().toLowerCase()
    if (!q) return list
    return list.filter(
      (job) =>
        job.title.toLowerCase().includes(q) ||
        job.company_name.toLowerCase().includes(q) ||
        job.department.toLowerCase().includes(q) ||
        job.team.toLowerCase().includes(q) ||
        job.hiring_manager_name.toLowerCase().includes(q) ||
        job.narration.toLowerCase().includes(q) ||
        job.description.toLowerCase().includes(q)
    )
  }, [jobsData, searchQuery])

  const selectedJob: Job | null = useMemo(() => {
    if (filteredJobs.length === 0) return null
    if (selectedJobId) {
      const found = filteredJobs.find((j) => j.id === selectedJobId)
      if (found) return found
    }
    return filteredJobs[0]
  }, [filteredJobs, selectedJobId])

  function handleEasyApply(jobId: string) {
    setAppliedJobIds((prev) => ({ ...prev, [jobId]: true }))
  }

  function handleAskForIntro(job: Job) {
    const contactId = job.anchor_user?.id ?? job.hiring_manager_id
    const contactName = job.anchor_user?.name ?? job.hiring_manager_name
    const contactTitle = job.anchor_user?.title ?? `Hiring Manager · ${job.department}`
    const firstName = contactName.split(/\s+/)[0] || contactName
    const draft = `Hi ${firstName}, I saw the ${job.title} role on ${job.team} at ${job.company_name} — would love a quick intro to the team if you have a minute.`
    onMessageUser?.(
      contactId,
      {
        name: contactName,
        title: contactTitle,
        company: job.company_name,
      },
      draft
    )
  }

  if (loading && !jobsData) {
    return (
      <div className="rounded-lg border border-[#e0dfdc] bg-white p-8 text-center text-sm text-[#666666]">
        Checking who you know inside hiring teams…
      </div>
    )
  }

  if (error && !jobsData) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error}
      </div>
    )
  }

  if (filteredJobs.length === 0) {
    return (
      <div className="rounded-lg border border-[#e0dfdc] bg-white p-8 text-center text-sm text-[#666666]">
        {searchQuery.trim()
          ? `No open roles match “${searchQuery.trim()}”.`
          : 'No open roles available right now.'}
      </div>
    )
  }

  return (
    <div className="grid grid-cols-1 overflow-hidden rounded-lg border border-[#e0dfdc] bg-white lg:grid-cols-[380px_minmax(0,1fr)]">
      {/* Left Pane: Scrollable Job List */}
      <aside className="flex flex-col border-b border-[#e0dfdc] lg:border-r lg:border-b-0">
        <div className="border-b border-[#e8e6e1] px-4 py-3.5">
          <h2 className="text-[15px] font-semibold tracking-tight text-[#191919]">
            Top job picks for you
          </h2>
          <p className="mt-0.5 text-xs text-[#666666]">
            Ordered strictly by who can walk your name into the room.
          </p>
        </div>

        <ul className="max-h-[340px] divide-y divide-[#e8e6e1] overflow-y-auto lg:max-h-[680px]">
          {filteredJobs.map((job) => {
            const isSelected = selectedJob?.id === job.id
            return (
              <li key={job.id}>
                <button
                  type="button"
                  onClick={() => setSelectedJobId(job.id)}
                  aria-current={isSelected ? 'true' : undefined}
                  className={`flex w-full cursor-pointer items-start gap-3 border-l-2 px-4 py-3.5 text-left transition-colors ${
                    isSelected
                      ? 'border-l-[#0a66c2] bg-[#edf3f8]'
                      : 'border-l-transparent bg-white hover:bg-[#f4f2ee]/65'
                  }`}
                >
                  <CompanyLogo company={job.company_name} size="md" className="mt-0.5" />

                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold leading-snug text-[#0a66c2]">
                      {job.title}
                    </p>
                    <p className="mt-0.5 truncate text-xs font-medium text-[#191919]">
                      {job.company_name}
                    </p>
                    <p className="truncate text-xs text-[#666666]">
                      {job.department} · {job.team}
                    </p>
                    <p className="mt-1.5 line-clamp-2 text-xs leading-snug text-[#666666]">
                      {job.narration}
                    </p>
                  </div>
                </button>
              </li>
            )
          })}
        </ul>
      </aside>

      {/* Right Pane: Selected Job Detail */}
      {selectedJob && (
        <section className="max-h-[680px] overflow-y-auto p-6">
          <div className="flex items-center gap-2.5">
            <CompanyLogo company={selectedJob.company_name} size="sm" />
            <span className="text-sm font-semibold text-[#191919]">
              {selectedJob.company_name}
            </span>
          </div>

          <h3 className="mt-2.5 text-2xl font-semibold tracking-tight text-[#191919]">
            {selectedJob.title}
          </h3>

          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-[#666666]">
            <span className="inline-flex items-center gap-1">
              <Briefcase className="h-3.5 w-3.5" aria-hidden="true" />
              {selectedJob.department} · {selectedJob.team}
            </span>
            <span aria-hidden="true">·</span>
            <span>
              Hiring Manager:{' '}
              {onOpenProfile ? (
                <button
                  type="button"
                  onClick={() => onOpenProfile(selectedJob.hiring_manager_id)}
                  className="cursor-pointer font-medium text-[#191919] hover:text-[#0a66c2] hover:underline"
                >
                  {selectedJob.hiring_manager_name}
                </button>
              ) : (
                <span className="font-medium text-[#191919]">
                  {selectedJob.hiring_manager_name}
                </span>
              )}
            </span>
          </div>

          {/* Primary LinkedIn CTAs */}
          <div className="mt-4 flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => handleEasyApply(selectedJob.id)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#0a66c2] px-5 py-2 text-sm font-semibold text-white transition-colors hover:bg-[#004182]"
            >
              <span>{appliedJobIds[selectedJob.id] ? 'Applied' : 'Easy Apply'}</span>
            </button>

            <button
              type="button"
              onClick={() => handleAskForIntro(selectedJob)}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#0a66c2] bg-white px-5 py-2 text-sm font-semibold text-[#0a66c2] transition-colors hover:border-[#004182] hover:bg-[#0a66c2]/10 hover:text-[#004182]"
            >
              <Send className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Ask for Intro</span>
            </button>
          </div>

          {/* Deadpan Easy Apply confirmation */}
          {appliedJobIds[selectedJob.id] && (
            <div
              role="status"
              className="mt-3.5 flex items-center gap-2 rounded-md border border-[#057642]/30 bg-[#057642]/5 px-3.5 py-2.5 text-sm font-medium text-[#057642]"
            >
              <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Application routed directly to your connection.</span>
            </div>
          )}

          {/* Your connections at [Company] callout */}
          <div className="mt-5 rounded-lg border border-[#e0dfdc] bg-[#f8f7f4] p-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#191919]">
              <Users className="h-4 w-4 text-[#0a66c2]" aria-hidden="true" />
              <span>Your connections at {selectedJob.company_name}</span>
            </div>
            <p className="mt-1.5 text-sm leading-relaxed text-[#191919]">
              {selectedJob.narration}
            </p>
          </div>

          {/* Inspector Mode telemetry strip */}
          {isInspector && selectedJob.nepo_fit !== undefined && (
            <div className="mt-4 rounded-lg border border-slate-700 bg-slate-900 p-3.5 font-mono text-xs text-slate-200">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                <span className="text-emerald-300">
                  nepo_fit = {selectedJob.nepo_fit.toFixed(2)}
                </span>
                <span className="text-slate-300">
                  anchor {(selectedJob.anchor_term ?? 0).toFixed(2)} + sponsors{' '}
                  {(selectedJob.sponsor_term ?? 0).toFixed(2)}
                </span>
                <span className="text-sky-300">
                  org_distance:{' '}
                  {selectedJob.org_distance !== null &&
                  selectedJob.org_distance !== undefined
                    ? selectedJob.org_distance
                    : 'none'}
                </span>
              </div>

              {selectedJob.anchor_user && (
                <div className="mt-2 border-t border-slate-800 pt-2">
                  <span className="text-emerald-300">top insider:</span>{' '}
                  {onOpenProfile ? (
                    <button
                      type="button"
                      onClick={() => onOpenProfile(selectedJob.anchor_user!.id)}
                      className="cursor-pointer underline decoration-slate-500 hover:text-white"
                    >
                      {selectedJob.anchor_user.name}
                    </button>
                  ) : (
                    <span>{selectedJob.anchor_user.name}</span>
                  )}{' '}
                  ({selectedJob.anchor_user.title}) · w=
                  {selectedJob.anchor_user.edge_strength.toFixed(2)} · influence=
                  {selectedJob.anchor_user.within_company_influence.toFixed(2)}
                </div>
              )}

              {selectedJob.sponsors && selectedJob.sponsors.length > 0 && (
                <div className="mt-1.5">
                  <span className="text-sky-300">vouching network:</span>{' '}
                  {selectedJob.sponsors.map((sponsor, idx) => (
                    <span key={sponsor.id}>
                      {idx > 0 ? ', ' : ''}
                      {onOpenProfile ? (
                        <button
                          type="button"
                          onClick={() => onOpenProfile(sponsor.id)}
                          className="cursor-pointer underline decoration-slate-500 hover:text-white"
                        >
                          {sponsor.name}
                        </button>
                      ) : (
                        <span>{sponsor.name}</span>
                      )}{' '}
                      (w={sponsor.edge_strength.toFixed(2)}, pr=
                      {sponsor.within_company_influence.toFixed(2)})
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Role description */}
          <div className="mt-6 border-t border-[#e8e6e1] pt-5">
            <h4 className="text-base font-semibold text-[#191919]">About the job</h4>
            <p className="mt-2 text-sm leading-relaxed text-[#191919]/90">
              {selectedJob.description}
            </p>
          </div>
        </section>
      )}
    </div>
  )
}
