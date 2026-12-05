"""RED-step contract tests for Phase 5: FastAPI REST Layer & Visibility Enforcement."""

from __future__ import annotations

import re
from typing import Any, Iterator

from fastapi.testclient import TestClient
import pytest

from app.config import ELO_K_BASE, HISTORICAL_MATCH_COUNT
from app.main import app, create_app

FORBIDDEN_INSPECTOR_KEYS: frozenset[str] = frozenset(
    {
        # Specified core inspector telemetry keys
        "nepo_score",
        "edge_strength",
        "weight_breakdown",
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
        "global_rank",
        "within_company_influence",
        "fam_factor",
        "industry_sim",
        # Additional inspector-only delta/detail keys & forbidden profile/job keys
        "fam_factor_before",
        "fam_factor_after",
        "nepo_score_before",
        "nepo_score_after",
        "nepo_score_delta",
        "operative_elo_after",
        "executive_elo_after",
        "ledger_entry",
        "rank_position",
        "org_distance",
        "anchor_user",
        "sponsors",
        "skills",
        "endorsements",
    }
)

FLOAT_SCORE_RE = re.compile(r"\b\d+\.\d+\b")
ELO_NUMBER_RE = re.compile(r"\b[89]\d{2}\b|\b1\d{3}\b|\b2\d{3}\b")


def _find_forbidden_keys(
    payload: Any,
    forbidden: frozenset[str] = FORBIDDEN_INSPECTOR_KEYS,
    path: str = "$",
) -> list[str]:
    """Recursively scan JSON payload and return paths of any forbidden keys."""
    violations: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            cur_path = f"{path}.{key}"
            if key in forbidden:
                violations.append(cur_path)
            violations.extend(_find_forbidden_keys(value, forbidden=forbidden, path=cur_path))
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            violations.extend(_find_forbidden_keys(item, forbidden=forbidden, path=f"{path}[{idx}]"))
    return violations


def _assert_no_forbidden_keys(payload: Any, context: str = "") -> None:
    violations = _find_forbidden_keys(payload)
    assert not violations, f"Forbidden inspector/score keys leaked ({context}): {violations}"


def _assert_qualitative_copy_clean(text: str, context: str = "") -> None:
    """Verify generated qualitative copy does not leak floats, percentages, Elo, or score terms."""
    assert isinstance(text, str) and text.strip() != "", f"Empty qualitative copy ({context})"
    assert not FLOAT_SCORE_RE.search(text), f"Float score leaked ({context}): {text!r}"
    assert "%" not in text, f"Percentage leaked ({context}): {text!r}"
    assert not ELO_NUMBER_RE.search(text), f"Elo-like integer leaked ({context}): {text!r}"
    lowered = text.lower()
    for term in ("nepo_score", "nepo_fit", "neposcore", "elo", "k_stakes", "k-factor", "pairing_prob", "fam_factor"):
        assert term not in lowered, f"Forbidden metric term {term!r} leaked ({context}): {text!r}"


@pytest.fixture(scope="module")
def readonly_client() -> Iterator[TestClient]:
    """Shared TestClient over default app for non-mutating read & visibility audits."""
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def fresh_client() -> Iterator[TestClient]:
    """Isolated TestClient per test over a fresh app instance to avoid state leakage."""
    with TestClient(create_app()) as client:
        yield client


# ---------------------------------------------------------------------------
# 1. Strict Score-Free Visibility Audit (Core Public Contract)
# ---------------------------------------------------------------------------


def test_public_endpoints_contain_zero_forbidden_inspector_keys(readonly_client: TestClient) -> None:
    """Every public (non-inspector) GET endpoint returns zero forbidden score/telemetry keys."""
    public_urls = [
        "/api/accounts",
        "/api/accounts?inspector=0",
        "/api/feed?user_id=usr_chloe_vance",
        "/api/feed?user_id=usr_chloe_vance&inspector=false",
        "/api/jobs?user_id=usr_chloe_vance",
        "/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance",
        "/api/profiles/usr_dave_miller?viewer_id=usr_dave_miller",
        "/api/honeypot/targets?operative_id=usr_elena_rostova",
    ]

    for url in public_urls:
        resp = readonly_client.get(url)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}: {resp.text}"
        data = resp.json()
        _assert_no_forbidden_keys(data, context=url)


