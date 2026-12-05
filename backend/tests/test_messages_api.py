"""Unit and API tests for direct messaging threads, live rot-healing messages, and feed post creation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterator

from fastapi.testclient import TestClient
import pytest

from app.main import create_app

FORBIDDEN_PUBLIC_KEYS: frozenset[str] = frozenset(
    {
        "nepo_score",
        "edge_strength",
        "edge_strength_before",
        "edge_strength_after",
        "weight_breakdown",
        "sentiment_polarity",
        "formality_a_to_b",
        "formality_b_to_a",
        "reciprocity_ratio",
        "fam_factor",
        "nepo_fit",
        "anchor_term",
        "sponsor_term",
        "elo",
        "global_rank",
        "within_company_influence",
        "rank_position",
    }
)


def _find_forbidden_keys(payload: Any, path: str = "$") -> list[str]:
    violations: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            cur = f"{path}.{key}"
            if key in FORBIDDEN_PUBLIC_KEYS:
                violations.append(cur)
            violations.extend(_find_forbidden_keys(value, path=cur))
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            violations.extend(_find_forbidden_keys(item, path=f"{path}[{idx}]"))
    return violations


def _assert_score_free(payload: Any, context: str = "") -> None:
    violations = _find_forbidden_keys(payload)
    assert not violations, f"Forbidden score keys leaked ({context}): {violations}"


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """Isolated TestClient per test over a fresh app instance."""
    with TestClient(create_app()) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# 1. GET /api/messages/threads
# ---------------------------------------------------------------------------


def test_list_threads_public_shape_sorting_and_strict_visibility(client: TestClient) -> None:
    """GET /api/messages/threads returns score-free threads sorted by most recent message desc."""
    resp = client.get("/api/messages/threads?user_id=usr_chloe_vance&inspector=0")
    assert resp.status_code == 200
    data = resp.json()
    _assert_score_free(data, context="GET /api/messages/threads (public)")

    assert data["user_id"] == "usr_chloe_vance"
    threads = data["threads"]
    assert len(threads) >= 5

    required_keys = {
        "edge_id",
        "partner_id",
        "partner_name",
        "partner_title",
        "partner_company",
        "relationship_label",
        "last_message_preview",
        "last_message_at",
        "message_count",
        "is_rotting",
        "is_verified_family",
    }
    for thread in threads:
        assert required_keys.issubset(thread.keys())

    # Threads with messages must be ordered by last_message_at descending.
    timestamps = [
        datetime.fromisoformat(t["last_message_at"])
        for t in threads
        if t["last_message_at"] is not None
    ]
    assert timestamps == sorted(timestamps, reverse=True)

    by_partner = {t["partner_id"]: t for t in threads}
    assert "usr_priya_nair" in by_partner
    assert by_partner["usr_priya_nair"]["is_rotting"] is True
    assert by_partner["usr_priya_nair"]["is_verified_family"] is False
    assert by_partner["usr_priya_nair"]["message_count"] >= 1

    assert "usr_richard_vance" in by_partner
    assert by_partner["usr_richard_vance"]["is_rotting"] is False
    assert by_partner["usr_richard_vance"]["is_verified_family"] is True

    # Unknown user returns 404.
    assert client.get("/api/messages/threads?user_id=usr_nonexistent").status_code == 404


def test_list_threads_inspector_exposes_edge_metrics(client: TestClient) -> None:
    """GET /api/messages/threads?inspector=1 includes strength, fam_factor, sentiment, formality, reciprocity."""
    resp = client.get("/api/messages/threads?user_id=usr_chloe_vance&inspector=1")
    assert resp.status_code == 200
    threads = resp.json()["threads"]
    assert len(threads) >= 5

    for thread in threads:
        assert isinstance(thread["edge_strength"], float) and thread["edge_strength"] > 0.0
        assert isinstance(thread["fam_factor"], float) and thread["fam_factor"] >= 1.0
        assert -1.0 <= thread["sentiment_polarity"] <= 1.0
        assert 0.0 <= thread["formality_a_to_b"] <= 1.0
        assert 0.0 <= thread["formality_b_to_a"] <= 1.0
        assert 0.0 <= thread["reciprocity_ratio"] <= 1.0

    by_partner = {t["partner_id"]: t for t in threads}
    assert by_partner["usr_richard_vance"]["fam_factor"] == pytest.approx(1.25)
    assert by_partner["usr_priya_nair"]["fam_factor"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# 2. GET /api/messages/threads/{edge_id}
# ---------------------------------------------------------------------------


def test_thread_detail_public_inspector_and_access_control(client: TestClient) -> None:
    """GET /api/messages/threads/{edge_id} enforces endpoint auth, chronological order, and visibility."""
    threads = client.get("/api/messages/threads?user_id=usr_chloe_vance").json()["threads"]
    priya_thread = next(t for t in threads if t["partner_id"] == "usr_priya_nair")
    edge_id = priya_thread["edge_id"]

    # Public detail: chronological messages, score-free.
    pub_resp = client.get(f"/api/messages/threads/{edge_id}?user_id=usr_chloe_vance&inspector=0")
    assert pub_resp.status_code == 200
    pub_data = pub_resp.json()
    _assert_score_free(pub_data, context="GET /api/messages/threads/{edge_id} (public)")

    assert pub_data["edge_id"] == edge_id
    assert pub_data["partner_id"] == "usr_priya_nair"
    assert pub_data["partner_name"] == "Priya Nair"
    assert pub_data["is_rotting"] is True
    assert isinstance(pub_data["relationship_label"], str) and pub_data["relationship_label"]

    msgs = pub_data["messages"]
    assert len(msgs) == priya_thread["message_count"]
    msg_timestamps = [datetime.fromisoformat(m["timestamp"]) for m in msgs]
    assert msg_timestamps == sorted(msg_timestamps)
    for m in msgs:
        assert {"id", "sender_id", "sender_name", "recipient_id", "content", "timestamp"}.issubset(m.keys())
        assert m["sender_id"] in {"usr_chloe_vance", "usr_priya_nair"}
        assert m["recipient_id"] in {"usr_chloe_vance", "usr_priya_nair"}

    # Inspector detail: includes full 6-factor weight_breakdown.
    insp_resp = client.get(f"/api/messages/threads/{edge_id}?user_id=usr_chloe_vance&inspector=1")
    assert insp_resp.status_code == 200
    insp_data = insp_resp.json()
    bd = insp_data["weight_breakdown"]
    assert isinstance(bd, dict)
    for factor in (
        "weight",
        "recency_weighted_frequency",
        "sentiment_polarity",
        "formality_penalty",
        "reciprocity_ratio",
        "relationship_age_curve",
        "fam_factor",
        "silent_days",
        "is_rotting",
    ):
        assert factor in bd
    assert bd["is_rotting"] is True
    assert insp_data["edge_strength"] == pytest.approx(bd["weight"])

    # Non-endpoint receives 403 Forbidden.
    forbid_resp = client.get(f"/api/messages/threads/{edge_id}?user_id=usr_dave_miller")
    assert forbid_resp.status_code == 403

    # Missing edge or missing user receives 404.
    assert client.get("/api/messages/threads/edge_missing?user_id=usr_chloe_vance").status_code == 404
    assert client.get(f"/api/messages/threads/{edge_id}?user_id=usr_missing").status_code == 404


# ---------------------------------------------------------------------------
# 3. POST /api/messages/send (Live Rot Healing + New Edge Creation)
# ---------------------------------------------------------------------------


def test_send_message_to_priya_heals_rot_and_raises_edge_strength(client: TestClient) -> None:
    """Sending a live message from Chloe to Priya Nair heals rot, clears rot nudge, and increases weight."""
    # Confirm Priya starts rotting and appears in Chloe's feed rot nudges.
    feed_before = client.get("/api/feed?user_id=usr_chloe_vance").json()
    assert any(n["user_id"] == "usr_priya_nair" for n in feed_before["rot_nudges"])

    threads_before = client.get("/api/messages/threads?user_id=usr_chloe_vance&inspector=1").json()["threads"]
    priya_before = next(t for t in threads_before if t["partner_id"] == "usr_priya_nair")
    assert priya_before["is_rotting"] is True
    count_before = priya_before["message_count"]
    strength_before = priya_before["edge_strength"]

    # Send a warm live message with inspector=1.
    send_resp = client.post(
        "/api/messages/send?inspector=1",
        json={
            "sender_id": "usr_chloe_vance",
            "recipient_id": "usr_priya_nair",
            "content": "Hey Priya! Miss you so much — coffee or brunch this week? Would love to catch up!",
        },
    )
    assert send_resp.status_code == 200
    body = send_resp.json()
    assert body["edge_id"] == priya_before["edge_id"]
    assert body["is_rotting"] is False
    assert body["edge_strength_before"] == pytest.approx(strength_before, rel=1e-4)
    assert body["edge_strength_after"] > body["edge_strength_before"]
    assert body["message"]["sender_id"] == "usr_chloe_vance"
    assert body["message"]["sender_name"] == "Chloe Vance"
    assert body["message"]["recipient_id"] == "usr_priya_nair"
    assert "coffee" in body["message"]["content"]

    # Priya disappears from feed rot nudges.
    feed_after = client.get("/api/feed?user_id=usr_chloe_vance").json()
    assert all(n["user_id"] != "usr_priya_nair" for n in feed_after["rot_nudges"])

    # Priya's thread jumps to the top of the inbox with healed rot and incremented count.
    threads_after = client.get("/api/messages/threads?user_id=usr_chloe_vance&inspector=1").json()["threads"]
    assert threads_after[0]["partner_id"] == "usr_priya_nair"
    assert threads_after[0]["is_rotting"] is False
    assert threads_after[0]["message_count"] == count_before + 1
    assert threads_after[0]["edge_strength"] == pytest.approx(body["edge_strength_after"], rel=1e-4)

    # Thread detail shows the new message at the end and silent_days == 0.
    detail = client.get(
        f"/api/messages/threads/{priya_before['edge_id']}?user_id=usr_chloe_vance&inspector=1"
    ).json()
    assert detail["is_rotting"] is False
    assert detail["weight_breakdown"]["is_rotting"] is False
    assert detail["weight_breakdown"]["silent_days"] == pytest.approx(0.0)
    assert detail["messages"][-1]["id"] == body["message"]["id"]

    # Consecutive message gets a strictly newer timestamp (+1 min) and public response is score-free.
    followup_resp = client.post(
        "/api/messages/send",
        json={
            "sender_id": "usr_priya_nair",
            "recipient_id": "usr_chloe_vance",
            "content": "Omg yes! Thursday morning matcha works great!",
        },
    )
    assert followup_resp.status_code == 200
    followup_body = followup_resp.json()
    _assert_score_free(followup_body, context="POST /api/messages/send (public)")
    assert datetime.fromisoformat(followup_body["message"]["timestamp"]) > datetime.fromisoformat(
        body["message"]["timestamp"]
    )


def test_send_message_creates_new_edge_for_unconnected_users_and_validates_inputs(
    client: TestClient,
) -> None:
    """Sending a message between unconnected users creates a new non-family edge; bad inputs error cleanly."""
    # Find a user not yet connected to Chloe Vance.
    chloe_threads = client.get("/api/messages/threads?user_id=usr_chloe_vance").json()["threads"]
    connected_ids = {t["partner_id"] for t in chloe_threads}
    stranger_id = "usr_vanguard_vp_clin"
    assert stranger_id not in connected_ids

    resp = client.post(
        "/api/messages/send?inspector=1",
        json={
            "sender_id": "usr_chloe_vance",
            "recipient_id": stranger_id,
            "content": "Hi! Loved your recent talk and would love to connect.",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["edge_strength_before"] == pytest.approx(0.0)
    assert data["edge_strength_after"] > 0.0
    assert data["is_rotting"] is False

    # Thread is now readable by both participants.
    detail = client.get(f"/api/messages/threads/{data['edge_id']}?user_id={stranger_id}").json()
    _assert_score_free(detail, context="new thread detail public")
    assert detail["partner_id"] == "usr_chloe_vance"
    assert len(detail["messages"]) == 1

    # Validation errors.
    assert (
        client.post(
            "/api/messages/send",
            json={"sender_id": "usr_chloe_vance", "recipient_id": "usr_chloe_vance", "content": "hi"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/messages/send",
            json={"sender_id": "usr_chloe_vance", "recipient_id": "usr_priya_nair", "content": "   "},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/messages/send",
            json={"sender_id": "usr_missing", "recipient_id": "usr_priya_nair", "content": "hello"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/messages/send",
            json={"sender_id": "usr_chloe_vance", "recipient_id": "usr_missing", "content": "hello"},
        ).status_code
        == 404
    )


# ---------------------------------------------------------------------------
# 4. POST /api/feed/posts
# ---------------------------------------------------------------------------


def test_create_feed_post_public_score_free_and_persists_to_feed(client: TestClient) -> None:
    """POST /api/feed/posts validates input, appends a fresh post, and returns a score-free DTO."""
    resp = client.post(
        "/api/feed/posts",
        json={
            "author_id": "usr_chloe_vance",
            "content": "Humbled to announce I am exploring purely meritocratic opportunities!",
        },
    )
    assert resp.status_code == 200
    post = resp.json()
    _assert_score_free(post, context="POST /api/feed/posts (public)")

    assert post["author_id"] == "usr_chloe_vance"
    assert post["author_name"] == "Chloe Vance"
    assert post["author_certified_nepo"] is True
    assert post["relationship_tag"] == "you"
    assert "meritocratic" in post["content"]
    assert datetime.fromisoformat(post["timestamp"])

    # Created post persists in Chloe's feed and ranks first among her own posts.
    feed = client.get("/api/feed?user_id=usr_chloe_vance").json()
    own_posts = [p for p in feed["posts"] if p["author_id"] == "usr_chloe_vance"]
    assert own_posts, "Expected Chloe's new post in her feed"
    assert own_posts[0]["id"] == post["id"]
    assert own_posts[0]["content"] == post["content"]

    # Inspector variant exposes edge_strength and rank_position.
    insp_resp = client.post(
        "/api/feed/posts?inspector=1",
        json={"author_id": "usr_dave_miller", "content": "Heading to SaaS Summit next week!"},
    )
    assert insp_resp.status_code == 200
    insp_post = insp_resp.json()
    assert insp_post["edge_strength"] == pytest.approx(1.0)
    assert insp_post["rank_position"] == 1

    # Validation: empty content -> 400, unknown author -> 404.
    assert (
        client.post(
            "/api/feed/posts",
            json={"author_id": "usr_chloe_vance", "content": "   \n  "},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/feed/posts",
            json={"author_id": "usr_unknown", "content": "Hello world"},
        ).status_code
        == 404
    )
