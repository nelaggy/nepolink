"""RED-step contract tests for Phase 2: NepoRank, Wright fam_factor, Rot & Path to Power."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math

import pytest

from app.config import (
    FORMALITY_MAX,
    FORMALITY_MIN,
    PATH_EPSILON,
    RECIPROCITY_MAX,
    RECIPROCITY_MIN,
    ROT_GRACE_DAYS,
    ROT_RATE_IN_LAW,
    ROT_RATE_NORMAL,
    SEED,
    SENTIMENT_MAX,
    SENTIMENT_MIN,
    WRIGHT_KINSHIP_COEFFICIENTS,
)
from app.data.generator import generate_world
from app.engine.neporank import EdgeWeightBreakdown, NepoRankResult, compute_neporank
from app.engine.path_to_power import PathHop, PathToPowerResult, compute_path_to_power
from app.models.domain import (
    Company,
    FamilyStatus,
    FamilySubtype,
    Message,
    SocialEdge,
    User,
    WorldData,
)

REF_TIME = datetime(2026, 10, 15, 12, 0, 0, tzinfo=timezone.utc)


def _make_user(uid: str, name: str | None = None) -> User:
    return User(
        id=uid,
        name=name or uid,
        title="Member",
        company_id=None,
        level=None,
        department=None,
        team=None,
        manager_id=None,
        is_operative=False,
    )


def _make_edge(
    eid: str,
    user_a: str,
    user_b: str,
    *,
    label: str = "colleague",
    family_subtype: FamilySubtype | None = None,
    family_status: FamilyStatus = FamilyStatus.NONE,
    is_divorced: bool = False,
    age_days: int = 730,
) -> SocialEdge:
    return SocialEdge(
        id=eid,
        user_a=user_a,
        user_b=user_b,
        relationship_label=label,
        family_subtype=family_subtype,
        family_status=family_status,
        claimed_by=user_a if family_status == FamilyStatus.UNVERIFIED else None,
        is_divorced=is_divorced,
        created_at=REF_TIME - timedelta(days=age_days),
    )


def _make_messages(
    prefix: str,
    user_a: str,
    user_b: str,
    *,
    n_a_to_b: int,
    n_b_to_a: int,
    days_ago_list: list[float] | None = None,
    content_a: str = "Hey, let's catch up soon!",
    content_b: str = "Sounds great, let's do it!",
    start_idx: int = 1,
) -> list[Message]:
    msgs: list[Message] = []
    total = n_a_to_b + n_b_to_a
    if days_ago_list is None:
        days_ago_list = [float(5 + i * 3) for i in range(total)]
    assert len(days_ago_list) == total
    idx = 0
    for _ in range(n_a_to_b):
        msgs.append(
            Message(
                id=f"{prefix}_{start_idx + idx:04d}",
                sender_id=user_a,
                recipient_id=user_b,
                content=content_a,
                timestamp=REF_TIME - timedelta(days=days_ago_list[idx]),
            )
        )
        idx += 1
    for _ in range(n_b_to_a):
        msgs.append(
            Message(
                id=f"{prefix}_{start_idx + idx:04d}",
                sender_id=user_b,
                recipient_id=user_a,
                content=content_b,
                timestamp=REF_TIME - timedelta(days=days_ago_list[idx]),
            )
        )
        idx += 1
    return msgs


def _edge_between(world: WorldData, u1: str, u2: str) -> SocialEdge:
    pair = {u1, u2}
    for edge in world.edges:
        if {edge.user_a, edge.user_b} == pair:
            return edge
    raise AssertionError(f"Expected edge between {u1} and {u2}")


@pytest.fixture(scope="module")
def seeded_world() -> WorldData:
    return generate_world(seed=SEED)


@pytest.fixture(scope="module")
def seeded_neporank(seeded_world: WorldData) -> NepoRankResult:
    return compute_neporank(seeded_world)


# ---------------------------------------------------------------------------
# 1. Interface & structural invariants on seeded world
# ---------------------------------------------------------------------------


def test_neporank_result_structure_and_factor_bounds(
    seeded_world: WorldData,
    seeded_neporank: NepoRankResult,
) -> None:
    """compute_neporank populates bounded breakdowns, normalized scores, and badges."""
    assert isinstance(seeded_neporank, NepoRankResult)
    assert set(seeded_neporank.edge_weights.keys()) == {e.id for e in seeded_world.edges}
    user_ids = {u.id for u in seeded_world.users}
    assert set(seeded_neporank.nepo_scores.keys()) == user_ids
    assert set(seeded_neporank.global_pagerank.keys()) == user_ids
    assert set(seeded_neporank.certified_nepo.keys()) == user_ids
    assert set(seeded_neporank.rotting_edges.keys()) == user_ids

    for eid, bd in seeded_neporank.edge_weights.items():
        assert isinstance(bd, EdgeWeightBreakdown), f"Bad breakdown type for {eid}"
        assert 0.0 < bd.recency_weighted_frequency <= 1.0 + 1e-9
        assert SENTIMENT_MIN - 1e-9 <= bd.sentiment_polarity <= SENTIMENT_MAX + 1e-9
        assert FORMALITY_MIN - 1e-9 <= bd.formality_penalty <= FORMALITY_MAX + 1e-9
        assert RECIPROCITY_MIN - 1e-9 <= bd.reciprocity_ratio <= RECIPROCITY_MAX + 1e-9
        assert 0.0 < bd.relationship_age_curve <= 1.0 + 1e-9
        assert 1.0 <= bd.fam_factor <= 1.5 + 1e-9
        assert bd.silent_days >= 0.0
        assert isinstance(bd.is_rotting, bool)
        expected_weight = (
            bd.recency_weighted_frequency
            * bd.sentiment_polarity
            * bd.formality_penalty
            * bd.reciprocity_ratio
            * bd.relationship_age_curve
            * bd.fam_factor
        )
        assert bd.weight == pytest.approx(expected_weight, rel=1e-6)

    for score in seeded_neporank.nepo_scores.values():
        assert 0.0 <= score <= 100.0
    assert sum(seeded_neporank.global_pagerank.values()) == pytest.approx(1.0, rel=1e-4)
    assert all(pr > 0.0 for pr in seeded_neporank.global_pagerank.values())


# ---------------------------------------------------------------------------
# 2. Per-user baseline normalization (anti-"bad texter") & shrinkage m = 2
# ---------------------------------------------------------------------------


def test_per_user_baseline_normalization_protects_bad_texter() -> None:
    """Dry, formal, slow-replying texter's warm edge stays strong; cold outreach is penalized."""
    users = [
        _make_user("bad"),
        _make_user("inner"),
        _make_user("c1"),
        _make_user("c2"),
        _make_user("c3"),
        _make_user("chatty"),
        _make_user("close"),
        _make_user("f1"),
        _make_user("f2"),
        _make_user("f3"),
        _make_user("spammer"),
        _make_user("victim"),
        _make_user("v1"),
        _make_user("v2"),
        _make_user("v3"),
    ]
    edges = [
        # Bad texter's inner-circle edge & 3 routine threads (always terse/formal, slow replies)
        _make_edge("e_bad_inner", "bad", "inner"),
        _make_edge("e_bad_c1", "bad", "c1"),
        _make_edge("e_bad_c2", "bad", "c2"),
        _make_edge("e_bad_c3", "bad", "c3"),
        # Chatty texter's close edge & 3 casual threads
        _make_edge("e_chatty_close", "chatty", "close"),
        _make_edge("e_chatty_f1", "chatty", "f1"),
        _make_edge("e_chatty_f2", "chatty", "f2"),
        _make_edge("e_chatty_f3", "chatty", "f3"),
        # Cold outreach: spammer -> victim, while victim has normal reciprocal threads
        _make_edge("e_cold", "spammer", "victim"),
        _make_edge("e_vic_v1", "victim", "v1"),
        _make_edge("e_vic_v2", "victim", "v2"),
        _make_edge("e_vic_v3", "victim", "v3"),
    ]

    messages: list[Message] = []
    # Bad texter sends 2 replies vs 4 incoming with inner, 1 vs 4 with c1..c3
    messages.extend(_make_messages("m_bi", "bad", "inner", n_a_to_b=2, n_b_to_a=4))
    for i, peer in enumerate(["c1", "c2", "c3"], start=1):
        messages.extend(_make_messages(f"m_bc{i}", "bad", peer, n_a_to_b=1, n_b_to_a=4))

    # Chatty texter sends 3 vs 3 across all friends
    messages.extend(_make_messages("m_cc", "chatty", "close", n_a_to_b=3, n_b_to_a=3))
    for i, peer in enumerate(["f1", "f2", "f3"], start=1):
        messages.extend(_make_messages(f"m_cf{i}", "chatty", peer, n_a_to_b=3, n_b_to_a=3))

    # Cold outreach: spammer sends 4 messages, victim sends 0
    messages.extend(_make_messages("m_cold", "spammer", "victim", n_a_to_b=4, n_b_to_a=0))
    for i, peer in enumerate(["v1", "v2", "v3"], start=1):
        messages.extend(_make_messages(f"m_vv{i}", "victim", peer, n_a_to_b=3, n_b_to_a=3))

    thread_analysis = {
        "e_bad_inner": {"sentiment_polarity": 0.35, "formality_a_to_b": 0.70, "formality_b_to_a": 0.45},
        "e_bad_c1": {"sentiment_polarity": -0.10, "formality_a_to_b": 0.85, "formality_b_to_a": 0.55},
        "e_bad_c2": {"sentiment_polarity": -0.10, "formality_a_to_b": 0.85, "formality_b_to_a": 0.55},
        "e_bad_c3": {"sentiment_polarity": -0.10, "formality_a_to_b": 0.85, "formality_b_to_a": 0.55},
        "e_chatty_close": {"sentiment_polarity": 0.75, "formality_a_to_b": 0.15, "formality_b_to_a": 0.15},
        "e_chatty_f1": {"sentiment_polarity": 0.75, "formality_a_to_b": 0.15, "formality_b_to_a": 0.15},
        "e_chatty_f2": {"sentiment_polarity": 0.75, "formality_a_to_b": 0.15, "formality_b_to_a": 0.15},
        "e_chatty_f3": {"sentiment_polarity": 0.75, "formality_a_to_b": 0.15, "formality_b_to_a": 0.15},
        "e_cold": {"sentiment_polarity": -0.35, "formality_a_to_b": 0.95, "formality_b_to_a": 0.20},
        "e_vic_v1": {"sentiment_polarity": 0.65, "formality_a_to_b": 0.20, "formality_b_to_a": 0.20},
        "e_vic_v2": {"sentiment_polarity": 0.65, "formality_a_to_b": 0.20, "formality_b_to_a": 0.20},
        "e_vic_v3": {"sentiment_polarity": 0.65, "formality_a_to_b": 0.20, "formality_b_to_a": 0.20},
    }

    world = WorldData(
        seed=1,
        reference_time=REF_TIME,
        companies=[],
        users=users,
        edges=edges,
        messages=messages,
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world, thread_analysis=thread_analysis)

    w_bad_inner = res.edge_weights["e_bad_inner"]
    w_chatty_close = res.edge_weights["e_chatty_close"]
    w_cold = res.edge_weights["e_cold"]

    # Bad texter's warmest inner-circle edge scores comparably to chatty user's close edge
    assert w_bad_inner.weight >= 0.70 * w_chatty_close.weight
    assert w_bad_inner.reciprocity_ratio >= 0.90
    assert w_bad_inner.sentiment_polarity > 1.0

    # True one-way cold outreach still gets penalized across reciprocity, sentiment, and weight
    assert w_cold.weight < 0.45 * w_bad_inner.weight
    assert w_cold.reciprocity_ratio < w_bad_inner.reciprocity_ratio
    assert w_cold.sentiment_polarity < w_bad_inner.sentiment_polarity