def test_public_qualitative_copy_and_dave_miller_espionage_isolation(readonly_client: TestClient) -> None:
    """Generated narrations/dossiers are score-free and Dave Miller sees zero espionage hints."""
    # Feed qualitative relationship tags and rot nudges
    feed = readonly_client.get("/api/feed?user_id=usr_chloe_vance").json()
    for post in feed["posts"]:
        _assert_qualitative_copy_clean(post["relationship_tag"], context=f"feed post {post['id']}")
    for nudge in feed["rot_nudges"]:
        _assert_qualitative_copy_clean(nudge["prompt"], context=f"rot nudge {nudge['user_id']}")
        assert not any(ch.isdigit() for ch in nudge["prompt"]), f"Digit leaked in rot nudge: {nudge['prompt']!r}"

    # Job narrations
    jobs = readonly_client.get("/api/jobs?user_id=usr_chloe_vance").json()
    for job in jobs["jobs"]:
        _assert_qualitative_copy_clean(job["narration"], context=f"job {job['id']}")

    # Honeypot target dossiers (still score-free in public mode)
    targets = readonly_client.get("/api/honeypot/targets?operative_id=usr_elena_rostova").json()
    for target in targets["targets"]:
        _assert_qualitative_copy_clean(target["dossier_summary"], context=f"dossier {target['executive_id']}")
        for bullet in target["dossier_bullets"]:
            _assert_qualitative_copy_clean(bullet, context=f"bullet {target['executive_id']}")

    # Dave Miller (Target Executive) sees normal NepoLink with zero espionage indicators
    dave_profile = readonly_client.get("/api/profiles/usr_dave_miller?viewer_id=usr_dave_miller").json()
    _assert_no_forbidden_keys(dave_profile, context="dave profile")
    dave_json_str = str(dave_profile).lower()
    for hidden_term in ("honeypot", "operative", "nda_complaints", "executive_signals", "burned", "approach"):
        assert hidden_term not in dave_json_str, f"Espionage leak {hidden_term!r} visible to Dave Miller"


# ---------------------------------------------------------------------------
# 2. Inspector Mode (?inspector=1) Telemetry Verification
# ---------------------------------------------------------------------------


