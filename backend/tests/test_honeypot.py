"""RED-step contract tests for Phase 3: Honeypot Division (True Elo Matchmaker)."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import re

import pytest

from app.config import (
    ELO_BURN_K_MULTIPLIER,
    ELO_INITIAL_RATING,
    ELO_K_BASE,
    ELO_K_RANGE,
    ELO_SCALE,
    HISTORICAL_MATCH_COUNT,
    INDUSTRY_SIM_ADJACENT,
    INDUSTRY_SIM_EXACT,
    INDUSTRY_SIM_MISMATCH,
    SEED,
)
from app.data.generator import generate_world
from app.engine.honeypot import (
    ApproachResult,
    HoneypotEngine,
    TargetSuggestion,
    compute_k_stakes,
    expected_score,
    industry_similarity,
)
from app.models.domain import User, WorldData
from app.models.honeypot import (
    ApproachProspect,
    ExecutiveSignals,
    MatchEvent,
    MatchOutcome,
)


@pytest.fixture(scope="module")
def world() -> WorldData:
    """Canonical seeded synthetic world."""
    return generate_world(seed=SEED)


@pytest.fixture(scope="module")
def baseline_nepo_scores(world: WorldData) -> dict[str, float]:
    """Deterministic synthetic NepoScores keyed by user_id for Phase 3 isolation."""
    scores: dict[str, float] = {}
    for user in world.users:
        if user.is_operative:
            scores[user.id] = 12.0
        elif user.id == "usr_dave_miller":
            scores[user.id] = 68.0
        elif user.level is not None:
            scores[user.id] = min(95.0, 15.0 + user.level * 12.0)
        else:
            scores[user.id] = 30.0
    return scores


@pytest.fixture(scope="module")
def baseline_edge_weights(world: WorldData) -> dict[str, float]:
    """Deterministic synthetic edge weights keyed by edge_id for Phase 3 isolation."""
    weights: dict[str, float] = {}
    for edge in world.edges:
        if edge.family_subtype is not None and edge.family_status.value == "verified":
            weights[edge.id] = 0.88
        else:
            weights[edge.id] = 0.45
    return weights


def _users_by_id(world: WorldData) -> dict[str, User]:
    return {u.id: u for u in world.users}


def _companies_by_id(world: WorldData) -> dict[str, str]:
    return {c.id: c.industry for c in world.companies}


def _assert_no_hidden_score_leak(text: str) -> None:
    """Ensure qualitative copy does not leak Elo, K-factor, NepoScore, or decimal scores."""
    lowered = text.lower()
    for forbidden in ("elo", "k_stakes", "k-factor", "k =", "neposcore", "nepo_score", "pairing_prob", "expected_win"):
        assert forbidden not in lowered, f"Forbidden score term {forbidden!r} leaked in copy: {text!r}"
    # No 4-digit Elo ratings (e.g. 1500, 1642) or decimal probabilities (e.g. 0.65, 57.7%)
    assert not re.search(r"\b[89]\d{2}\b|\b1\d{3}\b|\b2\d{3}\b", text), f"Elo-like number leaked in copy: {text!r}"
    assert not re.search(r"\b0\.\d+\b|\d+\.\d+%?", text), f"Float/percentage leaked in copy: {text!r}"


# ---------------------------------------------------------------------------
# 1. Pure mathematical helpers
# ---------------------------------------------------------------------------


def test_industry_similarity_exact_adjacent_and_mismatch() -> None:
    """Exact match = 1.0, adjacent (SaaS/FinTech) = 0.65, mismatch (SaaS/Biotech) = 0.0, symmetric."""
    assert industry_similarity("Enterprise SaaS", "Enterprise SaaS") == pytest.approx(INDUSTRY_SIM_EXACT)
    assert industry_similarity("FinTech", "FinTech") == pytest.approx(1.0)
    assert industry_similarity("Biotech", "Biotech") == pytest.approx(1.0)

    # Adjacent industries
    assert industry_similarity("Enterprise SaaS", "FinTech") == pytest.approx(INDUSTRY_SIM_ADJACENT)
    assert industry_similarity("FinTech", "Enterprise SaaS") == pytest.approx(0.65)

    # Hard mismatch: SaaS CFO operative must never match Biotech
    assert industry_similarity("Enterprise SaaS", "Biotech") == pytest.approx(INDUSTRY_SIM_MISMATCH)
    assert industry_similarity("Biotech", "Enterprise SaaS") == pytest.approx(0.0)
    assert industry_similarity("FinTech", "Biotech") == pytest.approx(0.0)


def test_expected_score_canonical_elo_formula() -> None:
    """expected_score follows 1 / (1 + 10^((r_exec - r_op) / 400))."""
    assert expected_score(1500.0, 1500.0) == pytest.approx(0.5)
    assert expected_score(1900.0, 1500.0) == pytest.approx(1.0 / (1.0 + 10.0 ** (-400.0 / ELO_SCALE)))
    assert expected_score(1500.0, 1900.0) == pytest.approx(1.0 / 11.0)
    assert expected_score(1620.0, 1485.0) + expected_score(1485.0, 1620.0) == pytest.approx(1.0)
    assert expected_score(1700.0, 1500.0) > expected_score(1500.0, 1500.0) > expected_score(1300.0, 1500.0)


def test_compute_k_stakes_range_and_monotonicity(world: WorldData) -> None:
    """K_stakes lies in [16.0, 64.0] and scales up with seniority, centrality, and leak signals."""
    low_intern = User(
        id="usr_test_intern",
        name="Intern Test",
        title="Software Engineer I",
        company_id="comp_stripe",
        level=1,
        department="Engineering",
        team="Core",
        executive_signals=ExecutiveSignals(conferences_per_year=0, nda_complaints=0, insecure_messaging=False),
    )
    mid_mgr = User(
        id="usr_test_mgr",
        name="Manager Test",
        title="Engineering Manager",
        company_id="comp_stripe",
        level=3,
        department="Engineering",
        team="Core",
        executive_signals=ExecutiveSignals(conferences_per_year=2, nda_complaints=1, insecure_messaging=False),
    )
    high_vp = User(
        id="usr_test_vp",
        name="VP Test",
        title="VP Finance",
        company_id="comp_apex",
        level=5,
        department="Finance",
        team="FP&A",
        executive_signals=ExecutiveSignals(conferences_per_year=5, nda_complaints=4, insecure_messaging=True),
    )
    ceo_max = User(
        id="usr_test_ceo",
        name="CEO Test",
        title="Chief Executive Officer",
        company_id="comp_apex",
        level=6,
        department="Executive",
        team="Executive",
        executive_signals=ExecutiveSignals(conferences_per_year=8, nda_complaints=6, insecure_messaging=True),
    )

    k_min = compute_k_stakes(low_intern, nepo_score=0.0)
    k_mid = compute_k_stakes(mid_mgr, nepo_score=50.0)
    k_vp = compute_k_stakes(high_vp, nepo_score=80.0)
    k_max = compute_k_stakes(ceo_max, nepo_score=100.0)

    for k in (k_min, k_mid, k_vp, k_max):
        assert ELO_K_BASE <= k <= (ELO_K_BASE + ELO_K_RANGE)

    assert k_min < k_mid < k_vp <= k_max
    # Centrality alone increases K_stakes
    assert compute_k_stakes(mid_mgr, nepo_score=90.0) > compute_k_stakes(mid_mgr, nepo_score=10.0)
    # Leak plausibility alone increases K_stakes
    assert compute_k_stakes(high_vp, nepo_score=50.0) > compute_k_stakes(
        high_vp.model_copy(
            update={"executive_signals": ExecutiveSignals(conferences_per_year=0, nda_complaints=0, insecure_messaging=False)}
        ),
        nepo_score=50.0,
    )

    # Check every executive in the generated world stays inside [16, 64]
    for user in world.users:
        if user.level is not None:
            k_val = compute_k_stakes(user, nepo_score=50.0)
            assert 16.0 <= k_val <= 64.0


# ---------------------------------------------------------------------------
# 2. Initialization & Anti-Static-Trait Invariant
# ---------------------------------------------------------------------------


def test_initial_elo_is_1500_for_all_regardless_of_traits(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """Before simulation, every operative & executive starts at exactly 1500.0."""
    engine = HoneypotEngine(
        world=world,
        nepo_scores=baseline_nepo_scores,
        edge_weights=baseline_edge_weights,
        seed=SEED,
        simulate_history=False,
    )

    assert engine.ledger == []

    operatives = [u for u in world.users if u.is_operative]
    executives = [u for u in world.users if not u.is_operative and u.level is not None and u.level >= 3]
    assert len(operatives) >= 8
    assert len(executives) >= 18

    for op in operatives:
        assert engine.ratings[op.id] == pytest.approx(ELO_INITIAL_RATING)

    for exec_user in executives:
        assert engine.ratings[exec_user.id] == pytest.approx(ELO_INITIAL_RATING)

    # Specifically: high attractiveness Elena (0.92) and lower attractiveness Dominic (0.70) both start at 1500.0
    assert engine.ratings["usr_elena_rostova"] == pytest.approx(1500.0)
    assert engine.ratings["usr_op_dominic"] == pytest.approx(1500.0)
    # Level-6 CEO and Level-3 Manager both start at 1500.0
    assert engine.ratings["usr_apex_ceo"] == pytest.approx(1500.0)
    assert engine.ratings["usr_dave_miller"] == pytest.approx(1500.0)


# ---------------------------------------------------------------------------
# 3. Canonical record_match: Zero-Sum, Stakes-Scaled K, and Burn Mechanics
# ---------------------------------------------------------------------------


def test_record_match_zero_sum_and_stakes_delta(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """record_match updates Elo zero-sum and high-stakes VP moves ratings more than low-stakes intern."""
    engine_vp = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED)
    engine_intern = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED)

    ts = datetime(2026, 10, 14, 15, 0, tzinfo=timezone.utc)
    ev_vp = engine_vp.record_match(
        operative_id="usr_elena_rostova",
        executive_id="usr_dave_miller",  # VP Finance (level 5, high leak signals)
        outcome=MatchOutcome.ATTENTION_WON,
        timestamp=ts,
        note="Coffee at conference",
    )
    ev_intern = engine_intern.record_match(
        operative_id="usr_elena_rostova",
        executive_id="usr_apex_ic1_eng",  # Level 1 IC
        outcome=MatchOutcome.ATTENTION_WON,
        timestamp=ts,
        note="Cold ping",
    )

    assert isinstance(ev_vp, MatchEvent)
    assert ev_vp.outcome == MatchOutcome.ATTENTION_WON
    assert ev_vp.timestamp == ts

    delta_op_vp = ev_vp.r_op_after - ev_vp.r_op_before
    delta_exec_vp = ev_vp.r_exec_after - ev_vp.r_exec_before
    assert delta_op_vp > 0.0
    assert delta_exec_vp < 0.0
    assert abs(delta_op_vp + delta_exec_vp) < 1e-9

    delta_op_intern = ev_intern.r_op_after - ev_intern.r_op_before
    delta_exec_intern = ev_intern.r_exec_after - ev_intern.r_exec_before
    assert abs(delta_op_intern + delta_exec_intern) < 1e-9

    # Identical rating gap (1500 vs 1500 -> E_o = 0.5), but high-stakes VP produces larger |ΔR|
    assert ev_vp.k_used > ev_intern.k_used
    assert abs(delta_op_vp) > abs(delta_op_intern)

    # Rebuffed outcome gives S_o = 0.0 (operative drops, executive rises)
    ev_rebuff = engine_vp.record_match(
        operative_id="usr_op_viktor",
        executive_id="usr_meridian_vp_res",
        outcome=MatchOutcome.REBUFFED,
    )
    d_op_r = ev_rebuff.r_op_after - ev_rebuff.r_op_before
    d_ex_r = ev_rebuff.r_exec_after - ev_rebuff.r_exec_before
    assert d_op_r < 0.0
    assert d_ex_r > 0.0
    assert abs(d_op_r + d_ex_r) < 1e-9


def test_record_match_burned_uses_175_multiplier_and_flags_company(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """Burned outcome applies K_eff = 1.75 * K_stakes and marks operative burned for target & company."""
    engine = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED)
    users = _users_by_id(world)
    dave = users["usr_dave_miller"]
    expected_k_stakes = compute_k_stakes(dave, baseline_nepo_scores["usr_dave_miller"])

    ev = engine.record_match(
        operative_id="usr_elena_rostova",
        executive_id="usr_dave_miller",
        outcome=MatchOutcome.BURNED,
        note="Executive spotted fake fractional CFO credentials",
    )

    assert ev.outcome == MatchOutcome.BURNED
    assert ev.k_used == pytest.approx(ELO_BURN_K_MULTIPLIER * expected_k_stakes)

    d_op = ev.r_op_after - ev.r_op_before
    d_ex = ev.r_exec_after - ev.r_exec_before
    assert d_op < 0.0
    assert d_ex > 0.0
    assert abs(d_op + d_ex) < 1e-9

    # Burned for Dave Miller AND other Apex Cloud executives, but NOT Stripe executives
    assert engine.is_burned("usr_elena_rostova", "usr_dave_miller") is True
    assert engine.is_burned("usr_elena_rostova", "usr_apex_vp_eng") is True
    assert engine.is_burned("usr_elena_rostova", "usr_richard_vance") is False

    suggestions = engine.suggest_targets("usr_elena_rostova", limit=30)
    by_exec = {s.executive_id: s for s in suggestions}
    assert by_exec["usr_dave_miller"].prospect == ApproachProspect.BURNED
    if "usr_apex_vp_eng" in by_exec:
        assert by_exec["usr_apex_vp_eng"].prospect == ApproachProspect.BURNED
    if "usr_richard_vance" in by_exec:
        assert by_exec["usr_richard_vance"].prospect != ApproachProspect.BURNED


# ---------------------------------------------------------------------------
# 4. Historical Ledger Simulation
# ---------------------------------------------------------------------------


def test_simulate_historical_ledger_deterministic_zero_sum_and_spread(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """300-match simulation is deterministic, zero-sum conserved, industry-gated, and produces >=300 Elo spread."""
    eng_a = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED)
    eng_b = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED)
    eng_diff = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED + 1)

    ledger_a = eng_a.simulate_historical_ledger(num_matches=HISTORICAL_MATCH_COUNT)
    ledger_b = eng_b.simulate_historical_ledger(num_matches=HISTORICAL_MATCH_COUNT)
    ledger_diff = eng_diff.simulate_historical_ledger(num_matches=HISTORICAL_MATCH_COUNT)

    assert len(ledger_a) == HISTORICAL_MATCH_COUNT
    assert ledger_a == ledger_b
    assert eng_a.ratings == eng_b.ratings
    assert ledger_a != ledger_diff

    # Also verify simulate_history=True constructor flag matches explicit call
    eng_init = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED, simulate_history=True)
    assert eng_init.ledger == ledger_a
    assert eng_init.ratings == eng_a.ratings

    users = _users_by_id(world)
    companies = _companies_by_id(world)
    outcomes_seen: set[MatchOutcome] = set()

    for idx, ev in enumerate(ledger_a):
        outcomes_seen.add(ev.outcome)
        d_op = ev.r_op_after - ev.r_op_before
        d_ex = ev.r_exec_after - ev.r_exec_before
        assert abs(d_op + d_ex) < 1e-9

        op = users[ev.operative_id]
        ex = users[ev.executive_id]
        assert op.is_operative is True
        assert op.operative_profile is not None
        assert ex.company_id is not None
        assert industry_similarity(op.operative_profile.cover_industry, companies[ex.company_id]) > 0.0

        if idx > 0:
            assert ev.timestamp >= ledger_a[idx - 1].timestamp

    # Global sum conservation across all rated accounts
    total_rating = sum(eng_a.ratings.values())
    assert total_rating == pytest.approx(len(eng_a.ratings) * ELO_INITIAL_RATING, abs=1e-6)

    # Realistic emergent Elo spread
    elo_span = max(eng_a.ratings.values()) - min(eng_a.ratings.values())
    assert elo_span >= 300.0
    assert {MatchOutcome.ATTENTION_WON, MatchOutcome.REBUFFED}.issubset(outcomes_seen)


# ---------------------------------------------------------------------------
# 5. Matchmaking, Industry Blocking, Pairing Prob, Approach Difficulty & Dossier
# ---------------------------------------------------------------------------


def test_suggest_targets_blocks_industry_mismatch_and_rejects_non_operatives(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """Elena Rostova (SaaS CFO) NEVER matches Vanguard Bio; non-operatives raise ValueError."""
    engine = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED, simulate_history=True)

    with pytest.raises(ValueError):
        engine.suggest_targets("usr_chloe_vance")

    with pytest.raises(ValueError):
        engine.suggest_targets("usr_dave_miller")

    elena_targets = engine.suggest_targets("usr_elena_rostova", limit=100)
    assert len(elena_targets) > 0
    assert all(isinstance(t, TargetSuggestion) for t in elena_targets)
    # Hard industry block: zero Biotech / Vanguard Bio targets for SaaS CFO
    assert all(t.company_id != "comp_vanguard" and t.industry != "Biotech" for t in elena_targets)
    assert all(t.industry_sim > 0.0 for t in elena_targets)

    # Camila Reyes (Biotech) ONLY matches Vanguard Bio
    camila_targets = engine.suggest_targets("usr_op_camila", limit=100)
    assert len(camila_targets) > 0
    assert all(t.company_id == "comp_vanguard" and t.industry == "Biotech" for t in camila_targets)


def test_suggest_targets_ranking_elo_fairness_and_attractiveness_effect(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """Pairing probability combines industry_sim, attractiveness/sophistication, and exp(-|R_e - R_o|/350)."""
    engine = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED, simulate_history=False)

    # Set Dave Miller at 1500.0 (exact match to Elena) and Apex VP Eng at 2100.0 (far Elo gap)
    engine.ratings["usr_elena_rostova"] = 1500.0
    engine.ratings["usr_dave_miller"] = 1500.0
    engine.ratings["usr_apex_vp_eng"] = 2100.0

    elena_suggestions = engine.suggest_targets("usr_elena_rostova", limit=50)
    unburned = [s for s in elena_suggestions if s.prospect != ApproachProspect.BURNED]
    assert unburned == sorted(unburned, key=lambda s: s.pairing_prob, reverse=True)

    by_id = {s.executive_id: s for s in elena_suggestions}
    assert "usr_dave_miller" in by_id
    assert "usr_apex_vp_eng" in by_id
    assert by_id["usr_dave_miller"].pairing_prob > by_id["usr_apex_vp_eng"].pairing_prob

    # Attractiveness & cover sophistication increase pairing probability against the same target at equal Elo
    # Compare Elena (Enterprise SaaS, attr=0.92, soph=0.91) vs Sloane (Enterprise SaaS, lower attr/soph)
    engine.ratings["usr_op_sloane"] = 1500.0
    sloane_by_id = {s.executive_id: s for s in engine.suggest_targets("usr_op_sloane", limit=50)}
    assert by_id["usr_dave_miller"].pairing_prob > sloane_by_id["usr_dave_miller"].pairing_prob


def test_approach_difficulty_scales_with_family_and_strong_ties(
    world: WorldData,
    baseline_edge_weights: dict[str, float],
) -> None:
    """Targets with verified family & dense strong ties have higher approach_difficulty_score."""
    # Construct two Apex Cloud executives at identical Elo: one isolated, one heavily insulated
    nepo_scores = {u.id: 20.0 for u in world.users}
    nepo_scores["usr_apex_dir_sales"] = 88.0  # Has verified sibling in generator.py
    nepo_scores["usr_apex_mgr_fin"] = 12.0

    # Zero out weights except verified family / strong ties around usr_apex_dir_sales
    custom_weights: dict[str, float] = {}
    for edge in world.edges:
        if "usr_apex_dir_sales" in {edge.user_a, edge.user_b}:
            custom_weights[edge.id] = 0.92
        elif "usr_apex_mgr_fin" in {edge.user_a, edge.user_b}:
            custom_weights[edge.id] = 0.10
        else:
            custom_weights[edge.id] = 0.30

    engine = HoneypotEngine(world, nepo_scores, custom_weights, seed=SEED, simulate_history=False)
    suggestions = {s.executive_id: s for s in engine.suggest_targets("usr_elena_rostova", limit=50)}

    assert "usr_apex_dir_sales" in suggestions
    assert "usr_apex_mgr_fin" in suggestions
    assert suggestions["usr_apex_dir_sales"].approach_difficulty_score > suggestions["usr_apex_mgr_fin"].approach_difficulty_score


def test_dave_miller_dossier_is_qualitative_and_score_free(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """Elena's suggested targets include Dave Miller with score-free conference/NDA dossier copy."""
    engine = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED, simulate_history=False)
    suggestions = engine.suggest_targets("usr_elena_rostova", limit=10)

    dave_cards = [s for s in suggestions if s.executive_id == "usr_dave_miller"]
    assert len(dave_cards) == 1
    dave_card = dave_cards[0]

    assert dave_card.company_name == "Apex Cloud"
    assert dave_card.prospect in {
        ApproachProspect.PROMISING,
        ApproachProspect.DELICATE,
        ApproachProspect.DIFFICULT,
    }

    combined_copy = " ".join([dave_card.dossier_summary, *dave_card.dossier_bullets]).lower()
    assert "conference" in combined_copy
    assert "nda" in combined_copy
    _assert_no_hidden_score_leak(dave_card.dossier_summary)
    for bullet in dave_card.dossier_bullets:
        _assert_no_hidden_score_leak(bullet)


