import { useEffect, useState } from 'react'
import {
  fetchInspectorGraph,
  fetchPathToPower,
  type InspectorGraphResponse,
  type InspectorPathResponse,
} from '../api/client'
import { ForceGraph } from '../components/ForceGraph'
import { useAuth } from '../context/AuthContext'

interface GraphPageProps {
  refreshKey?: number
}

export function GraphPage({ refreshKey = 0 }: GraphPageProps) {
  const { activeAccountId } = useAuth()
  const [graph, setGraph] = useState<InspectorGraphResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [selectedTargetId, setSelectedTargetId] = useState('')
  const [pathResult, setPathResult] = useState<InspectorPathResponse | null>(null)
  const [isLoadingPath, setIsLoadingPath] = useState(false)
  const [pathError, setPathError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    fetchInspectorGraph(activeAccountId)
      .then((data) => {
        if (!cancelled) {
          setGraph(data)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Unable to load inspector graph')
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
  }, [activeAccountId, refreshKey])

  useEffect(() => {
    if (!selectedTargetId || selectedTargetId === activeAccountId) {
      setPathResult(null)
      setPathError(null)
      return
    }

    let cancelled = false
    setIsLoadingPath(true)
    setPathError(null)
    fetchPathToPower(activeAccountId, selectedTargetId)
      .then((res) => {
        if (!cancelled) {
          setPathResult(res)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setPathResult(null)
          setPathError(err instanceof Error ? err.message : 'No connected path found')
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoadingPath(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [activeAccountId, selectedTargetId, refreshKey])

  if (loading && !graph) {
    return (
      <div className="rounded-lg border border-slate-800 bg-slate-900 p-8 text-center font-mono text-xs text-slate-300">
        Constructing weighted NepoRank force graph…
      </div>
    )
  }

  if (error && !graph) {
    return (
      <div className="rounded-lg border border-rose-500/40 bg-rose-950/70 p-6 font-mono text-xs text-rose-200">
        {error}
      </div>
    )
  }

  if (!graph) return null

  return (
    <ForceGraph
      graph={graph}
      focusUserId={activeAccountId}
      pathResult={pathResult}
      selectedTargetId={selectedTargetId}
      onSelectTarget={setSelectedTargetId}
      isLoadingPath={isLoadingPath}
      pathError={pathError}
    />
  )
}