def test_inspector_mode_exposes_exact_telemetry_on_all_endpoints(readonly_client: TestClient) -> None:
    """Passing ?inspector=1 illuminates every hidden score and breakdown specified in PLAN.md §6."""
    # 1) /api/accounts?inspector=1
    acc_resp = readonly_client.get("/api/accounts?inspector=1")
    assert acc_resp.status_code == 200
    accounts = {a["id"]: a for a in acc_resp.json()["accounts"]}
    assert isinstance(accounts["usr_chloe_vance"]["nepo_score"], float)
    assert accounts["usr_chloe_vance"]["elo"] is None
    assert isinstance(accounts["usr_elena_rostova"]["nepo_score"], float)
    assert isinstance(accounts["usr_elena_rostova"]["elo"], float)
    assert isinstance(accounts["usr_dave_miller"]["nepo_score"], float)
    assert isinstance(accounts["usr_dave_miller"]["elo"], float)

    # 2) /api/feed?user_id=usr_chloe_vance&inspector=1
    feed_resp = readonly_client.get("/api/feed?user_id=usr_chloe_vance&inspector=1")
    assert feed_resp.status_code == 200
    posts = feed_resp.json()["posts"]
    assert len(posts) >= 30
    assert [p["rank_position"] for p in posts] == list(range(1, len(posts) + 1))

    top_post = posts[0]
    assert isinstance(top_post["edge_strength"], float) and top_post["edge_strength"] > 0.0
    bd = top_post["weight_breakdown"]
    assert isinstance(bd, dict)
    for factor in (
        "weight",
        "recency_weighted_frequency",
        "sentiment_polarity",
        "formality_penalty",
        "reciprocity_ratio",
        "relationship_age_curve",
        "fam_factor",
    ):
        assert factor in bd and isinstance(bd[factor], float)

    # 3) /api/jobs?user_id=usr_chloe_vance&inspector=1
    jobs_resp = readonly_client.get("/api/jobs?user_id=usr_chloe_vance&inspector=1")
    assert jobs_resp.status_code == 200
    jobs = jobs_resp.json()["jobs"]
    top_job = jobs[0]
    assert top_job["nepo_fit"] > 0.0
    assert top_job["anchor_term"] > 0.0
    assert top_job["sponsor_term"] > 0.0
    assert top_job["anchor_user"]["id"] == "usr_richard_vance"
    assert len(top_job["sponsors"]) >= 2
    assert top_job["org_distance"] == 0
    assert top_job["nepo_fit"] == pytest.approx(top_job["anchor_term"] + top_job["sponsor_term"], rel=1e-5)

    # 4) /api/profiles/{id}?viewer_id=X&inspector=1
    chloe_prof = readonly_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance&inspector=1").json()
    assert isinstance(chloe_prof["nepo_score"], float) and chloe_prof["nepo_score"] > 0.0
    assert isinstance(chloe_prof["global_rank"], int) and chloe_prof["global_rank"] >= 1
    assert chloe_prof["within_company_influence"] is None
    for conn in chloe_prof["connections"]:
        assert isinstance(conn["edge_strength"], float)
        assert isinstance(conn["fam_factor"], float)

    dave_prof = readonly_client.get("/api/profiles/usr_dave_miller?viewer_id=usr_dave_miller&inspector=1").json()
    assert isinstance(dave_prof["within_company_influence"], float)
    assert 0.0 < dave_prof["within_company_influence"] <= 1.0

    # 5) /api/honeypot/targets?operative_id=usr_elena_rostova&inspector=1
    hp_resp = readonly_client.get("/api/honeypot/targets?operative_id=usr_elena_rostova&inspector=1")
    assert hp_resp.status_code == 200
    targets = hp_resp.json()["targets"]
    assert len(targets) > 0
    for target in targets:
        for field in (
            "operative_elo",
            "target_elo",
            "expected_win_prob",
            "k_stakes",
            "pairing_prob",
            "approach_difficulty_score",
            "industry_sim",
        ):
            assert field in target and isinstance(target[field], float)


# ---------------------------------------------------------------------------
# 3. Access Control (403 Forbidden for Non-Operatives)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("non_op_id", ["usr_dave_miller", "usr_chloe_vance"])
def test_honeypot_endpoints_return_403_for_non_operatives(
    readonly_client: TestClient,
    non_op_id: str,
) -> None:
    """Executives and regular users receive 403 Forbidden on all /api/honeypot/* routes."""
    resp_targets = readonly_client.get(f"/api/honeypot/targets?operative_id={non_op_id}")
    assert resp_targets.status_code == 403

    resp_targets_insp = readonly_client.get(f"/api/honeypot/targets?operative_id={non_op_id}&inspector=1")
    assert resp_targets_insp.status_code == 403

    resp_approach = readonly_client.post(
        "/api/honeypot/approach",
        json={"operative_id": non_op_id, "executive_id": "usr_dave_miller"},
    )
    assert resp_approach.status_code == 403


def test_honeypot_approach_blocks_industry_mismatch(fresh_client: TestClient) -> None:
    """Elena Rostova (SaaS CFO) cannot approach a Biotech executive (Vanguard Bio)."""
    resp = fresh_client.post(
        "/api/honeypot/approach",
        json={"operative_id": "usr_elena_rostova", "executive_id": "usr_vanguard_vp_clin"},
    )
    assert resp.status_code in (400, 422)


# ---------------------------------------------------------------------------
# 4. Functional & Demo Script Behavior
# ---------------------------------------------------------------------------


