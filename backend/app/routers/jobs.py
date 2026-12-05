"""Nepotism-ranked jobs endpoint with qualitative insider narration."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.engine.job_fit import score_jobs_for_user
from app.models.api import (
    JobConnectionRef,
    JobInspector,
    JobPublic,
    JobsInspectorResponse,
    JobsPublicResponse,
)
from app.state import WorldState, get_world_state, pair_key

router = APIRouter(prefix="/api", tags=["jobs"])


def _connection_ref(
    state: WorldState,
    viewer_id: str,
    company_id: str,
    target_user_id: str,
) -> JobConnectionRef | None:
    target = state.users_by_id.get(target_user_id)
    if target is None:
        return None
    edge = state.edges_by_pair.get(pair_key(viewer_id, target_user_id))
    edge_strength = 0.0
    if edge is not None:
        bd = state.neporank.edge_weights.get(edge.id)
        if bd is not None:
            edge_strength = bd.weight
    within_influence = state.company_influence.get(company_id, {}).get(target_user_id, 0.0)
    return JobConnectionRef(
        id=target.id,
        name=target.name,
        title=target.title,
        edge_strength=edge_strength,
        within_company_influence=within_influence,
    )


@router.get("/jobs", response_model=None)
def list_jobs(
    user_id: str = Query(...),
    inspector: bool = Query(default=False),
    state: WorldState = Depends(get_world_state),
) -> JobsPublicResponse | JobsInspectorResponse:
    """Return open roles ranked strictly by nepotism (score-free publicly)."""
    state.require_user(user_id)
    jobs_by_id = {j.id: j for j in state.world.jobs}
    fit_results = score_jobs_for_user(state.world, state.neporank, user_id)

    if inspector:
        insp_jobs: list[JobInspector] = []
        for fit in fit_results:
            job = jobs_by_id[fit.job_id]
            company = state.companies_by_id[job.company_id]
            hm = state.users_by_id.get(job.hiring_manager_id)
            anchor_ref = (
                _connection_ref(state, user_id, job.company_id, fit.anchor_user_id)
                if fit.anchor_user_id is not None
                else None
            )
            sponsor_refs = [
                ref
                for sid in fit.sponsor_user_ids
                if (ref := _connection_ref(state, user_id, job.company_id, sid)) is not None
            ]
            insp_jobs.append(
                JobInspector(
                    id=job.id,
                    title=job.title,
                    company_id=job.company_id,
                    company_name=company.name,
                    department=job.department,
                    team=job.team,
                    level=job.level,
                    hiring_manager_id=job.hiring_manager_id,
                    hiring_manager_name=hm.name if hm else job.hiring_manager_id,
                    description=job.description,
                    narration=fit.narration,
                    nepo_fit=fit.nepo_fit,
                    anchor_term=fit.anchor_term,
                    sponsor_term=fit.sponsor_term,
                    anchor_user=anchor_ref,
                    sponsors=sponsor_refs,
                    org_distance=fit.org_distance,
                )
            )
        return JobsInspectorResponse(user_id=user_id, jobs=insp_jobs)

    pub_jobs: list[JobPublic] = []
    for fit in fit_results:
        job = jobs_by_id[fit.job_id]
        company = state.companies_by_id[job.company_id]
        hm = state.users_by_id.get(job.hiring_manager_id)
        pub_jobs.append(
            JobPublic(
                id=job.id,
                title=job.title,
                company_id=job.company_id,
                company_name=company.name,
                department=job.department,
                team=job.team,
                level=job.level,
                hiring_manager_id=job.hiring_manager_id,
                hiring_manager_name=hm.name if hm else job.hiring_manager_id,
                description=job.description,
                narration=fit.narration,
            )
        )
    return JobsPublicResponse(user_id=user_id, jobs=pub_jobs)
