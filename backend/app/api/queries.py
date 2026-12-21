from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.concurrency import guard_analysis
from app.api.deps import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.plan import PlanCategory
from app.schemas.query import (
    CandidateRunDetailOut,
    CandidateRunSummaryOut,
    HighSchoolRunDetailOut,
    HighSchoolRunSummaryOut,
    InversionItemOut,
    JuniorSchoolRunDetailOut,
    JuniorSchoolRunSummaryOut,
    PlanItemStatOut,
    PlanRunDetailOut,
    PlanRunStatOut,
    RunStatsOut,
)
from app.services import query_service

router = APIRouter(prefix="/runs/{run_id}", tags=["queries-and-stats"])


@router.get(
    "/candidates",
    response_model=PaginatedResponse[CandidateRunSummaryOut],
    summary="四维查询-按考生分页查询录取去向",
)
def query_candidates(
    run_id: int,
    junior_id: int | None = Query(default=None),
    admitted: bool | None = Query(default=None),
    batch: int | None = Query(default=None, ge=1, le=4),
    school_id: int | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CandidateRunSummaryOut]:
    return query_service.query_run_candidates(
        db,
        run_id,
        junior_id=junior_id,
        admitted=admitted,
        batch=batch,
        school_id=school_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/candidates/{candidate_id}",
    dependencies=[Depends(guard_analysis)],
    response_model=CandidateRunDetailOut,
    summary="四维查询-按考生查询逐志愿轨迹与原因码",
)
def query_candidate_detail(
    run_id: int, candidate_id: int, db: Session = Depends(get_db)
) -> CandidateRunDetailOut:
    return query_service.query_run_candidate_detail(db, run_id, candidate_id)


@router.get(
    "/plans",
    dependencies=[Depends(guard_analysis)],
    response_model=PaginatedResponse[PlanRunStatOut],
    summary="四维查询-按计划查询余额、最低分与末位考生",
)
def query_plans(
    run_id: int,
    batch: int | None = Query(default=None, ge=1, le=4),
    school_id: int | None = Query(default=None),
    category: PlanCategory | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PlanRunStatOut]:
    return query_service.query_run_plans(
        db,
        run_id,
        batch=batch,
        school_id=school_id,
        category=category,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/plans/{plan_id}",
    dependencies=[Depends(guard_analysis)],
    response_model=PlanRunDetailOut,
    summary="四维查询-单计划详情（含录取名单、初中分配子池与结转流水）",
)
def query_plan_detail(run_id: int, plan_id: int, db: Session = Depends(get_db)) -> PlanRunDetailOut:
    return query_service.query_run_plan_detail(db, run_id, plan_id)


@router.get(
    "/high-schools",
    dependencies=[Depends(guard_analysis)],
    response_model=list[HighSchoolRunSummaryOut],
    summary="四维查询-按高中查询总体与分批统计",
)
def query_high_schools(
    run_id: int,
    unified_batch: int | None = Query(default=None, ge=3, le=4),
    keyword: str | None = Query(default=None),
    include_allocations: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[HighSchoolRunSummaryOut]:
    if not include_allocations:
        return query_service.query_run_high_schools_fast(
            db, run_id, unified_batch=unified_batch, keyword=keyword
        )
    return query_service.query_run_high_schools(
        db, run_id, unified_batch=unified_batch, keyword=keyword
    )


@router.get(
    "/high-schools/{school_id}",
    dependencies=[Depends(guard_analysis)],
    response_model=HighSchoolRunDetailOut,
    summary="四维查询-单高中录取明细与结转流水",
)
def query_high_school_detail(
    run_id: int,
    school_id: int,
    batch: int | None = Query(default=None, ge=1, le=4),
    db: Session = Depends(get_db),
) -> HighSchoolRunDetailOut:
    return query_service.query_run_high_school_detail(db, run_id, school_id, batch=batch)


@router.get(
    "/junior-schools",
    dependencies=[Depends(guard_analysis)],
    response_model=list[JuniorSchoolRunSummaryOut],
    summary="四维查询-按初中查询生源去向与名额分配完成情况",
)
def query_junior_schools(
    run_id: int,
    keyword: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[JuniorSchoolRunSummaryOut]:
    return query_service.query_run_junior_schools(db, run_id, keyword=keyword)


@router.get(
    "/junior-schools/{school_id}",
    dependencies=[Depends(guard_analysis)],
    response_model=JuniorSchoolRunDetailOut,
    summary="四维查询-单初中生源录取明细与各高中指标完成明细",
)
def query_junior_school_detail(
    run_id: int,
    school_id: int,
    batch: int | None = Query(default=None, ge=1, le=4),
    admitted: bool | None = Query(default=None),
    db: Session = Depends(get_db),
) -> JuniorSchoolRunDetailOut:
    return query_service.query_run_junior_school_detail(
        db, run_id, school_id, batch=batch, admitted=admitted
    )


@router.get(
    "/stats",
    dependencies=[Depends(guard_analysis)],
    response_model=RunStatsOut,
    summary="统计总览（总体、分数分布、分批、分校与分计划最低分/末位考生）",
)
def get_run_stats(
    run_id: int,
    include_details: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> RunStatsOut:
    if not include_details:
        return query_service.get_run_stats_summary(db, run_id)
    return query_service.get_run_stats(db, run_id)


def school_page(
    run_id: int,
    unified_batch: int | None = Query(None, ge=3, le=4),
    keyword: str | None = None,
    include_allocations: bool = Query(default=True),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[HighSchoolRunSummaryOut]:
    if not include_allocations:
        return query_service.query_run_high_schools_page(
            db,
            run_id,
            unified_batch=unified_batch,
            keyword=keyword,
            page=page,
            page_size=page_size,
        )
    rows = query_service.query_run_high_schools(db, run_id, unified_batch=unified_batch, keyword=keyword)
    return PaginatedResponse(
        items=rows[(page - 1) * page_size : page * page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
    )


def junior_page(
    run_id: int,
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[JuniorSchoolRunSummaryOut]:
    rows = query_service.query_run_junior_schools(db, run_id, keyword=keyword)
    return PaginatedResponse(
        items=rows[(page - 1) * page_size : page * page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
    )


def plan_items_page(
    run_id: int,
    batch: int | None = Query(default=None, ge=1, le=4),
    school_id: int | None = Query(default=None),
    junior_id: int | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PlanItemStatOut]:
    return query_service.query_run_plan_items(
        db,
        run_id,
        batch=batch,
        school_id=school_id,
        junior_id=junior_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


def inversions_page(
    run_id: int,
    school_id: int | None = Query(default=None),
    junior_id: int | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InversionItemOut]:
    return query_service.query_run_inversions(
        db,
        run_id,
        school_id=school_id,
        junior_id=junior_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