def test_accounts_returns_three_hero_demo_personas(readonly_client: TestClient) -> None:
    """GET /api/accounts includes Chloe Vance, Elena Rostova, and Dave Miller with flags."""
    resp = readonly_client.get("/api/accounts")
    assert resp.status_code == 200
    accounts = {a["id"]: a for a in resp.json()["accounts"]}

    assert {"usr_chloe_vance", "usr_elena_rostova", "usr_dave_miller"}.issubset(accounts.keys())

    chloe = accounts["usr_chloe_vance"]
    assert chloe["name"] == "Chloe Vance"
    assert chloe["is_operative"] is False
    assert chloe["certified_nepo"] is True

    elena = accounts["usr_elena_rostova"]
    assert elena["name"] == "Elena Rostova"
    assert elena["is_operative"] is True
    assert elena["certified_nepo"] is False

    dave = accounts["usr_dave_miller"]
    assert dave["name"] == "Dave Miller"
    assert dave["is_operative"] is False
    assert dave["company"] == "Apex Cloud"


def test_feed_orders_chloe_connections_above_strangers_and_nudges_priya(readonly_client: TestClient) -> None:
    """GET /api/feed ranks Chloe's family/close connections above strangers and surfaces Priya's rot."""
    public_feed = readonly_client.get("/api/feed?user_id=usr_chloe_vance").json()
    insp_feed = readonly_client.get("/api/feed?user_id=usr_chloe_vance&inspector=1").json()

    posts_pub = public_feed["posts"]
    posts_insp = insp_feed["posts"]
    assert [p["id"] for p in posts_pub] == [p["id"] for p in posts_insp]

    # Top posts come from Chloe's family/connected circle; bottom posts are zero-edge strangers
    family_ids = {"usr_richard_vance", "usr_tessa_vance", "usr_catherine_vance", "usr_arthur_vance", "usr_diana_vance"}
    top_five_authors = {p["author_id"] for p in posts_pub[:5]}
    assert top_five_authors & family_ids, "Expected Chloe's family posts near top of strength-sorted feed"

    # Non-increasing edge_strength across the feed
    strengths = [p["edge_strength"] for p in posts_insp]
    assert strengths == sorted(strengths, reverse=True)
    assert strengths[0] > strengths[-1]
    assert strengths[-1] == pytest.approx(0.0)

    # Rot nudges include Priya Nair since March
    priya_nudges = [n for n in public_feed["rot_nudges"] if n["user_id"] == "usr_priya_nair"]
    assert len(priya_nudges) == 1
    assert "Priya" in priya_nudges[0]["prompt"]
    assert "March" in priya_nudges[0]["prompt"]


def test_jobs_ranks_stripe_first_vanguard_last_with_zero_skills(readonly_client: TestClient) -> None:
    """GET /api/jobs ranks Chloe's Stripe role #1 with narration and Vanguard Bio roles last."""
    resp = readonly_client.get("/api/jobs?user_id=usr_chloe_vance")
    assert resp.status_code == 200
    jobs = resp.json()["jobs"]
    assert len(jobs) == 15

    # No skills field anywhere
    for job in jobs:
        assert "skills" not in job

    # #1 is Stripe with family/connection narration
    top = jobs[0]
    assert top["company_id"] == "comp_stripe"
    assert top["company_name"] == "Stripe"
    top_narration_l = top["narration"].lower()
    assert any(kw in top_narration_l for kw in ("uncle", "cousin", "stripe"))

    # Bottom 3 are Vanguard Bio with zero-connection narration
    for bottom in jobs[-3:]:
        assert bottom["company_id"] == "comp_vanguard"
        assert bottom["company_name"] == "Vanguard Bio"
        assert "no one" in bottom["narration"].lower()


def test_chloe_profile_has_certified_nepo_and_marcus_pending_claim(readonly_client: TestClient) -> None:
    """GET /api/profiles/usr_chloe_vance shows Certified Nepo, no skills, and Marcus Vance's pending claim."""
    resp = readonly_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance")
    assert resp.status_code == 200
    profile = resp.json()

    assert profile["id"] == "usr_chloe_vance"
    assert profile["certified_nepo"] is True
    assert "skills" not in profile
    assert "endorsements" not in profile

    pending = profile["pending_family_claims"]
    marcus_claims = [c for c in pending if c["claimant_id"] == "usr_marcus_vance"]
    assert len(marcus_claims) == 1
    assert "unverified" in marcus_claims[0]["relationship_label"].lower()


