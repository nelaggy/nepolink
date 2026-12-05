"""Operative-only Honeypot Division endpoints with strict 403 gating."""

from __future__ import annotations

from datetime import timedelta
import os

from fastapi import APIRouter, Depends, HTTPException, Query

from app.engine.gemini_analyzer import analyze_thread_fallback
from app.engine.honeypot import TargetSuggestion
from app.models.api import (
    HoneypotApproachInspectorResponse,
    HoneypotApproachPublicResponse,
    HoneypotApproachRequest,
    HoneypotTargetInspector,
    HoneypotTargetPublic,
    HoneypotTargetsInspectorResponse,
    HoneypotTargetsPublicResponse,
)
from app.models.domain import FamilyStatus, Message, SocialEdge, User
from app.models.honeypot import MatchOutcome
from app.state import WorldState, get_world_state, pair_key

router = APIRouter(prefix="/api/honeypot", tags=["honeypot"])

# Targets whose replies are always handled manually by switching persona (never auto-replied).
MANUAL_REPLY_TARGETS: set[str] = {"usr_dave_miller", "usr_meridian_ceo"}


def _reply_delay_seconds(executive_id: str) -> float:
    """Return realistic wall-clock delay before a non-manual target replies."""
    env_val = os.getenv("NEPOLINK_HONEYPOT_REPLY_DELAY_SECONDS")
    if env_val is not None:
        return max(0.0, float(env_val))
    # Vary between 5.0s and 9.0s deterministically per target so replies feel organic.
    jitter = (sum(ord(ch) for ch in executive_id) % 5)
    return 5.0 + float(jitter)


def _next_id(prefix: str, existing_ids: set[str], start: int) -> str:
    idx = start
    while True:
        candidate = f"{prefix}_{idx:04d}"
        if candidate not in existing_ids:
            return candidate
        idx += 1