def test_shrinkage_m2_prevents_one_edge_user_zero_deviation() -> None:
    """With BASELINE_SHRINKAGE_M=2, a 1-edge user's extreme thread still deviates from baseline."""
    users = [_make_user("loner_a"), _make_user("loner_b"), _make_user("bg1"), _make_user("bg2"), _make_user("bg3")]
    edges = [
        _make_edge("e_loner", "loner_a", "loner_b"),
        _make_edge("e_bg1", "bg1", "bg2"),
        _make_edge("e_bg2", "bg2", "bg3"),
        _make_edge("e_bg3", "bg1", "bg3"),
    ]
    messages = (
        _make_messages("m_l", "loner_a", "loner_b", n_a_to_b=3, n_b_to_a=3)
        + _make_messages("m_b1", "bg1", "bg2", n_a_to_b=2, n_b_to_a=2)
        + _make_messages("m_b2", "bg2", "bg3", n_a_to_b=2, n_b_to_a=2)
        + _make_messages("m_b3", "bg1", "bg3", n_a_to_b=2, n_b_to_a=2)
    )
    thread_analysis = {
        "e_loner": {"sentiment_polarity": 0.90, "formality_a_to_b": 0.90, "formality_b_to_a": 0.10},
        "e_bg1": {"sentiment_polarity": -0.20, "formality_a_to_b": 0.40, "formality_b_to_a": 0.40},
        "e_bg2": {"sentiment_polarity": -0.20, "formality_a_to_b": 0.40, "formality_b_to_a": 0.40},
        "e_bg3": {"sentiment_polarity": -0.20, "formality_a_to_b": 0.40, "formality_b_to_a": 0.40},
    }
    world = WorldData(
        seed=2,
        reference_time=REF_TIME,
        companies=[],
        users=users,
        edges=edges,
        messages=messages,
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world, thread_analysis=thread_analysis)
    loner_bd = res.edge_weights["e_loner"]

    # Without shrinkage (m=0), mu_sent(loner_a)=mu_sent(loner_b)=0.90 -> sentiment_polarity==1.0
    # and formality_penalty==1.0. With m=2, global mean pulls baselines so both deviate cleanly.
    assert loner_bd.sentiment_polarity > 1.10
    assert loner_bd.formality_penalty < 0.80