def test_family_confirm_mutates_state_and_recomputes_neporank(fresh_client: TestClient) -> None:
    """POST /api/family/confirm confirms Marcus Vance's claim, clears pending, and boosts NepoScore."""
    before_prof = fresh_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance&inspector=1").json()
    marcus_claim = next(c for c in before_prof["pending_family_claims"] if c["claimant_id"] == "usr_marcus_vance")
    edge_id = marcus_claim["edge_id"]
    nepo_before = before_prof["nepo_score"]

    # Public confirm response must still be score-free if inspector=1 is not passed,
    # so test public confirm first on a separate flow or test inspector=1 here and public on reject.
    confirm_resp = fresh_client.post(
        "/api/family/confirm?inspector=1",
        json={"user_id": "usr_chloe_vance", "edge_id": edge_id, "confirm": True},
    )
    assert confirm_resp.status_code == 200
    body = confirm_resp.json()
    assert body["edge_id"] == edge_id
    assert body["family_status"] == "verified"
    assert body["certified_nepo"] is True
    assert body["fam_factor_before"] == pytest.approx(1.0)
    assert body["fam_factor_after"] == pytest.approx(1.125)
    assert body["nepo_score_before"] == pytest.approx(nepo_before, rel=1e-4)
    assert body["nepo_score_after"] > body["nepo_score_before"]
    assert body["nepo_score_delta"] == pytest.approx(body["nepo_score_after"] - body["nepo_score_before"], rel=1e-4)

    # Profile now reflects verified Marcus connection & higher NepoScore
    after_prof = fresh_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance&inspector=1").json()
    assert all(c["claimant_id"] != "usr_marcus_vance" for c in after_prof["pending_family_claims"])
    assert after_prof["nepo_score"] == pytest.approx(body["nepo_score_after"], rel=1e-4)
    marcus_conn = next(c for c in after_prof["connections"] if c["user_id"] == "usr_marcus_vance")
    assert marcus_conn["family_status"] == "verified"
    assert marcus_conn["fam_factor"] == pytest.approx(1.125)


def test_family_reject_public_is_score_free_and_keeps_fam_factor_one(fresh_client: TestClient) -> None:
    """POST /api/family/confirm with confirm=False (public) leaks zero scores and rejects claim."""
    before_prof = fresh_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance").json()
    marcus_claim = next(c for c in before_prof["pending_family_claims"] if c["claimant_id"] == "usr_marcus_vance")
    edge_id = marcus_claim["edge_id"]

    reject_resp = fresh_client.post(
        "/api/family/confirm",
        json={"user_id": "usr_chloe_vance", "edge_id": edge_id, "confirm": False},
    )
    assert reject_resp.status_code == 200
    body = reject_resp.json()
    _assert_no_forbidden_keys(body, context="POST /api/family/confirm (public)")
    assert body["edge_id"] == edge_id
    assert body["family_status"] == "rejected"
    assert body["certified_nepo"] is True

    after_prof = fresh_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance&inspector=1").json()
    assert all(c["claimant_id"] != "usr_marcus_vance" for c in after_prof["pending_family_claims"])
    marcus_conn = next(c for c in after_prof["connections"] if c["user_id"] == "usr_marcus_vance")
    assert marcus_conn["family_status"] == "rejected"
    assert marcus_conn["fam_factor"] == pytest.approx(1.0)


