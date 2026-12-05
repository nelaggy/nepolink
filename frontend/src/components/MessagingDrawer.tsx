import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { ChevronDown, ChevronUp, Search, Send, X } from 'lucide-react'
import {
  fetchMessageThreads,
  fetchThreadDetail,
  sendMessage,
  type ChatMessage,
  type MessageThreadDetailResponse,
  type MessageThreadSummary,
  type SendMessageResponse,
} from '../api/client'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'
import { Avatar } from './Avatar'
import { InspectorPill } from './InspectorPill'

export interface OpenPartnerMeta {
  name: string
  title?: string
  company?: string | null
  relationshipLabel?: string
}

export interface MessagingDrawerProps {
  /** Externally open a docked chat with this user ID (e.g. from "Message" or "Ask for Intro"). */
  openPartnerId?: string | null
  /** Optional metadata when opening a chat with someone not yet in the thread list. */
  openPartnerMeta?: OpenPartnerMeta | null
  /** Optional prefilled message draft for the opened partner. */
  initialDraft?: string | null
  /** Hide the floating overlay (e.g. when viewing the full-page Messaging tab). */
  hidden?: boolean
  /** Called when the docked chat window is dismissed. */
  onClosePartner?: () => void
  /** Called after sending a message so pages can refresh feed/rot nudges/profile. */
  onMessageSent?: (response: SendMessageResponse) => void
  /** Called when clicking a partner's name in the chat header. */
  onOpenProfile?: (userId: string) => void
  /** Increment to force-reload threads (e.g. after demo reset). */
  refreshKey?: number
}

interface ActiveChatTarget {
  edgeId: string | null
  partnerId: string
  partnerName: string
  partnerTitle: string
  partnerCompany: string | null
  relationshipLabel: string
}

interface StrengthDelta {
  before: number
  after: number
  healedRot: boolean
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

export function MessagingDrawer({
  openPartnerId = null,
  openPartnerMeta = null,
  initialDraft = null,
  hidden = false,
  onClosePartner,
  onMessageSent,
  onOpenProfile,
  refreshKey = 0,
}: MessagingDrawerProps) {
  const { accounts, activeAccount, activeAccountId } = useAuth()
  const { isInspector } = useInspector()

  const [isExpanded, setIsExpanded] = useState(false)
  const [searchFilter, setSearchFilter] = useState('')
  const [threads, setThreads] = useState<MessageThreadSummary[]>([])
  const [threadsLoading, setThreadsLoading] = useState(false)
  const [threadsError, setThreadsError] = useState<string | null>(null)

  const [activeChat, setActiveChat] = useState<ActiveChatTarget | null>(null)
  const [isChatMinimized, setIsChatMinimized] = useState(false)
  const [threadDetail, setThreadDetail] = useState<MessageThreadDetailResponse | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)

  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState<string | null>(null)
  const [lastDelta, setLastDelta] = useState<StrengthDelta | null>(null)

  const messagesEndRef = useRef<HTMLDivElement | null>(null)

  const loadThreads = useCallback(async () => {
    if (!activeAccountId) return
    setThreadsLoading(true)
    setThreadsError(null)
    try {
      const res = await fetchMessageThreads(activeAccountId, isInspector)
      setThreads(res.threads)
    } catch (err) {
      setThreadsError(err instanceof Error ? err.message : 'Unable to load messages')
    } finally {
      setThreadsLoading(false)
    }
  }, [activeAccountId, isInspector])

  // Reload threads when persona, inspector mode, or refreshKey changes.
  useEffect(() => {
    void loadThreads()
  }, [loadThreads, refreshKey])

  // Reset open chat when switching active persona.
  useEffect(() => {
    setActiveChat(null)
    setThreadDetail(null)
    setDraft('')
    setSendError(null)
    setLastDelta(null)
  }, [activeAccountId])

