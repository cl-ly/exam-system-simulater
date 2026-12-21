from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.concurrency import guard_analysis
from app.api.deps import get_app_settings, get_db, get_engine_runner
from app.core.config import Settings
from app.services.engine_port import EngineRunner
from app.schemas.common import PaginatedResponse
from app.schemas.run import (
    AdmissionLogOut,
    AdmissionOut,
    RunCreate,
    RunDetailOut,
    RunMode,
    RunOut,
    RunStatus,
    TransferLogOut,
    ValidateRequest,
    ValidateResponse,
)
from app.services import run_service

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("/validate", response_model=ValidateResponse, summary="运行前数据校验")
def validate_run(
    payload: ValidateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ValidateResponse:
    return run_service.validate_before_run(db, payload, settings)


@router.post(
    "",
    response_model=RunDetailOut,
    status_code=status.HTTP_201_CREATED,
    summary="创建并执行模拟运行（支持 FULL 与 BATCH 按批执行）",
)
def create_run(
    payload: RunCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    engine_runner: EngineRunner = Depends(get_engine_runner),
) -> RunDetailOut:
    return run_service.create_and_execute_run(db, payload, settings, engine_runner)


@router.get("", response_model=PaginatedResponse[RunOut], summary="分页查询历史运行列表")
def list_runs(
    year: int | None = Query(default=None),
    mode: RunMode | None = Query(default=None),
    status_filter: RunStatus | None = Query(default=None, alias="status"),
    include_compare: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RunOut]:
    return run_service.list_runs(
        db,
        year=year,
        mode=mode,
        status=status_filter,
        include_compare=include_compare,
        page=page,
        page_size=page_size,
    )


@router.get("/{run_id}", dependencies=[Depends(guard_analysis)], response_model=RunDetailOut, summary="获取单次运行详情（只读）")
def get_run(
    run_id: int,
    include_details: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> RunDetailOut:
    return run_service.get_run_detail(db, run_id, include_details=include_details)


@router.get("/{run_id}/plan-states", dependencies=[Depends(guard_analysis)], response_model=PaginatedResponse[dict[str, Any]], summary="分页查询计划余额账本")
def list_run_plan_states(
    run_id: int,
    batch: int | None = Query(default=None, ge=1, le=4),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> PaginatedResponse[dict[str, Any]]:
    return run_service.list_run_plan_states(
        db, run_id, batch=batch, keyword=keyword, page=page, page_size=page_size
    )


@router.get("/{run_id}/transfer-logs", dependencies=[Depends(guard_analysis)], response_model=PaginatedResponse[dict[str, Any]], summary="分页查询余额结转流水")
def list_run_transfer_logs_page(
    run_id: int,
    school_id: int | None = Query(default=None),
    from_batch: int | None = Query(default=None, ge=1, le=2),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> PaginatedResponse[dict[str, Any]]:
    return run_service.list_run_transfer_logs_page(
        db,
        run_id,
        school_id=school_id,
        from_batch=from_batch,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


@router.get("/{run_id}/snapshot", dependencies=[Depends(guard_analysis)], response_model=dict[str, Any], summary="读取该次运行的冻结快照")
def get_run_snapshot(run_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    return run_service.get_run_snapshot_content(db, run_id)


@router.get("/{run_id}/admissions", dependencies=[Depends(guard_analysis)], response_model=PaginatedResponse[AdmissionOut], summary="分页查询录取名单")
def list_run_admissions(
    run_id: int,
    batch: int | None = Query(default=None, ge=1, le=4),
    school_id: int | None = Query(default=None),
    junior_id: int | None = Query(default=None),
    plan_id: int | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdmissionOut]:
    return run_service.list_run_admissions(
        db,
        run_id,
        batch=batch,
        school_id=school_id,
        junior_id=junior_id,
        plan_id=plan_id,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


@router.get("/{run_id}/logs", dependencies=[Depends(guard_analysis)], response_model=PaginatedResponse[AdmissionLogOut], summary="分页查询投档日志")
def list_run_logs(
    run_id: int,
    candidate_id: int | None = Query(default=None),
    batch: int | None = Query(default=None, ge=0, le=4),
    plan_id: int | None = Query(default=None),
    action: Literal["ADMIT", "SKIP"] | None = Query(default=None),
    reason_code: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AdmissionLogOut]:
    return run_service.list_run_logs(
        db,
        run_id,
        candidate_id=candidate_id,
        batch=batch,
        plan_id=plan_id,
        action=action,
        reason_code=reason_code,
        page=page,
        page_size=page_size,
    )


@router.get("/{run_id}/transfers", dependencies=[Depends(guard_analysis)], response_model=list[TransferLogOut], summary="查询余额结转流水")
def list_run_transfers(
    run_id: int,
    school_id: int | None = Query(default=None),
    from_batch: int | None = Query(default=None, ge=1, le=2),
    db: Session = Depends(get_db),
) -> list[TransferLogOut]:
    return run_service.list_run_transfers(db, run_id, school_id=school_id, from_batch=from_batch)