def test_seeded_world_dave_miller_inner_circle_resists_bad_texter_penalty(
    seeded_world: WorldData,
    seeded_neporank: NepoRankResult,
) -> None:
    """In the seeded world, dry/formal Dave Miller keeps strong ties with his inner circle."""
    deputy_edge = _edge_between(seeded_world, "usr_dave_miller", "usr_apex_dir_fin")
    ceo_edge = _edge_between(seeded_world, "usr_dave_miller", "usr_apex_ceo")
    deputy_bd = seeded_neporank.edge_weights[deputy_edge.id]
    ceo_bd = seeded_neporank.edge_weights[ceo_edge.id]

    # 3-message threads over 1..160d have recency_weighted_frequency ~0.44, so the exact
    # PLAN.md §3.1 product places Dave's inner circle around ~0.31-0.32 (well above the 0.25
    # strong-tie sponsor threshold, above Dave's weak contacts, and >3x cold one-way outreach).
    assert deputy_bd.weight > 0.25
    assert ceo_bd.weight > 0.25
    assert deputy_bd.sentiment_polarity > 1.0
    assert ceo_bd.sentiment_polarity > 1.0
    assert deputy_bd.is_rotting is False
    assert ceo_bd.is_rotting is False

    weak_edge = _edge_between(seeded_world, "usr_dave_miller", "usr_loomis_ic1_inv")
    cold_edge = _edge_between(seeded_world, "usr_op_dominic", "usr_stripe_ceo")
    assert deputy_bd.weight > 2.0 * seeded_neporank.edge_weights[weak_edge.id].weight
    assert ceo_bd.weight > 2.0 * seeded_neporank.edge_weights[weak_edge.id].weight
    assert deputy_bd.weight > 3.0 * seeded_neporank.edge_weights[cold_edge.id].weight
    assert ceo_bd.weight > 3.0 * seeded_neporank.edge_weights[cold_edge.id].weight


