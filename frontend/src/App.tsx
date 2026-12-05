import { useEffect, useState } from 'react'
import { resetDemoState } from './api/client'
import { Navbar, type NavTab } from './components/Navbar'
import { AuthProvider, useAuth } from './context/AuthContext'
import { InspectorProvider, useInspector } from './context/InspectorContext'
import { FeedPage } from './pages/FeedPage'
import { GraphPage } from './pages/GraphPage'
import { HoneypotPage } from './pages/HoneypotPage'
import { JobsPage } from './pages/JobsPage'
import { ProfilePage } from './pages/ProfilePage'

function AppShell() {
  const { activeAccount, activeAccountId, refreshAccounts } = useAuth()
  const { isInspector } = useInspector()

  const [activeTab, setActiveTab] = useState<NavTab>('feed')
  const [inspectedProfileId, setInspectedProfileId] = useState<string | undefined>(undefined)
  const [refreshKey, setRefreshKey] = useState(0)
  const [resetting, setResetting] = useState(false)

  const isOperative = Boolean(activeAccount?.is_operative)

  useEffect(() => {
    setInspectedProfileId(undefined)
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
    setActiveTab(tab)
  }

  function handleOpenProfile(userId: string) {
    setInspectedProfileId(userId)
    setActiveTab('profile')
  }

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
    <div className="min-h-screen flex flex-col bg-[#f8f7f4] text-slate-900">
      <Navbar activeTab={effectiveTab} onSelectTab={handleSelectTab} />

      {isInspector && (
        <div className="border-b border-emerald-500/30 bg-slate-900/95 text-slate-100 backdrop-blur">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-2 font-mono text-xs sm:px-6">
            <div className="flex items-center gap-2 text-emerald-300">
              <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" aria-hidden="true" />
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
                className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:border-slate-500 hover:text-white disabled:opacity-50"
              >
                <span>{resetting ? 'Resetting…' : 'Reset Demo'}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6">
        {effectiveTab === 'feed' && (
          <FeedPage refreshKey={refreshKey} onOpenProfile={handleOpenProfile} />
        )}
        {effectiveTab === 'jobs' && <JobsPage refreshKey={refreshKey} />}
        {effectiveTab === 'profile' && (
          <ProfilePage
            profileId={inspectedProfileId}
            refreshKey={refreshKey}
            onBackToOwnProfile={() => setInspectedProfileId(undefined)}
            onOpenProfile={handleOpenProfile}
          />
        )}
        {effectiveTab === 'honeypot' && isOperative && (
          <HoneypotPage refreshKey={refreshKey} />
        )}
        {effectiveTab === 'graph' && isInspector && <GraphPage refreshKey={refreshKey} />}
      </main>

      <footer className="border-t border-slate-200 bg-white py-4 text-center text-xs text-slate-400">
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
