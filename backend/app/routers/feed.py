"""Strength-sorted social feed and qualitative relationship-rot nudge endpoints."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.engine.narratives import narrate_edge_relationship, narrate_rot_nudge
from app.engine.neporank import EdgeWeightBreakdown
from app.models.api import (
    CreateFeedPostRequest,
    FeedInspectorResponse,
    FeedPostInspector,
    FeedPostPublic,
    FeedPublicResponse,
    RotNudgePublic,
)
from app.models.domain import Post
from app.state import WorldState, get_world_state, pair_key

router = APIRouter(prefix="/api", tags=["feed"])


def _build_rot_nudges(state: WorldState, user_id: str) -> list[RotNudgePublic]:
    nudge_items: list[tuple[float, str, RotNudgePublic]] = []
    for edge_id in state.neporank.rotting_edges.get(user_id, []):
        edge = state.edges_by_id.get(edge_id)
        if edge is None:
            continue
        other_id = edge.user_b if edge.user_a == user_id else edge.user_a
        other_user = state.users_by_id.get(other_id)
        if other_user is None:
            continue

        edge_msgs = state.messages_by_pair.get(pair_key(edge.user_a, edge.user_b), [])
        last_contact = max((m.timestamp for m in edge_msgs), default=edge.created_at)
        bd = state.neporank.edge_weights.get(edge_id)
        silent_days = bd.silent_days if bd is not None else 0.0
        company = state.companies_by_id.get(other_user.company_id) if other_user.company_id else None

        nudge_items.append(
            (
                -silent_days,
                other_user.id,
                RotNudgePublic(
                    edge_id=edge_id,
                    user_id=other_user.id,
                    name=other_user.name,
                    title=other_user.title,
                    company=company.name if company else None,
                    prompt=narrate_rot_nudge(other_user, last_contact),
                ),
            )
        )

    nudge_items.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in nudge_items]


@router.get("/feed", response_model=None)
def get_feed(
    user_id: str = Query(...),
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> FeedPublicResponse | FeedInspectorResponse:
    """Return strength-sorted feed posts and rot nudges for `user_id`."""
    state.require_user(user_id)
    rot_nudges = _build_rot_nudges(state, user_id)

    ranked_rows: list[tuple[float, float, str, dict]] = []
    for post in state.world.posts:
        author = state.users_by_id.get(post.author_id)
        if author is None:
            continue
        author_company = state.companies_by_id.get(author.company_id) if author.company_id else None

        breakdown: EdgeWeightBreakdown | None = None
        if post.author_id == user_id:
            edge_strength = 1.0
            relationship_tag = "you"
        else:
            edge = state.edges_by_pair.get(pair_key(user_id, post.author_id))
            if edge is not None:
                breakdown = state.neporank.edge_weights.get(edge.id)
                edge_strength = breakdown.weight if breakdown is not None else 0.0
                ta = state.thread_analyses.get(edge.id)
                relationship_tag = narrate_edge_relationship(
                    edge,
                    breakdown=breakdown,
                    thread_analysis_label=ta.relationship_label if ta else None,
                )
            else:
                edge_strength = 0.0
                relationship_tag = "outside your network"

        ranked_rows.append(
            (
                -edge_strength,
                -post.timestamp.timestamp(),
                post.id,
                {
                    "id": post.id,
                    "author_id": author.id,
                    "author_name": author.name,
                    "author_title": author.title,
                    "author_company": author_company.name if author_company else None,
                    "author_certified_nepo": state.neporank.certified_nepo.get(author.id, False),
                    "content": post.content,
                    "timestamp": post.timestamp,
                    "relationship_tag": relationship_tag,
                    "edge_strength": edge_strength,
                    "weight_breakdown": breakdown,
                },
            )
        )

    ranked_rows.sort(key=lambda item: (item[0], item[1], item[2]))

    if inspector:
        insp_posts = [
            FeedPostInspector(
                id=row["id"],
                author_id=row["author_id"],
                author_name=row["author_name"],
                author_title=row["author_title"],
                author_company=row["author_company"],
                author_certified_nepo=row["author_certified_nepo"],
                content=row["content"],
                timestamp=row["timestamp"],
                relationship_tag=row["relationship_tag"],
                rank_position=rank_pos,
                edge_strength=row["edge_strength"],
                weight_breakdown=row["weight_breakdown"],
            )
            for rank_pos, (_, _, _, row) in enumerate(ranked_rows, start=1)
        ]
        return FeedInspectorResponse(user_id=user_id, posts=insp_posts, rot_nudges=rot_nudges)

    pub_posts = [
        FeedPostPublic(
            id=row["id"],
            author_id=row["author_id"],
            author_name=row["author_name"],
            author_title=row["author_title"],
            author_company=row["author_company"],
            author_certified_nepo=row["author_certified_nepo"],
            content=row["content"],
            timestamp=row["timestamp"],
            relationship_tag=row["relationship_tag"],
        )
        for _, _, _, row in ranked_rows
    ]
    return FeedPublicResponse(user_id=user_id, posts=pub_posts, rot_nudges=rot_nudges)


@router.post("/feed/posts", response_model=None)
def create_feed_post(
    payload: CreateFeedPostRequest,
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> FeedPostPublic | FeedPostInspector:
    """Publish a new social feed post authored by `author_id`."""
    author = state.require_user(payload.author_id)
    cleaned_content = payload.content.strip()
    if not cleaned_content:
        raise HTTPException(status_code=400, detail="Post content must not be empty.")

    latest_post_ts = max((p.timestamp for p in state.world.posts), default=None)
    if latest_post_ts is not None:
        post_ts = max(state.world.reference_time, latest_post_ts + timedelta(minutes=1))
    else:
        post_ts = state.world.reference_time

    existing_ids = {p.id for p in state.world.posts}
    idx = len(state.world.posts) + 1
    while f"post_live_{idx:04d}" in existing_ids:
        idx += 1
    post_id = f"post_live_{idx:04d}"

    new_post = Post(
        id=post_id,
        author_id=author.id,
        content=cleaned_content,
        timestamp=post_ts,
    )
    state.world.posts.append(new_post)

    author_company = (
        state.companies_by_id.get(author.company_id) if author.company_id else None
    )
    certified_nepo = state.neporank.certified_nepo.get(author.id, False)

    if inspector:
        return FeedPostInspector(
            id=new_post.id,
            author_id=author.id,
            author_name=author.name,
            author_title=author.title,
            author_company=author_company.name if author_company else None,
            author_certified_nepo=certified_nepo,
            content=new_post.content,
            timestamp=new_post.timestamp,
            relationship_tag="you",
            rank_position=1,
            edge_strength=1.0,
            weight_breakdown=None,
        )

    return FeedPostPublic(
        id=new_post.id,
        author_id=author.id,
        author_name=author.name,
        author_title=author.title,
        author_company=author_company.name if author_company else None,
        author_certified_nepo=certified_nepo,
        content=new_post.content,
        timestamp=new_post.timestamp,
        relationship_tag="you",
    )