# ---------------------------------------------------------------------------
# 3. Wright's kinship coefficient (fam_factor)
# ---------------------------------------------------------------------------


def test_wright_kinship_all_eight_subtypes_and_ordering() -> None:
    """All 8 Wright subtypes match exact fam_factor; sibling > first_cousin > unverified cousin."""
    subtypes = list(FamilySubtype)
    users = [_make_user("hub")] + [_make_user(f"rel_{i}") for i in range(len(subtypes) + 3)]
    edges: list[SocialEdge] = []
    messages: list[Message] = []
    thread_analysis: dict[str, dict] = {}

    for i, subtype in enumerate(subtypes):
        eid = f"e_{subtype.value}"
        peer = f"rel_{i}"
        edges.append(
            _make_edge(
                eid,
                "hub",
                peer,
                label=subtype.value,
                family_subtype=subtype,
                family_status=FamilyStatus.VERIFIED,
                age_days=730,
            )
        )
        messages.extend(_make_messages(f"m_{i}", "hub", peer, n_a_to_b=3, n_b_to_a=3))
        thread_analysis[eid] = {
            "sentiment_polarity": 0.50,
            "formality_a_to_b": 0.30,
            "formality_b_to_a": 0.30,
        }

    # Unverified cousin, rejected sibling, and non-family control with identical history
    extra_specs = [
        ("e_unverified_cousin", f"rel_{len(subtypes)}", FamilySubtype.FIRST_COUSIN, FamilyStatus.UNVERIFIED),
        ("e_rejected_sibling", f"rel_{len(subtypes) + 1}", FamilySubtype.SIBLING, FamilyStatus.REJECTED),
        ("e_non_family", f"rel_{len(subtypes) + 2}", None, FamilyStatus.NONE),
    ]
    for idx, (eid, peer, fsub, fstat) in enumerate(extra_specs):
        edges.append(_make_edge(eid, "hub", peer, family_subtype=fsub, family_status=fstat, age_days=730))
        messages.extend(_make_messages(f"m_ex_{idx}", "hub", peer, n_a_to_b=3, n_b_to_a=3))
        thread_analysis[eid] = {
            "sentiment_polarity": 0.50,
            "formality_a_to_b": 0.30,
            "formality_b_to_a": 0.30,
        }

    world = WorldData(
        seed=3,
        reference_time=REF_TIME,
        companies=[],
        users=users,
        edges=edges,
        messages=messages,
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world, thread_analysis=thread_analysis)

    for subtype in subtypes:
        eid = f"e_{subtype.value}"
        expected = 1.0 + WRIGHT_KINSHIP_COEFFICIENTS[subtype.value]
        assert res.edge_weights[eid].fam_factor == pytest.approx(expected, rel=1e-9)

    assert res.edge_weights["e_unverified_cousin"].fam_factor == pytest.approx(1.0)
    assert res.edge_weights["e_rejected_sibling"].fam_factor == pytest.approx(1.0)
    assert res.edge_weights["e_non_family"].fam_factor == pytest.approx(1.0)

    w_sibling = res.edge_weights["e_sibling"].weight
    w_cousin = res.edge_weights["e_first_cousin"].weight
    w_unverified = res.edge_weights["e_unverified_cousin"].weight

    assert w_sibling > w_cousin > w_unverified
    assert w_sibling / w_cousin == pytest.approx(1.50 / 1.125, rel=1e-6)
    assert w_cousin / w_unverified == pytest.approx(1.125 / 1.00, rel=1e-6)