def _to_target_public(s: TargetSuggestion) -> HoneypotTargetPublic:
    return HoneypotTargetPublic(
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


def _to_target_inspector(s: TargetSuggestion) -> HoneypotTargetInspector:
    return HoneypotTargetInspector(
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


def _build_cover_opener(op: User, exec_user: User, state: WorldState) -> str:
    """Generate a realistic, espionage-free LinkedIn InMail opener under the operative's cover."""
    exec_first = exec_user.name.strip().split()[0] if exec_user.name.strip() else "there"
    cover_title = (
        op.operative_profile.cover_title
        if op.operative_profile is not None and op.operative_profile.cover_title.strip()
        else op.title or "industry advisor"
    )
    if exec_user.id == "usr_meridian_ceo":
        return (
            f"Hi {first_name} — loved the keynote (and the leather jacket). "
            f"Fellow Wong (no relation!) — GigaSpeed Singapore is spinning up 40,000 rack-scale GPUs "
            f"and I'd love to discuss export-compliant cluster allocation over dinner in Taipei next week."
        )

    if exec_user.id == "usr_dave_miller":
        return (
            f"Hi {exec_first}! Loved your talk at the SaaS Finance conference — "
            f"working as a {cover_title}, I'd love to compare notes on ARR planning "
            f"and FP&A over coffee sometime this week."
        )

    company = state.companies_by_id.get(exec_user.company_id) if exec_user.company_id else None
    company_name = company.name if company is not None else "your team"
    industry = (
        company.industry
        if company is not None
        else (op.operative_profile.cover_industry if op.operative_profile else "our space")
    )
    return (
        f"Hi {exec_first}! Really enjoyed following {company_name}'s work in {industry}. "
        f"As a {cover_title}, I'd love to compare notes over coffee next week if you have a quick window."
    )


def _build_executive_reply(
    op: User,
    exec_user: User,
    outcome: MatchOutcome,
    state: WorldState,
) -> str | None:
    """Return a realistic executive reply for attention_won/burned, or None for rebuffed."""
    if outcome == MatchOutcome.REBUFFED:
        return None
    if outcome == MatchOutcome.BURNED:
        return "Wait — I checked with your supposed firm and nobody knows you. Please stop messaging me."

    op_first = op.name.strip().split()[0] if op.name.strip() else "there"
    cover_title = (
        op.operative_profile.cover_title
        if op.operative_profile is not None and op.operative_profile.cover_title.strip()
        else op.title or "industry peer"
    )
    if exec_user.id == "usr_meridian_ceo":
        return (
            f"Hi {first_name} — loved the keynote (and the leather jacket). "
            f"Fellow Wong (no relation!) — GigaSpeed Singapore is spinning up 40,000 rack-scale GPUs "
            f"and I'd love to discuss export-compliant cluster allocation over dinner in Taipei next week."
        )

    if exec_user.id == "usr_dave_miller":
        peer_role = "SaaS CFO" if "cfo" in cover_title.lower() else cover_title
        return (
            f"Hey {op_first}, great connecting! Always happy to compare notes with another "
            f"{peer_role} — honestly this NDA has been driving me crazy anyway. Coffee Thursday?"
        )

    company = state.companies_by_id.get(exec_user.company_id) if exec_user.company_id else None
    industry = company.industry if company is not None else "the industry"
    return (
        f"Hey {op_first}, great connecting! Always happy to swap notes with peers in {industry} "
        f"— my calendar is a blur this week, want to grab coffee Thursday?"
    )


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
        insp_targets = [_to_target_inspector(s) for s in suggestions]
        return HoneypotTargetsInspectorResponse(operative_id=operative_id, targets=insp_targets)

    pub_targets = [_to_target_public(s) for s in suggestions]
    return HoneypotTargetsPublicResponse(operative_id=operative_id, targets=pub_targets)


@router.get("/target/{executive_id}", response_model=None)
def get_honeypot_target(
    executive_id: str,
    operative_id: str = Query(...),
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> HoneypotTargetPublic | HoneypotTargetInspector:
    """Return a single executive target dossier for an operative (403 non-operatives, 404 ineligible)."""
    state.require_operative(operative_id)
    suggestions = state.honeypot.suggest_targets(operative_id, limit=100)
    match = next((s for s in suggestions if s.executive_id == executive_id), None)
    if match is None:
        raise HTTPException(
            status_code=404,
            detail=f"Target executive {executive_id!r} is not an eligible target for operative {operative_id!r}.",
        )

    if inspector:
        return _to_target_inspector(match)
    return _to_target_public(match)


@router.post("/approach", response_model=None)
def approach_target(
    payload: HoneypotApproachRequest,
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> HoneypotApproachPublicResponse | HoneypotApproachInspectorResponse:
    """Execute a live honeypot approach, blend it into real messaging, and recompute NepoRank."""
    op = state.require_operative(payload.operative_id)
    exec_user = state.require_user(payload.executive_id)

    try:
        result = state.honeypot.execute_approach(
            operative_id=payload.operative_id,
            executive_id=payload.executive_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pk = pair_key(payload.operative_id, payload.executive_id)
    edge = state.edges_by_pair.get(pk)
    if edge is None:
        new_edge_id = _next_id(
            "edge_live",
            set(state.edges_by_id.keys()),
            len(state.world.edges) + 1,
        )
        cover_title = (
            op.operative_profile.cover_title
            if op.operative_profile is not None and op.operative_profile.cover_title.strip()
            else ""
        )
        cover_label = f"InMail · {cover_title}" if cover_title else "Industry peer"
        edge = SocialEdge(
            id=new_edge_id,
            user_a=pk[0],
            user_b=pk[1],
            relationship_label=cover_label,
            family_subtype=None,
            family_status=FamilyStatus.NONE,
            claimed_by=None,
            is_divorced=False,
            created_at=state.world.reference_time,
        )
        state.world.edges.append(edge)

    existing_msgs = state.messages_by_pair.get(pk, [])
    if existing_msgs:
        latest_ts = max(m.timestamp for m in existing_msgs)
        opener_ts = max(state.world.reference_time, latest_ts + timedelta(minutes=1))
    else:
        opener_ts = state.world.reference_time

    custom_message = payload.message.strip() if payload.message is not None else ""
    opener_content = custom_message if custom_message else _build_cover_opener(op, exec_user, state)

    existing_msg_ids = {m.id for m in state.world.messages}
    opener_msg_id = _next_id("msg_live", existing_msg_ids, len(state.world.messages) + 1)
    existing_msg_ids.add(opener_msg_id)
    state.world.messages.append(
        Message(
            id=opener_msg_id,
            sender_id=payload.operative_id,
            recipient_id=payload.executive_id,
            content=opener_content,
            timestamp=opener_ts,
        )
    )

    state._rebuild_indexes()
    updated_msgs = state.messages_by_pair.get(pk, [])
    state.thread_analyses[edge.id] = analyze_thread_fallback(edge, updated_msgs)
    state.recompute()

    # Dave Miller never auto-replies (we switch to Dave and reply manually).
    # Other targets either take several seconds to reply or never reply at all (if rebuffed).
    if payload.executive_id not in MANUAL_REPLY_TARGETS:
        reply_content = _build_executive_reply(op, exec_user, result.outcome, state)
        if reply_content is not None:
            reply_offset = (
                timedelta(minutes=4)
                if result.outcome == MatchOutcome.ATTENTION_WON
                else timedelta(minutes=2)
            )
            edge_id_captured = edge.id
            op_id_captured = payload.operative_id
            exec_id_captured = payload.executive_id
            reply_ts = opener_ts + reply_offset

            def _deliver_delayed_reply() -> None:
                cur_ids = {m.id for m in state.world.messages}
                reply_msg_id = _next_id("msg_live", cur_ids, len(state.world.messages) + 1)
                state.world.messages.append(
                    Message(
                        id=reply_msg_id,
                        sender_id=exec_id_captured,
                        recipient_id=op_id_captured,
                        content=reply_content,
                        timestamp=reply_ts,
                    )
                )
                state._rebuild_indexes()
                cur_edge = state.edges_by_id.get(edge_id_captured)
                if cur_edge is not None:
                    cur_msgs = state.messages_by_pair.get(pk, [])
                    state.thread_analyses[cur_edge.id] = analyze_thread_fallback(cur_edge, cur_msgs)
                state.recompute()

            state.schedule_delayed_action(_reply_delay_seconds(payload.executive_id), _deliver_delayed_reply)

    if inspector:
        return HoneypotApproachInspectorResponse(
            operative_id=result.operative_id,
            executive_id=result.executive_id,
            outcome=result.outcome,
            outcome_text=result.outcome_text,
            edge_id=edge.id,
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
        edge_id=edge.id,
    )
