"""Direct messaging, thread listing, and live rot-healing message endpoints."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.engine.gemini_analyzer import analyze_thread_fallback
from app.engine.narratives import narrate_edge_relationship
from app.models.api import (
    MessageItem,
    MessageThreadDetailInspectorResponse,
    MessageThreadDetailPublicResponse,
    MessageThreadSummaryInspector,
    MessageThreadSummaryPublic,
    MessageThreadsInspectorResponse,
    MessageThreadsPublicResponse,
    SendMessageInspectorResponse,
    SendMessagePublicResponse,
    SendMessageRequest,
)
from app.models.domain import FamilyStatus, Message, SocialEdge
from app.state import WorldState, get_world_state, pair_key

router = APIRouter(prefix="/api/messages", tags=["messages"])


def _is_verified_family(edge: SocialEdge) -> bool:
    return (
        edge.family_status == FamilyStatus.VERIFIED
        and edge.family_subtype is not None
        and not edge.is_divorced
    )


def _preview_text(content: str, max_len: int = 120) -> str:
    cleaned = " ".join(content.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 3].rstrip() + "..."


def _next_id(prefix: str, existing_ids: set[str], start: int) -> str:
    idx = start
    while True:
        candidate = f"{prefix}_{idx:04d}"
        if candidate not in existing_ids:
            return candidate
        idx += 1


def _serialize_message(state: WorldState, msg: Message) -> MessageItem:
    sender = state.users_by_id.get(msg.sender_id)
    sender_name = sender.name if sender is not None else msg.sender_id
    return MessageItem(
        id=msg.id,
        sender_id=msg.sender_id,
        sender_name=sender_name,
        recipient_id=msg.recipient_id,
        content=msg.content,
        timestamp=msg.timestamp,
    )


@router.get("/threads", response_model=None)
def list_threads(
    user_id: str = Query(...),
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> MessageThreadsPublicResponse | MessageThreadsInspectorResponse:
    """Return all conversation threads for `user_id`, sorted by most recent message descending."""
    state.require_user(user_id)

    rows: list[tuple[int, float, str, dict]] = []
    for edge in state.edges_by_user.get(user_id, []):
        partner_id = edge.user_b if edge.user_a == user_id else edge.user_a
        partner = state.users_by_id.get(partner_id)
        if partner is None:
            continue

        partner_company = (
            state.companies_by_id.get(partner.company_id) if partner.company_id else None
        )
        edge_msgs = state.messages_by_pair.get(pair_key(edge.user_a, edge.user_b), [])
        bd = state.neporank.edge_weights.get(edge.id)
        ta = state.thread_analyses.get(edge.id)
        rel_label = narrate_edge_relationship(
            edge,
            breakdown=bd,
            thread_analysis_label=ta.relationship_label if ta else None,
        )

        if edge_msgs:
            last_msg = max(edge_msgs, key=lambda m: (m.timestamp, m.id))
            last_preview = _preview_text(last_msg.content)
            last_at = last_msg.timestamp
            has_msg_order = 0
            sort_ts = last_msg.timestamp.timestamp()
        else:
            last_preview = ""
            last_at = None
            has_msg_order = 1
            sort_ts = edge.created_at.timestamp()

        rows.append(
            (
                has_msg_order,
                -sort_ts,
                edge.id,
                {
                    "edge_id": edge.id,
                    "partner_id": partner.id,
                    "partner_name": partner.name,
                    "partner_title": partner.title,
                    "partner_company": partner_company.name if partner_company else None,
                    "relationship_label": rel_label,
                    "last_message_preview": last_preview,
                    "last_message_at": last_at,
                    "message_count": len(edge_msgs),
                    "is_rotting": bd.is_rotting if bd is not None else False,
                    "is_verified_family": _is_verified_family(edge),
                    "edge_strength": bd.weight if bd is not None else 0.0,
                    "fam_factor": bd.fam_factor if bd is not None else 1.0,
                    "sentiment_polarity": (
                        bd.raw_sentiment
                        if bd is not None
                        else (ta.sentiment_polarity if ta is not None else 0.0)
                    ),
                    "formality_a_to_b": (
                        bd.raw_formality_a_to_b
                        if bd is not None
                        else (ta.formality_a_to_b if ta is not None else 0.5)
                    ),
                    "formality_b_to_a": (
                        bd.raw_formality_b_to_a
                        if bd is not None
                        else (ta.formality_b_to_a if ta is not None else 0.5)
                    ),
                    "reciprocity_ratio": bd.raw_reciprocity if bd is not None else 0.0,
                },
            )
        )

    rows.sort(key=lambda item: (item[0], item[1], item[2]))

    if inspector:
        insp_threads = [
            MessageThreadSummaryInspector(
                edge_id=row["edge_id"],
                partner_id=row["partner_id"],
                partner_name=row["partner_name"],
                partner_title=row["partner_title"],
                partner_company=row["partner_company"],
                relationship_label=row["relationship_label"],
                last_message_preview=row["last_message_preview"],
                last_message_at=row["last_message_at"],
                message_count=row["message_count"],
                is_rotting=row["is_rotting"],
                is_verified_family=row["is_verified_family"],
                edge_strength=row["edge_strength"],
                fam_factor=row["fam_factor"],
                sentiment_polarity=row["sentiment_polarity"],
                formality_a_to_b=row["formality_a_to_b"],
                formality_b_to_a=row["formality_b_to_a"],
                reciprocity_ratio=row["reciprocity_ratio"],
            )
            for _, _, _, row in rows
        ]
        return MessageThreadsInspectorResponse(user_id=user_id, threads=insp_threads)

    pub_threads = [
        MessageThreadSummaryPublic(
            edge_id=row["edge_id"],
            partner_id=row["partner_id"],
            partner_name=row["partner_name"],
            partner_title=row["partner_title"],
            partner_company=row["partner_company"],
            relationship_label=row["relationship_label"],
            last_message_preview=row["last_message_preview"],
            last_message_at=row["last_message_at"],
            message_count=row["message_count"],
            is_rotting=row["is_rotting"],
            is_verified_family=row["is_verified_family"],
        )
        for _, _, _, row in rows
    ]
    return MessageThreadsPublicResponse(user_id=user_id, threads=pub_threads)


@router.get("/threads/{edge_id}", response_model=None)
def get_thread_detail(
    edge_id: str,
    user_id: str = Query(...),
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> MessageThreadDetailPublicResponse | MessageThreadDetailInspectorResponse:
    """Return full chronological message history for an edge thread accessible to `user_id`."""
    state.require_user(user_id)
    edge = state.edges_by_id.get(edge_id)
    if edge is None:
        raise HTTPException(status_code=404, detail=f"Edge {edge_id!r} not found.")
    if user_id not in (edge.user_a, edge.user_b):
        raise HTTPException(
            status_code=403,
            detail="User is not a participant in this conversation thread.",
        )

    partner_id = edge.user_b if edge.user_a == user_id else edge.user_a
    partner = state.require_user(partner_id)
    partner_company = (
        state.companies_by_id.get(partner.company_id) if partner.company_id else None
    )

    edge_msgs = sorted(
        state.messages_by_pair.get(pair_key(edge.user_a, edge.user_b), []),
        key=lambda m: (m.timestamp, m.id),
    )
    serialized_msgs = [_serialize_message(state, m) for m in edge_msgs]

    bd = state.neporank.edge_weights.get(edge.id)
    ta = state.thread_analyses.get(edge.id)
    rel_label = narrate_edge_relationship(
        edge,
        breakdown=bd,
        thread_analysis_label=ta.relationship_label if ta else None,
    )
    is_rotting = bd.is_rotting if bd is not None else False
    is_verified_family = _is_verified_family(edge)

    if inspector and bd is not None:
        return MessageThreadDetailInspectorResponse(
            edge_id=edge.id,
            user_id=user_id,
            partner_id=partner.id,
            partner_name=partner.name,
            partner_title=partner.title,
            partner_company=partner_company.name if partner_company else None,
            relationship_label=rel_label,
            is_rotting=is_rotting,
            is_verified_family=is_verified_family,
            messages=serialized_msgs,
            edge_strength=bd.weight,
            weight_breakdown=bd,
        )

    return MessageThreadDetailPublicResponse(
        edge_id=edge.id,
        user_id=user_id,
        partner_id=partner.id,
        partner_name=partner.name,
        partner_title=partner.title,
        partner_company=partner_company.name if partner_company else None,
        relationship_label=rel_label,
        is_rotting=is_rotting,
        is_verified_family=is_verified_family,
        messages=serialized_msgs,
    )


@router.post("/send", response_model=None)
def send_message(
    payload: SendMessageRequest,
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> SendMessagePublicResponse | SendMessageInspectorResponse:
    """Append a live message along an existing or new edge, heal rot, and recompute NepoRank."""
    state.require_user(payload.sender_id)
    state.require_user(payload.recipient_id)
    if payload.sender_id == payload.recipient_id:
        raise HTTPException(status_code=400, detail="Cannot send a direct message to yourself.")

    cleaned_content = payload.content.strip()
    if not cleaned_content:
        raise HTTPException(status_code=400, detail="Message content must not be empty.")

    pk = pair_key(payload.sender_id, payload.recipient_id)
    edge = state.edges_by_pair.get(pk)
    if edge is not None:
        bd_before = state.neporank.edge_weights.get(edge.id)
        edge_strength_before = bd_before.weight if bd_before is not None else 0.0
    else:
        edge_strength_before = 0.0
        new_edge_id = _next_id("edge_live", set(state.edges_by_id.keys()), len(state.world.edges) + 1)
        edge = SocialEdge(
            id=new_edge_id,
            user_a=pk[0],
            user_b=pk[1],
            relationship_label="new connection",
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
        msg_ts = max(state.world.reference_time, latest_ts + timedelta(minutes=1))
    else:
        msg_ts = state.world.reference_time

    existing_msg_ids = {m.id for m in state.world.messages}
    new_msg_id = _next_id("msg_live", existing_msg_ids, len(state.world.messages) + 1)
    new_msg = Message(
        id=new_msg_id,
        sender_id=payload.sender_id,
        recipient_id=payload.recipient_id,
        content=cleaned_content,
        timestamp=msg_ts,
    )
    state.world.messages.append(new_msg)
    state._rebuild_indexes()

    updated_msgs = state.messages_by_pair.get(pk, [])
    state.thread_analyses[edge.id] = analyze_thread_fallback(edge, updated_msgs)
    state.recompute()

    bd_after = state.neporank.edge_weights.get(edge.id)
    is_rotting = bd_after.is_rotting if bd_after is not None else False
    edge_strength_after = bd_after.weight if bd_after is not None else 0.0
    msg_dto = _serialize_message(state, new_msg)

    if inspector:
        return SendMessageInspectorResponse(
            edge_id=edge.id,
            message=msg_dto,
            is_rotting=is_rotting,
            edge_strength_before=edge_strength_before,
            edge_strength_after=edge_strength_after,
        )

    return SendMessagePublicResponse(
        edge_id=edge.id,
        message=msg_dto,
        is_rotting=is_rotting,
    )
