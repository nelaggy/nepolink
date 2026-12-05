"""Operative-only Honeypot Division endpoints with strict 403 gating."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.models.api import (
    HoneypotApproachInspectorResponse,
    HoneypotApproachPublicResponse,
    HoneypotApproachRequest,
    HoneypotTargetInspector,
    HoneypotTargetPublic,
    HoneypotTargetsInspectorResponse,
    HoneypotTargetsPublicResponse,
)
from app.state import WorldState, get_world_state

router = APIRouter(prefix="/api/honeypot", tags=["honeypot"])


@router.get("/targets", response_model=None)
def get_honeypot_targets(
    operative_id: str = Query(...),
    limit: int = Query(default=20, ge=1, le=100),
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> HoneypotTargetsPublicResponse | HoneypotTargetsInspectorResponse:
    """Return industry-compatible executive targets for an operative (403 for non-operatives)."""
    state.require_operative(operative_id)
    suggestions = state.honeypot.suggest_targets(operative_id, limit=limit)

    if inspector:
        insp_targets = [
            HoneypotTargetInspector(
                executive_id=s.executive_id,
                name=s.name,
                title=s.title,
                company_id=s.company_id,
                company_name=s.company_name,
                industry=s.industry,
                prospect=s.prospect,
                dossier_summary=s.dossier_summary,
                dossier_bullets=s.dossier_bullets,
                operative_elo=s.operative_elo,
                target_elo=s.target_elo,
                expected_win_prob=s.expected_win_prob,
                k_stakes=s.k_stakes,
                pairing_prob=s.pairing_prob,
                approach_difficulty_score=s.approach_difficulty_score,
                industry_sim=s.industry_sim,
            )
            for s in suggestions
        ]
        return HoneypotTargetsInspectorResponse(operative_id=operative_id, targets=insp_targets)

    pub_targets = [
        HoneypotTargetPublic(
            executive_id=s.executive_id,
            name=s.name,
            title=s.title,
            company_id=s.company_id,
            company_name=s.company_name,
            industry=s.industry,
            prospect=s.prospect,
            dossier_summary=s.dossier_summary,
            dossier_bullets=s.dossier_bullets,
        )
        for s in suggestions
    ]
    return HoneypotTargetsPublicResponse(operative_id=operative_id, targets=pub_targets)


@router.post("/approach", response_model=None)
def approach_target(
    payload: HoneypotApproachRequest,
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> HoneypotApproachPublicResponse | HoneypotApproachInspectorResponse:
    """Execute a live honeypot approach (403 for non-operatives, 400 on industry mismatch)."""
    state.require_operative(payload.operative_id)
    state.require_user(payload.executive_id)

    try:
        result = state.honeypot.execute_approach(
            operative_id=payload.operative_id,
            executive_id=payload.executive_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if inspector:
        return HoneypotApproachInspectorResponse(
            operative_id=result.operative_id,
            executive_id=result.executive_id,
            outcome=result.outcome,
            outcome_text=result.outcome_text,
            elo_delta_op=result.elo_delta_op,
            elo_delta_exec=result.elo_delta_exec,
            k_used=result.k_used,
            operative_elo_after=result.operative_elo_after,
            executive_elo_after=result.executive_elo_after,
            ledger_entry=result.match_event,
        )

    return HoneypotApproachPublicResponse(
        operative_id=result.operative_id,
        executive_id=result.executive_id,
        outcome=result.outcome,
        outcome_text=result.outcome_text,
    )
