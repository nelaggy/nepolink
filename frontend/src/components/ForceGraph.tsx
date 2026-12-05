import * as d3 from 'd3'
import { X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import type {
  InspectorGraphEdge,
  InspectorGraphNode,
  InspectorGraphResponse,
  InspectorPathResponse,
} from '../api/client'

interface ForceGraphProps {
  graph: InspectorGraphResponse
  focusUserId: string
  pathResult: InspectorPathResponse | null
  selectedTargetId: string
  onSelectTarget: (targetId: string) => void
  isLoadingPath: boolean
  pathError: string | null
}

interface SimNode extends d3.SimulationNodeDatum {
  id: string
  data: InspectorGraphNode
}

interface SimLink extends d3.SimulationLinkDatum<SimNode> {
  id: string
  data: InspectorGraphEdge
}

const COMPANY_PALETTE: Record<string, string> = {
  cmp_stripe: '#635bff',
  cmp_apex: '#0ea5e9',
  cmp_meridian: '#10b981',
  cmp_vanguard: '#8b5cf6',
  cmp_loomis: '#f59e0b',
}

function getNodeColor(node: InspectorGraphNode): string {
  if (node.is_operative) return '#f43f5e'
  if (node.company_id && COMPANY_PALETTE[node.company_id]) {
    return COMPANY_PALETTE[node.company_id]
  }
  const palette = ['#38bdf8', '#a78bfa', '#34d399', '#fbbf24', '#fb7185']
  const key = node.company_name ?? node.id
  let hash = 0
  for (let i = 0; i < key.length; i += 1) {
    hash = (hash * 31 + key.charCodeAt(i)) >>> 0
  }
  return palette[hash % palette.length]
}

function formatFamFactor(factor: number): string {
  const scaled = Math.round(factor * 100)
  if (Math.abs(factor * 100 - scaled) < 1e-6) {
    return factor.toFixed(2)
  }
  return String(Number(factor.toFixed(4)))
}

export function ForceGraph({
  graph,
  focusUserId,
  pathResult,
  selectedTargetId,
  onSelectTarget,
  isLoadingPath,
  pathError,
}: ForceGraphProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)
  const viewportRef = useRef<SVGGElement | null>(null)
  const [selectedNode, setSelectedNode] = useState<InspectorGraphNode | null>(null)

  const pathEdgeIds = useMemo(
    () => new Set(pathResult?.hops.map((h) => h.edge_id) ?? []),
    [pathResult]
  )

  const pathNodeIds = useMemo(() => {
    const ids = new Set<string>()
    if (!pathResult) return ids
    ids.add(pathResult.from_id)
    ids.add(pathResult.to_id)
    for (const hop of pathResult.hops) {
      ids.add(hop.from_user_id)
      ids.add(hop.to_user_id)
    }
    return ids
  }, [pathResult])

  const targetOptions = useMemo(() => {
    return graph.nodes
      .filter((n) => n.id !== focusUserId)
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name))
  }, [graph.nodes, focusUserId])

  useEffect(() => {
    const svgEl = svgRef.current
    const viewportEl = viewportRef.current
    if (!svgEl || !viewportEl) return

    const width = 920
    const height = 540

    const svgSelection = d3.select(svgEl)
    const viewport = d3.select(viewportEl)
    viewport.selectAll('*').remove()

    const zoomBehavior = d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.35, 3.5])
      .on('zoom', (event) => {
        viewport.attr('transform', event.transform.toString())
      })

    svgSelection.call(zoomBehavior)

    const simNodes: SimNode[] = graph.nodes.map((node, index) => {
      const angle = (index / Math.max(1, graph.nodes.length)) * Math.PI * 2
      const radius = node.id === focusUserId ? 0 : 160
      return {
        id: node.id,
        data: node,
        x: width / 2 + Math.cos(angle) * radius,
        y: height / 2 + Math.sin(angle) * radius,
      }
    })

    const nodeById = new Map(simNodes.map((n) => [n.id, n]))
    const simLinks: SimLink[] = graph.edges
      .filter((edge) => nodeById.has(edge.source) && nodeById.has(edge.target))
      .map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        data: edge,
      }))

    const simulation = d3
      .forceSimulation<SimNode>(simNodes)
      .force(
        'link',
        d3
          .forceLink<SimNode, SimLink>(simLinks)
          .id((d) => d.id)
          .distance((link) => 155 - link.data.edge_strength * 75)
          .strength((link) => 0.25 + link.data.edge_strength * 0.55)
      )
      .force('charge', d3.forceManyBody().strength(-240))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force(
        'collide',
        d3.forceCollide<SimNode>().radius((d) => 14 + (d.data.nepo_score / 100) * 18)
      )
      .stop()

    for (let i = 0; i < 120; i += 1) {
      simulation.tick()
    }

    const linkGroup = viewport.append('g').attr('class', 'links')
    const linkLines = linkGroup
      .selectAll<SVGLineElement, SimLink>('line')
      .data(simLinks)
      .enter()
      .append('line')
      .attr('x1', (d) => (d.source as SimNode).x ?? width / 2)
      .attr('y1', (d) => (d.source as SimNode).y ?? height / 2)
      .attr('x2', (d) => (d.target as SimNode).x ?? width / 2)
      .attr('y2', (d) => (d.target as SimNode).y ?? height / 2)
      .attr('stroke', (d) => {
        if (pathEdgeIds.has(d.id)) return '#34d399'
        if (d.data.is_verified_family) return '#dc2626'
        if (d.data.is_unverified_family) return '#f59e0b'
        if (d.data.is_rotting) return '#94a3b8'
        return '#64748b'
      })
      .attr('stroke-width', (d) => {
        const base = Math.max(1.2, d.data.edge_strength * 5)
        return pathEdgeIds.has(d.id) ? base + 2.5 : base
      })
      .attr('stroke-dasharray', (d) => {
        if (pathEdgeIds.has(d.id)) return null
        if (d.data.is_unverified_family) return '6 4'
        if (d.data.is_rotting) return '3 4'
        return null
      })
      .attr('stroke-opacity', (d) => {
        if (pathEdgeIds.size > 0 && !pathEdgeIds.has(d.id)) return 0.25
        if (d.data.is_rotting) return 0.45
        if (d.data.is_verified_family || pathEdgeIds.has(d.id)) return 0.95
        return Math.max(0.3, Math.min(0.85, 0.25 + d.data.edge_strength * 0.7))
      })

    const nodeGroup = viewport.append('g').attr('class', 'nodes')
    const nodeGroups = nodeGroup
      .selectAll<SVGGElement, SimNode>('g')
      .data(simNodes)
      .enter()
      .append('g')
      .attr('transform', (d) => `translate(${d.x ?? width / 2},${d.y ?? height / 2})`)
      .style('cursor', 'pointer')
      .on('click', (_event, d) => {
        setSelectedNode(d.data)
      })

    nodeGroups
      .append('circle')
      .attr('r', (d) => 8 + (d.data.nepo_score / 100) * 16)
      .attr('fill', (d) => getNodeColor(d.data))
      .attr('fill-opacity', (d) => {
        if (pathNodeIds.size > 0 && !pathNodeIds.has(d.id)) return 0.45
        return 0.95
      })
      .attr('stroke', (d) => {
        if (pathNodeIds.has(d.id)) return '#34d399'
        if (d.id === focusUserId) return '#ffffff'
        if (d.data.certified_nepo) return '#f59e0b'
        return '#0f172a'
      })
      .attr('stroke-width', (d) => {
        if (pathNodeIds.has(d.id) || d.id === focusUserId) return 3.2
        if (d.data.certified_nepo) return 2.8
        return 1.5
      })

    // Crosshair overlay for honeypot operatives
    const operativeNodes = nodeGroups.filter((d) => d.data.is_operative)
    operativeNodes
      .append('line')
      .attr('x1', -14)
      .attr('x2', 14)
      .attr('y1', 0)
      .attr('y2', 0)
      .attr('stroke', '#ffe4e6')
      .attr('stroke-width', 1.4)
    operativeNodes
      .append('line')
      .attr('x1', 0)
      .attr('x2', 0)
      .attr('y1', -14)
      .attr('y2', 14)
      .attr('stroke', '#ffe4e6')
      .attr('stroke-width', 1.4)

    nodeGroups
      .append('text')
      .text((d) => d.data.name)
      .attr('x', (d) => 11 + (d.data.nepo_score / 100) * 16)
      .attr('y', 4)
      .attr('fill', '#e2e8f0')
      .attr('font-size', '11px')
      .attr('font-family', 'ui-monospace, SFMono-Regular, Menlo, monospace')

    const dragBehavior = d3
      .drag<SVGGElement, SimNode>()
      .on('start', (event, d) => {
        if (!event.active) simulation.alphaTarget(0.25).restart()
        d.fx = d.x
        d.fy = d.y
      })
      .on('drag', (event, d) => {
        d.fx = event.x
        d.fy = event.y
      })
      .on('end', (event, d) => {
        if (!event.active) simulation.alphaTarget(0)
        d.fx = null
        d.fy = null
      })

    nodeGroups.call(dragBehavior)

    simulation.on('tick', () => {
      linkLines
        .attr('x1', (d) => (d.source as SimNode).x ?? width / 2)
        .attr('y1', (d) => (d.source as SimNode).y ?? height / 2)
        .attr('x2', (d) => (d.target as SimNode).x ?? width / 2)
        .attr('y2', (d) => (d.target as SimNode).y ?? height / 2)
      nodeGroups.attr('transform', (d) => `translate(${d.x ?? width / 2},${d.y ?? height / 2})`)
    })

    return () => {
      simulation.stop()
    }
  }, [graph, focusUserId, pathEdgeIds, pathNodeIds])

  const focusNode = graph.nodes.find((n) => n.id === focusUserId) ?? null

  return (
    <div className="space-y-4">
      {/* Path to Power Control & Formula Bar */}
      <section className="rounded-lg border border-slate-800 bg-slate-900 text-slate-100">
        <div className="flex flex-wrap items-end justify-between gap-4 px-5 py-4">
          <div className="min-w-[240px] flex-1">
            <label
              htmlFor="path-to-power-select"
              className="block font-mono text-[11px] font-semibold uppercase tracking-wider text-emerald-300"
            >
              Path to Power Target
            </label>
            <p className="mt-0.5 text-xs text-slate-400">
              Shortest weighted chain from{' '}
              <span className="font-semibold text-white">
                {focusNode?.name ?? focusUserId}
              </span>{' '}
              minimizing <code className="font-mono text-slate-300">-ln(w)</code>
            </p>
            <select
              id="path-to-power-select"
              aria-label="Path to Power target"
              value={selectedTargetId}
              onChange={(e) => onSelectTarget(e.target.value)}
              className="mt-2.5 w-full max-w-md rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 transition-colors focus:border-emerald-400 focus:outline-none"
            >
              <option value="">Select a target executive or node…</option>
              {targetOptions.map((node) => (
                <option key={node.id} value={node.id}>
                  {node.name} — {node.title}
                  {node.company_name ? ` (${node.company_name})` : ''}
                </option>
              ))}
            </select>
          </div>

          {pathResult && (
            <div className="rounded-md border border-emerald-500/35 bg-slate-950 px-4 py-2.5 font-mono text-xs tabular-nums">
              <div className="text-emerald-300">
                Chain strength:{' '}
                <span className="font-semibold text-emerald-200">
                  {pathResult.total_strength.toFixed(4)}
                </span>
              </div>
              <div className="mt-0.5 text-slate-400">
                Cost (-ln): {pathResult.total_cost.toFixed(4)} · {pathResult.hops.length}{' '}
                {pathResult.hops.length === 1 ? 'hop' : 'hops'}
              </div>
            </div>
          )}
        </div>

        {(isLoadingPath || pathError || (pathResult && pathResult.hops.length > 0)) && (
          <div className="border-t border-slate-800 bg-slate-950 px-5 py-3">
            {isLoadingPath && (
              <p className="font-mono text-xs text-slate-400">Computing shortest weighted path…</p>
            )}
            {pathError && (
              <p className="font-mono text-xs text-rose-300">{pathError}</p>
            )}
            {pathResult && pathResult.hops.length > 0 && (
              <div>
                <p className="font-mono text-[10px] uppercase tracking-wider text-slate-500">
                  Hop-by-hop formula breakdown
                </p>
                <p className="mt-1.5 overflow-x-auto font-mono text-xs leading-relaxed tabular-nums text-emerald-300">
                  {pathResult.hops
                    .map(
                      (hop, idx) =>
                        `${idx + 1}. ${hop.from_name} → ${hop.to_name} (${hop.relationship_label}): ${hop.weight.toFixed(2)} × ${formatFamFactor(hop.fam_factor)}`
                    )
                    .join('  |  ')}
                </p>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Force Graph Viewport */}
      <section className="overflow-hidden rounded-lg border border-slate-800 bg-slate-950">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 bg-slate-900 px-4 py-2.5 font-mono text-[11px] text-slate-300">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2 w-3.5 rounded-[2px] bg-red-600" />
              Verified family
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-0 w-3.5 border-t-2 border-dashed border-amber-500" />
              Unverified family
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-0 w-3.5 border-t-2 border-dashed border-slate-400" />
              Rotting tie
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-amber-500 bg-slate-800" />
              Certified Nepo
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-rose-500" />
              Operative
            </span>
          </div>
          <span className="text-slate-500">Scroll to zoom · Drag nodes</span>
        </div>

        <svg
          ref={svgRef}
          viewBox="0 0 920 540"
          role="img"
          aria-label="NepoLink social and family force graph"
          className="h-[520px] w-full select-none bg-slate-950"
        >
          <g ref={viewportRef} />
        </svg>

        {selectedNode && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 bg-slate-900 px-4 py-3 font-mono text-xs text-slate-200">
            <div className="min-w-0">
              <span className="font-semibold text-white">{selectedNode.name}</span>
              <span className="text-slate-400">
                {' '}
                — {selectedNode.title}
                {selectedNode.company_name ? ` · ${selectedNode.company_name}` : ''}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-3 tabular-nums text-emerald-300">
              <span>NepoScore: {selectedNode.nepo_score.toFixed(1)}</span>
              <span>Rank #{selectedNode.global_rank}</span>
              {selectedNode.within_company_influence !== null && (
                <span>Company PR: {selectedNode.within_company_influence.toFixed(2)}</span>
              )}
              {selectedNode.elo !== null && <span>Elo: {selectedNode.elo.toFixed(1)}</span>}
              <button
                type="button"
                onClick={() => setSelectedNode(null)}
                aria-label="Clear selected node"
                className="ml-1 inline-flex h-5 w-5 cursor-pointer items-center justify-center rounded text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
