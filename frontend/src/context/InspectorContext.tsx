import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'

interface InspectorContextValue {
  isInspector: boolean
  setInspector: (next: boolean) => void
  toggleInspector: () => void
}

const InspectorContext = createContext<InspectorContextValue | undefined>(undefined)

function readInspectorFromUrl(): boolean {
  if (typeof window === 'undefined') return false
  const params = new URLSearchParams(window.location.search)
  const val = params.get('inspector')
  return val === '1' || val === 'true'
}

function writeInspectorToUrl(enabled: boolean): void {
  if (typeof window === 'undefined') return
  const url = new URL(window.location.href)
  if (enabled) {
    url.searchParams.set('inspector', '1')
  } else {
    url.searchParams.delete('inspector')
  }
  const nextSearch = url.searchParams.toString()
  const nextUrl = `${url.pathname}${nextSearch ? `?${nextSearch}` : ''}${url.hash}`
  window.history.replaceState(window.history.state, '', nextUrl)
}

export function InspectorProvider({ children }: { children: ReactNode }) {
  const [isInspector, setIsInspectorState] = useState<boolean>(() => readInspectorFromUrl())

  const setInspector = useCallback((next: boolean) => {
    setIsInspectorState(next)
    writeInspectorToUrl(next)
  }, [])

  const toggleInspector = useCallback(() => {
    setIsInspectorState((prev) => {
      const next = !prev
      writeInspectorToUrl(next)
      return next
    })
  }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === 'i') {
        event.preventDefault()
        toggleInspector()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [toggleInspector])

  return (
    <InspectorContext.Provider value={{ isInspector, setInspector, toggleInspector }}>
      {children}
    </InspectorContext.Provider>
  )
}

export function useInspector(): InspectorContextValue {
  const ctx = useContext(InspectorContext)
  if (!ctx) {
    throw new Error('useInspector must be used within an InspectorProvider')
  }
  return ctx
}