# ---------------------------------------------------------------------------
# 4. Relationship rot & immunity
# ---------------------------------------------------------------------------


def test_rot_immunity_blood_in_law_divorced_and_non_family() -> None:
    """After 500 silent days: blood immune, in_law 50% rot, divorced/non-family 100% rot."""
    users = [_make_user("u0"), _make_user("u_blood"), _make_user("u_inlaw"), _make_user("u_div"), _make_user("u_friend")]
    edges = [
        _make_edge("e_blood", "u0", "u_blood", family_subtype=FamilySubtype.SIBLING, family_status=FamilyStatus.VERIFIED, age_days=730),
        _make_edge("e_inlaw", "u0", "u_inlaw", family_subtype=FamilySubtype.IN_LAW, family_status=FamilyStatus.VERIFIED, is_divorced=False, age_days=730),
        _make_edge("e_div", "u0", "u_div", family_subtype=FamilySubtype.IN_LAW, family_status=FamilyStatus.VERIFIED, is_divorced=True, age_days=730),
        _make_edge("e_friend", "u0", "u_friend", family_subtype=None, family_status=FamilyStatus.NONE, age_days=730),
    ]
    silent_days = [500.0, 505.0]
    messages = (
        _make_messages("mb", "u0", "u_blood", n_a_to_b=1, n_b_to_a=1, days_ago_list=silent_days)
        + _make_messages("mi", "u0", "u_inlaw", n_a_to_b=1, n_b_to_a=1, days_ago_list=silent_days)
        + _make_messages("md", "u0", "u_div", n_a_to_b=1, n_b_to_a=1, days_ago_list=silent_days)
        + _make_messages("mf", "u0", "u_friend", n_a_to_b=1, n_b_to_a=1, days_ago_list=silent_days)
    )
    thread_analysis = {
        e.id: {"sentiment_polarity": 0.40, "formality_a_to_b": 0.30, "formality_b_to_a": 0.30}
        for e in edges
    }
    world = WorldData(
        seed=4,
        reference_time=REF_TIME,
        companies=[],
        users=users,
        edges=edges,
        messages=messages,
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world, thread_analysis=thread_analysis)

    bd_blood = res.edge_weights["e_blood"]
    bd_inlaw = res.edge_weights["e_inlaw"]
    bd_div = res.edge_weights["e_div"]
    bd_friend = res.edge_weights["e_friend"]

    assert bd_blood.silent_days == pytest.approx(500.0, abs=1e-6)
    # Blood family: age >= 730d -> growth = 1.0, rot = 1.0 (zero decay)
    assert bd_blood.relationship_age_curve == pytest.approx(1.0, rel=1e-6)
    assert bd_blood.is_rotting is False

    # Married in-law: 50% rot rate
    expected_inlaw_curve = math.exp(-ROT_RATE_IN_LAW * (500.0 - ROT_GRACE_DAYS))
    assert bd_inlaw.relationship_age_curve == pytest.approx(expected_inlaw_curve, rel=1e-5)

    # Divorced in-law & non-family: full normal rot rate and is_rotting=True
    expected_normal_curve = math.exp(-ROT_RATE_NORMAL * (500.0 - ROT_GRACE_DAYS))
    assert bd_div.relationship_age_curve == pytest.approx(expected_normal_curve, rel=1e-5)
    assert bd_friend.relationship_age_curve == pytest.approx(expected_normal_curve, rel=1e-5)
    assert bd_div.is_rotting is True
    assert bd_friend.is_rotting is True

    assert bd_blood.relationship_age_curve > bd_inlaw.relationship_age_curve > bd_div.relationship_age_curve
    assert "e_friend" in res.rotting_edges["u0"]
    assert "e_friend" in res.rotting_edges["u_friend"]
    assert "e_div" in res.rotting_edges["u0"]
    assert "e_blood" not in res.rotting_edges["u0"]


