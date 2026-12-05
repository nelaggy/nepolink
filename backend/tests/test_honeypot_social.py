"""Tests for blending Honeypot approaches into live messaging and operative target profile lookup."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import time
from typing import Any, Iterator

from fastapi.testclient import TestClient
import pytest

from app.engine.honeypot import ApproachResult
from app.main import create_app
from app.models.honeypot import MatchOutcome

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
        "operative_elo",
        "target_elo",
        "expected_win_prob",
        "k_stakes",
        "k_used",
        "pairing_prob",
        "approach_difficulty_score",
        "elo_delta_op",
        "elo_delta_exec",
        "operative_elo_after",
        "executive_elo_after",
        "ledger_entry",
        "global_rank",
        "within_company_influence",
        "rank_position",
        "industry_sim",
    }
)

ESPIONAGE_TERMS: tuple[str, ...] = (
    "honeypot",
    "operative",
    "elo",
    "target",
    "burned",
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


def _assert_no_espionage_terms(payload: Any, context: str = "") -> None:
    serialized = json.dumps(payload).lower()
    for term in ESPIONAGE_TERMS:
        assert term not in serialized, f"Espionage term {term!r} leaked ({context}): {serialized}"


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """Isolated TestClient per test over a fresh app instance."""
    with TestClient(create_app()) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# 1. Blended Honeypot Approach -> Real Messaging Thread (Both Sides)
# ---------------------------------------------------------------------------


def test_elena_approach_creates_blended_thread_visible_to_both_and_clean_for_dave(
    client: TestClient,
) -> None:
    """Elena approaching Dave creates a live thread visible to both, clean for Dave, and replyable."""
    approach_resp = client.post(
        "/api/honeypot/approach",
        json={
            "operative_id": "usr_elena_rostova",
            "executive_id": "usr_dave_miller",
        },
    )
    assert approach_resp.status_code == 200
    body = approach_resp.json()
    _assert_score_free(body, context="POST /api/honeypot/approach (public)")
    assert body["operative_id"] == "usr_elena_rostova"
    assert body["executive_id"] == "usr_dave_miller"
    assert body["outcome"] in {"attention_won", "rebuffed", "burned"}
    edge_id = body["edge_id"]
    assert isinstance(edge_id, str) and edge_id

    # Visible in Elena's threads
    elena_threads_resp = client.get("/api/messages/threads?user_id=usr_elena_rostova")
    assert elena_threads_resp.status_code == 200
    elena_threads = elena_threads_resp.json()["threads"]
    elena_dave_thread = next((t for t in elena_threads if t["partner_id"] == "usr_dave_miller"), None)
    assert elena_dave_thread is not None
    assert elena_dave_thread["edge_id"] == edge_id
    assert elena_dave_thread["is_verified_family"] is False
    assert elena_dave_thread["is_rotting"] is False

    # Visible in Dave's threads (public, score-free, espionage-free)
    dave_threads_resp = client.get("/api/messages/threads?user_id=usr_dave_miller")
    assert dave_threads_resp.status_code == 200
    dave_threads_data = dave_threads_resp.json()
    _assert_score_free(dave_threads_data, context="Dave GET /api/messages/threads")
    dave_elena_thread = next(
        (t for t in dave_threads_data["threads"] if t["partner_id"] == "usr_elena_rostova"),
        None,
    )
    assert dave_elena_thread is not None
    assert dave_elena_thread["edge_id"] == edge_id
    _assert_no_espionage_terms(dave_elena_thread, context="Dave thread summary")

    # Dave's full thread detail is score-free and espionage-free
    dave_detail_resp = client.get(f"/api/messages/threads/{edge_id}?user_id=usr_dave_miller")
    assert dave_detail_resp.status_code == 200
    dave_detail = dave_detail_resp.json()
    _assert_score_free(dave_detail, context="Dave GET /api/messages/threads/{edge_id}")
    _assert_no_espionage_terms(dave_detail, context="Dave thread detail")

    msgs = dave_detail["messages"]
    assert len(msgs) >= 1
    assert msgs[0]["sender_id"] == "usr_elena_rostova"
    assert msgs[0]["recipient_id"] == "usr_dave_miller"
    assert "saas finance" in msgs[0]["content"].lower()
    assert "arr" in msgs[0]["content"].lower() or "fp&a" in msgs[0]["content"].lower()

    # Dave Miller never auto-replies: only Elena's cover InMail is present until Dave replies manually.
    assert len(msgs) == 1

    # Dave's public profile remains 100% score-free and espionage-free after approach
    dave_profile_resp = client.get("/api/profiles/usr_dave_miller?viewer_id=usr_dave_miller")
    assert dave_profile_resp.status_code == 200
    dave_profile = dave_profile_resp.json()
    _assert_score_free(dave_profile, context="Dave public profile post-approach")
    _assert_no_espionage_terms(dave_profile, context="Dave public profile post-approach")

    # Dave can reply back to Elena via POST /api/messages/send on the exact same edge
    reply_resp = client.post(
        "/api/messages/send",
        json={
            "sender_id": "usr_dave_miller",
            "recipient_id": "usr_elena_rostova",
            "content": "Thursday at 2pm works great! Let's grab coffee near Howard St.",
        },
    )
    assert reply_resp.status_code == 200
    reply_body = reply_resp.json()
    _assert_score_free(reply_body, context="Dave POST /api/messages/send")
    assert reply_body["edge_id"] == edge_id
    assert reply_body["message"]["sender_id"] == "usr_dave_miller"
    assert reply_body["message"]["recipient_id"] == "usr_elena_rostova"

    # Both sides now see Dave's live reply at the end of the thread
    elena_detail = client.get(f"/api/messages/threads/{edge_id}?user_id=usr_elena_rostova").json()
    assert elena_detail["messages"][-1]["id"] == reply_body["message"]["id"]
    assert "Thursday at 2pm" in elena_detail["messages"][-1]["content"]


def test_honeypot_approach_custom_message_and_all_three_outcome_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dave Miller never auto-replies; other targets reply after a delay on attention_won/burned or stay silent on rebuffed."""
    monkeypatch.setenv("NEPOLINK_HONEYPOT_REPLY_DELAY_SECONDS", "0.06")

    # 1. Dave Miller: never auto-replies even when outcome is attention_won
    app_dave = create_app()
    with TestClient(app_dave) as test_client:
        state = app_dave.state.world_state

        def _force_win(operative_id: str, executive_id: str, timestamp=None) -> ApproachResult:
            event = state.honeypot.record_match(
                operative_id=operative_id,
                executive_id=executive_id,
                outcome=MatchOutcome.ATTENTION_WON,
                timestamp=timestamp,
                note="Forced attention_won",
            )
            return ApproachResult(
                operative_id=operative_id,
                executive_id=executive_id,
                outcome=MatchOutcome.ATTENTION_WON,
                outcome_text="Forced attention_won outcome.",
                match_event=event,
                elo_delta_op=event.r_op_after - event.r_op_before,
                elo_delta_exec=event.r_exec_after - event.r_exec_before,
                k_used=event.k_used,
                operative_elo_after=event.r_op_after,
                executive_elo_after=event.r_exec_after,
            )

        monkeypatch.setattr(state.honeypot, "execute_approach", _force_win)
        custom_opener = "Hi Dave! Saw your SaaS Finance keynote — coffee to swap FP&A notes?"
        resp = test_client.post(
            "/api/honeypot/approach?inspector=1",
            json={
                "operative_id": "usr_elena_rostova",
                "executive_id": "usr_dave_miller",
                "message": custom_opener,
            },
        )
        assert resp.status_code == 200
        edge_id = resp.json()["edge_id"]
        time.sleep(0.15)
        detail = test_client.get(f"/api/messages/threads/{edge_id}?user_id=usr_dave_miller").json()
        assert len(detail["messages"]) == 1
        assert detail["messages"][0]["content"] == custom_opener

    # 2. Other targets (e.g. Gavin Price): delayed reply on attention_won / burned, no reply on rebuffed
    for outcome in (MatchOutcome.ATTENTION_WON, MatchOutcome.BURNED, MatchOutcome.REBUFFED):
        app = create_app()
        with TestClient(app) as test_client:
            state = app.state.world_state

            def _make_fake_execute(forced_outcome: MatchOutcome):
                def _fake_execute(operative_id: str, executive_id: str, timestamp=None) -> ApproachResult:
                    event = state.honeypot.record_match(
                        operative_id=operative_id,
                        executive_id=executive_id,
                        outcome=forced_outcome,
                        timestamp=timestamp,
                        note=f"Forced {forced_outcome.value}",
                    )
                    return ApproachResult(
                        operative_id=operative_id,
                        executive_id=executive_id,
                        outcome=forced_outcome,
                        outcome_text=f"Forced {forced_outcome.value} outcome.",
                        match_event=event,
                        elo_delta_op=event.r_op_after - event.r_op_before,
                        elo_delta_exec=event.r_exec_after - event.r_exec_before,
                        k_used=event.k_used,
                        operative_elo_after=event.r_op_after,
                        executive_elo_after=event.r_exec_after,
                    )

                return _fake_execute

            monkeypatch.setattr(state.honeypot, "execute_approach", _make_fake_execute(outcome))

            custom_opener = "Hi Gavin! Would love to trade notes on SaaS FP&A over coffee."
            resp = test_client.post(
                "/api/honeypot/approach?inspector=1",
                json={
                    "operative_id": "usr_elena_rostova",
                    "executive_id": "usr_apex_dir_fin",
                    "message": custom_opener,
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["outcome"] == outcome.value
            edge_id = data["edge_id"]
            assert isinstance(edge_id, str) and edge_id

            # Immediately after approach: no instant reply yet
            immediate = test_client.get(
                f"/api/messages/threads/{edge_id}?user_id=usr_apex_dir_fin"
            ).json()
            assert len(immediate["messages"]) == 1
            assert immediate["messages"][0]["content"] == custom_opener

            # After the reply delay elapses:
            time.sleep(0.15)
            detail = test_client.get(
                f"/api/messages/threads/{edge_id}?user_id=usr_apex_dir_fin"
            ).json()
            _assert_score_free(detail, context=f"Target thread detail ({outcome.value})")
            _assert_no_espionage_terms(detail, context=f"Target thread detail ({outcome.value})")

            msgs = detail["messages"]
            if outcome == MatchOutcome.ATTENTION_WON:
                assert len(msgs) == 2
                assert msgs[1]["sender_id"] == "usr_apex_dir_fin"
                assert datetime.fromisoformat(msgs[1]["timestamp"]) - datetime.fromisoformat(
                    msgs[0]["timestamp"]
                ) == timedelta(minutes=4)
            elif outcome == MatchOutcome.BURNED:
                assert len(msgs) == 2
                assert msgs[1]["sender_id"] == "usr_apex_dir_fin"
                assert "stop messaging me" in msgs[1]["content"].lower()
                assert datetime.fromisoformat(msgs[1]["timestamp"]) - datetime.fromisoformat(
                    msgs[0]["timestamp"]
                ) == timedelta(minutes=2)
            else:
                assert len(msgs) == 1


# ---------------------------------------------------------------------------
# 2. GET /api/honeypot/target/{executive_id}
# ---------------------------------------------------------------------------


def test_get_honeypot_target_public_inspector_and_403_404_gating(client: TestClient) -> None:
    """GET /api/honeypot/target/{executive_id} returns 200 for operatives, 403 non-operatives, 404 ineligible."""
    # Public mode (score-free)
    pub_resp = client.get("/api/honeypot/target/usr_dave_miller?operative_id=usr_elena_rostova")
    assert pub_resp.status_code == 200
    pub = pub_resp.json()
    _assert_score_free(pub, context="GET /api/honeypot/target/usr_dave_miller (public)")
    assert pub["executive_id"] == "usr_dave_miller"
    assert pub["name"] == "Dave Miller"
    assert pub["company_id"] == "comp_apex"
    assert pub["company_name"] == "Apex Cloud"
    assert pub["industry"] == "Enterprise SaaS"
    assert pub["prospect"] in {"promising", "delicate", "difficult", "burned"}
    assert "conference" in pub["dossier_summary"].lower()
    assert isinstance(pub["dossier_bullets"], list) and len(pub["dossier_bullets"]) >= 2

    # Inspector mode (full telemetry)
    insp_resp = client.get(
        "/api/honeypot/target/usr_dave_miller?operative_id=usr_elena_rostova&inspector=1"
    )
    assert insp_resp.status_code == 200
    insp = insp_resp.json()
    assert insp["executive_id"] == "usr_dave_miller"
    for field in (
        "operative_elo",
        "target_elo",
        "expected_win_prob",
        "k_stakes",
        "pairing_prob",
        "approach_difficulty_score",
        "industry_sim",
    ):
        assert field in insp and isinstance(insp[field], float)

    # Non-operatives receive 403 Forbidden (both public and inspector)
    for non_op in ("usr_dave_miller", "usr_chloe_vance"):
        assert (
            client.get(f"/api/honeypot/target/usr_dave_miller?operative_id={non_op}").status_code
            == 403
        )
        assert (
            client.get(
                f"/api/honeypot/target/usr_dave_miller?operative_id={non_op}&inspector=1"
            ).status_code
            == 403
        )

    # Industry-incompatible executive (Biotech for SaaS operative) -> 404
    assert (
        client.get(
            "/api/honeypot/target/usr_vanguard_vp_clin?operative_id=usr_elena_rostova"
        ).status_code
        == 404
    )

    # Non-executive / unknown target -> 404
    assert (
        client.get("/api/honeypot/target/usr_chloe_vance?operative_id=usr_elena_rostova").status_code
        == 404
    )
    assert (
        client.get("/api/honeypot/target/usr_nonexistent?operative_id=usr_elena_rostova").status_code
        == 404
    )

    # Unknown operative -> 404
    assert (
        client.get("/api/honeypot/target/usr_dave_miller?operative_id=usr_nonexistent").status_code
        == 404
    )