def test_honeypot_targets_and_live_approach_public_vs_inspector_and_ledger(fresh_client: TestClient) -> None:
    """Elena -> Dave Miller approach returns score-free copy publicly, Elo deltas in inspector, and appends ledger."""
    # Elena's public target cards include Dave Miller and zero Biotech executives
    targets_pub = fresh_client.get("/api/honeypot/targets?operative_id=usr_elena_rostova").json()["targets"]
    assert all(t["company_id"] != "comp_vanguard" and t["industry"] != "Biotech" for t in targets_pub)
    dave_cards = [t for t in targets_pub if t["executive_id"] == "usr_dave_miller"]
    assert len(dave_cards) == 1
    assert "conference" in dave_cards[0]["dossier_summary"].lower()
    assert "nda" in dave_cards[0]["dossier_summary"].lower()

    ledger_before = fresh_client.get("/api/inspector/ledger").json()
    initial_count = len(ledger_before["entries"])
    assert initial_count == HISTORICAL_MATCH_COUNT

    # 1) Public live approach -> score-free qualitative outcome, zero Elo keys
    approach_pub = fresh_client.post(
        "/api/honeypot/approach",
        json={"operative_id": "usr_elena_rostova", "executive_id": "usr_dave_miller"},
    )
    assert approach_pub.status_code == 200
    pub_body = approach_pub.json()
    _assert_no_forbidden_keys(pub_body, context="POST /api/honeypot/approach (public)")
    assert pub_body["operative_id"] == "usr_elena_rostova"
    assert pub_body["executive_id"] == "usr_dave_miller"
    assert pub_body["outcome"] in {"attention_won", "rebuffed", "burned"}
    _assert_qualitative_copy_clean(pub_body["outcome_text"], context="public approach outcome_text")

    ledger_mid = fresh_client.get("/api/inspector/ledger").json()
    assert len(ledger_mid["entries"]) == initial_count + 1

    # 2) Inspector live approach -> includes zero-sum Elo deltas, k_used, and ledger_entry
    approach_insp = fresh_client.post(
        "/api/honeypot/approach?inspector=1",
        json={"operative_id": "usr_elena_rostova", "executive_id": "usr_dave_miller"},
    )
    assert approach_insp.status_code == 200
    insp_body = approach_insp.json()
    assert insp_body["elo_delta_op"] + insp_body["elo_delta_exec"] == pytest.approx(0.0, abs=1e-9)
    assert insp_body["k_used"] >= ELO_K_BASE
    assert insp_body["ledger_entry"]["operative_id"] == "usr_elena_rostova"
    assert insp_body["ledger_entry"]["executive_id"] == "usr_dave_miller"

    ledger_after = fresh_client.get("/api/inspector/ledger").json()
    assert len(ledger_after["entries"]) == initial_count + 2
    assert ledger_after["entries"][-1]["match_id"] == insp_body["ledger_entry"]["match_id"]


# ---------------------------------------------------------------------------
# 5. Inspector Graph, Path to Power, Ledger, and State Reset
# ---------------------------------------------------------------------------


def test_inspector_graph_and_path_to_power(readonly_client: TestClient) -> None:
    """Inspector graph exposes weighted edges + family/rot flags; path finds Chloe -> Stripe CEO."""
    graph_resp = readonly_client.get("/api/inspector/graph?user_id=usr_chloe_vance")
    assert graph_resp.status_code == 200
    graph = graph_resp.json()
    assert graph["focus_user_id"] == "usr_chloe_vance"
    assert len(graph["nodes"]) >= 60
    assert len(graph["edges"]) >= 200

    nodes_by_id = {n["id"]: n for n in graph["nodes"]}
    assert nodes_by_id["usr_chloe_vance"]["certified_nepo"] is True
    assert nodes_by_id["usr_chloe_vance"]["nepo_score"] > 0.0
    assert nodes_by_id["usr_elena_rostova"]["is_operative"] is True

    # Verify family and rot flags on Chloe's edges
    def find_edge(u1: str, u2: str) -> dict[str, Any]:
        for edge in graph["edges"]:
            if {edge["source"], edge["target"]} == {u1, u2}:
                return edge
        raise AssertionError(f"Edge {u1} <-> {u2} not found in inspector graph")

    richard_edge = find_edge("usr_chloe_vance", "usr_richard_vance")
    assert richard_edge["is_verified_family"] is True
    assert richard_edge["is_rotting"] is False
    assert richard_edge["fam_factor"] == pytest.approx(1.25)
    assert richard_edge["edge_strength"] > 0.0

    priya_edge = find_edge("usr_chloe_vance", "usr_priya_nair")
    assert priya_edge["is_verified_family"] is False
    assert priya_edge["is_rotting"] is True
    assert priya_edge["fam_factor"] == pytest.approx(1.0)

    # Path to Power: Chloe Vance -> Stripe CEO (Claire Lin)
    path_resp = readonly_client.get("/api/inspector/path?from_id=usr_chloe_vance&to_id=usr_stripe_ceo")
    assert path_resp.status_code == 200
    path = path_resp.json()
    assert path["from_id"] == "usr_chloe_vance"
    assert path["to_id"] == "usr_stripe_ceo"
    assert len(path["hops"]) >= 2
    assert path["hops"][0]["from_user_id"] == "usr_chloe_vance"
    assert path["hops"][-1]["to_user_id"] == "usr_stripe_ceo"
    assert path["total_strength"] > 0.0
    for hop in path["hops"]:
        assert isinstance(hop["weight"], float) and hop["weight"] > 0.0
        assert isinstance(hop["fam_factor"], float) and hop["fam_factor"] >= 1.0
        assert isinstance(hop["cost"], float)