# ---------------------------------------------------------------------------
# 6. Live Approach Execution
# ---------------------------------------------------------------------------


def test_execute_approach_appends_ledger_updates_elo_and_returns_qualitative_copy(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """execute_approach resolves live, appends to ledger, conserves zero-sum Elo, and emits score-free text."""
    engine = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED, simulate_history=True)
    initial_len = len(engine.ledger)
    op_before = engine.ratings["usr_elena_rostova"]
    dave_before = engine.ratings["usr_dave_miller"]

    # Non-operatives cannot execute honeypot approaches
    with pytest.raises(ValueError):
        engine.execute_approach("usr_chloe_vance", "usr_dave_miller")

    result = engine.execute_approach("usr_elena_rostova", "usr_dave_miller")
    assert isinstance(result, ApproachResult)
    assert len(engine.ledger) == initial_len + 1
    assert engine.ledger[-1] == result.match_event

    assert abs(result.elo_delta_op + result.elo_delta_exec) < 1e-9
    assert result.k_used >= ELO_K_BASE
    assert engine.ratings["usr_elena_rostova"] == pytest.approx(op_before + result.elo_delta_op)
    assert engine.ratings["usr_dave_miller"] == pytest.approx(dave_before + result.elo_delta_exec)

    assert result.outcome in {MatchOutcome.ATTENTION_WON, MatchOutcome.REBUFFED, MatchOutcome.BURNED}
    assert isinstance(result.outcome_text, str) and len(result.outcome_text.strip()) > 0
    _assert_no_hidden_score_leak(result.outcome_text)


