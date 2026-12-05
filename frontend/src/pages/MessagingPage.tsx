import { Search, Send } from 'lucide-react'
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from 'react'
import {
  fetchMessageThreads,
  fetchThreadDetail,
  sendMessage,
  type ChatMessage,
  type MessageThreadDetailResponse,
  type MessageThreadSummary,
} from '../api/client'
import { Avatar } from '../components/Avatar'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

export interface MessagingPageProps {
  refreshKey?: number
  initialPartnerId?: string | null
  onOpenProfile?: (userId: string) => void
  onMessageSent?: () => void
}

interface ActiveConversation {
  edgeId: string | null
  partnerId: string
  partnerName: string
  partnerTitle: string
  partnerCompany: string | null
  relationshipLabel: string
}

function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

function formatMessageTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function fallbackNameFromId(userId: string): string {
  return userId
    .replace(/^usr_/, '')
    .split('_')
    .filter(Boolean)
    .map((part) => part[0].toUpperCase() + part.slice(1))
    .join(' ')
}

export function MessagingPage({
  refreshKey = 0,
  initialPartnerId = null,
  onOpenProfile,
  onMessageSent,
}: MessagingPageProps) {
  const { accounts, activeAccount, activeAccountId } = useAuth()
  const { isInspector } = useInspector()

  const [threads, setThreads] = useState<MessageThreadSummary[]>([])
  const [threadsLoading, setThreadsLoading] = useState(true)
  const [threadsError, setThreadsError] = useState<string | null>(null)
  const [searchFilter, setSearchFilter] = useState('')

  const [activeConv, setActiveConv] = useState<ActiveConversation | null>(null)
  const [threadDetail, setThreadDetail] = useState<MessageThreadDetailResponse | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)

  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState<string | null>(null)
  const [lastDelta, setLastDelta] = useState<{
    before: number
    after: number
    healedRot: boolean
  } | null>(null)

  const messagesEndRef = useRef<HTMLDivElement | null>(null)

  const loadThreads = useCallback(async () => {
    if (!activeAccountId) return
    setThreadsLoading(true)
    setThreadsError(null)
    try {
      const res = await fetchMessageThreads(activeAccountId, isInspector)
      setThreads(res.threads)
    } catch (err) {
      setThreadsError(err instanceof Error ? err.message : 'Unable to load conversations')
    } finally {
      setThreadsLoading(false)
    }
  }, [activeAccountId, isInspector])

  useEffect(() => {
    void loadThreads()
  }, [loadThreads, refreshKey])

  // Reset active conversation when switching persona
  useEffect(() => {
    setActiveConv(null)
    setThreadDetail(null)
    setDraft('')
    setSendError(null)
    setLastDelta(null)
  }, [activeAccountId])

  // Select initialPartnerId if provided, or auto-select the first thread once loaded
  useEffect(() => {
    if (initialPartnerId && initialPartnerId !== activeAccountId) {
      const match = threads.find((t) => t.partner_id === initialPartnerId)
      if (match) {
        setActiveConv({
          edgeId: match.edge_id,
          partnerId: match.partner_id,
          partnerName: match.partner_name,
          partnerTitle: match.partner_title,
          partnerCompany: match.partner_company,
          relationshipLabel: match.relationship_label,
        })
      } else {
        const account = accounts.find((a) => a.id === initialPartnerId)
        setActiveConv((prev) => {
          if (prev && prev.partnerId === initialPartnerId && prev.edgeId) {
            return prev
          }
          return {
            edgeId: null,
            partnerId: initialPartnerId,
            partnerName: account?.name ?? fallbackNameFromId(initialPartnerId),
            partnerTitle: account?.title ?? account?.role ?? '',
            partnerCompany: account?.company ?? null,
            relationshipLabel: 'new connection',
          }
        })
      }
      return
    }

    if (!activeConv && threads.length > 0) {
      const first = threads[0]
      setActiveConv({
        edgeId: first.edge_id,
        partnerId: first.partner_id,
        partnerName: first.partner_name,
        partnerTitle: first.partner_title,
        partnerCompany: first.partner_company,
        relationshipLabel: first.relationship_label,
      })
    }
  }, [initialPartnerId, threads, accounts, activeAccountId, activeConv])

  const activeEdgeId = activeConv?.edgeId ?? null

  // Load full chronological thread detail whenever activeEdgeId changes
  useEffect(() => {
    if (!activeEdgeId) {
      setThreadDetail(null)
      setDetailLoading(false)
      setDetailError(null)
      return
    }

    let cancelled = false
    setDetailLoading(true)
    setDetailError(null)
    fetchThreadDetail(activeEdgeId, activeAccountId, isInspector)
      .then((detail) => {
        if (!cancelled) {
          setThreadDetail(detail)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDetailError(err instanceof Error ? err.message : 'Unable to load conversation')
        }
      })
      .finally(() => {
        if (!cancelled) {
          setDetailLoading(false)
        }
      })

    const intervalId = window.setInterval(() => {
      fetchThreadDetail(activeEdgeId, activeAccountId, isInspector)
        .then((detail) => {
          if (!cancelled) setThreadDetail(detail)
        })
        .catch(() => {
          // Ignore transient poll errors
        })
    }, 3000)

    return () => {
      cancelled = true
      window.clearInterval(intervalId)
    }
  }, [activeEdgeId, activeAccountId, isInspector, refreshKey])

  const messageCount = threadDetail?.messages.length ?? 0
  useEffect(() => {
    const el = messagesEndRef.current
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messageCount, activeConv?.partnerId])

  const filteredThreads = useMemo(() => {
    const q = searchFilter.trim().toLowerCase()
    if (!q) return threads
    return threads.filter(
      (t) =>
        t.partner_name.toLowerCase().includes(q) ||
        (t.partner_company ?? '').toLowerCase().includes(q) ||
        t.relationship_label.toLowerCase().includes(q) ||
        t.last_message_preview.toLowerCase().includes(q)
    )
  }, [threads, searchFilter])

  function handleSelectThread(thread: MessageThreadSummary) {
    setActiveConv({
      edgeId: thread.edge_id,
      partnerId: thread.partner_id,
      partnerName: thread.partner_name,
      partnerTitle: thread.partner_title,
      partnerCompany: thread.partner_company,
      relationshipLabel: thread.relationship_label,
    })
    setSendError(null)
    setLastDelta(null)
  }

  async function submitMessage() {
    if (!activeConv || sending) return
    const trimmed = draft.trim()
    if (!trimmed) return

    const wasRotting = Boolean(threadDetail?.is_rotting)
    setSending(true)
    setSendError(null)
    try {
      const res = await sendMessage(
        {
          sender_id: activeAccountId,
          recipient_id: activeConv.partnerId,
          content: trimmed,
        },
        isInspector
      )
      setDraft('')

      const healedRot = wasRotting && !res.is_rotting
      if (
        res.edge_strength_before !== undefined &&
        res.edge_strength_after !== undefined
      ) {
        setLastDelta({
          before: res.edge_strength_before,
          after: res.edge_strength_after,
          healedRot,
        })
      } else if (healedRot) {
        setLastDelta({ before: 0, after: 0, healedRot: true })
      }

      if (activeConv.edgeId !== res.edge_id) {
        setActiveConv((prev) => (prev ? { ...prev, edgeId: res.edge_id } : prev))
      }

      setThreadDetail((prev) => {
        if (!prev) {
          return {
            edge_id: res.edge_id,
            user_id: activeAccountId,
            partner_id: activeConv.partnerId,
            partner_name: activeConv.partnerName,
            partner_title: activeConv.partnerTitle,
            partner_company: activeConv.partnerCompany,
            relationship_label: activeConv.relationshipLabel,
            is_rotting: res.is_rotting,
            is_verified_family: false,
            messages: [res.message],
            ...(res.edge_strength_after !== undefined
              ? { edge_strength: res.edge_strength_after }
              : {}),
          }
        }
        const exists = prev.messages.some((m) => m.id === res.message.id)
        const nextMessages: ChatMessage[] = exists
          ? prev.messages
          : [...prev.messages, res.message]
        return {
          ...prev,
          edge_id: res.edge_id,
          is_rotting: res.is_rotting,
          messages: nextMessages,
          ...(res.edge_strength_after !== undefined
            ? { edge_strength: res.edge_strength_after }
            : {}),
        }
      })

      void loadThreads()
      fetchThreadDetail(res.edge_id, activeAccountId, isInspector)
        .then((fresh) => setThreadDetail(fresh))
        .catch(() => {
          // Keep optimistic thread state
        })

      onMessageSent?.()
    } catch (err) {
      setSendError(err instanceof Error ? err.message : 'Failed to send message')
    } finally {
      setSending(false)
    }
  }

  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submitMessage()
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void submitMessage()
    }
  }

  const partnerName = threadDetail?.partner_name ?? activeConv?.partnerName ?? ''
  const partnerTitle = threadDetail?.partner_title ?? activeConv?.partnerTitle ?? ''
  const partnerCompany = threadDetail?.partner_company ?? activeConv?.partnerCompany ?? null
  const relLabel = threadDetail?.relationship_label ?? activeConv?.relationshipLabel ?? ''
  const isRotting = threadDetail?.is_rotting ?? false
  const messages = threadDetail?.messages ?? []
  const breakdown = threadDetail?.weight_breakdown ?? null

  return (
    <div className="grid min-h-[600px] grid-cols-1 overflow-hidden rounded-lg border border-[#e0dfdc] bg-white lg:grid-cols-[320px_minmax(0,1fr)]">
      {/* Left Pane: Searchable Conversation List */}
      <aside className="flex flex-col border-b border-[#e0dfdc] lg:border-r lg:border-b-0">
        <div className="flex items-center justify-between border-b border-[#e8e6e1] px-4 py-3">
          <h2 className="text-[15px] font-semibold tracking-tight text-[#191919]">
            Messaging
          </h2>
          <span className="text-xs text-[#666666]">
            {activeAccount?.name ?? 'Inbox'}
          </span>
        </div>

        <div className="border-b border-[#e8e6e1] px-3 py-2.5">
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-[#666666]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchFilter}
              onChange={(e) => setSearchFilter(e.target.value)}
              placeholder="Search messages"
              aria-label="Search messages"
              className="h-8 w-full rounded bg-[#edf3f8] pr-3 pl-8 text-xs text-[#191919] placeholder:text-[#666666] focus:bg-[#e5eef6] focus:outline-none focus:ring-2 focus:ring-[#0a66c2]/25"
            />
          </div>
        </div>

        <div className="max-h-[280px] flex-1 overflow-y-auto lg:max-h-[600px]">
          {threadsLoading && threads.length === 0 ? (
            <p className="p-5 text-center text-xs text-[#666666]">
              Loading conversations…
            </p>
          ) : threadsError && threads.length === 0 ? (
            <p className="p-5 text-center text-xs text-rose-700">{threadsError}</p>
          ) : filteredThreads.length === 0 ? (
            <p className="p-5 text-center text-xs text-[#666666]">
              {searchFilter.trim()
                ? 'No matching conversations.'
                : 'No messages yet.'}
            </p>
          ) : (
            <ul className="divide-y divide-[#e8e6e1]">
              {filteredThreads.map((thread) => {
                const isSelected = activeConv?.partnerId === thread.partner_id
                return (
                  <li key={thread.edge_id}>
                    <button
                      type="button"
                      onClick={() => handleSelectThread(thread)}
                      aria-current={isSelected ? 'true' : undefined}
                      className={`flex w-full cursor-pointer items-start gap-3 border-l-2 px-3.5 py-3 text-left transition-colors ${
                        isSelected
                          ? 'border-l-[#0a66c2] bg-[#edf3f8]'
                          : 'border-l-transparent bg-white hover:bg-[#f4f2ee]/70'
                      }`}
                    >
                      <Avatar
                        userId={thread.partner_id}
                        name={thread.partner_name}
                        size="md"
                      />

                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="flex min-w-0 items-center gap-1.5">
                            <span className="truncate text-sm font-semibold text-[#191919]">
                              {thread.partner_name}
                            </span>
                            {thread.is_rotting && (
                              <span
                                title="Fading tie"
                                aria-label="Fading tie"
                                className="h-2 w-2 shrink-0 rounded-full bg-amber-500"
                              />
                            )}
                          </span>
                          <span className="shrink-0 text-[11px] text-[#666666]">
                            {formatShortDate(thread.last_message_at)}
                          </span>
                        </div>

                        <p className="truncate text-xs text-[#666666]">
                          {thread.relationship_label}
                        </p>

                        <p className="mt-0.5 truncate text-xs text-[#666666]">
                          {thread.last_message_preview}
                        </p>
                      </div>
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      </aside>

      {/* Right Pane: Full Chronological Chat Transcript + Composer */}
      <section className="flex min-h-[520px] flex-col lg:max-h-[700px]">
        {!activeConv ? (
          <div className="flex flex-1 items-center justify-center p-8 text-center text-sm text-[#666666]">
            Select a conversation to read your message history.
          </div>
        ) : (
          <>
            {/* Partner Header */}
            <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e8e6e1] px-5 py-3.5">
              <div className="flex min-w-0 items-center gap-3">
                <button
                  type="button"
                  onClick={() => onOpenProfile?.(activeConv.partnerId)}
                  className="shrink-0 cursor-pointer rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0a66c2]"
                  aria-label={`Open ${partnerName}'s profile`}
                >
                  <Avatar userId={activeConv.partnerId} name={partnerName} size="sm" />
                </button>
                <div className="min-w-0">
                  {onOpenProfile ? (
                    <button
                      type="button"
                      onClick={() => onOpenProfile(activeConv.partnerId)}
                      className="block max-w-full cursor-pointer truncate text-left text-sm font-semibold text-[#191919] hover:text-[#0a66c2] hover:underline"
                    >
                      {partnerName}
                    </button>
                  ) : (
                    <h3 className="truncate text-sm font-semibold text-[#191919]">
                      {partnerName}
                    </h3>
                  )}
                  <p className="truncate text-xs text-[#666666]">
                    {partnerTitle}
                    {partnerCompany ? ` · ${partnerCompany}` : ''}
                    {relLabel ? ` · ${relLabel}` : ''}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2.5">
                {isRotting && (
                  <span className="text-xs font-medium text-[#8a4b08]">Fading tie</span>
                )}
                {isInspector && threadDetail?.edge_strength !== undefined && (
                  <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                    w(i,j) = {threadDetail.edge_strength.toFixed(2)}
                  </span>
                )}
              </div>
            </header>

            {/* Inspector Mode Telemetry Strip */}
            {isInspector && breakdown && (
              <div className="border-b border-slate-800 bg-slate-900 px-5 py-2.5 font-mono text-[11px] text-slate-200">
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  <span>
                    <span className="text-slate-400">sentiment:</span>{' '}
                    <span className="text-emerald-300">
                      {breakdown.sentiment_polarity.toFixed(3)}
                    </span>{' '}
                    <span className="text-slate-500">
                      (raw {breakdown.raw_sentiment.toFixed(2)})
                    </span>
                  </span>
                  <span>
                    <span className="text-slate-400">formality:</span>{' '}
                    <span className="text-sky-300">
                      {breakdown.formality_penalty.toFixed(3)}
                    </span>{' '}
                    <span className="text-slate-500">
                      (raw {breakdown.raw_formality_a_to_b.toFixed(2)}/
                      {breakdown.raw_formality_b_to_a.toFixed(2)})
                    </span>
                  </span>
                  <span>
                    <span className="text-slate-400">reciprocity:</span>{' '}
                    <span className="text-amber-300">
                      {breakdown.reciprocity_ratio.toFixed(3)}
                    </span>{' '}
                    <span className="text-slate-500">
                      (raw {breakdown.raw_reciprocity.toFixed(2)})
                    </span>
                  </span>
                  <span>
                    <span className="text-slate-400">fam:</span>{' '}
                    {breakdown.fam_factor.toFixed(2)}
                  </span>
                  <span className="text-slate-400">
                    silent_days: {breakdown.silent_days.toFixed(1)}
                  </span>
                </div>
              </div>
            )}

            {/* Rot healed / strength delta banner */}
            {lastDelta && (lastDelta.healedRot || isInspector) && (
              <div className="flex items-center justify-between gap-2 border-b border-emerald-200/80 bg-emerald-50 px-5 py-2 text-xs text-emerald-900">
                <span>
                  {lastDelta.healedRot
                    ? 'Connection warmed up — tie is active again.'
                    : 'Message delivered.'}
                </span>
                {isInspector && lastDelta.after > 0 && (
                  <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                    w: {lastDelta.before.toFixed(2)} → {lastDelta.after.toFixed(2)}
                  </span>
                )}
              </div>
            )}

            {/* Chronological Transcript */}
            <div className="flex-1 space-y-4 overflow-y-auto bg-white px-5 py-4">
              {detailLoading && !threadDetail ? (
                <p className="py-8 text-center text-xs text-[#666666]">
                  Loading message history…
                </p>
              ) : detailError && !threadDetail ? (
                <p className="py-8 text-center text-xs text-rose-700">{detailError}</p>
              ) : messages.length === 0 ? (
                <div className="py-10 text-center">
                  <p className="text-sm font-medium text-[#191919]">
                    Start a conversation with {partnerName}
                  </p>
                  <p className="mt-1 text-xs text-[#666666]">
                    Keeping in touch is the only way to keep a non-family tie warm.
                  </p>
                </div>
              ) : (
                messages.map((msg) => {
                  const isMine = msg.sender_id === activeAccountId
                  return (
                    <div
                      key={msg.id}
                      className={`flex items-start gap-2.5 ${
                        isMine ? 'justify-end' : 'justify-start'
                      }`}
                    >
                      {!isMine && (
                        <Avatar
                          userId={msg.sender_id}
                          name={msg.sender_name}
                          size="xs"
                          className="mt-0.5"
                        />
                      )}

                      <div
                        className={`max-w-[78%] ${
                          isMine ? 'items-end text-right' : 'items-start text-left'
                        }`}
                      >
                        <div
                          className={`mb-1 flex items-center gap-2 text-[11px] text-[#666666] ${
                            isMine ? 'justify-end' : 'justify-start'
                          }`}
                        >
                          <span className="font-medium text-[#191919]">
                            {isMine ? activeAccount?.name ?? 'You' : msg.sender_name}
                          </span>
                          <span>{formatMessageTime(msg.timestamp)}</span>
                        </div>

                        <div
                          className={`inline-block rounded-2xl px-3.5 py-2 text-left text-sm leading-relaxed whitespace-pre-wrap ${
                            isMine
                              ? 'rounded-tr-sm bg-[#0a66c2] text-white'
                              : 'rounded-tl-sm bg-[#f4f2ee] text-[#191919]'
                          }`}
                        >
                          {msg.content}
                        </div>
                      </div>
                    </div>
                  )
                })
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Composer */}
            <form
              onSubmit={handleFormSubmit}
              className="border-t border-[#e8e6e1] bg-white px-5 py-3.5"
            >
              {sendError && (
                <p className="mb-2 text-xs text-rose-700" role="alert">
                  {sendError}
                </p>
              )}

              <div className="flex items-end gap-2.5">
                <textarea
                  rows={2}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={handleComposerKeyDown}
                  placeholder={`Write a message to ${partnerName}...`}
                  aria-label={`Write a message to ${partnerName}`}
                  className="flex-1 resize-none rounded-lg border border-[#e0dfdc] bg-[#f4f2ee] px-3.5 py-2 text-sm text-[#191919] placeholder:text-[#666666] focus:border-[#0a66c2] focus:bg-white focus:outline-none"
                />

                <button
                  type="submit"
                  disabled={sending || !draft.trim()}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-[#0a66c2] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[#004182] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{sending ? 'Sending...' : 'Send'}</span>
                </button>
              </div>
            </form>
          </>
        )}
      </section>
    </div>
  )
}