def test_inspector_ledger_and_reset_restores_initial_state(fresh_client: TestClient) -> None:
    """GET /api/inspector/ledger enforces zero-sum history and POST /api/inspector/reset restores state."""
    ledger_initial = fresh_client.get("/api/inspector/ledger").json()
    assert len(ledger_initial["entries"]) == HISTORICAL_MATCH_COUNT
    for entry in ledger_initial["entries"]:
        d_op = entry["r_op_after"] - entry["r_op_before"]
        d_ex = entry["r_exec_after"] - entry["r_exec_before"]
        assert abs(d_op + d_ex) < 1e-9

    # Mutate both family claim and honeypot ledger
    prof = fresh_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance").json()
    marcus_edge_id = next(c["edge_id"] for c in prof["pending_family_claims"] if c["claimant_id"] == "usr_marcus_vance")
    fresh_client.post(
        "/api/family/confirm",
        json={"user_id": "usr_chloe_vance", "edge_id": marcus_edge_id, "confirm": True},
    )
    fresh_client.post(
        "/api/honeypot/approach",
        json={"operative_id": "usr_elena_rostova", "executive_id": "usr_dave_miller"},
    )
    assert len(fresh_client.get("/api/inspector/ledger").json()["entries"]) == HISTORICAL_MATCH_COUNT + 1

    # Reset restores clean initial seeded state
    reset_resp = fresh_client.post("/api/inspector/reset")
    assert reset_resp.status_code == 200
    assert len(fresh_client.get("/api/inspector/ledger").json()["entries"]) == HISTORICAL_MATCH_COUNT
    prof_reset = fresh_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance").json()
    assert any(c["claimant_id"] == "usr_marcus_vance" for c in prof_reset["pending_family_claims"])


# ---------------------------------------------------------------------------
# 6. Judge Audit Edge-Case Tests
# ---------------------------------------------------------------------------


def test_dave_miller_full_public_isolation_and_third_party_profile_hides_pending_claims(
    readonly_client: TestClient,
) -> None:
    """Dave's public feed/jobs/profile & viewing Elena's profile expose zero espionage hints or pending claims."""
    for url in (
        "/api/feed?user_id=usr_dave_miller",
        "/api/jobs?user_id=usr_dave_miller",
        "/api/profiles/usr_elena_rostova?viewer_id=usr_dave_miller",
        "/api/profiles/usr_chloe_vance?viewer_id=usr_dave_miller",
    ):
        resp = readonly_client.get(url)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}: {resp.text}"
        payload = resp.json()
        _assert_no_forbidden_keys(payload, context=url)
        lowered = str(payload).lower()
        for hidden_term in ("honeypot", "operative", "nda_complaints", "executive_signals", "burned", "cover_industry"):
            assert hidden_term not in lowered, f"Espionage leak {hidden_term!r} in {url}"

    # Viewing another user's profile must not expose their private pending family claims
    chloe_as_dave = readonly_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_dave_miller").json()
    assert chloe_as_dave["pending_family_claims"] == []


