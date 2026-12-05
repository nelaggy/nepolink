import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { fetchAccounts, type Account } from '../api/client'
import { useInspector } from './InspectorContext'

const DEFAULT_ACCOUNT_ID = 'usr_chloe_vance'

interface AuthContextValue {
  accounts: Account[]
  activeAccount: Account | null
  activeAccountId: string
  setActiveAccountId: (id: string) => void
  refreshAccounts: () => Promise<void>
  isLoading: boolean
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
  const { isInspector } = useInspector()
  const [accounts, setAccounts] = useState<Account[]>([])
  const [activeAccountId, setActiveAccountId] = useState<string>(DEFAULT_ACCOUNT_ID)
  const [isLoading, setIsLoading] = useState<boolean>(true)

  const refreshAccounts = useCallback(async () => {
    try {
      const res = await fetchAccounts(isInspector)
      setAccounts(res.accounts)
      setActiveAccountId((prev) => {
        if (res.accounts.some((acc) => acc.id === prev)) {
          return prev
        }
        const chloe = res.accounts.find((acc) => acc.id === DEFAULT_ACCOUNT_ID)
        return chloe ? chloe.id : (res.accounts[0]?.id ?? prev)
      })
    } catch {
      // Keep graceful empty state if API is unavailable (e.g., standalone render tests)
    } finally {
      setIsLoading(false)
    }
  }, [isInspector])

  useEffect(() => {
    void refreshAccounts()
  }, [refreshAccounts])

  const activeAccount = useMemo(
    () => accounts.find((acc) => acc.id === activeAccountId) ?? accounts[0] ?? null,
    [accounts, activeAccountId]
  )

  return (
    <AuthContext.Provider
      value={{
        accounts,
        activeAccount,
        activeAccountId: activeAccount?.id ?? activeAccountId,
        setActiveAccountId,
        refreshAccounts,
        isLoading,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return ctx
}