  // Open chat programmatically when parent sets openPartnerId.
  useEffect(() => {
    if (!openPartnerId || openPartnerId === activeAccountId) {
      return
    }
    const existingThread = threads.find((t) => t.partner_id === openPartnerId)
    if (existingThread) {
      setActiveChat({
        edgeId: existingThread.edge_id,
        partnerId: existingThread.partner_id,
        partnerName: existingThread.partner_name,
        partnerTitle: existingThread.partner_title,
        partnerCompany: existingThread.partner_company,
        relationshipLabel: existingThread.relationship_label,
      })
    } else {
      const accountMatch = accounts.find((a) => a.id === openPartnerId)
      setActiveChat((prev) => {
        if (prev && prev.partnerId === openPartnerId && prev.edgeId) {
          return prev
        }
        return {
          edgeId: null,
          partnerId: openPartnerId,
          partnerName:
            openPartnerMeta?.name ?? accountMatch?.name ?? fallbackNameFromId(openPartnerId),
          partnerTitle: openPartnerMeta?.title ?? accountMatch?.title ?? '',
          partnerCompany: openPartnerMeta?.company ?? accountMatch?.company ?? null,
          relationshipLabel: openPartnerMeta?.relationshipLabel ?? 'new connection',
        }
      })
    }
    setIsChatMinimized(false)
    setSendError(null)
    setLastDelta(null)
    if (initialDraft) {
      setDraft(initialDraft)
    }
  }, [openPartnerId, openPartnerMeta, initialDraft, threads, accounts, activeAccountId])

  const activeEdgeId = activeChat?.edgeId ?? null

