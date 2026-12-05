"""True Elo matchmaker, stakes-scaled K-factor, and historical ledger for NepoLink Honeypot Division."""

from __future__ import annotations

from datetime import datetime, timedelta
import math
import random

from pydantic import BaseModel, Field

from app.config import (
    ELO_BURN_K_MULTIPLIER,
    ELO_INITIAL_RATING,
    ELO_K_BASE,
    ELO_K_RANGE,
    ELO_SCALE,
    ELO_STAKES_WEIGHT_CENTRALITY,
    ELO_STAKES_WEIGHT_LEAK,
    ELO_STAKES_WEIGHT_SENIORITY,
    HISTORICAL_MATCH_COUNT,
    HONEYPOT_FAIRNESS_SCALE,
    INDUSTRY_SIM_ADJACENT,
    INDUSTRY_SIM_EXACT,
    INDUSTRY_SIM_MISMATCH,
    SEED,
)
from app.models.domain import Company, FamilyStatus, User, WorldData
from app.models.honeypot import (
    ApproachProspect,
    ExecutiveSignals,
    MatchEvent,
    MatchOutcome,
)

# Symmetric pairs of industries close enough that a cover identity remains plausible.
_ADJACENT_INDUSTRIES: set[frozenset[str]] = {
    frozenset({"enterprise saas", "fintech"}),
    frozenset({"enterprise saas", "ai infrastructure"}),
    frozenset({"enterprise saas", "venture capital"}),
    frozenset({"fintech", "venture capital"}),
    frozenset({"ai infrastructure", "venture capital"}),
}

_ATTENTION_WON_TEXTS: tuple[str, ...] = (
    "Replied in four minutes and suggested drinks after the afternoon panel.",
    "Accepted the coffee intro and moved the conversation off-platform.",
    "Shared a personal number to continue the discussion after the keynote.",
)

_REBUFFED_TEXTS: tuple[str, ...] = (
    "Left on read after a brief glance at the cover profile.",
    "Sent a polite brush-off citing a packed board calendar.",
    "Declined the coffee invite and routed the message to corporate comms.",
)

_BURNED_TEXTS: tuple[str, ...] = (
    "Cover blown: target spotted inconsistencies in the backstory and flagged compliance.",
    "Target checked with a trusted colleague, exposed the cover, and cut off contact.",
)


class TargetSuggestion(BaseModel):
    """Suggested target executive card with score-free dossier copy and inspector telemetry."""

    executive_id: str
    name: str
    title: str
    company_id: str
    company_name: str
    industry: str
    prospect: ApproachProspect
    dossier_summary: str
    dossier_bullets: list[str] = Field(default_factory=list)
    operative_elo: float
    target_elo: float
    expected_win_prob: float
    k_stakes: float
    pairing_prob: float
    approach_difficulty_score: float
    industry_sim: float


class ApproachResult(BaseModel):
    """Result of a live honeypot approach, including qualitative text and inspector Elo deltas."""

    operative_id: str
    executive_id: str
    outcome: MatchOutcome
    outcome_text: str
    match_event: MatchEvent
    elo_delta_op: float
    elo_delta_exec: float
    k_used: float
    operative_elo_after: float
    executive_elo_after: float


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def industry_similarity(cover_industry: str, target_industry: str) -> float:
    """Compute symmetric plausibility between an operative's cover industry and a target's industry."""
    left = cover_industry.strip().lower()
    right = target_industry.strip().lower()
    if not left or not right:
        return INDUSTRY_SIM_MISMATCH
    if left == right:
        return INDUSTRY_SIM_EXACT
    if frozenset({left, right}) in _ADJACENT_INDUSTRIES:
        return INDUSTRY_SIM_ADJACENT
    return INDUSTRY_SIM_MISMATCH


def expected_score(r_op: float, r_exec: float) -> float:
    """Canonical Elo expected win probability for the operative against the executive."""
    return 1.0 / (1.0 + 10.0 ** ((r_exec - r_op) / ELO_SCALE))


