"""Inspector-mode telemetry endpoints: force graph, Path to Power, Elo ledger, and reset."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.config import GEMINI_API_KEY
from app.engine.gemini_analyzer import analyze_thread
from app.engine.narratives import narrate_edge_relationship
from app.engine.path_to_power import compute_path_to_power
from app.models.api import (
    AnalyzeThreadRequest,
    AnalyzeThreadResponse,
    InspectorGraphEdge,
    InspectorGraphNode,
    InspectorGraphResponse,
    InspectorLedgerResponse,
    InspectorPathHop,
    InspectorPathResponse,
    InspectorResetResponse,
)
from app.models.domain import FamilyStatus
from app.state import WorldState, get_world_state, pair_key

router = APIRouter(prefix="/api/inspector", tags=["inspector"])


@router.get("/graph", response_model=InspectorGraphResponse)
def get_inspector_graph(
    user_id: str | None = Query(default=None),
    state: WorldState = Depends(get_world_state),
) -> InspectorGraphResponse:
    """Return full weighted social/family graph for d3-force visualization."""
    if user_id is not None:
        state.require_user(user_id)

    nodes: list[InspectorGraphNode] = []
    for user in state.world.users:
        company = state.companies_by_id.get(user.company_id) if user.company_id else None
        within_influence: float | None = None
        if user.company_id is not None and not user.is_operative:
            within_influence = state.company_influence.get(user.company_id, {}).get(user.id)

        nodes.append(
            InspectorGraphNode(
                id=user.id,
                name=user.name,
                title=user.title,
                company_id=user.company_id,
                company_name=company.name if company else None,
                level=user.level,
                certified_nepo=state.neporank.certified_nepo.get(user.id, False),
                nepo_score=state.neporank.nepo_scores.get(user.id, 0.0),
                global_rank=state.global_rank_by_user.get(user.id, 1),
                is_operative=user.is_operative,
                within_company_influence=within_influence,
                elo=state.honeypot.ratings.get(user.id),
            )
        )

    edges: list[InspectorGraphEdge] = []
    for edge in state.world.edges:
        bd = state.neporank.edge_weights.get(edge.id)
        if bd is None:
            continue
        ta = state.thread_analyses.get(edge.id)
        rel_label = narrate_edge_relationship(
            edge,
            breakdown=bd,
            thread_analysis_label=ta.relationship_label if ta else None,
        )
        is_verified_family = (
            edge.family_status == FamilyStatus.VERIFIED
            and edge.family_subtype is not None
            and not edge.is_divorced
        )
        is_unverified_family = edge.family_status == FamilyStatus.UNVERIFIED
        edges.append(
            InspectorGraphEdge(
                id=edge.id,
                source=edge.user_a,
                target=edge.user_b,
                relationship_label=rel_label,
                family_status=edge.family_status.value,
                family_subtype=edge.family_subtype.value if edge.family_subtype else None,
                is_verified_family=is_verified_family,
                is_unverified_family=is_unverified_family,
                is_divorced=edge.is_divorced,
                is_rotting=bd.is_rotting,
                silent_days=bd.silent_days,
                fam_factor=bd.fam_factor,
                edge_strength=bd.weight,
                weight_breakdown=bd,
            )
        )

    return InspectorGraphResponse(focus_user_id=user_id, nodes=nodes, edges=edges)


@router.get("/path", response_model=InspectorPathResponse)
def get_path_to_power(
    from_id: str = Query(...),
    to_id: str = Query(...),
    state: WorldState = Depends(get_world_state),
) -> InspectorPathResponse:
    """Compute shortest weighted Path to Power (-ln(w)) between two users."""
    state.require_user(from_id)
    state.require_user(to_id)

    result = compute_path_to_power(state.world, state.neporank, from_id=from_id, to_id=to_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No connected path found from {from_id!r} to {to_id!r}.",
        )

    hops: list[InspectorPathHop] = []
    for hop in result.hops:
        from_user = state.users_by_id[hop.from_user_id]
        to_user = state.users_by_id[hop.to_user_id]
        edge = state.edges_by_id.get(hop.edge_id)
        bd = state.neporank.edge_weights.get(hop.edge_id)
        ta = state.thread_analyses.get(hop.edge_id)
        rel_label = (
            narrate_edge_relationship(
                edge,
                breakdown=bd,
                thread_analysis_label=ta.relationship_label if ta else None,
            )
            if edge is not None
            else "connection"
        )
        hops.append(
            InspectorPathHop(
                from_user_id=hop.from_user_id,
                to_user_id=hop.to_user_id,
                from_name=from_user.name,
                to_name=to_user.name,
                edge_id=hop.edge_id,
                relationship_label=rel_label,
                weight=hop.weight,
                fam_factor=hop.fam_factor,
                cost=hop.cost,
            )
        )

    return InspectorPathResponse(
        from_id=result.from_id,
        to_id=result.to_id,
        hops=hops,
        total_cost=result.total_cost,
        total_strength=result.total_strength,
    )


@router.get("/ledger", response_model=InspectorLedgerResponse)
def get_inspector_ledger(
    state: WorldState = Depends(get_world_state),
) -> InspectorLedgerResponse:
    """Return the full canonical zero-sum Elo match ledger and current ratings."""
    return InspectorLedgerResponse(
        entries=state.honeypot.ledger,
        ratings=state.honeypot.ratings,
    )


@router.post("/reset", response_model=InspectorResetResponse)
def reset_world_state(
    state: WorldState = Depends(get_world_state),
) -> InspectorResetResponse:
    """Reset the live in-memory world, NepoRank, and Honeypot ledger to initial seeded state."""
    state.reset()
    return InspectorResetResponse(
        status="reset",
        seed=state.seed,
        ledger_count=len(state.honeypot.ledger),
    )


@router.post("/analyze-thread", response_model=AnalyzeThreadResponse)
def reanalyze_thread(
    payload: AnalyzeThreadRequest,
    state: WorldState = Depends(get_world_state),
) -> AnalyzeThreadResponse:
    """Live re-analysis of an edge's message thread via Gemini (or deterministic fallback)."""
    edge = state.edges_by_id.get(payload.edge_id)
    if edge is None:
        raise HTTPException(status_code=404, detail=f"Edge {payload.edge_id!r} not found.")

    msgs = state.messages_by_pair.get(pair_key(edge.user_a, edge.user_b), [])
    api_key = GEMINI_API_KEY.strip() or None
    analysis = analyze_thread(edge, msgs, api_key=api_key)
    state.thread_analyses[edge.id] = analysis
    state.recompute()

    bd = state.neporank.edge_weights.get(edge.id)
    return AnalyzeThreadResponse(
        analysis=analysis,
        edge_strength=bd.weight if bd is not None else 0.0,
    )
