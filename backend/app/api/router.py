from fastapi import APIRouter

from app.api import (
    candidates,
    cases,
    data,
    health,
    plans,
    qualifications,
    queries,
    quota_allocations,
    runs,
    schools,
    volunteers,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(schools.router)
api_router.include_router(candidates.router)
api_router.include_router(plans.router)
api_router.include_router(quota_allocations.router)
api_router.include_router(qualifications.router)
api_router.include_router(volunteers.router)
api_router.include_router(runs.router)
api_router.include_router(queries.router)
api_router.include_router(cases.router)
api_router.include_router(data.router)
api_router.include_router(data.export_router)

# Paths used by the Vue results dashboard.
for path, handler in [
    ('/stats/{run_id}', queries.get_run_stats),
    ('/results/{run_id}/plans', queries.query_plans),
    ('/results/{run_id}/schools', queries.school_page),
    ('/results/{run_id}/juniors', queries.junior_page),
    ('/results/{run_id}/candidates', queries.query_candidates),
    ('/results/{run_id}/candidate/{candidate_id}', queries.query_candidate_detail),
]:
    api_router.add_api_route(path, handler, methods=['GET'], tags=['results'])