def test_seeded_world_priya_nair_rot_and_chloe_family_immunity(
    seeded_world: WorldData,
    seeded_neporank: NepoRankResult,
) -> None:
    """In the seeded world, Chloe<->Priya is rotting; Chloe's verified family edges are immune."""
    priya_edge = _edge_between(seeded_world, "usr_chloe_vance", "usr_priya_nair")
    priya_bd = seeded_neporank.edge_weights[priya_edge.id]
    assert priya_bd.silent_days >= 90.0
    assert priya_bd.is_rotting is True
    assert priya_edge.id in seeded_neporank.rotting_edges["usr_chloe_vance"]

    for family_id in ("usr_richard_vance", "usr_tessa_vance", "usr_catherine_vance", "usr_arthur_vance", "usr_diana_vance"):
        f_edge = _edge_between(seeded_world, "usr_chloe_vance", family_id)
        f_bd = seeded_neporank.edge_weights[f_edge.id]
        assert f_bd.is_rotting is False
        assert f_edge.id not in seeded_neporank.rotting_edges["usr_chloe_vance"]


# ---------------------------------------------------------------------------
# 5. Certified Nepo badge & Personalized PageRank
# ---------------------------------------------------------------------------


def test_certified_nepo_badge_and_nepo_scores(
    seeded_world: WorldData,
    seeded_neporank: NepoRankResult,
) -> None:
    """Chloe Vance is Certified Nepo; unverified-only and non-family users are not."""
    assert seeded_neporank.certified_nepo["usr_chloe_vance"] is True
    assert seeded_neporank.certified_nepo["usr_richard_vance"] is True
    assert seeded_neporank.certified_nepo["usr_tessa_vance"] is True

    # Marcus Vance only has an unverified claim to Chloe
    assert seeded_neporank.certified_nepo["usr_marcus_vance"] is False
    # Dave Miller and Elena Rostova have no verified family edges
    assert seeded_neporank.certified_nepo["usr_dave_miller"] is False
    assert seeded_neporank.certified_nepo["usr_elena_rostova"] is False

    # Chloe's dense family ego-network outscores sparse operative accounts
    assert seeded_neporank.nepo_scores["usr_chloe_vance"] > seeded_neporank.nepo_scores["usr_elena_rostova"]


# ---------------------------------------------------------------------------
# 6. Path to Power (Dijkstra over -ln(max(w, 1e-4)))
# ---------------------------------------------------------------------------


