"""Within-company PageRank influence, asymmetric org-chart distance, and job nepo_fit."""

from __future__ import annotations

from collections import deque

import numpy as np
from pydantic import BaseModel

from app.config import (
    JOB_GAMMA_DOWN,
    JOB_GAMMA_UP,
    JOB_LATERAL_DIFF_DEPT,
    JOB_LATERAL_SAME_DEPT,
    JOB_LATERAL_SAME_TEAM,
    JOB_ORG_EDGE_WEIGHT,
    JOB_PEER_RELEVANCE,
    JOB_SPONSOR_LAMBDA,
    JOB_SPONSOR_MIN_STRENGTH,
)
from app.engine.narratives import narrate_job_fit
from app.engine.neporank import NepoRankResult, _build_column_stochastic_matrix, run_pagerank
from app.models.domain import Job, SocialEdge, User, WorldData


class JobFitResult(BaseModel):
    """Nepotism-only fit breakdown and score-free narration for a single job."""

    job_id: str
    nepo_fit: float
    anchor_term: float
    sponsor_term: float
    anchor_user_id: str | None
    sponsor_user_ids: list[str]
    org_distance: int | None
    narration: str


def compute_company_influence(
    world: WorldData,
    neporank_result: NepoRankResult,
) -> dict[str, dict[str, float]]:
    """Compute within-company PageRank influence normalized to max == 1.0 per company."""
    influence: dict[str, dict[str, float]] = {}

    for company in world.companies:
        comp_emps = [
            u for u in world.users if u.company_id == company.id and not u.is_operative
        ]
        n = len(comp_emps)
        if n == 0:
            influence[company.id] = {}
            continue

        emp_ids = [u.id for u in comp_emps]
        idx_by_id = {uid: idx for idx, uid in enumerate(emp_ids)}
        adj = np.zeros((n, n), dtype=np.float64)

        # Directed reporting edges (subordinate -> manager) channel org authority upward.
        for emp in comp_emps:
            if emp.manager_id is not None and emp.manager_id in idx_by_id and emp.manager_id != emp.id:
                src = idx_by_id[emp.id]
                dst = idx_by_id[emp.manager_id]
                adj[dst, src] += JOB_ORG_EDGE_WEIGHT

        # Internal social edges add bidirectional informal influence weighted by w(u, v).
        for edge in world.edges:
            ia = idx_by_id.get(edge.user_a)
            ib = idx_by_id.get(edge.user_b)
            if ia is None or ib is None or ia == ib:
                continue
            bd = neporank_result.edge_weights.get(edge.id)
            w = bd.weight if bd is not None else 0.0
            if w > 0.0:
                adj[ia, ib] += w
                adj[ib, ia] += w

        transition, dangling_mask = _build_column_stochastic_matrix(adj)
        teleport = np.full(n, 1.0 / n, dtype=np.float64)
        pr_vec = run_pagerank(transition, dangling_mask, teleport)

        max_pr = float(pr_vec.max())
        if max_pr > 0.0:
            influence[company.id] = {
                uid: float(pr_vec[idx]) / max_pr for idx, uid in enumerate(emp_ids)
            }
        else:
            influence[company.id] = {uid: 1.0 for uid in emp_ids}

    return influence


def position_relevance(employee: User, job: Job) -> float:
    """Compute asymmetric org-chart + lateral relevance of an insider for a role."""
    if employee.is_operative or employee.company_id != job.company_id:
        return 0.0
    if employee.id == job.hiring_manager_id:
        return 1.0
    if employee.level is None:
        return 0.0

    delta = employee.level - job.level
    if delta > 0:
        vertical = JOB_GAMMA_UP ** delta
    elif delta == 0:
        vertical = JOB_PEER_RELEVANCE
    else:
        vertical = JOB_GAMMA_DOWN ** abs(delta)

    if employee.department == job.department and employee.team == job.team:
        lateral = JOB_LATERAL_SAME_TEAM
    elif employee.department == job.department:
        lateral = JOB_LATERAL_SAME_DEPT
    else:
        lateral = JOB_LATERAL_DIFF_DEPT

    return vertical * lateral