def test_error_status_codes_and_inspector_analyze_thread(fresh_client: TestClient) -> None:
    """Endpoints enforce 400/403/404 validation and /api/inspector/analyze-thread recomputes cleanly."""
    # Family confirm validation: 403 non-participant, 400 non-family edge, 404 unknown user/edge
    chloe_prof = fresh_client.get("/api/profiles/usr_chloe_vance?viewer_id=usr_chloe_vance").json()
    marcus_edge_id = next(
        c["edge_id"] for c in chloe_prof["pending_family_claims"] if c["claimant_id"] == "usr_marcus_vance"
    )
    non_family_edge_id = next(
        c["edge_id"] for c in chloe_prof["connections"] if c["user_id"] == "usr_priya_nair"
    )

    assert (
        fresh_client.post(
            "/api/family/confirm",
            json={"user_id": "usr_dave_miller", "edge_id": marcus_edge_id, "confirm": True},
        ).status_code
        == 403
    )
    assert (
        fresh_client.post(
            "/api/family/confirm",
            json={"user_id": "usr_chloe_vance", "edge_id": non_family_edge_id, "confirm": True},
        ).status_code
        == 400
    )
    assert (
        fresh_client.post(
            "/api/family/confirm",
            json={"user_id": "usr_unknown", "edge_id": marcus_edge_id, "confirm": True},
        ).status_code
        == 404
    )
    assert (
        fresh_client.post(
            "/api/family/confirm",
            json={"user_id": "usr_chloe_vance", "edge_id": "edge_missing", "confirm": True},
        ).status_code
        == 404
    )

    # Honeypot validation: 400 operative-on-operative, 404 unknown operative/executive
    assert (
        fresh_client.post(
            "/api/honeypot/approach",
            json={"operative_id": "usr_elena_rostova", "executive_id": "usr_op_viktor"},
        ).status_code
        == 400
    )
    assert (
        fresh_client.post(
            "/api/honeypot/approach",
            json={"operative_id": "usr_unknown", "executive_id": "usr_dave_miller"},
        ).status_code
        == 404
    )
    assert (
        fresh_client.post(
            "/api/honeypot/approach",
            json={"operative_id": "usr_elena_rostova", "executive_id": "usr_unknown"},
        ).status_code
        == 404
    )

    # Inspector path & analyze-thread
    assert fresh_client.get("/api/inspector/path?from_id=usr_chloe_vance&to_id=usr_missing").status_code == 404
    assert fresh_client.post("/api/inspector/analyze-thread", json={"edge_id": "edge_missing"}).status_code == 404

    reanalyze = fresh_client.post("/api/inspector/analyze-thread", json={"edge_id": marcus_edge_id})
    assert reanalyze.status_code == 200
    re_data = reanalyze.json()
    assert re_data["edge_strength"] > 0.0
    assert -1.0 <= re_data["analysis"]["sentiment_polarity"] <= 1.0


def test_burned_target_surfaces_burned_prospect_and_blocks_followup_approach(fresh_client: TestClient) -> None:
    """Once an operative is burned at a company, target cards show 'burned' and follow-ups are blocked cleanly."""
    from app.models.honeypot import MatchOutcome

    # Burn Elena's cover at Apex Cloud via Dave Miller on the app's WorldState
    world_state = fresh_client.app.state.world_state  # type: ignore[union-attr]
    world_state.honeypot.record_match(
        operative_id="usr_elena_rostova",
        executive_id="usr_dave_miller",
        outcome=MatchOutcome.BURNED,
    )

    targets_resp = fresh_client.get("/api/honeypot/targets?operative_id=usr_elena_rostova&limit=50")
    assert targets_resp.status_code == 200
    targets_payload = targets_resp.json()
    _assert_no_forbidden_keys(targets_payload, context="burned targets public")
    apex_targets = [t for t in targets_payload["targets"] if t["company_id"] == "comp_apex"]
    assert apex_targets and all(t["prospect"] == "burned" for t in apex_targets)

    followup_resp = fresh_client.post(
        "/api/honeypot/approach?inspector=1",
        json={"operative_id": "usr_elena_rostova", "executive_id": "usr_apex_vp_eng"},
    )
    assert followup_resp.status_code == 200
    followup = followup_resp.json()
    assert followup["outcome"] == "rebuffed"
    assert "flagged" in followup["outcome_text"].lower() or "blocked" in followup["outcome_text"].lower()
    assert followup["elo_delta_op"] + followup["elo_delta_exec"] == pytest.approx(0.0, abs=1e-9)