def test_path_to_power_dijkstra_prefers_multiplicatively_stronger_multi_hop() -> None:
    """Dijkstra over -ln(max(w, 1e-4)) prefers two 0.80 hops (0.64) over one 0.10 hop."""
    users = [_make_user("a"), _make_user("b"), _make_user("c"), _make_user("isolated")]
    edges = [
        _make_edge("e_ab", "a", "b", family_subtype=FamilySubtype.SIBLING, family_status=FamilyStatus.VERIFIED),
        _make_edge("e_bc", "b", "c"),
        _make_edge("e_ac", "a", "c"),
    ]
    # Give a-b and b-c recent balanced messages, and a-c old silent 1-way message
    messages = (
        _make_messages("mab", "a", "b", n_a_to_b=6, n_b_to_a=6, days_ago_list=[float(i + 1) for i in range(12)])
        + _make_messages("mbc", "b", "c", n_a_to_b=6, n_b_to_a=6, days_ago_list=[float(i + 1) for i in range(12)])
        + _make_messages("mac", "a", "c", n_a_to_b=1, n_b_to_a=0, days_ago_list=[400.0])
    )
    world = WorldData(
        seed=5,
        reference_time=REF_TIME,
        companies=[],
        users=users,
        edges=edges,
        messages=messages,
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world)
    w_ab = res.edge_weights["e_ab"].weight
    w_bc = res.edge_weights["e_bc"].weight
    w_ac = res.edge_weights["e_ac"].weight
    assert w_ab * w_bc > w_ac

    path = compute_path_to_power(world, res, "a", "c")
    assert isinstance(path, PathToPowerResult)
    assert path.from_id == "a"
    assert path.to_id == "c"
    assert [h.edge_id for h in path.hops] == ["e_ab", "e_bc"]
    assert all(isinstance(h, PathHop) for h in path.hops)
    assert path.hops[0].fam_factor == pytest.approx(1.50)
    assert path.hops[1].fam_factor == pytest.approx(1.00)
    assert path.total_strength == pytest.approx(w_ab * w_bc, rel=1e-6)
    expected_cost = -math.log(max(w_ab, PATH_EPSILON)) - math.log(max(w_bc, PATH_EPSILON))
    assert path.total_cost == pytest.approx(expected_cost, rel=1e-6)

    assert compute_path_to_power(world, res, "a", "isolated") is None


def test_path_to_power_seeded_chloe_to_stripe_ceo(
    seeded_world: WorldData,
    seeded_neporank: NepoRankResult,
) -> None:
    """Chloe reaches Stripe CEO through weighted shortest path with exact hop math."""
    path = compute_path_to_power(seeded_world, seeded_neporank, "usr_chloe_vance", "usr_stripe_ceo")
    assert path is not None
    assert len(path.hops) >= 2
    assert path.hops[0].from_user_id == "usr_chloe_vance"
    assert path.hops[-1].to_user_id == "usr_stripe_ceo"
    for idx in range(len(path.hops) - 1):
        assert path.hops[idx].to_user_id == path.hops[idx + 1].from_user_id

    prod_strength = 1.0
    sum_cost = 0.0
    for hop in path.hops:
        bd = seeded_neporank.edge_weights[hop.edge_id]
        assert hop.weight == pytest.approx(bd.weight, rel=1e-6)
        assert hop.fam_factor == pytest.approx(bd.fam_factor, rel=1e-6)
        prod_strength *= hop.weight
        sum_cost += -math.log(max(hop.weight, PATH_EPSILON))

    assert path.total_strength == pytest.approx(prod_strength, rel=1e-6)
    assert path.total_cost == pytest.approx(sum_cost, rel=1e-6)


# ---------------------------------------------------------------------------
# 7. Edge cases: empty/isolated graph, rot boundary, negative-cost cycle guard
# ---------------------------------------------------------------------------


def test_empty_world_and_isolated_user_zero_message_edge() -> None:
    """Empty world returns empty maps; isolated user and 0-message edge stay bounded."""
    empty_world = WorldData(
        seed=6,
        reference_time=REF_TIME,
        companies=[],
        users=[],
        edges=[],
        messages=[],
        jobs=[],
        posts=[],
    )
    empty_res = compute_neporank(empty_world)
    assert empty_res.edge_weights == {}
    assert empty_res.nepo_scores == {}
    assert empty_res.global_pagerank == {}
    assert empty_res.certified_nepo == {}
    assert empty_res.rotting_edges == {}

    world = WorldData(
        seed=7,
        reference_time=REF_TIME,
        companies=[],
        users=[_make_user("u1"), _make_user("u2"), _make_user("lonely")],
        edges=[_make_edge("e_empty", "u1", "u2", age_days=200)],
        messages=[],
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world)
    bd = res.edge_weights["e_empty"]
    assert bd.recency_weighted_frequency == pytest.approx(1e-6)
    assert bd.silent_days == pytest.approx(200.0)
    assert bd.is_rotting is True
    assert res.nepo_scores["lonely"] == pytest.approx(0.0)
    assert res.certified_nepo["lonely"] is False
    assert res.rotting_edges["lonely"] == []
    assert res.global_pagerank["lonely"] > 0.0


