import {
  ChevronDown,
  ChevronUp,
  Globe,
  MessageSquare,
  Repeat2,
  Send,
  ThumbsUp,
} from 'lucide-react'
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  createFeedPost,
  fetchFeed,
  type FeedPost,
  type FeedResponse,
} from '../api/client'
import { Avatar } from '../components/Avatar'
import { CertifiedNepoBadge } from '../components/CertifiedNepoBadge'
import { RotSidebar } from '../components/RotSidebar'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'
import { getUserBannerGradient } from '../utils/avatars'

export interface MessageUserMeta {
  name: string
  title?: string
  company?: string | null
}

export interface FeedPageProps {
  refreshKey?: number
  searchQuery?: string
  onOpenProfile?: (userId: string) => void
  onMessageUser?: (
    userId: string,
    meta?: MessageUserMeta,
    draft?: string
  ) => void
}

interface LocalComment {
  id: string
  authorId: string
  authorName: string
  content: string
  createdAt: string
}

function formatPostDate(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

function FeedPostCard({
  post,
  activeUserId,
  activeUserName,
  onOpenProfile,
  onMessageUser,
}: {
  post: FeedPost
  activeUserId: string
  activeUserName: string
  onOpenProfile?: (userId: string) => void
  onMessageUser?: (
    userId: string,
    meta?: MessageUserMeta,
    draft?: string
  ) => void
}) {
  const { isInspector } = useInspector()
  const [expandedFactors, setExpandedFactors] = useState(false)
  const [liked, setLiked] = useState(false)
  const [likeCount, setLikeCount] = useState(0)
  const [commentOpen, setCommentOpen] = useState(false)
  const [commentDraft, setCommentDraft] = useState('')
  const [comments, setComments] = useState<LocalComment[]>([])
  const [repostToast, setRepostToast] = useState(false)

  function handleToggleLike() {
    setLiked((prev) => {
      const next = !prev
      setLikeCount((c) => (next ? c + 1 : Math.max(0, c - 1)))
      return next
    })
  }

  function handleAddComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = commentDraft.trim()
    if (!trimmed) return
    setComments((prev) => [
      ...prev,
      {
        id: `cmt_${Date.now()}_${prev.length}`,
        authorId: activeUserId,
        authorName: activeUserName,
        content: trimmed,
        createdAt: 'Just now',
      },
    ])
    setCommentDraft('')
  }

  function handleRepost() {
    setRepostToast(true)
    window.setTimeout(() => {
      setRepostToast(false)
    }, 2600)
  }

  function handleSend() {
    onMessageUser?.(
      post.author_id,
      {
        name: post.author_name,
        title: post.author_title,
        company: post.author_company,
      },
      `Saw your update on NepoLink — would love to catch up soon.`
    )
  }

  return (
    <article className="overflow-hidden rounded-lg border border-[#e0dfdc] bg-white">
      {/* Author header */}
      <div className="flex items-start gap-3 px-4 pt-3.5 pb-2">
        <button
          type="button"
          onClick={() => onOpenProfile?.(post.author_id)}
          className="shrink-0 cursor-pointer rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0a66c2]"
          aria-label={`View ${post.author_name}'s profile`}
        >
          <Avatar userId={post.author_id} name={post.author_name} size="md" />
        </button>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
            {onOpenProfile ? (
              <button
                type="button"
                onClick={() => onOpenProfile(post.author_id)}
                className="cursor-pointer text-left text-sm font-semibold leading-snug text-[#191919] hover:text-[#0a66c2] hover:underline"
              >
                {post.author_name}
              </button>
            ) : (
              <h3 className="text-sm font-semibold leading-snug text-[#191919]">
                {post.author_name}
              </h3>
            )}
            {post.author_certified_nepo && <CertifiedNepoBadge compact />}
          </div>

          <p className="truncate text-xs leading-snug text-[#666666]">
            {post.author_title}
            {post.author_company ? ` · ${post.author_company}` : ''} · {post.relationship_tag}
          </p>

          <p className="mt-0.5 flex items-center gap-1 text-[11px] text-[#666666]">
            <span>{formatPostDate(post.timestamp)}</span>
            <span aria-hidden="true">·</span>
            <Globe className="h-3 w-3 shrink-0" aria-hidden="true" />
          </p>
        </div>
      </div>

      {/* Post content */}
      <div className="px-4 py-2 text-sm leading-[1.48] whitespace-pre-line text-[#191919]">
        {post.content}
      </div>

      {/* Local engagement summary (only shown after user interacts) */}
      {(likeCount > 0 || comments.length > 0 || repostToast) && (
        <div className="flex items-center justify-between px-4 pt-1 pb-1.5 text-xs text-[#666666]">
          <div className="flex items-center gap-3">
            {likeCount > 0 && (
              <span className="inline-flex items-center gap-1">
                <ThumbsUp
                  className="h-3.5 w-3.5 fill-[#0a66c2] text-[#0a66c2]"
                  aria-hidden="true"
                />
                <span>{likeCount}</span>
              </span>
            )}
            {repostToast && (
              <span className="font-medium text-[#057642]">
                Reposted to your inner circle
              </span>
            )}
          </div>
          {comments.length > 0 && (
            <button
              type="button"
              onClick={() => setCommentOpen(true)}
              className="cursor-pointer hover:text-[#0a66c2] hover:underline"
            >
              {comments.length} {comments.length === 1 ? 'comment' : 'comments'}
            </button>
          )}
        </div>
      )}

      {/* LinkedIn interactive action bar */}
      <div className="mx-3 mt-1 grid grid-cols-4 gap-1 border-t border-[#e8e6e1] py-1">
        <button
          type="button"
          onClick={handleToggleLike}
          aria-pressed={liked}
          className={`flex cursor-pointer items-center justify-center gap-1.5 rounded px-2 py-2 text-xs font-semibold transition-colors hover:bg-[#f4f2ee] ${
            liked ? 'text-[#0a66c2]' : 'text-[#666666] hover:text-[#191919]'
          }`}
        >
          <ThumbsUp
            className={`h-4 w-4 ${liked ? 'fill-[#0a66c2]/15 text-[#0a66c2]' : ''}`}
            aria-hidden="true"
          />
          <span>{liked ? 'Liked' : 'Like'}</span>
        </button>

        <button
          type="button"
          onClick={() => setCommentOpen((prev) => !prev)}
          aria-expanded={commentOpen}
          className="flex cursor-pointer items-center justify-center gap-1.5 rounded px-2 py-2 text-xs font-semibold text-[#666666] transition-colors hover:bg-[#f4f2ee] hover:text-[#191919]"
        >
          <MessageSquare className="h-4 w-4" aria-hidden="true" />
          <span>Comment</span>
        </button>

        <button
          type="button"
          onClick={handleRepost}
          className="flex cursor-pointer items-center justify-center gap-1.5 rounded px-2 py-2 text-xs font-semibold text-[#666666] transition-colors hover:bg-[#f4f2ee] hover:text-[#191919]"
        >
          <Repeat2 className="h-4 w-4" aria-hidden="true" />
          <span>Repost</span>
        </button>

        <button
          type="button"
          onClick={handleSend}
          className="flex cursor-pointer items-center justify-center gap-1.5 rounded px-2 py-2 text-xs font-semibold text-[#666666] transition-colors hover:bg-[#f4f2ee] hover:text-[#191919]"
        >
          <Send className="h-4 w-4" aria-hidden="true" />
          <span>Send</span>
        </button>
      </div>

      {/* Inline comment drawer */}
      {commentOpen && (
        <div className="border-t border-[#e8e6e1] bg-[#faf9f7] px-4 py-3">
          <form onSubmit={handleAddComment} className="flex items-center gap-2">
            <Avatar userId={activeUserId} name={activeUserName} size="xs" />
            <input
              type="text"
              value={commentDraft}
              onChange={(e) => setCommentDraft(e.target.value)}
              placeholder="Add a comment..."
              aria-label={`Add a comment on ${post.author_name}'s post`}
              className="h-9 flex-1 rounded-full border border-[#c8c6c2] bg-white px-3.5 text-xs text-[#191919] placeholder:text-[#666666] focus:border-[#0a66c2] focus:outline-none"
            />
            <button
              type="submit"
              disabled={!commentDraft.trim()}
              className="cursor-pointer rounded-full bg-[#0a66c2] px-3.5 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#004182] disabled:cursor-not-allowed disabled:opacity-45"
            >
              Comment
            </button>
          </form>

          {comments.length > 0 && (
            <ul className="mt-3 space-y-2.5">
              {comments.map((comment) => (
                <li key={comment.id} className="flex items-start gap-2">
                  <Avatar userId={comment.authorId} name={comment.authorName} size="xs" />
                  <div className="min-w-0 flex-1 rounded-lg bg-[#f4f2ee] px-3 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-[#191919]">
                        {comment.authorName}
                      </span>
                      <span className="text-[10px] text-[#666666]">{comment.createdAt}</span>
                    </div>
                    <p className="mt-0.5 text-xs leading-snug text-[#191919]">
                      {comment.content}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Inspector Mode telemetry footer */}
      {isInspector && post.edge_strength !== undefined && (
        <div className="border-t border-slate-800 bg-slate-900 px-4 py-2 font-mono text-[11px] text-slate-200">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-3">
              {post.rank_position !== undefined && (
                <span className="text-sky-300">#{post.rank_position}</span>
              )}
              <span className="text-emerald-300">
                {post.relationship_tag === 'outside your network'
                  ? `strength = ${post.edge_strength.toFixed(2)}`
                  : `w(i,j) = ${post.edge_strength.toFixed(2)}`}
              </span>
            </div>

            {post.weight_breakdown && (
              <button
                type="button"
                onClick={() => setExpandedFactors((prev) => !prev)}
                className="inline-flex cursor-pointer items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 transition-colors hover:border-slate-500 hover:text-white"
              >
                <span>6 factors</span>
                {expandedFactors ? (
                  <ChevronUp className="h-3 w-3" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3 w-3" aria-hidden="true" />
                )}
              </button>
            )}
          </div>

          {expandedFactors && post.weight_breakdown && (
            <div className="mt-2.5 border-t border-slate-800 pt-2.5 text-xs">
              <div className="text-[10px] uppercase tracking-wider text-emerald-300">
                recency × sentiment × formality × reciprocity × age × fam
              </div>
              <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 sm:grid-cols-3">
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
              <div className="mt-2 border-t border-slate-800 pt-1.5 text-[11px] text-slate-400">
                silent_days: {post.weight_breakdown.silent_days.toFixed(1)} · is_rotting:{' '}
                {String(post.weight_breakdown.is_rotting)}
              </div>
            </div>
          )}
        </div>
      )}
    </article>
  )
}

export function FeedPage({
  refreshKey = 0,
  searchQuery = '',
  onOpenProfile,
  onMessageUser,
}: FeedPageProps) {
  const { activeAccount, activeAccountId } = useAuth()
  const { isInspector } = useInspector()

  const [feed, setFeed] = useState<FeedResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // "Start a post" composer state
  const [composerOpen, setComposerOpen] = useState(false)
  const [postContent, setPostContent] = useState('')
  const [posting, setPosting] = useState(false)
  const [postError, setPostError] = useState<string | null>(null)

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

  // Collapse composer when switching persona
  useEffect(() => {
    setComposerOpen(false)
    setPostContent('')
    setPostError(null)
  }, [activeAccountId])

  async function handlePublishPost(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = postContent.trim()
    if (!trimmed || posting) return

    setPosting(true)
    setPostError(null)
    try {
      const created = await createFeedPost(
        { author_id: activeAccountId, content: trimmed },
        isInspector
      )
      setFeed((prev) =>
        prev
          ? { ...prev, posts: [created, ...prev.posts] }
          : { user_id: activeAccountId, posts: [created], rot_nudges: [] }
      )
      setPostContent('')
      setComposerOpen(false)
    } catch (err) {
      setPostError(err instanceof Error ? err.message : 'Unable to publish post')
    } finally {
      setPosting(false)
    }
  }

  const filteredPosts = useMemo(() => {
    const posts = feed?.posts ?? []
    const q = searchQuery.trim().toLowerCase()
    if (!q) return posts
    return posts.filter(
      (post) =>
        post.author_name.toLowerCase().includes(q) ||
        post.author_title.toLowerCase().includes(q) ||
        (post.author_company ?? '').toLowerCase().includes(q) ||
        post.relationship_tag.toLowerCase().includes(q) ||
        post.content.toLowerCase().includes(q)
    )
  }, [feed, searchQuery])

  const activeName = activeAccount?.name ?? 'Chloe Vance'
  const activeHeadline = activeAccount
    ? `${activeAccount.title || activeAccount.role}${
        activeAccount.company ? ` · ${activeAccount.company}` : ''
      }`
    : 'NepoLink Member'

  const rotNudges = feed?.rot_nudges ?? []

  return (
    <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[225px_minmax(0,1fr)_300px]">
      {/* Left Rail: LinkedIn Mini Profile Card */}
      <aside className="overflow-hidden rounded-lg border border-[#e0dfdc] bg-white">
        <div
          className="h-14 w-full"
          style={{ background: getUserBannerGradient(activeAccountId, activeName) }}
          aria-hidden="true"
        />

        <div className="px-4 pb-4 text-center">
          <div className="-mt-8 flex justify-center">
            <button
              type="button"
              onClick={() => onOpenProfile?.(activeAccountId)}
              className="cursor-pointer rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0a66c2]"
              aria-label={`Open ${activeName}'s profile`}
            >
              <Avatar userId={activeAccountId} name={activeName} size="lg" ring />
            </button>
          </div>

          <div className="mt-2.5">
            <button
              type="button"
              onClick={() => onOpenProfile?.(activeAccountId)}
              className="cursor-pointer text-base font-semibold leading-snug text-[#191919] hover:text-[#0a66c2] hover:underline"
            >
              {activeName}
            </button>

            {activeAccount?.certified_nepo && (
              <div className="mt-1 flex justify-center">
                <CertifiedNepoBadge compact />
              </div>
            )}

            <p className="mt-1 text-xs leading-snug text-[#666666]">{activeHeadline}</p>
          </div>
        </div>

        <div className="divide-y divide-[#e8e6e1] border-t border-[#e8e6e1] text-left">
          <button
            type="button"
            onClick={() => onOpenProfile?.(activeAccountId)}
            className="flex w-full cursor-pointer flex-col px-4 py-2.5 transition-colors hover:bg-[#f4f2ee]"
          >
            <span className="text-xs font-semibold text-[#191919]">Connections</span>
            <span className="text-[11px] text-[#666666]">Grow your warm introductions</span>
          </button>

          <button
            type="button"
            onClick={() => onOpenProfile?.(activeAccountId)}
            className="flex w-full cursor-pointer flex-col px-4 py-2.5 transition-colors hover:bg-[#f4f2ee]"
          >
            <span className="text-xs font-semibold text-[#191919]">Inner Circle</span>
            <span className="text-[11px] text-[#666666]">People who actually pick up</span>
          </button>
        </div>
      </aside>

      {/* Center Column: Composer + Feed Posts */}
      <section className="min-w-0 space-y-3">
        {/* LinkedIn "Start a post" Composer */}
        <div className="rounded-lg border border-[#e0dfdc] bg-white p-3.5">
          {!composerOpen ? (
            <div className="flex items-center gap-2.5">
              <Avatar userId={activeAccountId} name={activeName} size="md" />
              <button
                type="button"
                onClick={() => setComposerOpen(true)}
                className="flex-1 cursor-pointer rounded-full border border-[#b2b2b2] bg-white px-4 py-2.5 text-left text-sm font-medium text-[#666666] transition-colors hover:bg-[#f4f2ee]"
              >
                Start a post, brag about your uncle...
              </button>
            </div>
          ) : (
            <form onSubmit={(e) => void handlePublishPost(e)} className="space-y-3">
              <div className="flex items-center gap-2.5">
                <Avatar userId={activeAccountId} name={activeName} size="md" />
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-[#191919]">{activeName}</p>
                  <p className="truncate text-xs text-[#666666]">Posting to your network</p>
                </div>
              </div>

              <textarea
                rows={3}
                value={postContent}
                onChange={(e) => setPostContent(e.target.value)}
                placeholder="Share a warm intro, thank your uncle, or announce a nepotism win..."
                aria-label="Post content"
                autoFocus
                className="w-full resize-none rounded-lg border border-[#e0dfdc] bg-[#f8f7f4] p-3 text-sm text-[#191919] placeholder:text-[#666666] focus:border-[#0a66c2] focus:bg-white focus:outline-none"
              />

              {postError && (
                <p className="text-xs text-rose-700" role="alert">
                  {postError}
                </p>
              )}

              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setComposerOpen(false)
                    setPostError(null)
                  }}
                  className="cursor-pointer rounded-full px-3.5 py-1.5 text-xs font-semibold text-[#666666] transition-colors hover:bg-[#f4f2ee] hover:text-[#191919]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={posting || !postContent.trim()}
                  className="cursor-pointer rounded-full bg-[#0a66c2] px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#004182] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {posting ? 'Posting...' : 'Post'}
                </button>
              </div>
            </form>
          )}
        </div>

        {/* Active search filter notice */}
        {searchQuery.trim() !== '' && (
          <div className="px-1 text-xs text-[#666666]">
            Filtering feed for &ldquo;{searchQuery.trim()}&rdquo;
          </div>
        )}

        {/* Loading / Error / Posts */}
        {loading && !feed ? (
          <div className="rounded-lg border border-[#e0dfdc] bg-white p-8 text-center text-sm text-[#666666]">
            Curating posts from the people who actually return your calls…
          </div>
        ) : error && !feed ? (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
            {error}
          </div>
        ) : filteredPosts.length > 0 ? (
          filteredPosts.map((post) => (
            <FeedPostCard
              key={post.id}
              post={post}
              activeUserId={activeAccountId}
              activeUserName={activeName}
              onOpenProfile={onOpenProfile}
              onMessageUser={onMessageUser}
            />
          ))
        ) : (
          <div className="rounded-lg border border-[#e0dfdc] bg-white p-8 text-center text-sm text-[#666666]">
            {searchQuery.trim()
              ? 'No network posts match your search.'
              : 'No updates in your network yet.'}
          </div>
        )}
      </section>

      {/* Right Rail: Fading Ties + LinkedIn-style muted footer */}
      <div className="space-y-4">
        <RotSidebar
          nudges={rotNudges}
          onOpenProfile={onOpenProfile}
          onMessageUser={(uid) => {
            const matched = rotNudges.find((n) => n.user_id === uid)
            onMessageUser?.(
              uid,
              matched
                ? { name: matched.name, title: matched.title, company: matched.company }
                : undefined
            )
          }}
        />

        <div className="px-4 text-center text-[11px] leading-relaxed text-[#666666]">
          <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1">
            <span>About</span>
            <span>Warm Intros</span>
            <span>Accessibility</span>
            <span>Bloodline Verification</span>
          </div>
          <p className="mt-2 font-medium text-[#666666]">
            No scores. Just who picks up.
          </p>
          <p className="mt-1 text-[11px] text-[#767676]">
            <span className="mr-1 inline-flex h-4 w-4 items-center justify-center rounded-[2px] bg-[#0a66c2] text-[9px] font-bold text-white">
              NL
            </span>
            NepoLink Corporation © 2026
          </p>
        </div>
      </div>
    </div>
  )
}
