"""RED-step contract tests for Phase 2: Within-Company Influence, Job nepo_fit & Narratives."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re

import pytest

from app.config import (
    JOB_GAMMA_DOWN,
    JOB_GAMMA_UP,
    JOB_LATERAL_DIFF_DEPT,
    JOB_LATERAL_SAME_DEPT,
    JOB_LATERAL_SAME_TEAM,
    JOB_PEER_RELEVANCE,
    SEED,
)
from app.data.generator import generate_world
from app.engine.job_fit import (
    JobFitResult,
    compute_company_influence,
    position_relevance,
    score_jobs_for_user,
)
from app.engine.narratives import narrate_edge_relationship, narrate_rot_nudge
from app.engine.neporank import EdgeWeightBreakdown, NepoRankResult, compute_neporank
from app.models.domain import (
    Company,
    FamilyStatus,
    FamilySubtype,
    Job,
    Message,
    SocialEdge,
    User,
    WorldData,
)

REF_TIME = datetime(2026, 10, 15, 12, 0, 0, tzinfo=timezone.utc)
FLOAT_PATTERN = re.compile(r"\b\d+\.\d+\b")


def _assert_no_score_leakage(text: str) -> None:
    assert text.strip() != ""
    assert not FLOAT_PATTERN.search(text), f"Float score leaked in narration: {text!r}"
    assert "%" not in text, f"Percentage leaked in narration: {text!r}"
    lowered = text.lower()
    for forbidden in ("nepo_fit", "nepo_score", "pagerank", "fam_factor"):
        assert forbidden not in lowered, f"Forbidden score term {forbidden!r} leaked in: {text!r}"


@pytest.fixture(scope="module")
def seeded_world() -> WorldData:
    return generate_world(seed=SEED)


@pytest.fixture(scope="module")
def seeded_neporank(seeded_world: WorldData) -> NepoRankResult:
    return compute_neporank(seeded_world)


# ---------------------------------------------------------------------------
# 1. Within-Company Influence (PageRank normalized to max = 1.0)
# ---------------------------------------------------------------------------


def test_company_influence_normalized_and_covers_all_employees(
    seeded_world: WorldData,
    seeded_neporank: NepoRankResult,
) -> None:
    """Every company has normalized PageRank influence with max == 1.0 and CEO > IC1."""
    influence = compute_company_influence(seeded_world, seeded_neporank)
    assert set(influence.keys()) == {c.id for c in seeded_world.companies}

    for company in seeded_world.companies:
        comp_emps = [u for u in seeded_world.users if u.company_id == company.id and not u.is_operative]
        comp_scores = influence[company.id]
        assert set(comp_scores.keys()) == {u.id for u in comp_emps}
        assert max(comp_scores.values()) == pytest.approx(1.0, rel=1e-6)
        assert all(0.0 < val <= 1.0 + 1e-9 for val in comp_scores.values())

        ceos = [u for u in comp_emps if u.level == 6]
        ic1s = [u for u in comp_emps if u.level == 1]
        assert len(ceos) == 1 and len(ic1s) >= 1
        assert comp_scores[ceos[0].id] > max(comp_scores[ic.id] for ic in ic1s)


# ---------------------------------------------------------------------------
# 2. Position Relevance (hiring manager, asymmetric vertical, lateral decay)
# ---------------------------------------------------------------------------


def test_position_relevance_hierarchy_and_lateral_decay() -> None:
    """Hiring manager == 1.0; above (0.85) > peer (0.80) > below (0.45); same team > dept > diff."""
    job = Job(
        id="j1",
        title="Engineering Manager",
        company_id="comp_x",
        hiring_manager_id="hm",
        level=3,
        department="Engineering",
        team="Core",
    )

    def emp(uid: str, level: int | None, dept: str = "Engineering", team: str = "Core", comp: str = "comp_x") -> User:
        return User(id=uid, name=uid, title="Role", company_id=comp, level=level, department=dept, team=team)

    hm = emp("hm", 4)
    dir_above = emp("dir_above", 4)  # Delta = +1, same team
    vp_two_above = emp("vp_two_above", 5)  # Delta = +2, same team
    peer_same_team = emp("peer_team", 3)  # Delta = 0, same team
    peer_same_dept = emp("peer_dept", 3, team="Infra")  # Delta = 0, same dept
    peer_diff_dept = emp("peer_diff", 3, dept="Sales", team="Enterprise")  # Delta = 0, diff dept
    ic_one_below = emp("ic_below", 2)  # Delta = -1, same team
    ic_two_below = emp("ic1_below", 1)  # Delta = -2, same team
    outsider = emp("outsider", 5, comp="comp_other")

    assert position_relevance(hm, job) == pytest.approx(1.0)
    assert position_relevance(dir_above, job) == pytest.approx(JOB_GAMMA_UP * JOB_LATERAL_SAME_TEAM)
    assert position_relevance(peer_same_team, job) == pytest.approx(JOB_PEER_RELEVANCE * JOB_LATERAL_SAME_TEAM)
    assert position_relevance(ic_one_below, job) == pytest.approx(JOB_GAMMA_DOWN * JOB_LATERAL_SAME_TEAM)

    # Strictly ordered: hiring manager > 1-level above > peer > 1-level below
    assert (
        position_relevance(hm, job)
        > position_relevance(dir_above, job)
        > position_relevance(peer_same_team, job)
        > position_relevance(ic_one_below, job)
    )

    # Asymmetric vertical pull: +2 above decays much slower than -2 below
    assert position_relevance(vp_two_above, job) == pytest.approx((JOB_GAMMA_UP**2) * JOB_LATERAL_SAME_TEAM)
    assert position_relevance(ic_two_below, job) == pytest.approx((JOB_GAMMA_DOWN**2) * JOB_LATERAL_SAME_TEAM)
    assert position_relevance(vp_two_above, job) > position_relevance(ic_two_below, job)

    # Lateral decay: same team (1.0) > same dept (0.85) > different dept (0.60)
    assert position_relevance(peer_same_dept, job) == pytest.approx(JOB_PEER_RELEVANCE * JOB_LATERAL_SAME_DEPT)
    assert position_relevance(peer_diff_dept, job) == pytest.approx(JOB_PEER_RELEVANCE * JOB_LATERAL_DIFF_DEPT)
    assert (
        position_relevance(peer_same_team, job)
        > position_relevance(peer_same_dept, job)
        > position_relevance(peer_diff_dept, job)
    )

    assert position_relevance(outsider, job) == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# 3. Sponsorship Mass: 3 mid-level sponsors can beat 1 distant VP
# ---------------------------------------------------------------------------


def test_three_mid_level_sponsors_can_beat_one_distant_vp() -> None:
    """Combined sponsorship mass from 3 mid-level friends outscores 1 distant VP anchor."""
    companies = [
        Company(id="comp_vp", name="SingleVP Corp", industry="FinTech"),
        Company(id="comp_sp", name="SponsorSquad Corp", industry="FinTech"),
    ]
    users = [
        User(id="cand", name="Candidate", title="Applicant"),
        # Company A: CEO + distant VP (cand's sole connection) + HM
        User(id="vp_ceo", name="VP CEO", title="CEO", company_id="comp_vp", level=6, department="Exec", team="Exec"),
        User(id="vp_hm", name="VP HM", title="VP Eng", company_id="comp_vp", level=5, department="Eng", team="Core", manager_id="vp_ceo"),
        User(id="distant_vp", name="Distant VP", title="VP Finance", company_id="comp_vp", level=5, department="Finance", team="FP&A", manager_id="vp_ceo"),
        # Company B: CEO + HM + 4 mid-level friends (1 anchor + 3 sponsors)
        User(id="sp_ceo", name="SP CEO", title="CEO", company_id="comp_sp", level=6, department="Exec", team="Exec"),
        User(id="sp_hm", name="SP HM", title="VP Eng", company_id="comp_sp", level=5, department="Eng", team="Core", manager_id="sp_ceo"),
        User(id="mid_1", name="Mid 1", title="PM", company_id="comp_sp", level=3, department="Product", team="Growth", manager_id="sp_ceo"),
        User(id="mid_2", name="Mid 2", title="EM", company_id="comp_sp", level=3, department="Design", team="Brand", manager_id="sp_ceo"),
        User(id="mid_3", name="Mid 3", title="Lead", company_id="comp_sp", level=3, department="Ops", team="Risk", manager_id="sp_ceo"),
        User(id="mid_4", name="Mid 4", title="Mgr", company_id="comp_sp", level=3, department="Data", team="BI", manager_id="sp_ceo"),
    ]
    jobs = [
        Job(id="job_vp", title="Director of Engineering", company_id="comp_vp", hiring_manager_id="vp_hm", level=4, department="Eng", team="Core"),
        Job(id="job_sp", title="Director of Engineering", company_id="comp_sp", hiring_manager_id="sp_hm", level=4, department="Eng", team="Core"),
    ]

    edges = [
        SocialEdge(id="e_vp", user_a="cand", user_b="distant_vp", relationship_label="acquaintance", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_m1", user_a="cand", user_b="mid_1", relationship_label="close friend", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_m2", user_a="cand", user_b="mid_2", relationship_label="close friend", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_m3", user_a="cand", user_b="mid_3", relationship_label="close friend", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_m4", user_a="cand", user_b="mid_4", relationship_label="close friend", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        # Internal ties in comp_sp so the mid-level squad has solid within-company influence
        SocialEdge(id="e_sp_12", user_a="mid_1", user_b="mid_2", relationship_label="teammate", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_sp_23", user_a="mid_2", user_b="mid_3", relationship_label="teammate", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_sp_34", user_a="mid_3", user_b="mid_4", relationship_label="teammate", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_sp_41", user_a="mid_4", user_b="mid_1", relationship_label="teammate", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_sp_1hm", user_a="mid_1", user_b="sp_hm", relationship_label="colleague", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
        SocialEdge(id="e_sp_2hm", user_a="mid_2", user_b="sp_hm", relationship_label="colleague", family_status=FamilyStatus.NONE, created_at=REF_TIME - timedelta(days=730)),
    ]

    messages: list[Message] = []
    msg_idx = 1
    for peer in ["distant_vp", "mid_1", "mid_2", "mid_3", "mid_4"]:
        for k in range(6):
            s, r = ("cand", peer) if k % 2 == 0 else (peer, "cand")
            messages.append(
                Message(
                    id=f"msg_{msg_idx:04d}",
                    sender_id=s,
                    recipient_id=r,
                    content="Always happy to vouch for you!",
                    timestamp=REF_TIME - timedelta(days=2 + k),
                )
            )
            msg_idx += 1
    for u1, u2 in [("mid_1", "mid_2"), ("mid_2", "mid_3"), ("mid_3", "mid_4"), ("mid_4", "mid_1"), ("mid_1", "sp_hm"), ("mid_2", "sp_hm")]:
        for k in range(4):
            s, r = (u1, u2) if k % 2 == 0 else (u2, u1)
            messages.append(
                Message(
                    id=f"msg_{msg_idx:04d}",
                    sender_id=s,
                    recipient_id=r,
                    content="Synced on Q4 launch!",
                    timestamp=REF_TIME - timedelta(days=3 + k),
                )
            )
            msg_idx += 1

    thread_analysis = {
        "e_vp": {"sentiment_polarity": 0.70, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_m1": {"sentiment_polarity": 0.45, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_m2": {"sentiment_polarity": 0.45, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_m3": {"sentiment_polarity": 0.45, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_m4": {"sentiment_polarity": 0.45, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_sp_12": {"sentiment_polarity": 0.60, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_sp_23": {"sentiment_polarity": 0.60, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_sp_34": {"sentiment_polarity": 0.60, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_sp_41": {"sentiment_polarity": 0.60, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_sp_1hm": {"sentiment_polarity": 0.60, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
        "e_sp_2hm": {"sentiment_polarity": 0.60, "formality_a_to_b": 0.25, "formality_b_to_a": 0.25},
    }

    world = WorldData(
        seed=10,
        reference_time=REF_TIME,
        companies=companies,
        users=users,
        edges=edges,
        messages=messages,
        jobs=jobs,
        posts=[],
    )
    nr = compute_neporank(world, thread_analysis=thread_analysis)
    results = score_jobs_for_user(world, nr, "cand")
    by_id = {r.job_id: r for r in results}

    r_vp = by_id["job_vp"]
    r_sp = by_id["job_sp"]

    # Even if the distant VP's single anchor term is >= any individual mid-level anchor,
    # 3+ mid-level sponsors push SponsorSquad Corp's nepo_fit into #1.
    assert r_vp.anchor_term >= r_sp.anchor_term
    assert len(r_sp.sponsor_user_ids) == 3
    assert r_sp.nepo_fit > r_vp.nepo_fit
    assert results[0].job_id == "job_sp"
    assert r_sp.nepo_fit == pytest.approx(r_sp.anchor_term + r_sp.sponsor_term, rel=1e-6)


# ---------------------------------------------------------------------------
# 4. Chloe Vance seeded job ranking & score-free narration
# ---------------------------------------------------------------------------


def test_chloe_seeded_job_rankings_and_score_free_narration(
    seeded_world: WorldData,
    seeded_neporank: NepoRankResult,
) -> None:
    """Chloe's #1 job is at Stripe with family/connection narration; Vanguard Bio ranks last."""
    results = score_jobs_for_user(seeded_world, seeded_neporank, "usr_chloe_vance")
    assert len(results) == len(seeded_world.jobs)
    assert all(isinstance(r, JobFitResult) for r in results)

    # Strictly sorted descending by nepo_fit
    for idx in range(len(results) - 1):
        assert results[idx].nepo_fit >= results[idx + 1].nepo_fit

    jobs_by_id = {j.id: j for j in seeded_world.jobs}

    # Top job is at Stripe, anchored by Chloe's uncle (hiring manager) with Stripe sponsors
    top = results[0]
    top_job = jobs_by_id[top.job_id]
    assert top_job.company_id == "comp_stripe"
    assert top.anchor_user_id == "usr_richard_vance"
    assert top.org_distance == 0
    assert len(top.sponsor_user_ids) >= 2
    assert top.nepo_fit == pytest.approx(top.anchor_term + top.sponsor_term, rel=1e-6)

    top_lower = top.narration.lower()
    assert any(kw in top_lower for kw in ("uncle", "cousin", "connection", "stripe"))
    _assert_no_score_leakage(top.narration)

    # All 3 Vanguard Bio jobs have 0 connections and sit at the very bottom
    bottom_three = results[-3:]
    for res in bottom_three:
        job = jobs_by_id[res.job_id]
        assert job.company_id == "comp_vanguard"
        assert res.nepo_fit == pytest.approx(0.0)
        assert res.anchor_term == pytest.approx(0.0)
        assert res.sponsor_term == pytest.approx(0.0)
        assert res.anchor_user_id is None
        assert res.sponsor_user_ids == []
        assert res.org_distance is None
        assert any(kw in res.narration.lower() for kw in ("no one", "nobody", "no connections", "zero"))
        _assert_no_score_leakage(res.narration)

    # Zero score leakage across all job narrations
    for res in results:
        _assert_no_score_leakage(res.narration)