def test_rot_90_day_boundary_and_married_vs_divorced_in_law() -> None:
    """Rot alert triggers at >= 90 silent days for normal & divorced in-law, not at 89d or married in-law."""
    users = [_make_user("a"), _make_user("b89"), _make_user("b90"), _make_user("b_inlaw"), _make_user("b_div")]
    edges = [
        _make_edge("e_89", "a", "b89", age_days=730),
        _make_edge("e_90", "a", "b90", age_days=730),
        _make_edge("e_inlaw", "a", "b_inlaw", family_subtype=FamilySubtype.IN_LAW, family_status=FamilyStatus.VERIFIED, is_divorced=False, age_days=730),
        _make_edge("e_div", "a", "b_div", family_subtype=FamilySubtype.IN_LAW, family_status=FamilyStatus.VERIFIED, is_divorced=True, age_days=730),
    ]
    messages = (
        _make_messages("m89", "a", "b89", n_a_to_b=1, n_b_to_a=1, days_ago_list=[89.0, 95.0])
        + _make_messages("m90", "a", "b90", n_a_to_b=1, n_b_to_a=1, days_ago_list=[90.0, 95.0])
        + _make_messages("min", "a", "b_inlaw", n_a_to_b=1, n_b_to_a=1, days_ago_list=[120.0, 125.0])
        + _make_messages("mdiv", "a", "b_div", n_a_to_b=1, n_b_to_a=1, days_ago_list=[90.0, 95.0])
    )
    world = WorldData(
        seed=8,
        reference_time=REF_TIME,
        companies=[],
        users=users,
        edges=edges,
        messages=messages,
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world)
    assert res.edge_weights["e_89"].is_rotting is False
    assert res.edge_weights["e_90"].is_rotting is True
    assert res.edge_weights["e_inlaw"].is_rotting is False
    assert res.edge_weights["e_div"].is_rotting is True
    assert res.certified_nepo["b_inlaw"] is True
    assert res.certified_nepo["b_div"] is False


def test_path_to_power_self_unknown_and_family_weight_gt_one_simple_path() -> None:
    """Self-path is trivial, unknown ID returns None, and w > 1 edges do not cause cycles."""
    users = [_make_user("a"), _make_user("b"), _make_user("c")]
    edges = [
        _make_edge("e_ab", "a", "b", family_subtype=FamilySubtype.SIBLING, family_status=FamilyStatus.VERIFIED, age_days=730),
        _make_edge("e_bc", "b", "c", family_subtype=FamilySubtype.SIBLING, family_status=FamilyStatus.VERIFIED, age_days=730),
    ]
    messages = (
        _make_messages("mab", "a", "b", n_a_to_b=10, n_b_to_a=10, days_ago_list=[float(i + 1) for i in range(20)])
        + _make_messages("mbc", "b", "c", n_a_to_b=10, n_b_to_a=10, days_ago_list=[float(i + 1) for i in range(20)])
    )
    world = WorldData(
        seed=9,
        reference_time=REF_TIME,
        companies=[],
        users=users,
        edges=edges,
        messages=messages,
        jobs=[],
        posts=[],
    )
    res = compute_neporank(world)
    assert res.edge_weights["e_ab"].weight > 1.0
    assert res.edge_weights["e_bc"].weight > 1.0

    self_path = compute_path_to_power(world, res, "a", "a")
    assert self_path is not None
    assert self_path.hops == []
    assert self_path.total_cost == pytest.approx(0.0)
    assert self_path.total_strength == pytest.approx(1.0)

    assert compute_path_to_power(world, res, "a", "missing") is None

    path = compute_path_to_power(world, res, "a", "c")
    assert path is not None
    assert [h.edge_id for h in path.hops] == ["e_ab", "e_bc"]
    visited = [path.hops[0].from_user_id] + [h.to_user_id for h in path.hops]
    assert len(visited) == len(set(visited))