def _leak_plausibility(signals: ExecutiveSignals | None) -> float:
    if signals is None:
        return 0.0
    conf_norm = min(1.0, signals.conferences_per_year / 6.0)
    nda_norm = min(1.0, signals.nda_complaints / 4.0)
    insec_norm = 1.0 if signals.insecure_messaging else 0.0
    return _clamp(0.40 * conf_norm + 0.40 * nda_norm + 0.20 * insec_norm, 0.0, 1.0)


def compute_k_stakes(executive: User, nepo_score: float) -> float:
    """Compute stakes-scaled K-factor in [16.0, 64.0] from executive access and leak signals."""
    if executive.level is None:
        seniority_score = 0.0
    else:
        seniority_score = _clamp((executive.level - 1) / 5.0, 0.0, 1.0)

    centrality_score = _clamp(nepo_score / 100.0, 0.0, 1.0)
    leak_score = _leak_plausibility(executive.executive_signals)

    stakes = (
        ELO_STAKES_WEIGHT_SENIORITY * seniority_score
        + ELO_STAKES_WEIGHT_CENTRALITY * centrality_score
        + ELO_STAKES_WEIGHT_LEAK * leak_score
    )
    return ELO_K_BASE + ELO_K_RANGE * _clamp(stakes, 0.0, 1.0)


