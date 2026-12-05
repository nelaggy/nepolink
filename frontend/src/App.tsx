import { useCallback, useEffect, useState } from 'react'
import { resetDemoState } from './api/client'
import { MessagingDrawer, type OpenPartnerMeta } from './components/MessagingDrawer'
import { Navbar, type NavTab } from './components/Navbar'
import { AuthProvider, useAuth } from './context/AuthContext'
import { InspectorProvider, useInspector } from './context/InspectorContext'
import { FeedPage } from './pages/FeedPage'
import { GraphPage } from './pages/GraphPage'
import { HoneypotPage } from './pages/HoneypotPage'
import { JobsPage } from './pages/JobsPage'
import { MessagingPage } from './pages/MessagingPage'
import { ProfilePage } from './pages/ProfilePage'

function AppShell() {
  const { activeAccount, activeAccountId, refreshAccounts } = useAuth()
  const { isInspector } = useInspector()

  const [activeTab, setActiveTab] = useState<NavTab>('feed')
  const [inspectedProfileId, setInspectedProfileId] = useState<string | undefined>(undefined)
  const [searchQuery, setSearchQuery] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [messagesRefreshKey, setMessagesRefreshKey] = useState(0)
  const [resetting, setResetting] = useState(false)

  const [drawerPartnerId, setDrawerPartnerId] = useState<string | null>(null)
  const [drawerPartnerMeta, setDrawerPartnerMeta] = useState<OpenPartnerMeta | null>(null)
  const [drawerInitialDraft, setDrawerInitialDraft] = useState<string | null>(null)
  const [messagingPartnerId, setMessagingPartnerId] = useState<string | undefined>(undefined)

  const isOperative = Boolean(activeAccount?.is_operative)

  useEffect(() => {
    setInspectedProfileId(undefined)
    setDrawerPartnerId(null)
    setDrawerPartnerMeta(null)
    setDrawerInitialDraft(null)
    setMessagingPartnerId(undefined)
    setSearchQuery('')
  }, [activeAccountId])

  useEffect(() => {
    if (activeTab === 'honeypot' && !isOperative) {
      setActiveTab('feed')
    } else if (activeTab === 'graph' && !isInspector) {
      setActiveTab('feed')
    }
  }, [activeTab, isOperative, isInspector])

  const effectiveTab: NavTab =
    activeTab === 'honeypot' && !isOperative
      ? 'feed'
      : activeTab === 'graph' && !isInspector
        ? 'feed'
        : activeTab

  function handleSelectTab(tab: NavTab) {
    if (tab === 'profile') {
      setInspectedProfileId(undefined)
    }
    if (tab === 'messaging') {
      setMessagingPartnerId(undefined)
    }
    setActiveTab(tab)
  }

  const handleOpenProfile = useCallback((userId: string) => {
    setInspectedProfileId(userId)
    setActiveTab('profile')
  }, [])

  const handleMessageUser = useCallback(
    (userId: string, meta?: Partial<OpenPartnerMeta>, draft?: string) => {
      if (effectiveTab === 'messaging') {
        setMessagingPartnerId(userId)
        return
      }
      setDrawerPartnerId(userId)
      setDrawerPartnerMeta(
        meta && meta.name
          ? {
              name: meta.name,
              title: meta.title,
              company: meta.company,
              relationshipLabel: meta.relationshipLabel,
            }
          : null
      )
      setDrawerInitialDraft(draft ?? null)
    },
    [effectiveTab]
  )

  const handleCloseDrawerPartner = useCallback(() => {
    setDrawerPartnerId(null)
    setDrawerPartnerMeta(null)
    setDrawerInitialDraft(null)
  }, [])

  const handleMessageSent = useCallback(() => {
    setRefreshKey((k) => k + 1)
  }, [])

  const handleApproachResolved = useCallback(() => {
    setMessagesRefreshKey((k) => k + 1)
  }, [])

  async function handleResetDemo() {
    setResetting(true)
    try {
      await resetDemoState()
      await refreshAccounts()
      setRefreshKey((k) => k + 1)
    } catch {
      // Ignore if reset endpoint is unavailable
    } finally {
      setResetting(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#f4f2ee] text-[#191919]">
      <Navbar
        activeTab={effectiveTab}
        onSelectTab={handleSelectTab}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
      />

      {isInspector && (
        <div className="border-b border-emerald-500/30 bg-slate-900/95 text-slate-100 backdrop-blur">
          <div className="mx-auto flex max-w-[1128px] flex-wrap items-center justify-between gap-2 px-3 py-2 font-mono text-xs sm:px-4">
            <div className="flex items-center gap-2 text-emerald-300">
              <span
                className="inline-block h-2 w-2 rounded-full bg-emerald-400"
                aria-hidden="true"
              />
              <span className="font-semibold tracking-wider">
                INSPECTOR MODE ACTIVE — EXPOSING HIDDEN MACHINERY
              </span>
            </div>
            <div className="flex items-center gap-3 text-slate-400">
              <span>Ctrl/Cmd + Shift + I to toggle</span>
              <button
                type="button"
                disabled={resetting}
                onClick={() => void handleResetDemo()}
                className="inline-flex cursor-pointer items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 transition-colors hover:border-slate-500 hover:text-white disabled:opacity-50"
              >
                <span>{resetting ? 'Resetting…' : 'Reset Demo'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      <main className="mx-auto w-full max-w-[1128px] flex-1 px-3 py-5 sm:px-4">
        {effectiveTab === 'feed' && (
          <FeedPage
            refreshKey={refreshKey}
            searchQuery={searchQuery}
            onOpenProfile={handleOpenProfile}
            onMessageUser={handleMessageUser}
          />
        )}
        {effectiveTab === 'jobs' && (
          <JobsPage
            refreshKey={refreshKey}
            searchQuery={searchQuery}
            onMessageUser={handleMessageUser}
            onOpenProfile={handleOpenProfile}
          />
        )}
        {effectiveTab === 'messaging' && (
          <MessagingPage
            refreshKey={refreshKey + messagesRefreshKey}
            initialPartnerId={messagingPartnerId}
            onOpenProfile={handleOpenProfile}
            onMessageSent={handleMessageSent}
          />
        )}
        {effectiveTab === 'profile' && (
          <ProfilePage
            profileId={inspectedProfileId}
            refreshKey={refreshKey}
            onBackToOwnProfile={() => setInspectedProfileId(undefined)}
            onOpenProfile={handleOpenProfile}
            onMessageUser={handleMessageUser}
            onApproachResolved={handleApproachResolved}
          />
        )}
        {effectiveTab === 'honeypot' && isOperative && (
          <HoneypotPage
            refreshKey={refreshKey}
            onOpenProfile={handleOpenProfile}
            onMessageUser={handleMessageUser}
            onApproachResolved={handleApproachResolved}
          />
        )}
        {effectiveTab === 'graph' && isInspector && <GraphPage refreshKey={refreshKey} />}
      </main>

      <MessagingDrawer
        openPartnerId={drawerPartnerId}
        openPartnerMeta={drawerPartnerMeta}
        initialDraft={drawerInitialDraft}
        hidden={effectiveTab === 'messaging'}
        onClosePartner={handleCloseDrawerPartner}
        onMessageSent={handleMessageSent}
        onOpenProfile={handleOpenProfile}
        refreshKey={refreshKey + messagesRefreshKey}
      />

      <footer className="border-t border-[#e0dfdc] bg-white py-4 text-center text-xs text-[#666666]">
        There are no scores here. We would never.
      </footer>
    </div>
  )
}

function App() {
  return (
    <InspectorProvider>
      <AuthProvider>
        <AppShell />
      </AuthProvider>
    </InspectorProvider>
  )
}

export default App
