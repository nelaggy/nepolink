"""NepoRank edge weighting, Wright kinship factor, rot detection, and PageRank."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from pydantic import BaseModel

from app.config import (
    AGE_BASE,
    AGE_GROWTH_SPAN,
    AGE_PEAK_DAYS,
    BASELINE_SHRINKAGE_M,
    FORMALITY_DECAY_BETA,
    FORMALITY_MAX,
    FORMALITY_MIN,
    PAGERANK_DAMPING,
    PAGERANK_MAX_ITER,
    PAGERANK_TOL,
    RECENCY_HALF_LIFE_DAYS,
    RECENCY_SATURATION_ALPHA,
    RECIPROCITY_BASELINE_FLOOR,
    RECIPROCITY_MAX,
    RECIPROCITY_MIN,
    RECIPROCITY_SMOOTHING,
    ROT_ALERT_SILENT_DAYS,
    ROT_GRACE_DAYS,
    ROT_RATE_BLOOD_FAMILY,
    ROT_RATE_IN_LAW,
    ROT_RATE_NORMAL,
    SENTIMENT_MAX,
    SENTIMENT_MIN,
    SENTIMENT_SLOPE,
    WRIGHT_KINSHIP_COEFFICIENTS,
)
from app.engine.gemini_analyzer import analyze_thread_fallback
from app.models.domain import FamilyStatus, FamilySubtype, Message, SocialEdge, WorldData


class EdgeWeightBreakdown(BaseModel):
    """Full 6-factor and raw-metric breakdown for a single social edge."""

    weight: float
    recency_weighted_frequency: float
    sentiment_polarity: float
    formality_penalty: float
    reciprocity_ratio: float
    relationship_age_curve: float
    fam_factor: float
    raw_sentiment: float
    raw_formality_a_to_b: float
    raw_formality_b_to_a: float
    raw_reciprocity: float
    silent_days: float
    is_rotting: bool


class NepoRankResult(BaseModel):
    """Computed edge strengths, PageRank scores, Certified Nepo flags, and rotting ties."""

    edge_weights: dict[str, EdgeWeightBreakdown]
    nepo_scores: dict[str, float]
    global_pagerank: dict[str, float]
    certified_nepo: dict[str, bool]
    rotting_edges: dict[str, list[str]]
    ego_mass_scale: float = 0.0


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _pair_key(user_1: str, user_2: str) -> tuple[str, str]:
    return (user_1, user_2) if user_1 <= user_2 else (user_2, user_1)


def _group_messages_by_pair(messages: list[Message]) -> dict[tuple[str, str], list[Message]]:
    grouped: dict[tuple[str, str], list[Message]] = {}
    for msg in messages:
        grouped.setdefault(_pair_key(msg.sender_id, msg.recipient_id), []).append(msg)
    return grouped


def _extract_thread_metrics(
    edge: SocialEdge,
    edge_msgs: list[Message],
    thread_analysis: dict[str, Any] | None,
) -> tuple[float, float, float]:
    """Read (sentiment_polarity, formality_a_to_b, formality_b_to_a) with fallback."""
    entry = thread_analysis.get(edge.id) if thread_analysis is not None else None
    if entry is None:
        fallback = analyze_thread_fallback(edge, edge_msgs)
        return (
            fallback.sentiment_polarity,
            fallback.formality_a_to_b,
            fallback.formality_b_to_a,
        )

    if isinstance(entry, dict):
        if (
            "sentiment_polarity" in entry
            and "formality_a_to_b" in entry
            and "formality_b_to_a" in entry
        ):
            return (
                float(entry["sentiment_polarity"]),
                float(entry["formality_a_to_b"]),
                float(entry["formality_b_to_a"]),
            )
        fallback = analyze_thread_fallback(edge, edge_msgs)
        return (
            float(entry.get("sentiment_polarity", fallback.sentiment_polarity)),
            float(entry.get("formality_a_to_b", fallback.formality_a_to_b)),
            float(entry.get("formality_b_to_a", fallback.formality_b_to_a)),
        )

    return (
        float(entry.sentiment_polarity),
        float(entry.formality_a_to_b),
        float(entry.formality_b_to_a),
    )


def _rot_rate_for_edge(edge: SocialEdge) -> float:
    """Return daily rot rate based on verified kinship vs in-law/divorce status."""
    if edge.family_status == FamilyStatus.VERIFIED and edge.family_subtype is not None:
        if edge.family_subtype == FamilySubtype.IN_LAW:
            return ROT_RATE_NORMAL if edge.is_divorced else ROT_RATE_IN_LAW
        return ROT_RATE_BLOOD_FAMILY
    return ROT_RATE_NORMAL


def _fam_factor_for_edge(edge: SocialEdge) -> float:
    """Return Wright's kinship multiplier (1 + r) for mutually confirmed family."""
    if edge.family_status == FamilyStatus.VERIFIED and edge.family_subtype is not None:
        return 1.0 + WRIGHT_KINSHIP_COEFFICIENTS.get(edge.family_subtype.value, 0.0)
    return 1.0


