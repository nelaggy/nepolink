"""RED-step contract tests for Phase 1: Synthetic World Generator & Domain Models."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.config import SEED, WRIGHT_KINSHIP_COEFFICIENTS
from app.data.generator import generate_world
from app.data.loader import load_world, save_world
from app.models.domain import (
    Company,
    FamilyStatus,
    FamilySubtype,
    Job,
    Message,
    Post,
    SocialEdge,
    User,
    WorldData,
)
from app.models.honeypot import ExecutiveSignals, OperativeProfile

EXPECTED_COMPANIES = {
    "Stripe",
    "Apex Cloud",
    "Meridian AI",
    "Vanguard Bio",
    "Loomis Capital",
}

EXPECTED_FAMILY_SUBTYPES = {
    "parent_child",
    "sibling",
    "grandparent_grandchild",
    "aunt_uncle",
    "niece_nephew",
    "first_cousin",
    "first_cousin_once_removed",
    "in_law",
}


@pytest.fixture(scope="module")
def world() -> WorldData:
    """Generate the canonical seeded synthetic world once for read-only assertions."""
    return generate_world(seed=SEED)


def _user_map(world: WorldData) -> dict[str, User]:
    return {u.id: u for u in world.users}


def _company_map(world: WorldData) -> dict[str, Company]:
    return {c.id: c for c in world.companies}


def _find_user(world: WorldData, name: str) -> User:
    matches = [u for u in world.users if u.name == name]
    assert len(matches) == 1, f"Expected exactly 1 user named {name!r}, found {len(matches)}"
    return matches[0]


def _neighbors(world: WorldData, user_id: str) -> list[tuple[str, SocialEdge]]:
    result: list[tuple[str, SocialEdge]] = []
    for edge in world.edges:
        if edge.user_a == user_id:
            result.append((edge.user_b, edge))
        elif edge.user_b == user_id:
            result.append((edge.user_a, edge))
    return result


def _edge_between(world: WorldData, u1: str, u2: str) -> SocialEdge | None:
    pair = {u1, u2}
    for edge in world.edges:
        if {edge.user_a, edge.user_b} == pair:
            return edge
    return None


def _pair_messages(world: WorldData, u1: str, u2: str) -> list[Message]:
    pair = {u1, u2}
    return [m for m in world.messages if {m.sender_id, m.recipient_id} == pair]


# ---------------------------------------------------------------------------
# 1. Domain model & contract checks
# ---------------------------------------------------------------------------


def test_models_are_pydantic_v2() -> None:
    """All domain and honeypot schemas are Pydantic v2 BaseModels with expected enums."""
    for model_cls in (
        Company,
        User,
        SocialEdge,
        Message,
        Job,
        Post,
        WorldData,
        OperativeProfile,
        ExecutiveSignals,
    ):
        assert issubclass(model_cls, BaseModel)

    assert {member.value for member in FamilySubtype} == EXPECTED_FAMILY_SUBTYPES
    assert set(WRIGHT_KINSHIP_COEFFICIENTS.keys()) == EXPECTED_FAMILY_SUBTYPES
    assert {FamilyStatus.NONE.value, FamilyStatus.UNVERIFIED.value, FamilyStatus.VERIFIED.value}.issubset(
        {member.value for member in FamilyStatus}
    )


# ---------------------------------------------------------------------------
# 2. Determinism
# ---------------------------------------------------------------------------


def test_determinism_same_seed_identical_output() -> None:
    """Repeated calls with seed=67 (and default SEED) yield byte-for-byte identical data."""
    w1 = generate_world(seed=67)
    w2 = generate_world(seed=67)
    w_default = generate_world()

    assert isinstance(w1, WorldData)
    assert w1.seed == 67
    assert w1.reference_time.tzinfo is not None
    assert w1.model_dump() == w2.model_dump()
    if SEED == 67:
        assert w1.model_dump() == w_default.model_dump()


def test_different_seed_produces_different_world() -> None:
    """Changing the seed varies randomized graph/message attributes."""
    w_67 = generate_world(seed=67)
    w_other = generate_world(seed=999)

    assert w_other.seed == 999
    assert w_67.model_dump() != w_other.model_dump()


# ---------------------------------------------------------------------------
# 3. Companies & Org Charts
# ---------------------------------------------------------------------------


def test_companies_present(world: WorldData) -> None:
    """World contains the 5 required companies with distinct IDs and industries."""
    assert len(world.companies) == 5
    names = {c.name for c in world.companies}
    assert names == EXPECTED_COMPANIES
    assert len({c.id for c in world.companies}) == 5
    for company in world.companies:
        assert company.industry.strip() != ""


def test_org_charts_are_valid_multi_level_dags(world: WorldData) -> None:
    """Each company has levels 1..6, exactly 1 CEO at level 6, and a valid reporting DAG."""
    users_by_id = _user_map(world)

    for company in world.companies:
        employees = [
            u for u in world.users if u.company_id == company.id and not u.is_operative
        ]
        assert len(employees) >= 8, f"{company.name} has too few employees ({len(employees)})"

        levels = {u.level for u in employees}
        assert levels.issubset({1, 2, 3, 4, 5, 6})
        assert len(levels) >= 4, f"{company.name} org chart lacks level depth: {levels}"

        ceos = [u for u in employees if u.level == 6]
        assert len(ceos) == 1, f"{company.name} must have exactly 1 CEO at level 6"
        ceo = ceos[0]
        assert ceo.manager_id is None

        for emp in employees:
            assert emp.level is not None
            assert emp.department and emp.department.strip()
            assert emp.team and emp.team.strip()
            if emp.level < 6:
                assert emp.manager_id is not None, f"{emp.name} (L{emp.level}) missing manager_id"
                assert emp.manager_id in users_by_id
                manager = users_by_id[emp.manager_id]
                assert manager.company_id == company.id
                assert not manager.is_operative
                assert manager.level is not None and manager.level > emp.level

        # Verify every employee's reporting chain terminates at the company's single CEO without cycles.
        for emp in employees:
            visited: set[str] = set()
            curr: User | None = emp
            while curr is not None and curr.manager_id is not None:
                assert curr.id not in visited, f"Cycle in {company.name} reporting chain at {curr.name}"
                visited.add(curr.id)
                curr = users_by_id[curr.manager_id]
            assert curr is not None and curr.id == ceo.id


# ---------------------------------------------------------------------------
# 4. Population & Hero Personas
# ---------------------------------------------------------------------------


def test_population_counts_and_operatives(world: WorldData) -> None:
    """World has ~60-80 non-operative users across the 5 companies plus ~8 operatives."""
    assert len({u.id for u in world.users}) == len(world.users)

    company_ids = {c.id for c in world.companies}
    non_operatives = [u for u in world.users if not u.is_operative]
    company_employees = [u for u in non_operatives if u.company_id in company_ids]
    operatives = [u for u in world.users if u.is_operative]

    assert 55 <= len(company_employees) <= 85
    assert 60 <= len(non_operatives) <= 85
    assert 6 <= len(operatives) <= 12

    for op in operatives:
        assert op.company_id is None
        assert op.level is None
        assert op.department is None
        assert op.team is None
        assert op.manager_id is None
        assert op.executive_signals is None
        assert op.operative_profile is not None
        assert isinstance(op.operative_profile, OperativeProfile)
        assert op.operative_profile.cover_industry.strip() != ""
        assert 0.0 <= op.operative_profile.attractiveness <= 1.0
        assert 0.0 <= op.operative_profile.cover_sophistication <= 1.0

    for emp in company_employees:
        assert emp.operative_profile is None

    # Phase 3 requires a sizable executive pool (>= 18 executives with signals)
    executives_with_signals = [
        u for u in company_employees if u.level is not None and u.level >= 3 and u.executive_signals is not None
    ]
    assert len(executives_with_signals) >= 18


def test_hero_chloe_vance(world: WorldData) -> None:
    """Hero 1 (Chloe Vance) has verified Stripe uncle/cousin, rotting friend Priya, and unverified Marcus."""
    chloe = _find_user(world, "Chloe Vance")
    assert not chloe.is_operative
    users_by_id = _user_map(world)
    companies_by_id = _company_map(world)
    stripe = next(c for c in world.companies if c.name == "Stripe")

    chloe_neighbors = _neighbors(world, chloe.id)

    # Verified uncle who is VP Engineering at Stripe
    uncle_matches = [
        (users_by_id[other_id], edge)
        for other_id, edge in chloe_neighbors
        if edge.family_status == FamilyStatus.VERIFIED
        and edge.family_subtype in {FamilySubtype.AUNT_UNCLE, FamilySubtype.NIECE_NEPHEW}
        and users_by_id[other_id].company_id == stripe.id
        and "vp" in users_by_id[other_id].title.lower()
        and "engineering" in users_by_id[other_id].title.lower()
    ]
    assert len(uncle_matches) >= 1, "Chloe needs a verified uncle who is VP Engineering at Stripe"

    # Verified first cousin who is Staff Designer at Stripe
    cousin_matches = [
        (users_by_id[other_id], edge)
        for other_id, edge in chloe_neighbors
        if edge.family_status == FamilyStatus.VERIFIED
        and edge.family_subtype == FamilySubtype.FIRST_COUSIN
        and users_by_id[other_id].company_id == stripe.id
        and "staff" in users_by_id[other_id].title.lower()
        and "designer" in users_by_id[other_id].title.lower()
    ]
    assert len(cousin_matches) >= 1, "Chloe needs a verified first cousin who is Staff Designer at Stripe"

    # College friend Priya Nair with last message >= 90 days before reference_time
    priya = _find_user(world, "Priya Nair")
    priya_edge = _edge_between(world, chloe.id, priya.id)
    assert priya_edge is not None
    assert priya_edge.family_subtype is None
    assert priya_edge.family_status == FamilyStatus.NONE
    priya_msgs = _pair_messages(world, chloe.id, priya.id)
    assert len(priya_msgs) >= 1
    last_priya_msg = max(priya_msgs, key=lambda m: m.timestamp)
    silent_days = (world.reference_time - last_priya_msg.timestamp).total_seconds() / 86400.0
    assert silent_days >= 90.0
    assert last_priya_msg.timestamp.month == 3

    # Chloe has >= 3 connections at Stripe and 0 operative connections
    stripe_conns = [
        other_id for other_id, _ in chloe_neighbors if users_by_id[other_id].company_id == stripe.id
    ]
    assert len(stripe_conns) >= 3
    assert all(not users_by_id[other_id].is_operative for other_id, _ in chloe_neighbors)

    # One-sided unverified family claim from Marcus Vance
    marcus = _find_user(world, "Marcus Vance")
    marcus_edge = _edge_between(world, chloe.id, marcus.id)
    assert marcus_edge is not None
    assert marcus_edge.family_subtype is not None
    assert marcus_edge.family_status == FamilyStatus.UNVERIFIED
    assert marcus_edge.claimed_by == marcus.id

    # Sanity check Stripe company mapping
    assert companies_by_id[stripe.id].name == "Stripe"


def test_hero_elena_rostova(world: WorldData) -> None:
    """Hero 2 (Elena Rostova) is an operative with Fractional SaaS CFO cover and high traits."""
    elena = _find_user(world, "Elena Rostova")
    assert elena.is_operative is True
    assert elena.operative_profile is not None
    assert "fractional saas cfo" in elena.title.lower() or "fractional saas cfo" in elena.operative_profile.cover_title.lower()
    assert "saas" in elena.operative_profile.cover_industry.lower()
    assert elena.operative_profile.attractiveness >= 0.8
    assert elena.operative_profile.cover_sophistication >= 0.8


def test_hero_dave_miller(world: WorldData) -> None:
    """Hero 3 (Dave Miller) is VP Finance at Apex Cloud with conference & NDA leak signals."""
    dave = _find_user(world, "Dave Miller")
    apex = next(c for c in world.companies if c.name == "Apex Cloud")

    assert dave.is_operative is False
    assert dave.company_id == apex.id
    assert "vp" in dave.title.lower() and "finance" in dave.title.lower()
    assert dave.executive_signals is not None
    assert isinstance(dave.executive_signals, ExecutiveSignals)
    assert dave.executive_signals.conferences_per_year >= 4
    assert dave.executive_signals.nda_complaints >= 1


# ---------------------------------------------------------------------------
# 5. Social Graph & Family Ties
# ---------------------------------------------------------------------------


def test_social_graph_structure_and_family_subtypes(world: WorldData) -> None:
    """Graph has ~200-400 unique undirected edges, no self-loops, all 8 Wright subtypes, and unverified claims."""
    users_by_id = _user_map(world)
    assert 200 <= len(world.edges) <= 400
    assert len({e.id for e in world.edges}) == len(world.edges)

    seen_pairs: set[frozenset[str]] = set()
    subtypes_present: set[str] = set()
    verified_subtypes: set[str] = set()
    unverified_claims: list[SocialEdge] = []
    in_law_edges: list[SocialEdge] = []

    for edge in world.edges:
        assert edge.user_a in users_by_id
        assert edge.user_b in users_by_id
        assert edge.user_a != edge.user_b, f"Self-loop detected on {edge.user_a}"

        pair = frozenset({edge.user_a, edge.user_b})
        assert pair not in seen_pairs, f"Duplicate undirected edge for {pair}"
        seen_pairs.add(pair)

        assert edge.created_at <= world.reference_time
        assert edge.is_divorced is False

        if edge.family_subtype is not None:
            subtypes_present.add(edge.family_subtype.value)
            assert edge.family_status in {FamilyStatus.VERIFIED, FamilyStatus.UNVERIFIED}
            if edge.family_status == FamilyStatus.VERIFIED:
                verified_subtypes.add(edge.family_subtype.value)
            if edge.family_status == FamilyStatus.UNVERIFIED:
                assert edge.claimed_by in {edge.user_a, edge.user_b}
                unverified_claims.append(edge)
            if edge.family_subtype == FamilySubtype.IN_LAW:
                in_law_edges.append(edge)
        else:
            assert edge.family_status == FamilyStatus.NONE
            assert edge.claimed_by is None

    assert subtypes_present == EXPECTED_FAMILY_SUBTYPES
    assert verified_subtypes == EXPECTED_FAMILY_SUBTYPES
    assert len(unverified_claims) >= 2
    assert len(in_law_edges) >= 1


# ---------------------------------------------------------------------------
# 6. Simulated Messages
# ---------------------------------------------------------------------------


def test_messages_valid_endpoints_variety_and_rot_gaps(world: WorldData) -> None:
    """500-1200 messages map to valid edges, have register variety, and include >=90d rot silence gaps."""
    assert 500 <= len(world.messages) <= 1200
    assert len({m.id for m in world.messages}) == len(world.messages)

    users_by_id = _user_map(world)
    edge_by_pair: dict[frozenset[str], SocialEdge] = {
        frozenset({e.user_a, e.user_b}): e for e in world.edges
    }
    latest_by_pair: dict[frozenset[str], datetime] = {}
    unique_contents: set[str] = set()

    prev_ts: datetime | None = None
    for msg in world.messages:
        assert msg.sender_id in users_by_id
        assert msg.recipient_id in users_by_id
        assert msg.sender_id != msg.recipient_id
        assert msg.content.strip() != ""
        assert msg.timestamp <= world.reference_time
        if prev_ts is not None:
            assert msg.timestamp >= prev_ts, "Messages must be sorted chronologically"
        prev_ts = msg.timestamp

        pair = frozenset({msg.sender_id, msg.recipient_id})
        assert pair in edge_by_pair, f"Message {msg.id} references non-existent edge {pair}"
        assert msg.timestamp >= edge_by_pair[pair].created_at, (
            f"Message {msg.id} predates edge creation"
        )

        unique_contents.add(msg.content.strip())
        if pair not in latest_by_pair or msg.timestamp > latest_by_pair[pair]:
            latest_by_pair[pair] = msg.timestamp

    # Every edge has at least one message so no thread is empty
    assert set(latest_by_pair.keys()) == set(edge_by_pair.keys())

    # Realistic content/register variety across threads (not templated into 1-2 strings)
    assert len(unique_contents) >= 30

    # At least several non-family edges have deliberate >= 90 day silence gaps for relationship rot
    rotting_non_family_edges = [
        pair
        for pair, last_ts in latest_by_pair.items()
        if edge_by_pair[pair].family_subtype is None
        and (world.reference_time - last_ts).total_seconds() / 86400.0 >= 90.0
    ]
    assert len(rotting_non_family_edges) >= 3


# ---------------------------------------------------------------------------
# 7. Jobs & Feed Posts
# ---------------------------------------------------------------------------


def test_jobs_cover_all_companies_and_chloe_contrast(world: WorldData) -> None:
    """12-18 jobs span all 5 companies with valid hiring managers; Chloe has 0 connections at Vanguard Bio."""
    assert 12 <= len(world.jobs) <= 18
    assert len({j.id for j in world.jobs}) == len(world.jobs)

    users_by_id = _user_map(world)
    companies_by_id = _company_map(world)
    jobs_by_company_name: dict[str, list[Job]] = defaultdict(list)

    for job in world.jobs:
        assert job.company_id in companies_by_id
        assert job.hiring_manager_id in users_by_id
        hm = users_by_id[job.hiring_manager_id]
        assert hm.company_id == job.company_id
        assert not hm.is_operative
        assert hm.level is not None and hm.level > job.level
        assert 1 <= job.level <= 6
        assert job.title.strip() != ""
        assert job.department.strip() != ""
        assert job.team.strip() != ""
        jobs_by_company_name[companies_by_id[job.company_id].name].append(job)

    assert set(jobs_by_company_name.keys()) == EXPECTED_COMPANIES
    assert len(jobs_by_company_name["Stripe"]) >= 1
    assert len(jobs_by_company_name["Vanguard Bio"]) >= 1

    # Chloe must have zero 1-hop connections at Vanguard Bio so it serves as bottom-of-feed contrast
    chloe = _find_user(world, "Chloe Vance")
    vanguard = next(c for c in world.companies if c.name == "Vanguard Bio")
    chloe_vanguard_conns = [
        other_id
        for other_id, _ in _neighbors(world, chloe.id)
        if users_by_id[other_id].company_id == vanguard.id
    ]
    assert len(chloe_vanguard_conns) == 0


def test_posts_mix_chloe_connections_and_strangers(world: WorldData) -> None:
    """30-40 feed posts include both Chloe's family/connections and unconnected strangers."""
    assert 30 <= len(world.posts) <= 40
    assert len({p.id for p in world.posts}) == len(world.posts)

    users_by_id = _user_map(world)
    chloe = _find_user(world, "Chloe Vance")
    chloe_neighbor_edges = dict(_neighbors(world, chloe.id))

    family_posts = 0
    connection_posts = 0
    stranger_posts = 0

    for post in world.posts:
        assert post.author_id in users_by_id
        assert post.content.strip() != ""
        assert post.timestamp <= world.reference_time

        if post.author_id in chloe_neighbor_edges:
            connection_posts += 1
            if chloe_neighbor_edges[post.author_id].family_status == FamilyStatus.VERIFIED:
                family_posts += 1
        elif post.author_id != chloe.id:
            stranger_posts += 1

    assert family_posts >= 1
    assert connection_posts >= 3
    assert stranger_posts >= 5


# ---------------------------------------------------------------------------
# 8. Loader Round-Trip
# ---------------------------------------------------------------------------


def test_loader_round_trip(world: WorldData, tmp_path: Path) -> None:
    """save_world and load_world round-trip WorldData cleanly through JSON (Path and str)."""
    out_file = tmp_path / "nested" / "dir" / "world.json"
    save_world(world, out_file)
    assert out_file.exists()

    loaded = load_world(out_file)
    assert isinstance(loaded, WorldData)
    assert loaded.model_dump() == world.model_dump()

    # Also verify str path support
    loaded_from_str = load_world(str(out_file))
    assert loaded_from_str.model_dump() == world.model_dump()
