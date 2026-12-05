"""Shortest weighted Path to Power via Dijkstra over -ln(max(w, epsilon))."""

from __future__ import annotations

import heapq
import math

from pydantic import BaseModel

from app.config import PATH_EPSILON
from app.engine.neporank import NepoRankResult
from app.models.domain import WorldData


class PathHop(BaseModel):
    """Single directed traversal step along an undirected social edge."""

    from_user_id: str
    to_user_id: str
    edge_id: str
    weight: float
    fam_factor: float
    cost: float


class PathToPowerResult(BaseModel):
    """Minimum-cost (maximum multiplicative strength) path between two users."""

    from_id: str
    to_id: str
    hops: list[PathHop]
    total_cost: float
    total_strength: float


def compute_path_to_power(
    world: WorldData,
    neporank_result: NepoRankResult,
    from_id: str,
    to_id: str,
) -> PathToPowerResult | None:
    """Find the multiplicatively strongest simple social path over -ln(max(w, eps))."""
    user_ids = {u.id for u in world.users}
    if from_id not in user_ids or to_id not in user_ids:
        return None

    if from_id == to_id:
        return PathToPowerResult(
            from_id=from_id,
            to_id=to_id,
            hops=[],
            total_cost=0.0,
            total_strength=1.0,
        )

    adj: dict[str, list[tuple[str, str, float, float, float]]] = {}
    has_negative_cost = False
    for edge in world.edges:
        bd = neporank_result.edge_weights.get(edge.id)
        if bd is None:
            continue
        cost = -math.log(max(bd.weight, PATH_EPSILON))
        if cost < 0.0:
            has_negative_cost = True
        adj.setdefault(edge.user_a, []).append((edge.user_b, edge.id, bd.weight, bd.fam_factor, cost))
        adj.setdefault(edge.user_b, []).append((edge.user_a, edge.id, bd.weight, bd.fam_factor, cost))

    # When all edge costs >= 0 (w <= 1), standard single-pop Dijkstra is exact.
    # When strong family edges produce w > 1 (cost < 0), forbid revisiting nodes on the
    # active path to prevent negative 2-cycles while bounding pops per node.
    max_pops = 8 if has_negative_cost else 1
    pops: dict[str, int] = {}
    best_dist: dict[str, float] = {from_id: 0.0}
    best_target_hops: list[PathHop] | None = None
    best_target_cost = math.inf

    # Heap entries: (cost, node, hops_tuple, visited_frozenset)
    heap: list[tuple[float, str, tuple[PathHop, ...], frozenset[str]]] = [
        (0.0, from_id, (), frozenset({from_id}))
    ]

    while heap:
        cur_cost, cur_node, cur_hops, cur_visited = heapq.heappop(heap)
        if not has_negative_cost and cur_node == to_id:
            best_target_hops = list(cur_hops)
            break

        node_pops = pops.get(cur_node, 0)
        if node_pops >= max_pops:
            continue
        pops[cur_node] = node_pops + 1

        if cur_node == to_id:
            if cur_cost < best_target_cost:
                best_target_cost = cur_cost
                best_target_hops = list(cur_hops)
            continue

        for neighbor, edge_id, weight, fam_factor, edge_cost in adj.get(cur_node, ()):
            if neighbor in cur_visited:
                continue
            nxt_cost = cur_cost + edge_cost
            if nxt_cost < best_dist.get(neighbor, math.inf):
                best_dist[neighbor] = nxt_cost
                hop = PathHop(
                    from_user_id=cur_node,
                    to_user_id=neighbor,
                    edge_id=edge_id,
                    weight=weight,
                    fam_factor=fam_factor,
                    cost=edge_cost,
                )
                heapq.heappush(
                    heap,
                    (nxt_cost, neighbor, cur_hops + (hop,), cur_visited | {neighbor}),
                )

    if best_target_hops is None:
        return None

    total_cost = sum(h.cost for h in best_target_hops)
    total_strength = 1.0
    for hop in best_target_hops:
        total_strength *= hop.weight

    return PathToPowerResult(
        from_id=from_id,
        to_id=to_id,
        hops=best_target_hops,
        total_cost=total_cost,
        total_strength=total_strength,
    )