# ---------------------------------------------------------------------------
# 5. Relationship rot qualitative narration (Priya Nair since March)
# ---------------------------------------------------------------------------


def test_narrate_rot_nudge_for_priya_nair_is_qualitative(seeded_world: WorldData) -> None:
    """narrate_rot_nudge emits qualitative prompt naming Priya and March with zero numbers."""
    priya = next(u for u in seeded_world.users if u.id == "usr_priya_nair")
    pair = {"usr_chloe_vance", "usr_priya_nair"}
    last_ts = max(m.timestamp for m in seeded_world.messages if {m.sender_id, m.recipient_id} == pair)

    nudge = narrate_rot_nudge(priya, last_ts)
    assert "Priya" in nudge
    assert "March" in nudge
    assert not any(ch.isdigit() for ch in nudge), f"Unexpected digit in rot nudge: {nudge!r}"
    assert "%" not in nudge


# ---------------------------------------------------------------------------
# 6. Edge cases: score-free relationship narration, sponsor floor & guards
# ---------------------------------------------------------------------------


def test_narrate_edge_relationship_is_score_free_across_statuses() -> None:
    """Relationship narration covers unverified, rejected, in-law, and rotting states score-free."""
    unverified_blank = SocialEdge(
        id="e1",
        user_a="u1",
        user_b="u2",
        relationship_label="",
        family_subtype=FamilySubtype.FIRST_COUSIN,
        family_status=FamilyStatus.UNVERIFIED,
        claimed_by="u1",
        created_at=REF_TIME - timedelta(days=100),
    )
    assert narrate_edge_relationship(unverified_blank) == "alleged cousin, unverified"

    rejected = SocialEdge(
        id="e2",
        user_a="u1",
        user_b="u2",
        relationship_label="sibling",
        family_subtype=FamilySubtype.SIBLING,
        family_status=FamilyStatus.REJECTED,
        created_at=REF_TIME - timedelta(days=100),
    )
    assert narrate_edge_relationship(rejected) == "unconfirmed family claim"

    married_inlaw = SocialEdge(
        id="e3",
        user_a="u1",
        user_b="u2",
        relationship_label="brother-in-law",
        family_subtype=FamilySubtype.IN_LAW,
        family_status=FamilyStatus.VERIFIED,
        is_divorced=False,
        created_at=REF_TIME - timedelta(days=100),
    )
    divorced_inlaw = married_inlaw.model_copy(update={"id": "e4", "is_divorced": True})
    assert narrate_edge_relationship(married_inlaw) == "in-law"
    assert narrate_edge_relationship(divorced_inlaw) == "former in-law"

    rotting_friend = SocialEdge(
        id="e5",
        user_a="u1",
        user_b="u2",
        relationship_label="college friend",
        family_status=FamilyStatus.NONE,
        created_at=REF_TIME - timedelta(days=500),
    )
    rotting_bd = EdgeWeightBreakdown(
        weight=0.12,
        recency_weighted_frequency=0.25,
        sentiment_polarity=1.0,
        formality_penalty=1.0,
        reciprocity_ratio=1.0,
        relationship_age_curve=0.48,
        fam_factor=1.0,
        raw_sentiment=0.3,
        raw_formality_a_to_b=0.3,
        raw_formality_b_to_a=0.3,
        raw_reciprocity=1.0,
        silent_days=140.0,
        is_rotting=True,
    )
    rotting_label = narrate_edge_relationship(
        rotting_friend,
        breakdown=rotting_bd,
        thread_analysis_label="old buddy",
    )
    assert rotting_label == "old buddy, fading"

    for sample in (
        narrate_edge_relationship(unverified_blank),
        narrate_edge_relationship(rejected),
        narrate_edge_relationship(married_inlaw),
        narrate_edge_relationship(divorced_inlaw),
        rotting_label,
    ):
        _assert_no_score_leakage(sample)
        assert not any(ch.isdigit() for ch in sample)