class HoneypotEngine:
    """Stateful True Elo matchmaker and historical ledger engine for the Honeypot Division."""

    def __init__(
        self,
        world: WorldData,
        nepo_scores: dict[str, float],
        edge_weights: dict[str, float],
        seed: int = SEED,
        simulate_history: bool = False,
    ) -> None:
        self.world = world
        self.nepo_scores = dict(nepo_scores)
        self.edge_weights = dict(edge_weights)
        self.seed = seed
        self.rng = random.Random(seed)

        self._users_by_id: dict[str, User] = {u.id: u for u in world.users}
        self._companies_by_id: dict[str, Company] = {c.id: c for c in world.companies}
        self._edges_by_user: dict[str, list] = {u.id: [] for u in world.users}
        for edge in world.edges:
            if edge.user_a in self._edges_by_user:
                self._edges_by_user[edge.user_a].append(edge)
            if edge.user_b in self._edges_by_user:
                self._edges_by_user[edge.user_b].append(edge)

        # Every operative and executive initializes strictly at 1500.0 (no static trait offsets).
        self.ratings: dict[str, float] = {
            u.id: ELO_INITIAL_RATING
            for u in world.users
            if u.is_operative or u.company_id is not None
        }
        self.ledger: list[MatchEvent] = []
        self._burned_targets: set[tuple[str, str]] = set()
        self._burned_companies: set[tuple[str, str]] = set()

        if simulate_history:
            self.simulate_historical_ledger(num_matches=HISTORICAL_MATCH_COUNT)

    def _require_operative(self, operative_id: str) -> User:
        user = self._users_by_id.get(operative_id)
        if user is None or not user.is_operative or user.operative_profile is None:
            raise ValueError(f"User {operative_id!r} is not an active honeypot operative.")
        return user

    def _require_target(self, executive_id: str) -> User:
        user = self._users_by_id.get(executive_id)
        if user is None or user.is_operative or user.company_id is None:
            raise ValueError(f"User {executive_id!r} is not a valid corporate target.")
        return user

    def is_burned(self, operative_id: str, executive_id: str) -> bool:
        """Return True if the operative's cover is burned for this target or their company."""
        if (operative_id, executive_id) in self._burned_targets:
            return True
        exec_user = self._users_by_id.get(executive_id)
        if exec_user is not None and exec_user.company_id is not None:
            return (operative_id, exec_user.company_id) in self._burned_companies
        return False

    def _approach_difficulty(self, executive: User) -> tuple[float, int]:
        """Compute [0, 1] difficulty score from verified family ties, strong edges, and NepoScore."""
        edges = self._edges_by_user.get(executive.id, [])
        verified_family_weight = 0.0
        verified_family_count = 0
        strong_tie_weight = 0.0

        for edge in edges:
            w = self.edge_weights.get(edge.id, 0.0)
            if edge.family_subtype is not None and edge.family_status == FamilyStatus.VERIFIED:
                verified_family_count += 1
                verified_family_weight += w
            if w >= 0.35:
                strong_tie_weight += w

        nepo_norm = _clamp(self.nepo_scores.get(executive.id, 0.0) / 100.0, 0.0, 1.0)
        family_density = min(1.0, verified_family_weight / 2.0)
        strong_density = min(1.0, strong_tie_weight / 5.0)
        difficulty = _clamp(
            0.45 * nepo_norm + 0.30 * strong_density + 0.25 * family_density,
            0.0,
            1.0,
        )
        return difficulty, verified_family_count

    def _prospect_label(self, operative_id: str, executive_id: str, difficulty: float) -> ApproachProspect:
        if self.is_burned(operative_id, executive_id):
            return ApproachProspect.BURNED
        if difficulty < 0.38:
            return ApproachProspect.PROMISING
        if difficulty < 0.65:
            return ApproachProspect.DELICATE
        return ApproachProspect.DIFFICULT

    def _pairing_prob(self, operative: User, executive: User, ind_sim: float) -> float:
        """Compute matchmaking pairing probability using industry, cover appeal, Elo fairness, and target stakes."""
        if ind_sim <= 0.0 or operative.operative_profile is None:
            return 0.0
        r_op = self.ratings.get(operative.id, ELO_INITIAL_RATING)
        r_exec = self.ratings.get(executive.id, ELO_INITIAL_RATING)
        elo_fairness = math.exp(-abs(r_exec - r_op) / HONEYPOT_FAIRNESS_SCALE)
        op_appeal = (
            0.55 * operative.operative_profile.attractiveness
            + 0.45 * operative.operative_profile.cover_sophistication
        )
        # Access & leak-plausibility signals shape how preferentially an exec is targeted (not their Elo).
        nepo_score = self.nepo_scores.get(executive.id, 0.0)
        k_stakes = compute_k_stakes(executive, nepo_score)
        stakes_norm = (k_stakes - ELO_K_BASE) / max(1.0, ELO_K_RANGE)
        leak_norm = _leak_plausibility(executive.executive_signals)
        target_priority = 0.40 + 0.35 * stakes_norm + 0.55 * leak_norm

        # Plausible functional cover alignment (e.g., SaaS CFO cover -> Finance executive)
        cover_lower = operative.operative_profile.cover_title.lower()
        dept_lower = (executive.department or "").lower()
        title_lower = executive.title.lower()
        role_alignment = 1.0
        if (
            ("cfo" in cover_lower or "finance" in cover_lower)
            and ("finance" in dept_lower or "finance" in title_lower or "cfo" in title_lower)
        ) or (
            ("cto" in cover_lower or "eng" in cover_lower)
            and ("eng" in dept_lower or "eng" in title_lower or "cto" in title_lower)
        ) or (
            ("sales" in cover_lower or "cro" in cover_lower)
            and ("sales" in dept_lower or "sales" in title_lower or "revenue" in title_lower)
        ) or (
            ("ceo" in cover_lower or "gigaspeed" in cover_lower or "cloud" in cover_lower)
            and ("ceo" in title_lower or "chief executive" in title_lower or "executive" in dept_lower)
        ):
            role_alignment = 1.45

        return min(1.0, ind_sim * op_appeal * elo_fairness * target_priority * role_alignment)

    def _build_dossier(
        self,
        executive: User,
        company: Company,
        difficulty: float,
        verified_family_count: int,
    ) -> tuple[str, list[str]]:
        """Generate qualitative, score-free dossier summary and bullets for an executive target."""
        signals = executive.executive_signals
        bullets: list[str] = []

        if executive.id == "usr_meridian_ceo":
            bullets = [
                "Wears the same black leather jacket to 6 keynotes a year (Taipei, Singapore, GTC)",
                "Complained about GPU export controls & NDA restrictions 4 times publicly",
                "Frequently shifts conversations to off-channel messaging apps after Singapore dinners",
                "Briefly resigned last month; reinstated by the board 11 days later",
            ]
            summary = (
                f"{executive.title} at {company.name}. Hosts unscheduled Taipei & Singapore "
                f"dinners, wears a leather jacket to 6 keynotes a year, and complains publicly "
                f"about GPU export controls."
            )
            return summary, bullets

        if signals is not None and signals.conferences_per_year > 0:
            plural = "s" if signals.conferences_per_year != 1 else ""
            bullets.append(f"Attends {signals.conferences_per_year} industry conference{plural} a year")
        else:
            bullets.append("Rarely appears on the public conference circuit")

        if signals is not None and signals.nda_complaints > 0:
            plural = "s" if signals.nda_complaints != 1 else ""
            bullets.append(f"Complained about NDA restrictions {signals.nda_complaints} time{plural} publicly")

        if signals is not None and signals.insecure_messaging:
            bullets.append("Frequently shifts conversations to off-channel messaging apps")

        if verified_family_count > 0:
            bullets.append("Backed by verified family ties inside the network")
        elif difficulty >= 0.65:
            bullets.append("Heavily insulated by a tight executive inner circle")
        elif difficulty >= 0.38:
            bullets.append("Moderately connected across senior leadership")
        else:
            bullets.append("Lightly guarded with minimal gatekeeping ties")

        if signals is not None and signals.conferences_per_year > 0 and signals.nda_complaints > 0:
            summary = (
                f"{executive.title} at {company.name}. Attends {signals.conferences_per_year} "
                f"conferences a year and openly complains about NDA restrictions."
            )
        elif signals is not None and signals.conferences_per_year > 0:
            summary = (
                f"{executive.title} at {company.name}. Regular on the conference circuit "
                f"with an active external networking footprint."
            )
        else:
            summary = (
                f"{executive.title} at {company.name}. Keeps a guarded public profile "
                f"with selective outbound engagement."
            )
        return summary, bullets

    def record_match(
        self,
        operative_id: str,
        executive_id: str,
        outcome: MatchOutcome,
        timestamp: datetime | None = None,
        note: str = "",
    ) -> MatchEvent:
        """Record a single approach outcome and apply canonical zero-sum Elo updates."""
        self._require_operative(operative_id)
        exec_user = self._require_target(executive_id)

        r_op_before = self.ratings.get(operative_id, ELO_INITIAL_RATING)
        r_exec_before = self.ratings.get(executive_id, ELO_INITIAL_RATING)

        k_stakes = compute_k_stakes(exec_user, self.nepo_scores.get(executive_id, 0.0))
        if outcome == MatchOutcome.ATTENTION_WON:
            s_op = 1.0
            k_used = k_stakes
        elif outcome == MatchOutcome.REBUFFED:
            s_op = 0.0
            k_used = k_stakes
        else:
            s_op = 0.0
            k_used = ELO_BURN_K_MULTIPLIER * k_stakes
            self._burned_targets.add((operative_id, executive_id))
            if exec_user.company_id is not None:
                self._burned_companies.add((operative_id, exec_user.company_id))

        e_op = expected_score(r_op_before, r_exec_before)
        delta = k_used * (s_op - e_op)
        r_op_after = r_op_before + delta
        r_exec_after = r_exec_before - delta

        self.ratings[operative_id] = r_op_after
        self.ratings[executive_id] = r_exec_after

        event = MatchEvent(
            match_id=f"match_{len(self.ledger) + 1:04d}",
            timestamp=timestamp or self.world.reference_time,
            operative_id=operative_id,
            executive_id=executive_id,
            outcome=outcome,
            k_used=k_used,
            r_op_before=r_op_before,
            r_op_after=r_op_after,
            r_exec_before=r_exec_before,
            r_exec_after=r_exec_after,
            note=note,
        )
        self.ledger.append(event)
        return event

    def simulate_historical_ledger(
        self,
        num_matches: int = HISTORICAL_MATCH_COUNT,
    ) -> list[MatchEvent]:
        """Deterministically simulate historical matches to seed emergent Elo ratings."""
        operatives = [
            u for u in self.world.users if u.is_operative and u.operative_profile is not None
        ]
        executives = [
            u
            for u in self.world.users
            if not u.is_operative and u.company_id is not None and u.level is not None and u.level >= 3
        ]

        # Latent ability offsets only bias historical outcome draws; Elo always begins at 1500.0.
        sim_rng = random.Random(self.seed)
        op_latent: dict[str, float] = {
            op.id: (
                (op.operative_profile.cover_sophistication - 0.80) * 900.0
                + (op.operative_profile.attractiveness - 0.80) * 600.0
                + sim_rng.uniform(-140.0, 140.0)
            )
            for op in operatives
            if op.operative_profile is not None
        }
        exec_latent: dict[str, float] = {}
        for ex in executives:
            diff, _ = self._approach_difficulty(ex)
            leak = _leak_plausibility(ex.executive_signals)
            exec_latent[ex.id] = (diff - 0.45) * 700.0 - (leak - 0.40) * 500.0 + sim_rng.uniform(-140.0, 140.0)

        # Precompute industry-compatible pairs
        compatible_pairs: list[tuple[User, User, float]] = []
        for op in operatives:
            assert op.operative_profile is not None
            for ex in executives:
                assert ex.company_id is not None
                company = self._companies_by_id[ex.company_id]
                sim = industry_similarity(op.operative_profile.cover_industry, company.industry)
                if sim > 0.0:
                    compatible_pairs.append((op, ex, sim))

        start_time = self.world.reference_time - timedelta(days=180)
        step_seconds = max(60, int((179 * 86400) / max(1, num_matches)))
        created_events: list[MatchEvent] = []

        for idx in range(num_matches):
            unburned_candidates: list[tuple[User, User, float]] = []
            weights: list[float] = []
            for op, ex, sim in compatible_pairs:
                if self.is_burned(op.id, ex.id):
                    continue
                pair_w = self._pairing_prob(op, ex, sim)
                if pair_w > 0.0:
                    unburned_candidates.append((op, ex, pair_w))
                    weights.append(pair_w)

            if not unburned_candidates:
                break

            op, ex, _ = sim_rng.choices(unburned_candidates, weights=weights, k=1)[0]
            ts = start_time + timedelta(seconds=idx * step_seconds + sim_rng.randint(0, step_seconds // 2))

            r_op = self.ratings[op.id]
            r_exec = self.ratings[ex.id]
            eff_op = r_op + op_latent[op.id]
            eff_exec = r_exec + exec_latent[ex.id]
            win_prob = expected_score(eff_op, eff_exec)

            roll = sim_rng.random()
            # Keep hero operatives unburned at their primary demo targets before the live demo begins.
            can_burn = not (
                (op.id == "usr_elena_rostova" and ex.company_id == "comp_apex")
                or (op.id == "usr_op_viktor" and ex.company_id == "comp_meridian")
            )
            diff, _ = self._approach_difficulty(ex)
            burn_prob = 0.06 * (0.5 + diff) if can_burn else 0.0

            if roll < win_prob:
                outcome = MatchOutcome.ATTENTION_WON
                note = "Historical warm reply"
            elif roll > 1.0 - burn_prob:
                outcome = MatchOutcome.BURNED
                note = "Historical cover compromise"
            else:
                outcome = MatchOutcome.REBUFFED
                note = "Historical brush-off"

            ev = self.record_match(
                operative_id=op.id,
                executive_id=ex.id,
                outcome=outcome,
                timestamp=ts,
                note=note,
            )
            created_events.append(ev)

        return created_events

    def suggest_targets(self, operative_id: str, limit: int = 20) -> list[TargetSuggestion]:
        """Return industry-gated, pairing-ranked target executive cards for an operative."""
        operative = self._require_operative(operative_id)
        assert operative.operative_profile is not None
        r_op = self.ratings.get(operative.id, ELO_INITIAL_RATING)

        suggestions: list[TargetSuggestion] = []
        for user in self.world.users:
            if user.is_operative or user.company_id is None or user.level is None or user.level < 3:
                continue
            company = self._companies_by_id[user.company_id]
            ind_sim = industry_similarity(operative.operative_profile.cover_industry, company.industry)
            if ind_sim <= 0.0:
                continue

            r_exec = self.ratings.get(user.id, ELO_INITIAL_RATING)
            pairing_prob = self._pairing_prob(operative, user, ind_sim)
            difficulty, verified_family_count = self._approach_difficulty(user)
            prospect = self._prospect_label(operative.id, user.id, difficulty)
            k_stakes = compute_k_stakes(user, self.nepo_scores.get(user.id, 0.0))
            summary, bullets = self._build_dossier(user, company, difficulty, verified_family_count)

            suggestions.append(
                TargetSuggestion(
                    executive_id=user.id,
                    name=user.name,
                    title=user.title,
                    company_id=company.id,
                    company_name=company.name,
                    industry=company.industry,
                    prospect=prospect,
                    dossier_summary=summary,
                    dossier_bullets=bullets,
                    operative_elo=r_op,
                    target_elo=r_exec,
                    expected_win_prob=expected_score(r_op, r_exec),
                    k_stakes=k_stakes,
                    pairing_prob=pairing_prob,
                    approach_difficulty_score=difficulty,
                    industry_sim=ind_sim,
                )
            )

        suggestions.sort(
            key=lambda s: (
                -s.pairing_prob,
                -s.k_stakes,
                s.executive_id,
            )
        )
        return suggestions[:limit]

    def execute_approach(
        self,
        operative_id: str,
        executive_id: str,
        timestamp: datetime | None = None,
    ) -> ApproachResult:
        """Execute a live honeypot approach, update Elo zero-sum, and return qualitative copy."""
        operative = self._require_operative(operative_id)
        exec_user = self._require_target(executive_id)
        assert operative.operative_profile is not None
        assert exec_user.company_id is not None

        company = self._companies_by_id[exec_user.company_id]
        ind_sim = industry_similarity(operative.operative_profile.cover_industry, company.industry)
        if ind_sim <= 0.0:
            raise ValueError(
                f"Cover industry {operative.operative_profile.cover_industry!r} is incompatible with {company.industry!r}."
            )

        r_op = self.ratings.get(operative_id, ELO_INITIAL_RATING)
        r_exec = self.ratings.get(executive_id, ELO_INITIAL_RATING)
        difficulty, _ = self._approach_difficulty(exec_user)
        leak_score = _leak_plausibility(exec_user.executive_signals)

        if self.is_burned(operative_id, executive_id):
            outcome = MatchOutcome.REBUFFED
            outcome_text = "Cover already flagged at this firm; message was blocked at the gate."
        else:
            base_prob = expected_score(r_op, r_exec)
            adjusted_win_prob = _clamp(
                base_prob + 0.12 * (leak_score - difficulty) + 0.08 * (ind_sim - 0.65),
                0.08,
                0.92,
            )
            burn_prob = _clamp(0.04 + 0.08 * difficulty + 0.06 * (1.0 - ind_sim), 0.02, 0.22)
            roll = self.rng.random()

            if roll < adjusted_win_prob:
                outcome = MatchOutcome.ATTENTION_WON
                outcome_text = self.rng.choice(_ATTENTION_WON_TEXTS)
            elif roll > 1.0 - burn_prob:
                outcome = MatchOutcome.BURNED
                outcome_text = self.rng.choice(_BURNED_TEXTS)
            else:
                outcome = MatchOutcome.REBUFFED
                outcome_text = self.rng.choice(_REBUFFED_TEXTS)

        event = self.record_match(
            operative_id=operative_id,
            executive_id=executive_id,
            outcome=outcome,
            timestamp=timestamp or self.world.reference_time,
            note=outcome_text,
        )

        return ApproachResult(
            operative_id=operative_id,
            executive_id=executive_id,
            outcome=outcome,
            outcome_text=outcome_text,
            match_event=event,
            elo_delta_op=event.r_op_after - event.r_op_before,
            elo_delta_exec=event.r_exec_after - event.r_exec_before,
            k_used=event.k_used,
            operative_elo_after=event.r_op_after,
            executive_elo_after=event.r_exec_after,
        )
