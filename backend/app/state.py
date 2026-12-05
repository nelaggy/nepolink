"""In-memory WorldState container managing seeded data, NepoRank, and Honeypot state."""

from __future__ import annotations

import threading
from typing import Callable

from fastapi import HTTPException, Request

from app.config import SEED, THREAD_ANALYSIS_CACHE_PATH
from app.data.generator import generate_world
from app.engine.gemini_analyzer import ThreadAnalysis, load_or_compute_thread_analyses
from app.engine.honeypot import HoneypotEngine
from app.engine.job_fit import compute_company_influence
from app.engine.neporank import NepoRankResult, compute_neporank
from app.models.domain import Company, Message, SocialEdge, User, WorldData

DEMO_HERO_IDS: tuple[str, ...] = (
    "usr_chloe_vance",
    "usr_op_viktor",
    "usr_meridian_ceo",
    "usr_elena_rostova",
    "usr_dave_miller",
)


def pair_key(user_a: str, user_b: str) -> tuple[str, str]:
    """Return canonical sorted user-ID pair key for undirected edge/message lookup."""
    return (user_a, user_b) if user_a <= user_b else (user_b, user_a)


class WorldState:
    """Mutable live application state initialized from the deterministic seeded world."""

    def __init__(self, seed: int = SEED) -> None:
        self.seed = seed
        self.world: WorldData
        self.thread_analyses: dict[str, ThreadAnalysis]
        self.neporank: NepoRankResult
        self.company_influence: dict[str, dict[str, float]]
        self.honeypot: HoneypotEngine

        self.users_by_id: dict[str, User] = {}
        self.companies_by_id: dict[str, Company] = {}
        self.edges_by_id: dict[str, SocialEdge] = {}
        self.edges_by_pair: dict[tuple[str, str], SocialEdge] = {}
        self.edges_by_user: dict[str, list[SocialEdge]] = {}
        self.messages_by_pair: dict[tuple[str, str], list[Message]] = {}
        self.global_rank_by_user: dict[str, int] = {}
        self._ego_mass_scale: float | None = None
        self._lock = threading.RLock()
        self._pending_timers: list[threading.Timer] = []
        self._reset_generation: int = 0

        self.reset()

    def _rebuild_indexes(self) -> None:
        self.users_by_id = {u.id: u for u in self.world.users}
        self.companies_by_id = {c.id: c for c in self.world.companies}
        self.edges_by_id = {e.id: e for e in self.world.edges}
        self.edges_by_pair = {pair_key(e.user_a, e.user_b): e for e in self.world.edges}
        self.edges_by_user = {u.id: [] for u in self.world.users}
        for edge in self.world.edges:
            if edge.user_a in self.edges_by_user:
                self.edges_by_user[edge.user_a].append(edge)
            if edge.user_b in self.edges_by_user:
                self.edges_by_user[edge.user_b].append(edge)

        self.messages_by_pair = {}
        for msg in self.world.messages:
            self.messages_by_pair.setdefault(pair_key(msg.sender_id, msg.recipient_id), []).append(msg)

    def _update_global_ranks(self) -> None:
        ordered_users = sorted(
            self.world.users,
            key=lambda u: (
                -self.neporank.nepo_scores.get(u.id, 0.0),
                -self.neporank.global_pagerank.get(u.id, 0.0),
                u.id,
            ),
        )
        self.global_rank_by_user = {u.id: idx for idx, u in enumerate(ordered_users, start=1)}

    def recompute(self) -> None:
        """Recompute NepoRank, company influence, and sync Honeypot metrics after mutations."""
        self.neporank = compute_neporank(
            self.world,
            thread_analysis=self.thread_analyses,
            ego_mass_scale=self._ego_mass_scale,
        )
        self.company_influence = compute_company_influence(self.world, self.neporank)
        self._update_global_ranks()

        if hasattr(self, "honeypot") and self.honeypot is not None:
            self.honeypot.nepo_scores = dict(self.neporank.nepo_scores)
            self.honeypot.edge_weights = {
                eid: bd.weight for eid, bd in self.neporank.edge_weights.items()
            }

    def cancel_pending_timers(self) -> None:
        """Cancel any scheduled delayed replies (called on reset)."""
        with self._lock:
            self._reset_generation += 1
            for timer in self._pending_timers:
                timer.cancel()
            self._pending_timers.clear()

    def schedule_delayed_action(self, delay_seconds: float, fn: Callable[[], None]) -> None:
        """Schedule a thread-safe delayed mutation that auto-cancels if reset() is called."""
        with self._lock:
            gen = self._reset_generation

        def _runner() -> None:
            with self._lock:
                if gen != self._reset_generation:
                    return
                fn()

        if delay_seconds <= 0:
            _runner()
            return

        timer = threading.Timer(delay_seconds, _runner)
        timer.daemon = True
        with self._lock:
            self._pending_timers.append(timer)
        timer.start()

    def reset(self) -> None:
        """Restore the world, analyses, NepoRank, and Honeypot ledger to clean seeded state."""
        self.cancel_pending_timers()
        self.world = generate_world(seed=self.seed)
        self.thread_analyses = load_or_compute_thread_analyses(
            world=self.world,
            cache_path=THREAD_ANALYSIS_CACHE_PATH,
            api_key=None,
        )
        self._rebuild_indexes()
        self.neporank = compute_neporank(self.world, thread_analysis=self.thread_analyses)
        self._ego_mass_scale = self.neporank.ego_mass_scale or None
        self.company_influence = compute_company_influence(self.world, self.neporank)
        self._update_global_ranks()
        self.honeypot = HoneypotEngine(
            world=self.world,
            nepo_scores=self.neporank.nepo_scores,
            edge_weights={eid: bd.weight for eid, bd in self.neporank.edge_weights.items()},
            seed=self.seed,
            simulate_history=True,
        )

    def require_user(self, user_id: str) -> User:
        """Return user by ID or raise HTTP 404."""
        user = self.users_by_id.get(user_id)
        if user is None:
            raise HTTPException(status_code=404, detail=f"User {user_id!r} not found.")
        return user

    def require_operative(self, operative_id: str) -> User:
        """Return operative user or raise HTTP 404 / HTTP 403 for non-operatives."""
        user = self.require_user(operative_id)
        if not user.is_operative or user.operative_profile is None:
            raise HTTPException(
                status_code=403,
                detail="Honeypot Division access is restricted to active operatives.",
            )
        return user


def get_world_state(request: Request) -> WorldState:
    """FastAPI dependency returning the app's WorldState instance."""
    state: WorldState | None = getattr(request.app.state, "world_state", None)
    if state is None:
        state = WorldState(seed=SEED)
        request.app.state.world_state = state
    return state