def test_position_relevance_operative_and_missing_level_and_sponsor_floor() -> None:
    """Operatives & level-less non-HM users have 0 relevance; weak ties (<0.25) don't sponsor."""
    job = Job(
        id="j_guard",
        title="Staff Engineer",
        company_id="comp_g",
        hiring_manager_id="hm",
        level=3,
        department="Eng",
        team="Core",
    )
    op = User(
        id="op",
        name="Op",
        title="Cover",
        company_id="comp_g",
        level=5,
        department="Eng",
        team="Core",
        is_operative=True,
    )
    no_level = User(
        id="nl",
        name="NoLevel",
        title="Advisor",
        company_id="comp_g",
        level=None,
        department="Eng",
        team="Core",
    )
    assert position_relevance(op, job) == pytest.approx(0.0)
    assert position_relevance(no_level, job) == pytest.approx(0.0)

    # Weak non-anchor insider (w < 0.25) should be excluded from sponsorship mass.
    world = WorldData(
        seed=11,
        reference_time=REF_TIME,
        companies=[Company(id="comp_g", name="GuardCo", industry="SaaS")],
        users=[
            User(id="cand", name="Cand", title="Applicant"),
            User(id="hm", name="HM", title="Director", company_id="comp_g", level=4, department="Eng", team="Core"),
            User(id="weak", name="Weak", title="IC", company_id="comp_g", level=1, department="Sales", team="Field", manager_id="hm"),
        ],
        edges=[
            SocialEdge(id="e_hm", user_a="cand", user_b="hm", relationship_label="friend", created_at=REF_TIME - timedelta(days=730)),
            SocialEdge(id="e_weak", user_a="cand", user_b="weak", relationship_label="acquaintance", created_at=REF_TIME - timedelta(days=730)),
        ],
        messages=[
            Message(id="m1", sender_id="cand", recipient_id="hm", content="Hey!", timestamp=REF_TIME - timedelta(days=1)),
            Message(id="m2", sender_id="hm", recipient_id="cand", content="Hey!", timestamp=REF_TIME - timedelta(days=2)),
            Message(id="m3", sender_id="cand", recipient_id="hm", content="Coffee?", timestamp=REF_TIME - timedelta(days=3)),
            Message(id="m4", sender_id="hm", recipient_id="cand", content="Sure!", timestamp=REF_TIME - timedelta(days=4)),
            Message(id="m5", sender_id="cand", recipient_id="weak", content="Hello", timestamp=REF_TIME - timedelta(days=300)),
        ],
        jobs=[job],
        posts=[],
    )
    nr = compute_neporank(world)
    assert nr.edge_weights["e_weak"].weight < 0.25
    res = score_jobs_for_user(world, nr, "cand")[0]
    assert res.anchor_user_id == "hm"
    assert res.sponsor_user_ids == []
    assert res.sponsor_term == pytest.approx(0.0)
    _assert_no_score_leakage(res.narration)
