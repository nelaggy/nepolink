import { useState, type ComponentType } from 'react'
import {
  Briefcase,
  Crosshair,
  Home,
  MessageSquareText,
  Network,
  Search,
  Terminal,
  User,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useInspector } from '../context/InspectorContext'
import { Avatar } from './Avatar'

export type NavTab = 'feed' | 'jobs' | 'messaging' | 'profile' | 'honeypot' | 'graph'

export interface NavbarProps {
  activeTab: NavTab
  onSelectTab: (tab: NavTab) => void
  searchQuery?: string
  onSearchChange?: (query: string) => void
  unreadMessagesCount?: number
}

interface NavItemConfig {
  id: NavTab
  label: string
  icon: ComponentType<{ className?: string; strokeWidth?: number; 'aria-hidden'?: boolean }>
  visible: boolean
  tone?: 'default' | 'operative' | 'inspector'
  badgeCount?: number
}

export function Navbar({
  activeTab,
  onSelectTab,
  searchQuery,
  onSearchChange,
  unreadMessagesCount = 0,
}: NavbarProps) {
  const { accounts, activeAccount, activeAccountId, setActiveAccountId } = useAuth()
  const { isInspector, toggleInspector } = useInspector()
  const [internalSearch, setInternalSearch] = useState('')

  const currentSearch = searchQuery !== undefined ? searchQuery : internalSearch
  const isOperative = Boolean(activeAccount?.is_operative)

  function handleSearchInput(value: string) {
    if (searchQuery === undefined) {
      setInternalSearch(value)
    }
    onSearchChange?.(value)
  }

  const navItems: NavItemConfig[] = [
    { id: 'feed', label: 'Home', icon: Home, visible: true },
    { id: 'jobs', label: 'Jobs', icon: Briefcase, visible: true },
    {
      id: 'messaging',
      label: 'Messaging',
      icon: MessageSquareText,
      visible: true,
      badgeCount: unreadMessagesCount,
    },
    { id: 'profile', label: 'Profile', icon: User, visible: true },
    {
      id: 'honeypot',
      label: 'Honeypot',
      icon: Crosshair,
      visible: isOperative,
      tone: 'operative',
    },
    {
      id: 'graph',
      label: 'Graph',
      icon: Network,
      visible: isInspector,
      tone: 'inspector',
    },
  ]

  return (
    <header className="sticky top-0 z-30 h-[52px] border-b border-[#e0dfdc] bg-white">
      <div className="mx-auto flex h-full max-w-[1128px] items-center justify-between gap-2 px-3 sm:px-4">
        {/* Left: LinkedIn-style brand mark + search bar */}
        <div className="flex min-w-0 items-center gap-2">
          <button
            type="button"
            onClick={() => onSelectTab('feed')}
            className="flex items-center gap-1.5 rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0a66c2]"
            title="NepoLink Home"
          >
            <span
              className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-[4px] bg-[#0a66c2] text-[17px] font-bold leading-none tracking-tight text-white transition-colors hover:bg-[#004182]"
              aria-hidden="true"
            >
              NL
            </span>
            <h1 className="sr-only">NepoLink</h1>
          </button>

          <div className="relative hidden w-[210px] md:block lg:w-[270px]">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#666666]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={currentSearch}
              onChange={(e) => handleSearchInput(e.target.value)}
              placeholder="Search people, companies, roles"
              aria-label="Search people, companies, roles"
              className="h-[34px] w-full rounded-[4px] bg-[#edf3f8] pl-8 pr-3 text-sm text-[#191919] placeholder:text-[#666666] transition-all focus:bg-[#e5eef6] focus:outline-none focus:ring-2 focus:ring-[#191919]/20"
            />
          </div>
        </div>

        {/* Center: Authentic LinkedIn icon-over-label navigation */}
        <nav aria-label="Main navigation" className="flex h-full items-stretch">
          {navItems
            .filter((item) => item.visible)
            .map((item) => {
              const Icon = item.icon
              const isActive = activeTab === item.id

              let stateClasses =
                'border-transparent text-[#666666] hover:text-[#191919]'
              if (isActive) {
                if (item.tone === 'operative') {
                  stateClasses = 'border-[#915907] text-[#915907]'
                } else if (item.tone === 'inspector') {
                  stateClasses = 'border-emerald-700 text-emerald-700'
                } else {
                  stateClasses = 'border-[#191919] text-[#191919]'
                }
              } else if (item.tone === 'operative') {
                stateClasses = 'border-transparent text-[#915907]/85 hover:text-[#915907]'
              } else if (item.tone === 'inspector') {
                stateClasses = 'border-transparent text-emerald-700/85 hover:text-emerald-800'
              }

              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectTab(item.id)}
                  aria-current={isActive ? 'page' : undefined}
                  className={`relative flex h-full min-w-[58px] cursor-pointer flex-col items-center justify-center gap-0.5 border-b-2 px-2 transition-colors sm:min-w-[74px] ${stateClasses}`}
                >
                  <span className="relative inline-flex">
                    <Icon
                      className="h-[20px] w-[20px]"
                      strokeWidth={isActive ? 2.25 : 1.75}
                      aria-hidden={true}
                    />
                    {item.badgeCount !== undefined && item.badgeCount > 0 && (
                      <span
                        aria-hidden="true"
                        className="absolute -right-1.5 -top-1 flex h-3.5 min-w-[14px] items-center justify-center rounded-full bg-[#cc1016] px-1 text-[9px] font-bold leading-none text-white"
                      >
                        {item.badgeCount > 9 ? '9+' : item.badgeCount}
                      </span>
                    )}
                  </span>
                  <span
                    className={`text-[12px] leading-none ${
                      isActive ? 'font-medium' : 'font-normal'
                    }`}
                  >
                    {item.label}
                  </span>
                </button>
              )
            })}
        </nav>

        {/* Right: Divider + Me persona switcher + compact Inspector toggle */}
        <div className="flex items-center gap-2.5">
          <div className="hidden h-7 w-px bg-[#e0dfdc] sm:block" aria-hidden="true" />

          <div className="flex items-center gap-1.5 rounded-md px-1 py-1 transition-colors hover:bg-[#f4f2ee]">
            <Avatar
              userId={activeAccountId}
              name={activeAccount?.name ?? 'Chloe Vance'}
              size="xs"
            />
            <label htmlFor="persona-switcher" className="sr-only">
              Active persona
            </label>
            <select
              id="persona-switcher"
              aria-label="Active persona"
              value={activeAccountId}
              onChange={(e) => setActiveAccountId(e.target.value)}
              className="max-w-[132px] cursor-pointer truncate bg-transparent pr-1 text-xs font-medium text-[#191919] focus:outline-none"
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
            className={`inline-flex cursor-pointer items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
              isInspector
                ? 'border-emerald-500/60 bg-slate-900 font-mono text-emerald-300'
                : 'border-[#666666]/45 bg-white text-[#666666] hover:border-[#191919] hover:bg-[#f4f2ee] hover:text-[#191919]'
            }`}
          >
            <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{isInspector ? 'Inspector ON' : 'Inspector'}</span>
          </button>
        </div>
      </div>
    </header>
  )
}