  // Load full message history whenever activeEdgeId changes (or inspector mode toggles).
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
        if (cancelled) return
        setThreadDetail(detail)
      })
      .catch((err) => {
        if (cancelled) return
        setDetailError(err instanceof Error ? err.message : 'Unable to load conversation')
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

  // Keep scrolled to latest message when history updates.
  const messageCount = threadDetail?.messages.length ?? 0
  useEffect(() => {
    const el = messagesEndRef.current
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messageCount, activeChat?.partnerId, isChatMinimized])

  const rottingCount = useMemo(
    () => threads.filter((t) => t.is_rotting).length,
    [threads]
  )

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
    setActiveChat({
      edgeId: thread.edge_id,
      partnerId: thread.partner_id,
      partnerName: thread.partner_name,
      partnerTitle: thread.partner_title,
      partnerCompany: thread.partner_company,
      relationshipLabel: thread.relationship_label,
    })
    setIsChatMinimized(false)
    setSendError(null)
    setLastDelta(null)
  }

  function handleCloseChat() {
    setActiveChat(null)
    setThreadDetail(null)
    setDraft('')
    setSendError(null)
    setLastDelta(null)
    onClosePartner?.()
  }

  async function submitCurrentMessage() {
    if (!activeChat || sending) return
    const trimmed = draft.trim()
    if (!trimmed) return

    const wasRotting = Boolean(threadDetail?.is_rotting)
    setSending(true)
    setSendError(null)
    try {
      const res = await sendMessage(
        {
          sender_id: activeAccountId,
          recipient_id: activeChat.partnerId,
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
        setLastDelta({
          before: 0,
          after: 0,
          healedRot: true,
        })
      }

      // Attach newly created edge_id if this was a brand new conversation.
      if (activeChat.edgeId !== res.edge_id) {
        setActiveChat((prev) => (prev ? { ...prev, edgeId: res.edge_id } : prev))
      }

      // Optimistically update current thread detail so the new message appears immediately.
      setThreadDetail((prev) => {
        if (!prev) {
          return {
            edge_id: res.edge_id,
            user_id: activeAccountId,
            partner_id: activeChat.partnerId,
            partner_name: activeChat.partnerName,
            partner_title: activeChat.partnerTitle,
            partner_company: activeChat.partnerCompany,
            relationship_label: activeChat.relationshipLabel,
            is_rotting: res.is_rotting,
            is_verified_family: false,
            messages: [res.message],
            ...(res.edge_strength_after !== undefined
              ? { edge_strength: res.edge_strength_after }
              : {}),
          }
        }
        const alreadyPresent = prev.messages.some((m) => m.id === res.message.id)
        const nextMessages: ChatMessage[] = alreadyPresent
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

      // Refresh full thread detail & threads list in background so server state stays in sync.
      void loadThreads()
      fetchThreadDetail(res.edge_id, activeAccountId, isInspector)
        .then((fresh) => setThreadDetail(fresh))
        .catch(() => {
          // Keep optimistic detail
        })

      onMessageSent?.(res)
    } catch (err) {
      setSendError(err instanceof Error ? err.message : 'Failed to send message')
    } finally {
      setSending(false)
    }
  }

  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void submitCurrentMessage()
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void submitCurrentMessage()
    }
  }

  if (hidden) {
    return null
  }

  const chatPartnerName = threadDetail?.partner_name ?? activeChat?.partnerName ?? ''
  const chatPartnerTitle = threadDetail?.partner_title ?? activeChat?.partnerTitle ?? ''
  const chatPartnerCompany = threadDetail?.partner_company ?? activeChat?.partnerCompany ?? null
  const chatRelLabel = threadDetail?.relationship_label ?? activeChat?.relationshipLabel ?? ''
  const chatIsRotting = threadDetail?.is_rotting ?? false
  const chatMessages = threadDetail?.messages ?? []

  return (
    <div
      aria-label="Messaging overlay"
      className="pointer-events-none fixed bottom-0 right-4 z-40 flex items-end gap-3"
    >
      {/* Docked live chat window (left of the drawer) */}
      {activeChat && (
        <section
          aria-label={`Conversation with ${chatPartnerName}`}
          className={`pointer-events-auto flex w-[336px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-t-lg border border-b-0 border-[#e0dfdc] bg-white shadow-[0_0_0_1px_rgba(0,0,0,0.04),0_6px_18px_rgba(0,0,0,0.14)] ${
            isChatMinimized ? 'h-12' : 'h-[464px]'
          }`}
        >
          {/* Chat Header */}
          <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[#e0dfdc] bg-white px-3">
            <div className="flex min-w-0 items-center gap-2">
              <Avatar
                userId={activeChat.partnerId}
                name={chatPartnerName}
                size="sm"
              />
              <div className="min-w-0">
                {onOpenProfile ? (
                  <button
                    type="button"
                    onClick={() => onOpenProfile(activeChat.partnerId)}
                    className="block max-w-full cursor-pointer truncate text-left text-[13px] font-semibold leading-tight text-[#191919] hover:text-[#0a66c2] hover:underline"
                  >
                    {chatPartnerName}
                  </button>
                ) : (
                  <p className="truncate text-[13px] font-semibold leading-tight text-[#191919]">
                    {chatPartnerName}
                  </p>
                )}
                <p className="truncate text-[11px] leading-tight text-[#666666]">
                  {chatPartnerTitle}
                  {chatPartnerCompany ? ` · ${chatPartnerCompany}` : ''}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-0.5">
              <button
                type="button"
                onClick={() => setIsChatMinimized((prev) => !prev)}
                aria-label={isChatMinimized ? 'Expand conversation' : 'Minimize conversation'}
                className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-full text-[#666666] transition-colors hover:bg-[#f4f2ee] hover:text-[#191919]"
              >
                {isChatMinimized ? (
                  <ChevronUp className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
              <button
                type="button"
                onClick={handleCloseChat}
                aria-label="Close conversation"
                className="flex h-7 w-7 cursor-pointer items-center justify-center rounded-full text-[#666666] transition-colors hover:bg-[#f4f2ee] hover:text-[#191919]"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </div>

          {!isChatMinimized && (
            <>
              {/* Relationship context strip */}
              <div className="flex flex-wrap items-center justify-between gap-1.5 border-b border-[#e0dfdc]/70 bg-[#faf9f7] px-3 py-1.5 text-[11px] text-[#666666]">
                <span className="truncate">{chatRelLabel}</span>
                <div className="flex items-center gap-1.5">
                  {chatIsRotting && (
                    <span className="font-medium text-[#8a4b08]">Fading tie</span>
                  )}
                  {threadDetail?.edge_strength !== undefined && (
                    <InspectorPill>w={threadDetail.edge_strength.toFixed(2)}</InspectorPill>
                  )}
                </div>
              </div>

              {/* Rot-healed / Inspector strength delta strip */}
              {lastDelta && (lastDelta.healedRot || isInspector) && (
                <div className="flex items-center justify-between gap-2 border-b border-emerald-200/70 bg-emerald-50/80 px-3 py-1.5 text-[11px] text-emerald-900">
                  <span>
                    {lastDelta.healedRot ? 'Connection warmed up' : 'Message delivered'}
                  </span>
                  {isInspector && lastDelta.after > 0 && (
                    <InspectorPill tone="emerald">
                      w: {lastDelta.before.toFixed(2)} → {lastDelta.after.toFixed(2)}
                    </InspectorPill>
                  )}
                </div>
              )}

              {/* Chronological message history */}
              <div className="flex-1 space-y-3 overflow-y-auto bg-white px-3 py-3">
                {detailLoading && chatMessages.length === 0 ? (
                  <p className="py-6 text-center text-xs text-[#666666]">
                    Loading conversation…
                  </p>
                ) : detailError ? (
                  <p className="py-4 text-center text-xs text-rose-700">{detailError}</p>
                ) : chatMessages.length === 0 ? (
                  <div className="py-6 text-center">
                    <Avatar
                      userId={activeChat.partnerId}
                      name={chatPartnerName}
                      size="md"
                      className="mx-auto"
                    />
                    <p className="mt-2 text-sm font-semibold text-[#191919]">
                      {chatPartnerName}
                    </p>
                    <p className="mt-0.5 text-xs text-[#666666]">
                      Start a conversation to build this connection.
                    </p>
                  </div>
                ) : (
                  chatMessages.map((msg) => {
                    const isOwn = msg.sender_id === activeAccountId
                    return (
                      <div key={msg.id} className="flex items-start gap-2">
                        <Avatar
                          userId={msg.sender_id}
                          name={msg.sender_name}
                          size="xs"
                          className="mt-0.5"
                        />
                        <div
                          className={`min-w-0 flex-1 rounded-lg px-2.5 py-1.5 ${
                            isOwn ? 'bg-[#edf3f8]' : 'bg-[#f4f2ee]/70'
                          }`}
                        >
                          <div className="flex items-baseline justify-between gap-2">
                            <span className="truncate text-xs font-semibold text-[#191919]">
                              {msg.sender_name}
                            </span>
                            <span className="shrink-0 text-[10px] text-[#767676]">
                              {formatMessageTime(msg.timestamp)}
                            </span>
                          </div>
                          <p className="mt-0.5 whitespace-pre-wrap break-words text-xs leading-relaxed text-[#191919]">
                            {msg.content}
                          </p>
                        </div>
                      </div>
                    )
                  })
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Message Composer */}
              <form
                onSubmit={handleFormSubmit}
                className="shrink-0 border-t border-[#e0dfdc] bg-white p-2.5"
              >
                {sendError && (
                  <p className="mb-1.5 text-[11px] text-rose-700">{sendError}</p>
                )}
                <textarea
                  rows={2}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={handleComposerKeyDown}
                  placeholder={`Write a message to ${chatPartnerName}...`}
                  aria-label={`Message ${chatPartnerName}`}
                  className="w-full resize-none rounded-md border border-[#e0dfdc] bg-[#f4f2ee] px-2.5 py-1.5 text-xs text-[#191919] placeholder:text-[#666666] focus:border-[#0a66c2] focus:bg-white focus:outline-none"
                />
                <div className="mt-2 flex items-center justify-between">
                  <span className="text-[10px] text-[#767676]">
                    Enter to send
                  </span>
                  <button
                    type="submit"
                    disabled={sending || !draft.trim()}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-[#0a66c2] px-3.5 py-1 text-xs font-semibold text-white transition-colors hover:bg-[#004182] disabled:cursor-not-allowed disabled:bg-[#e0dfdc] disabled:text-[#767676]"
                  >
                    <Send className="h-3 w-3" aria-hidden="true" />
                    <span>{sending ? 'Sending…' : 'Send'}</span>
                  </button>
                </div>
              </form>
            </>
          )}
        </section>
      )}

      {/* Persistent Messaging Drawer (rightmost) */}
      <aside
        aria-label="Messaging drawer"
        className="pointer-events-auto flex w-[288px] flex-col overflow-hidden rounded-t-lg border border-b-0 border-[#e0dfdc] bg-white shadow-[0_0_0_1px_rgba(0,0,0,0.04),0_4px_12px_rgba(0,0,0,0.12)]"
      >
        {/* Header Bar */}
        <button
          type="button"
          onClick={() => setIsExpanded((prev) => !prev)}
          aria-expanded={isExpanded}
          aria-label={isExpanded ? 'Collapse messaging' : 'Expand messaging'}
          className="flex h-12 w-full cursor-pointer items-center justify-between px-3 text-left transition-colors hover:bg-[#f4f2ee]/60"
        >
          <div className="flex items-center gap-2">
            <Avatar
              userId={activeAccountId}
              name={activeAccount?.name ?? 'Chloe Vance'}
              size="xs"
              online
            />
            <span className="text-sm font-semibold text-[#191919]">Messaging</span>
            {rottingCount > 0 && (
              <span
                title={`${rottingCount} fading connection${rottingCount === 1 ? '' : 's'}`}
                className="inline-flex h-2 w-2 rounded-full bg-[#0a66c2]"
                aria-label={`${rottingCount} fading ties`}
              />
            )}
          </div>
          {isExpanded ? (
            <ChevronDown className="h-4 w-4 text-[#666666]" aria-hidden="true" />
          ) : (
            <ChevronUp className="h-4 w-4 text-[#666666]" aria-hidden="true" />
          )}
        </button>

        {/* Expanded Thread List */}
        {isExpanded && (
          <div className="flex h-[416px] flex-col border-t border-[#e0dfdc]">
            <div className="border-b border-[#e0dfdc]/70 p-2">
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#666666]"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={searchFilter}
                  onChange={(e) => setSearchFilter(e.target.value)}
                  placeholder="Search messages"
                  aria-label="Search messages"
                  className="h-8 w-full rounded-[4px] bg-[#edf3f8] pl-8 pr-2.5 text-xs text-[#191919] placeholder:text-[#666666] focus:outline-none focus:ring-1 focus:ring-[#0a66c2]"
                />
              </div>
            </div>

            <div className="flex-1 overflow-y-auto">
              {threadsLoading && threads.length === 0 ? (
                <p className="px-3 py-6 text-center text-xs text-[#666666]">
                  Loading threads…
                </p>
              ) : threadsError ? (
                <p className="px-3 py-6 text-center text-xs text-rose-700">
                  {threadsError}
                </p>
              ) : filteredThreads.length === 0 ? (
                <p className="px-3 py-6 text-center text-xs text-[#666666]">
                  No conversations found.
                </p>
              ) : (
                <ul className="divide-y divide-[#e0dfdc]/60">
                  {filteredThreads.map((thread) => {
                    const isSelected = activeChat?.partnerId === thread.partner_id
                    return (
                      <li key={thread.edge_id}>
                        <button
                          type="button"
                          onClick={() => handleSelectThread(thread)}
                          className={`flex w-full cursor-pointer items-start gap-2.5 px-3 py-2.5 text-left transition-colors ${
                            isSelected
                              ? 'border-l-2 border-l-[#0a66c2] bg-[#edf3f8]/70'
                              : 'hover:bg-[#f4f2ee]/70'
                          }`}
                        >
                          <Avatar
                            userId={thread.partner_id}
                            name={thread.partner_name}
                            size="sm"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-baseline justify-between gap-1.5">
                              <span className="truncate text-[13px] font-semibold text-[#191919]">
                                {thread.partner_name}
                              </span>
                              <span className="shrink-0 text-[11px] text-[#767676]">
                                {formatShortDate(thread.last_message_at)}
                              </span>
                            </div>
                            <div className="flex items-center gap-1.5 text-[11px] text-[#666666]">
                              <span className="truncate">{thread.relationship_label}</span>
                              {thread.is_rotting && (
                                <span className="shrink-0 font-medium text-[#8a4b08]">
                                  · Fading
                                </span>
                              )}
                            </div>
                            <p className="mt-0.5 truncate text-xs text-[#666666]">
                              {thread.last_message_preview || 'Start a conversation'}
                            </p>
                            {thread.edge_strength !== undefined && (
                              <div className="mt-1">
                                <InspectorPill>
                                  w={thread.edge_strength.toFixed(2)}
                                </InspectorPill>
                              </div>
                            )}
                          </div>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>
          </div>
        )}
      </aside>
    </div>
  )
}