# ---------------------------------------------------------------------------
# 7. Judge Audit Edge-Case Tests
# ---------------------------------------------------------------------------


def test_compute_k_stakes_handles_missing_signals_and_clamps_bounds() -> None:
    """compute_k_stakes safely handles level=None, signals=None, and out-of-range nepo_score."""
    bare_user = User(
        id="usr_bare",
        name="Bare User",
        title="Advisor",
        company_id="comp_apex",
        level=None,
        executive_signals=None,
    )
    k_low = compute_k_stakes(bare_user, nepo_score=-25.0)
    k_high = compute_k_stakes(bare_user, nepo_score=250.0)
    assert k_low == pytest.approx(ELO_K_BASE)
    assert ELO_K_BASE <= k_high <= (ELO_K_BASE + ELO_K_RANGE)


def test_execute_approach_blocks_biotech_and_burned_company_followup(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """execute_approach hard-blocks Biotech for SaaS CFO and blocks burned-company followups."""
    engine = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED, simulate_history=False)

    # Hard block on Biotech executive
    with pytest.raises(ValueError, match="incompatible"):
        engine.execute_approach("usr_elena_rostova", "usr_vanguard_vp_clin")

    # Rejects operative-on-operative or unknown target
    with pytest.raises(ValueError):
        engine.execute_approach("usr_elena_rostova", "usr_op_viktor")

    # Burn Elena at Apex Cloud via Dave Miller, then follow up on another Apex Cloud exec
    burn_ev = engine.record_match(
        operative_id="usr_elena_rostova",
        executive_id="usr_dave_miller",
        outcome=MatchOutcome.BURNED,
    )
    assert burn_ev.outcome == MatchOutcome.BURNED
    assert engine.is_burned("usr_elena_rostova", "usr_apex_vp_eng") is True

    followup = engine.execute_approach("usr_elena_rostova", "usr_apex_vp_eng")
    assert followup.outcome == MatchOutcome.REBUFFED
    assert abs(followup.elo_delta_op + followup.elo_delta_exec) < 1e-9
    _assert_no_hidden_score_leak(followup.outcome_text)