def _org_chart_distance(
    company_users: list[User],
    from_id: str,
    to_id: str,
) -> int | None:
    """Compute shortest hop count between two employees on the company reporting tree."""
    if from_id == to_id:
        return 0
    emp_ids = {u.id for u in company_users}
    if from_id not in emp_ids or to_id not in emp_ids:
        return None

    adj: dict[str, list[str]] = {uid: [] for uid in emp_ids}
    for u in company_users:
        if u.manager_id is not None and u.manager_id in emp_ids and u.manager_id != u.id:
            adj[u.id].append(u.manager_id)
            adj[u.manager_id].append(u.id)

    visited = {from_id}
    queue: deque[tuple[str, int]] = deque([(from_id, 0)])
    while queue:
        node, dist = queue.popleft()
        for nxt in adj[node]:
            if nxt == to_id:
                return dist + 1
            if nxt not in visited:
                visited.add(nxt)
                queue.append((nxt, dist + 1))

    return None


def score_jobs_for_user(
    world: WorldData,
    neporank_result: NepoRankResult,
    user_id: str,
) -> list[JobFitResult]:
    """Score and rank all jobs for `user_id` strictly by nepotism (`nepo_fit`)."""
    users_by_id = {u.id: u for u in world.users}
    companies_by_id = {c.id: c for c in world.companies}
    influence_by_company = compute_company_influence(world, neporank_result)

    # Index user_id's connections: neighbor_id -> (SocialEdge, edge_weight)
    user_conns: dict[str, tuple[SocialEdge, float]] = {}
    for edge in world.edges:
        bd = neporank_result.edge_weights.get(edge.id)
        w = bd.weight if bd is not None else 0.0
        if edge.user_a == user_id:
            user_conns[edge.user_b] = (edge, w)
        elif edge.user_b == user_id:
            user_conns[edge.user_a] = (edge, w)

    employees_by_company: dict[str, list[User]] = {}
    for u in world.users:
        if u.company_id is not None and not u.is_operative:
            employees_by_company.setdefault(u.company_id, []).append(u)

    results: list[JobFitResult] = []
    for job in world.jobs:
        comp_emps = employees_by_company.get(job.company_id, [])
        comp_emp_ids = {u.id for u in comp_emps}
        comp_influence = influence_by_company.get(job.company_id, {})

        # Insider connections at this job's company
        insiders: list[tuple[User, SocialEdge, float]] = []
        for peer_id, (edge, w) in user_conns.items():
            if peer_id in comp_emp_ids:
                peer_user = users_by_id[peer_id]
                insiders.append((peer_user, edge, w))

        if not insiders:
            narration = narrate_job_fit(
                company=companies_by_id.get(job.company_id),
                job=job,
                connections=[],
                anchor_user=None,
                anchor_edge=None,
                sponsors=[],
            )
            results.append(
                JobFitResult(
                    job_id=job.id,
                    nepo_fit=0.0,
                    anchor_term=0.0,
                    sponsor_term=0.0,
                    anchor_user_id=None,
                    sponsor_user_ids=[],
                    org_distance=None,
                    narration=narration,
                )
            )
            continue

        # Best anchor p* maximizing w(x, p) * position_relevance(p, R)
        anchor_user, anchor_edge, _ = max(
            insiders,
            key=lambda item: (item[2] * position_relevance(item[0], job), item[2], item[0].id),
        )
        anchor_w = next(w for u, _, w in insiders if u.id == anchor_user.id)
        anchor_term = anchor_w * position_relevance(anchor_user, job)

        # Remaining strong connections (w >= 0.25) form sponsorship mass
        sponsors = [
            (u, e, w)
            for u, e, w in insiders
            if u.id != anchor_user.id and w >= JOB_SPONSOR_MIN_STRENGTH
        ]
        sponsors.sort(key=lambda item: (-item[2] * comp_influence.get(item[0].id, 0.0), item[0].id))

        sponsor_term = JOB_SPONSOR_LAMBDA * sum(
            w * comp_influence.get(u.id, 0.0) for u, _, w in sponsors
        )
        nepo_fit = anchor_term + sponsor_term
        org_distance = _org_chart_distance(comp_emps, anchor_user.id, job.hiring_manager_id)

        narration = narrate_job_fit(
            company=companies_by_id.get(job.company_id),
            job=job,
            connections=[(u, e) for u, e, _ in insiders],
            anchor_user=anchor_user,
            anchor_edge=anchor_edge,
            sponsors=[(u, e) for u, e, _ in sponsors],
        )

        results.append(
            JobFitResult(
                job_id=job.id,
                nepo_fit=nepo_fit,
                anchor_term=anchor_term,
                sponsor_term=sponsor_term,
                anchor_user_id=anchor_user.id,
                sponsor_user_ids=[u.id for u, _, _ in sponsors],
                org_distance=org_distance,
                narration=narration,
            )
        )

    results.sort(key=lambda r: (-r.nepo_fit, r.job_id))
    return results
