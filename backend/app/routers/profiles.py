"""User profile, Certified Nepo badge, and family claim confirmation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.engine.narratives import narrate_edge_relationship
from app.models.api import (
    FamilyConfirmInspectorResponse,
    FamilyConfirmPublicResponse,
    FamilyConfirmRequest,
    PendingFamilyClaimPublic,
    ProfileConnectionInspector,
    ProfileConnectionPublic,
    ProfileInspectorResponse,
    ProfilePublicResponse,
)
from app.models.domain import FamilyStatus
from app.state import WorldState, get_world_state

router = APIRouter(prefix="/api", tags=["profiles"])


@router.get("/profiles/{user_id}", response_model=None)
def get_profile(
    user_id: str,
    viewer_id: str | None = Query(default=None),
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> ProfilePublicResponse | ProfileInspectorResponse:
    """Return user profile with connections and pending family claims (never skills or espionage data)."""
    user = state.require_user(user_id)
    if viewer_id is not None:
        state.require_user(viewer_id)

    company = state.companies_by_id.get(user.company_id) if user.company_id else None
    certified = state.neporank.certified_nepo.get(user.id, False)

    conn_rows: list[tuple[float, str, dict]] = []
    pending_claims: list[PendingFamilyClaimPublic] = []

    show_pending = viewer_id is None or viewer_id == user_id

    for edge in state.edges_by_user.get(user_id, []):
        other_id = edge.user_b if edge.user_a == user_id else edge.user_a
        other_user = state.users_by_id.get(other_id)
        if other_user is None:
            continue

        bd = state.neporank.edge_weights.get(edge.id)
        if bd is None:
            continue

        ta = state.thread_analyses.get(edge.id)
        rel_label = narrate_edge_relationship(
            edge,
            breakdown=bd,
            thread_analysis_label=ta.relationship_label if ta else None,
        )
        other_company = (
            state.companies_by_id.get(other_user.company_id) if other_user.company_id else None
        )

        conn_rows.append(
            (
                -bd.weight,
                other_id,
                {
                    "edge_id": edge.id,
                    "user_id": other_id,
                    "name": other_user.name,
                    "title": other_user.title,
                    "company_name": other_company.name if other_company else None,
                    "relationship_label": rel_label,
                    "family_status": edge.family_status.value,
                    "family_subtype": edge.family_subtype.value if edge.family_subtype else None,
                    "certified_nepo": state.neporank.certified_nepo.get(other_id, False),
                    "is_rotting": bd.is_rotting,
                    "edge_strength": bd.weight,
                    "fam_factor": bd.fam_factor,
                    "weight_breakdown": bd,
                },
            )
        )

        if (
            show_pending
            and edge.family_status == FamilyStatus.UNVERIFIED
            and edge.claimed_by != user_id
        ):
            claimant_id = edge.claimed_by or other_id
            claimant = state.users_by_id.get(claimant_id, other_user)
            claim_label = rel_label if "unverified" in rel_label.lower() else f"{rel_label}, unverified"
            pending_claims.append(
                PendingFamilyClaimPublic(
                    edge_id=edge.id,
                    claimant_id=claimant.id,
                    claimant_name=claimant.name,
                    claimant_title=claimant.title,
                    family_subtype=edge.family_subtype.value if edge.family_subtype else None,
                    relationship_label=claim_label,
                )
            )

    conn_rows.sort(key=lambda item: (item[0], item[1]))
    pending_claims.sort(key=lambda claim: claim.claimant_id)

    if inspector:
        within_influence: float | None = None
        if user.company_id is not None and not user.is_operative:
            within_influence = state.company_influence.get(user.company_id, {}).get(user.id)

        insp_conns = [
            ProfileConnectionInspector(
                edge_id=row["edge_id"],
                user_id=row["user_id"],
                name=row["name"],
                title=row["title"],
                company_name=row["company_name"],
                relationship_label=row["relationship_label"],
                family_status=row["family_status"],
                family_subtype=row["family_subtype"],
                certified_nepo=row["certified_nepo"],
                is_rotting=row["is_rotting"],
                edge_strength=row["edge_strength"],
                fam_factor=row["fam_factor"],
                weight_breakdown=row["weight_breakdown"],
            )
            for _, _, row in conn_rows
        ]
        return ProfileInspectorResponse(
            id=user.id,
            name=user.name,
            title=user.title,
            company_id=user.company_id,
            company_name=company.name if company else None,
            certified_nepo=certified,
            connections=insp_conns,
            pending_family_claims=pending_claims,
            nepo_score=state.neporank.nepo_scores.get(user.id, 0.0),
            global_rank=state.global_rank_by_user.get(user.id, 1),
            within_company_influence=within_influence,
        )

    pub_conns = [
        ProfileConnectionPublic(
            edge_id=row["edge_id"],
            user_id=row["user_id"],
            name=row["name"],
            title=row["title"],
            company_name=row["company_name"],
            relationship_label=row["relationship_label"],
            family_status=row["family_status"],
            family_subtype=row["family_subtype"],
            certified_nepo=row["certified_nepo"],
            is_rotting=row["is_rotting"],
        )
        for _, _, row in conn_rows
    ]
    return ProfilePublicResponse(
        id=user.id,
        name=user.name,
        title=user.title,
        company_id=user.company_id,
        company_name=company.name if company else None,
        certified_nepo=certified,
        connections=pub_conns,
        pending_family_claims=pending_claims,
    )


@router.post("/family/confirm", response_model=None)
def confirm_family_claim(
    payload: FamilyConfirmRequest,
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> FamilyConfirmPublicResponse | FamilyConfirmInspectorResponse:
    """Confirm or reject an unverified family claim and recompute NepoRank live."""
    state.require_user(payload.user_id)
    edge = state.edges_by_id.get(payload.edge_id)
    if edge is None:
        raise HTTPException(status_code=404, detail=f"Edge {payload.edge_id!r} not found.")
    if payload.user_id not in (edge.user_a, edge.user_b):
        raise HTTPException(status_code=403, detail="User is not a participant on this edge.")
    if edge.family_subtype is None:
        raise HTTPException(status_code=400, detail="Edge is not a family relationship claim.")

    bd_before = state.neporank.edge_weights.get(edge.id)
    fam_factor_before = bd_before.fam_factor if bd_before is not None else 1.0
    nepo_before = state.neporank.nepo_scores.get(payload.user_id, 0.0)

    edge.family_status = FamilyStatus.VERIFIED if payload.confirm else FamilyStatus.REJECTED
    state.recompute()

    bd_after = state.neporank.edge_weights.get(edge.id)
    fam_factor_after = bd_after.fam_factor if bd_after is not None else 1.0
    nepo_after = state.neporank.nepo_scores.get(payload.user_id, 0.0)
    ta = state.thread_analyses.get(edge.id)
    rel_label = narrate_edge_relationship(
        edge,
        breakdown=bd_after,
        thread_analysis_label=ta.relationship_label if ta else None,
    )
    certified = state.neporank.certified_nepo.get(payload.user_id, False)

    if inspector:
        return FamilyConfirmInspectorResponse(
            edge_id=edge.id,
            user_id=payload.user_id,
            family_status=edge.family_status.value,
            certified_nepo=certified,
            relationship_label=rel_label,
            fam_factor_before=fam_factor_before,
            fam_factor_after=fam_factor_after,
            nepo_score_before=nepo_before,
            nepo_score_after=nepo_after,
            nepo_score_delta=nepo_after - nepo_before,
        )

    return FamilyConfirmPublicResponse(
        edge_id=edge.id,
        user_id=payload.user_id,
        family_status=edge.family_status.value,
        certified_nepo=certified,
        relationship_label=rel_label,
    )