def run_pagerank(
    transition_matrix: np.ndarray,
    dangling_mask: np.ndarray,
    teleport: np.ndarray,
    damping: float = PAGERANK_DAMPING,
    tol: float = PAGERANK_TOL,
    max_iter: int = PAGERANK_MAX_ITER,
) -> np.ndarray:
    """Run power-iteration PageRank on column-stochastic transition matrix."""
    n = teleport.shape[0]
    if n == 0:
        return np.array([], dtype=np.float64)

    r = teleport.copy()
    for _ in range(max_iter):
        dangling_mass = float(r[dangling_mask].sum()) if dangling_mask.any() else 0.0
        r_next = damping * (transition_matrix @ r) + (damping * dangling_mass + (1.0 - damping)) * teleport
        if float(np.abs(r_next - r).sum()) < tol:
            r = r_next
            break
        r = r_next

    total = float(r.sum())
    if total > 0.0:
        r = r / total
    return r


def _build_column_stochastic_matrix(adj: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Convert non-negative adjacency matrix (A[dst, src]) to column-stochastic M."""
    col_sums = adj.sum(axis=0)
    dangling_mask = col_sums <= 0.0
    safe_sums = np.where(dangling_mask, 1.0, col_sums)
    transition = adj / safe_sums[np.newaxis, :]
    transition[:, dangling_mask] = 0.0
    return transition, dangling_mask


def compute_neporank(
    world: WorldData,
    thread_analysis: dict[str, Any] | None = None,
    ego_mass_scale: float | None = None,
) -> NepoRankResult:
    """Compute 6-factor edge weights, PageRank scores, badges, and rot flags."""
    user_ids = [u.id for u in world.users]
    n_users = len(user_ids)
    idx_by_user = {uid: idx for idx, uid in enumerate(user_ids)}

    certified_nepo: dict[str, bool] = {uid: False for uid in user_ids}
    rotting_edges: dict[str, list[str]] = {uid: [] for uid in user_ids}

    if n_users == 0:
        return NepoRankResult(
            edge_weights={},
            nepo_scores={},
            global_pagerank={},
            certified_nepo={},
            rotting_edges={},
        )

    grouped_msgs = _group_messages_by_pair(world.messages)

    # First pass: collect raw per-edge metrics for per-user baseline shrinkage.
    raw_records: list[dict[str, Any]] = []
    sent_sum_by_user: dict[str, float] = {uid: 0.0 for uid in user_ids}
    form_sum_by_user: dict[str, float] = {uid: 0.0 for uid in user_ids}
    rec_sum_by_user: dict[str, float] = {uid: 0.0 for uid in user_ids}
    deg_by_user: dict[str, int] = {uid: 0 for uid in user_ids}

    ln2 = math.log(2.0)

    for edge in world.edges:
        edge_msgs = grouped_msgs.get(_pair_key(edge.user_a, edge.user_b), [])
        raw_sent, raw_form_ab, raw_form_ba = _extract_thread_metrics(edge, edge_msgs, thread_analysis)

        n_ab = sum(1 for m in edge_msgs if m.sender_id == edge.user_a and m.recipient_id == edge.user_b)
        n_ba = sum(1 for m in edge_msgs if m.sender_id == edge.user_b and m.recipient_id == edge.user_a)
        raw_rec = (2.0 * min(n_ab, n_ba) + RECIPROCITY_SMOOTHING) / (
            n_ab + n_ba + RECIPROCITY_SMOOTHING
        )

        if edge_msgs:
            recency_sum = sum(
                math.exp(-ln2 * max(0.0, (world.reference_time - m.timestamp).total_seconds() / 86400.0) / RECENCY_HALF_LIFE_DAYS)
                for m in edge_msgs
            )
            last_msg_ts = max(m.timestamp for m in edge_msgs)
            silent_days = max(0.0, (world.reference_time - last_msg_ts).total_seconds() / 86400.0)
        else:
            recency_sum = 0.0
            silent_days = max(0.0, (world.reference_time - edge.created_at).total_seconds() / 86400.0)

        recency_freq = 1.0 - math.exp(-RECENCY_SATURATION_ALPHA * recency_sum)
        if recency_freq <= 0.0:
            recency_freq = 1e-6

        age_days = max(0.0, (world.reference_time - edge.created_at).total_seconds() / 86400.0)
        growth = min(1.0, AGE_BASE + AGE_GROWTH_SPAN * (age_days / AGE_PEAK_DAYS))
        rot_rate = _rot_rate_for_edge(edge)
        rot_decay = math.exp(-rot_rate * max(0.0, silent_days - ROT_GRACE_DAYS))
        age_curve = growth * rot_decay

        fam_factor = _fam_factor_for_edge(edge)
        is_rotting = (rot_rate == ROT_RATE_NORMAL) and (silent_days >= ROT_ALERT_SILENT_DAYS)

        if edge.family_status == FamilyStatus.VERIFIED and edge.family_subtype is not None and not edge.is_divorced:
            if edge.user_a in certified_nepo:
                certified_nepo[edge.user_a] = True
            if edge.user_b in certified_nepo:
                certified_nepo[edge.user_b] = True

        for uid, form_val in ((edge.user_a, raw_form_ab), (edge.user_b, raw_form_ba)):
            if uid in deg_by_user:
                sent_sum_by_user[uid] += raw_sent
                form_sum_by_user[uid] += form_val
                rec_sum_by_user[uid] += raw_rec
                deg_by_user[uid] += 1

        raw_records.append(
            {
                "edge": edge,
                "raw_sent": raw_sent,
                "raw_form_ab": raw_form_ab,
                "raw_form_ba": raw_form_ba,
                "raw_rec": raw_rec,
                "recency_freq": recency_freq,
                "age_curve": age_curve,
                "fam_factor": fam_factor,
                "silent_days": silent_days,
                "is_rotting": is_rotting,
            }
        )

    n_edges = len(raw_records)
    if n_edges > 0:
        global_sent = sum(rec["raw_sent"] for rec in raw_records) / n_edges
        global_form = sum(rec["raw_form_ab"] + rec["raw_form_ba"] for rec in raw_records) / (2.0 * n_edges)
        global_rec = sum(rec["raw_rec"] for rec in raw_records) / n_edges
    else:
        global_sent, global_form, global_rec = 0.0, 0.5, 1.0

    m = float(BASELINE_SHRINKAGE_M)
    mu_sent: dict[str, float] = {}
    mu_form: dict[str, float] = {}
    mu_rec: dict[str, float] = {}
    for uid in user_ids:
        deg = deg_by_user[uid]
        denom = deg + m
        mu_sent[uid] = (sent_sum_by_user[uid] + m * global_sent) / denom
        mu_form[uid] = (form_sum_by_user[uid] + m * global_form) / denom
        mu_rec[uid] = (rec_sum_by_user[uid] + m * global_rec) / denom

    # Second pass: compute baseline-normalized edge weights and populate adjacency matrix.
    edge_weights: dict[str, EdgeWeightBreakdown] = {}
    adj = np.zeros((n_users, n_users), dtype=np.float64)
    weighted_deg = np.zeros(n_users, dtype=np.float64)

    for rec in raw_records:
        edge: SocialEdge = rec["edge"]
        ua, ub = edge.user_a, edge.user_b

        delta_sent = rec["raw_sent"] - 0.5 * (mu_sent.get(ua, global_sent) + mu_sent.get(ub, global_sent))
        sentiment_mult = _clamp(1.0 + SENTIMENT_SLOPE * delta_sent, SENTIMENT_MIN, SENTIMENT_MAX)

        f_rel_ab = rec["raw_form_ab"] - mu_form.get(ua, global_form)
        f_rel_ba = rec["raw_form_ba"] - mu_form.get(ub, global_form)
        formality_mult = _clamp(
            math.exp(-FORMALITY_DECAY_BETA * abs(f_rel_ab - f_rel_ba)),
            FORMALITY_MIN,
            FORMALITY_MAX,
        )

        rec_baseline = max(
            RECIPROCITY_BASELINE_FLOOR,
            0.5 * (mu_rec.get(ua, global_rec) + mu_rec.get(ub, global_rec)),
        )
        reciprocity_mult = _clamp(rec["raw_rec"] / rec_baseline, RECIPROCITY_MIN, RECIPROCITY_MAX)

        weight = (
            rec["recency_freq"]
            * sentiment_mult
            * formality_mult
            * reciprocity_mult
            * rec["age_curve"]
            * rec["fam_factor"]
        )

        edge_weights[edge.id] = EdgeWeightBreakdown(
            weight=weight,
            recency_weighted_frequency=rec["recency_freq"],
            sentiment_polarity=sentiment_mult,
            formality_penalty=formality_mult,
            reciprocity_ratio=reciprocity_mult,
            relationship_age_curve=rec["age_curve"],
            fam_factor=rec["fam_factor"],
            raw_sentiment=rec["raw_sent"],
            raw_formality_a_to_b=rec["raw_form_ab"],
            raw_formality_b_to_a=rec["raw_form_ba"],
            raw_reciprocity=rec["raw_rec"],
            silent_days=rec["silent_days"],
            is_rotting=rec["is_rotting"],
        )

        if rec["is_rotting"]:
            if ua in rotting_edges:
                rotting_edges[ua].append(edge.id)
            if ub in rotting_edges:
                rotting_edges[ub].append(edge.id)

        ia = idx_by_user.get(ua)
        ib = idx_by_user.get(ub)
        if ia is not None and ib is not None and ia != ib:
            adj[ia, ib] += weight
            adj[ib, ia] += weight
            weighted_deg[ia] += weight
            weighted_deg[ib] += weight

    transition, dangling_mask = _build_column_stochastic_matrix(adj)

    uniform_teleport = np.full(n_users, 1.0 / n_users, dtype=np.float64)
    global_pr_vec = run_pagerank(transition, dangling_mask, uniform_teleport)
    global_pagerank = {uid: float(global_pr_vec[idx]) for idx, uid in enumerate(user_ids)}

    # Ego-network Personalized PageRank -> weighted ego mass -> [0, 100] NepoScore.
    raw_ego_mass = np.zeros(n_users, dtype=np.float64)
    for idx in range(n_users):
        deg_w = float(weighted_deg[idx])
        if deg_w <= 0.0:
            continue
        teleport = np.zeros(n_users, dtype=np.float64)
        teleport[idx] = 0.5
        teleport += 0.5 * (adj[:, idx] / deg_w)
        ego_pr = run_pagerank(transition, dangling_mask, teleport)
        raw_ego_mass[idx] = float(np.dot(ego_pr, global_pr_vec)) * math.sqrt(deg_w)

    max_ego = float(raw_ego_mass.max()) if n_users > 0 else 0.0
    # Leave headroom above the initial top node so confirming new family ties visibly raises their NepoScore.
    scale = ego_mass_scale if (ego_mass_scale is not None and ego_mass_scale > 0.0) else max_ego * 1.14
    if scale > 0.0:
        nepo_scores = {
            uid: round(_clamp(100.0 * float(raw_ego_mass[idx]) / scale, 0.0, 100.0), 4)
            for idx, uid in enumerate(user_ids)
        }
    else:
        nepo_scores = {uid: 0.0 for uid in user_ids}

    return NepoRankResult(
        edge_weights=edge_weights,
        nepo_scores=nepo_scores,
        global_pagerank=global_pagerank,
        certified_nepo=certified_nepo,
        rotting_edges=rotting_edges,
        ego_mass_scale=scale,
    )