def test_approach_difficulty_distinguishes_verified_vs_unverified_family(
    world: WorldData,
) -> None:
    """Verified family edges increase approach_difficulty_score strictly more than unverified claims."""
    from app.models.domain import FamilyStatus, FamilySubtype, SocialEdge

    exec_verified = User(
        id="usr_exec_ver",
        name="Verified Exec",
        title="VP Engineering",
        company_id="comp_apex",
        level=5,
        department="Engineering",
        team="Platform",
    )
    exec_unverified = User(
        id="usr_exec_unver",
        name="Unverified Exec",
        title="VP Engineering",
        company_id="comp_apex",
        level=5,
        department="Engineering",
        team="Platform",
    )
    kin = User(
        id="usr_kin",
        name="Kin User",
        title="Director",
        company_id="comp_apex",
        level=4,
    )
    elena = next(u for u in world.users if u.id == "usr_elena_rostova")

    edge_ver = SocialEdge(
        id="edge_ver",
        user_a="usr_exec_ver",
        user_b="usr_kin",
        relationship_label="sibling",
        family_subtype=FamilySubtype.SIBLING,
        family_status=FamilyStatus.VERIFIED,
        created_at=world.reference_time,
    )
    edge_unver = SocialEdge(
        id="edge_unver",
        user_a="usr_exec_unver",
        user_b="usr_kin",
        relationship_label="alleged sibling",
        family_subtype=FamilySubtype.SIBLING,
        family_status=FamilyStatus.UNVERIFIED,
        created_at=world.reference_time,
    )

    mini_world = WorldData(
        seed=world.seed,
        reference_time=world.reference_time,
        companies=world.companies,
        users=[elena, exec_verified, exec_unverified, kin],
        edges=[edge_ver, edge_unver],
        messages=[],
        jobs=[],
        posts=[],
    )
    nepo_scores = {u.id: 50.0 for u in mini_world.users}
    weights = {"edge_ver": 0.90, "edge_unver": 0.90}

    engine = HoneypotEngine(mini_world, nepo_scores, weights, seed=SEED, simulate_history=False)
    by_id = {s.executive_id: s for s in engine.suggest_targets("usr_elena_rostova", limit=10)}

    assert by_id["usr_exec_ver"].approach_difficulty_score > by_id["usr_exec_unver"].approach_difficulty_score


