import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'

export type NavTab = 'feed' | 'jobs' | 'profile' | 'honeypot' | 'graph'

interface NavbarProps {
  activeTab: NavTab
  onSelectTab: (tab: NavTab) => void
}

export function Navbar({ activeTab, onSelectTab }: NavbarProps) {
  const { accounts, activeAccount, activeAccountId, setActiveAccountId } = useAuth()
  const { isInspector, toggleInspector } = useInspector()

  const isOperative = Boolean(activeAccount?.is_operative)

  const navItems: Array<{
    id: NavTab
    label: string
    visible: boolean
    accent?: boolean
  }> = [
    { id: 'feed', label: 'Feed', visible: true },
    { id: 'jobs', label: 'Jobs', visible: true },
    { id: 'profile', label: 'Profile', visible: true },
    {
      id: 'honeypot',
      label: 'Honeypot',
      visible: isOperative,
      accent: true,
    },
    {
      id: 'graph',
      label: 'Graph',
      visible: isInspector,
    },
  ]

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2.5">
            <div
              className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-xs font-bold tracking-tight text-amber-300 shadow-xs"
              aria-hidden="true"
            >
              NL
            </div>
            <div>
              <h1 className="text-lg font-semibold leading-none tracking-tight text-slate-900">
                NepoLink
              </h1>
              <p className="mt-0.5 text-[11px] font-medium text-slate-500">
                Who you know
              </p>
            </div>
          </div>

          <nav aria-label="Main navigation" className="flex items-center gap-1">
            {navItems
              .filter((item) => item.visible)
              .map((item) => {
                const isActive = activeTab === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => onSelectTab(item.id)}
                    aria-current={isActive ? 'page' : undefined}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
                      isActive
                        ? item.accent
                          ? 'bg-slate-900 text-rose-200'
                          : 'bg-slate-900 text-white'
                        : item.accent
                          ? 'text-rose-800 hover:bg-rose-50'
                          : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`}
                  >
                    <span>{item.label}</span>
                  </button>
                )
              })}
          </nav>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <label htmlFor="persona-switcher" className="sr-only">
              Active persona
            </label>
            <select
              id="persona-switcher"
              aria-label="Active persona"
              value={activeAccountId}
              onChange={(e) => setActiveAccountId(e.target.value)}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-800 transition-colors hover:border-slate-300 focus:border-slate-900 focus:outline-none"
            >
              {accounts.length === 0 ? (
                <option value={activeAccountId}>Chloe Vance</option>
              ) : (
                accounts.map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.name}
                  </option>
                ))
              )}
            </select>
          </div>

          <button
            type="button"
            onClick={toggleInspector}
            aria-pressed={isInspector}
            title="Toggle Inspector Mode (Ctrl/Cmd + Shift + I)"
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-all ${
              isInspector
                ? 'border-emerald-500/60 bg-slate-900 text-emerald-300 shadow-[0_0_14px_rgba(16,185,129,0.22)]'
                : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50 hover:text-slate-900'
            }`}
          >
            <span>{isInspector ? 'Inspector ON' : 'Inspector'}</span>
          </button>
        </div>
      </div>
    </header>
  )
}
