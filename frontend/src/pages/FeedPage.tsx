import { ChevronDown, ChevronUp } from 'lucide-react'
import { useEffect, useState } from 'react'
import { fetchFeed, type FeedPost, type FeedResponse } from '../api/client'
import { CertifiedNepoBadge } from '../components/CertifiedNepoBadge'
import { InspectorPill } from '../components/InspectorPill'
import { RotSidebar } from '../components/RotSidebar'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

interface FeedPageProps {
  refreshKey?: number
  onOpenProfile?: (userId: string) => void
}

function formatPostDate(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

function FeedPostCard({
  post,
  onOpenProfile,
}: {
  post: FeedPost
  onOpenProfile?: (userId: string) => void
}) {
  const { isInspector } = useInspector()
  const [expanded, setExpanded] = useState(false)

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-shadow hover:shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            {onOpenProfile ? (
              <button
                type="button"
                onClick={() => onOpenProfile(post.author_id)}
                className="text-left text-base font-semibold text-slate-900 hover:underline"
              >
                {post.author_name}
              </button>
            ) : (
              <h3 className="text-base font-semibold text-slate-900">{post.author_name}</h3>
            )}
            {post.author_certified_nepo && <CertifiedNepoBadge compact />}
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
              {post.relationship_tag}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {post.author_title}
            {post.author_company ? ` · ${post.author_company}` : ''} ·{' '}
            {formatPostDate(post.timestamp)}
          </p>
        </div>

        {isInspector && post.edge_strength !== undefined && (
          <div className="flex flex-wrap items-center gap-1.5">
            {post.rank_position !== undefined && (
              <InspectorPill tone="sky">#{post.rank_position}</InspectorPill>
            )}
            <InspectorPill>
              {post.relationship_tag === 'outside your network'
                ? `strength = ${post.edge_strength.toFixed(2)}`
                : `w(i,j) = ${post.edge_strength.toFixed(2)}`}
            </InspectorPill>
            {post.weight_breakdown && (
              <button
                type="button"
                onClick={() => setExpanded((prev) => !prev)}
                className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300 hover:text-white"
              >
                <span>6 factors</span>
                {expanded ? (
                  <ChevronUp className="h-3 w-3" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3 w-3" aria-hidden="true" />
                )}
              </button>
            )}
          </div>
        )}
      </div>

      <p className="mt-3 text-sm leading-relaxed text-slate-800">{post.content}</p>

      {isInspector && expanded && post.weight_breakdown && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-900 p-3.5 font-mono text-xs text-slate-200">
          <div className="text-[11px] uppercase tracking-wider text-emerald-300">
            recency × sentiment × formality × reciprocity × age × fam
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
            <div>
              <span className="text-slate-400">recency:</span>{' '}
              {post.weight_breakdown.recency_weighted_frequency.toFixed(3)}
            </div>
            <div>
              <span className="text-slate-400">sentiment (norm):</span>{' '}
              {post.weight_breakdown.sentiment_polarity.toFixed(3)}{' '}
              <span className="text-slate-500">
                (raw {post.weight_breakdown.raw_sentiment.toFixed(2)})
              </span>
            </div>
            <div>
              <span className="text-slate-400">formality (norm):</span>{' '}
              {post.weight_breakdown.formality_penalty.toFixed(3)}{' '}
              <span className="text-slate-500">
                (raw {post.weight_breakdown.raw_formality_a_to_b.toFixed(2)}/
                {post.weight_breakdown.raw_formality_b_to_a.toFixed(2)})
              </span>
            </div>
            <div>
              <span className="text-slate-400">reciprocity (norm):</span>{' '}
              {post.weight_breakdown.reciprocity_ratio.toFixed(3)}{' '}
              <span className="text-slate-500">
                (raw {post.weight_breakdown.raw_reciprocity.toFixed(2)})
              </span>
            </div>
            <div>
              <span className="text-slate-400">age_curve:</span>{' '}
              {post.weight_breakdown.relationship_age_curve.toFixed(3)}
            </div>
            <div>
              <span className="text-slate-400">fam_factor:</span>{' '}
              {post.weight_breakdown.fam_factor.toFixed(3)}
            </div>
          </div>
          <div className="mt-2 border-t border-slate-800 pt-2 text-[11px] text-slate-400">
            silent_days: {post.weight_breakdown.silent_days.toFixed(1)} · is_rotting:{' '}
            {String(post.weight_breakdown.is_rotting)}
          </div>
        </div>
      )}
    </article>
  )
}

export function FeedPage({ refreshKey = 0, onOpenProfile }: FeedPageProps) {
  const { activeAccountId } = useAuth()
  const { isInspector } = useInspector()
  const [feed, setFeed] = useState<FeedResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    fetchFeed(activeAccountId, isInspector)
      .then((data) => {
        if (!cancelled) {
          setFeed(data)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Unable to load feed')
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

  if (loading && !feed) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Curating posts from the people who actually return your calls…
      </div>
    )
  }

  if (error && !feed) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error}
      </div>
    )
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <section className="space-y-4 lg:col-span-8">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Your Network Feed</h2>
            <p className="text-xs text-slate-500">
              Updates from the people closest to you appear first.
            </p>
          </div>
        </div>

        {feed && feed.posts.length > 0 ? (
          feed.posts.map((post) => (
            <FeedPostCard key={post.id} post={post} onOpenProfile={onOpenProfile} />
          ))
        ) : (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            No updates in your network yet.
          </div>
        )}
      </section>

      <div className="lg:col-span-4">
        <RotSidebar nudges={feed?.rot_nudges ?? []} onOpenProfile={onOpenProfile} />
      </div>
    </div>
  )
}