def test_full_ledger_replay_and_score_free_dossiers_across_all_operatives(
    world: WorldData,
    baseline_nepo_scores: dict[str, float],
    baseline_edge_weights: dict[str, float],
) -> None:
    """Historical ledger replays cleanly from 1500.0, keeps Elena unburned at Apex, and leaks zero scores."""
    engine = HoneypotEngine(world, baseline_nepo_scores, baseline_edge_weights, seed=SEED, simulate_history=True)

    # Replay every ledger entry from initial 1500.0
    replayed: dict[str, float] = {uid: ELO_INITIAL_RATING for uid in engine.ratings}
    for ev in engine.ledger:
        assert ev.r_op_before == pytest.approx(replayed[ev.operative_id])
        assert ev.r_exec_before == pytest.approx(replayed[ev.executive_id])
        d_op = ev.r_op_after - ev.r_op_before
        d_ex = ev.r_exec_after - ev.r_exec_before
        assert abs(d_op + d_ex) < 1e-9
        replayed[ev.operative_id] = ev.r_op_after
        replayed[ev.executive_id] = ev.r_exec_after

    for uid, rating in engine.ratings.items():
        assert rating == pytest.approx(replayed[uid])

    # Hero Elena must remain unburned at Apex Cloud before live demo
    assert engine.is_burned("usr_elena_rostova", "usr_dave_miller") is False

    # Every operative's suggested target dossiers must remain score-free
    operatives = [u for u in world.users if u.is_operative]
    for op in operatives:
        suggestions = engine.suggest_targets(op.id, limit=50)
        assert len(suggestions) > 0
        for s in suggestions:
            _assert_no_hidden_score_leak(s.dossier_summary)
            for bullet in s.dossier_bullets:
                _assert_no_hidden_score_leak(bullet)
