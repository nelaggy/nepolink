"""Account switcher and persona context endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.models.api import (
    AccountInspector,
    AccountPublic,
    AccountsInspectorResponse,
    AccountsPublicResponse,
)
from app.models.domain import User
from app.state import DEMO_HERO_IDS, WorldState, get_world_state

router = APIRouter(prefix="/api", tags=["accounts"])


def _ordered_accounts(state: WorldState, include_all: bool) -> list[User]:
    heroes = [state.users_by_id[uid] for uid in DEMO_HERO_IDS if uid in state.users_by_id]
    if not include_all:
        return heroes
    hero_set = set(DEMO_HERO_IDS)
    others = [u for u in state.world.users if u.id not in hero_set]
    return heroes + others


@router.get("/accounts", response_model=None)
def list_accounts(
    inspector: bool = Query(default=False),
    include_all: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> AccountsPublicResponse | AccountsInspectorResponse:
    """Return switchable demo personas (score-free by default; NepoScore/Elo in inspector)."""
    users = _ordered_accounts(state, include_all=include_all)

    if inspector:
        insp_accounts: list[AccountInspector] = []
        for user in users:
            company = state.companies_by_id.get(user.company_id) if user.company_id else None
            insp_accounts.append(
                AccountInspector(
                    id=user.id,
                    name=user.name,
                    role=user.title,
                    title=user.title,
                    company_id=user.company_id,
                    company=company.name if company else None,
                    is_operative=user.is_operative,
                    certified_nepo=state.neporank.certified_nepo.get(user.id, False),
                    nepo_score=state.neporank.nepo_scores.get(user.id, 0.0),
                    elo=state.honeypot.ratings.get(user.id),
                )
            )
        return AccountsInspectorResponse(accounts=insp_accounts)

    pub_accounts: list[AccountPublic] = []
    for user in users:
        company = state.companies_by_id.get(user.company_id) if user.company_id else None
        pub_accounts.append(
            AccountPublic(
                id=user.id,
                name=user.name,
                role=user.title,
                title=user.title,
                company_id=user.company_id,
                company=company.name if company else None,
                is_operative=user.is_operative,
                certified_nepo=state.neporank.certified_nepo.get(user.id, False),
            )
        )
    return AccountsPublicResponse(accounts=pub_accounts)
