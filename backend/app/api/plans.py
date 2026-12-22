from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db
from app.core.config import Settings
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.plan import (
    PlanBatchControlLine,
    PlanBatchControlLineOut,
    PlanCategory,
    PlanCreate,
    PlanOut,
    PlanUpdate,
)
from app.services import crud_service

router = APIRouter(prefix="/plans", tags=["plans"])


@router.get("", response_model=PaginatedResponse[PlanOut], summary="分页查询招生计划")
def list_plans(
    year: int | None = Query(default=None),
    school_id: int | None = Query(default=None),
    batch: int | None = Query(default=None, ge=1, le=4),
    category: PlanCategory | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PlanOut]:
    return crud_service.list_plans(
        db,
        year=year,
        school_id=school_id,
        batch=batch,
        category=category,
        page=page,
        page_size=page_size,
    )


@router.get("/{plan_id}", response_model=PlanOut, summary="获取招生计划详情")
def get_plan(plan_id: int, db: Session = Depends(get_db)) -> PlanOut:
    return crud_service.get_plan(db, plan_id)


@router.post("", response_model=PlanOut, status_code=status.HTTP_201_CREATED, summary="新增招生计划")
def create_plan(
    payload: PlanCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PlanOut:
    return crud_service.create_plan(db, payload, settings)


@router.put("/control-line", response_model=PlanBatchControlLineOut, summary="批量更新计划控制线")
def batch_update_plan_control_line(
    payload: PlanBatchControlLine,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PlanBatchControlLineOut:
    return crud_service.batch_update_plan_control_line(db, payload, settings)


@router.put("/{plan_id}", response_model=PlanOut, summary="更新招生计划")
def update_plan(
    plan_id: int,
    payload: PlanUpdate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PlanOut:
    return crud_service.update_plan(db, plan_id, payload, settings)


@router.delete("/{plan_id}", response_model=MessageResponse, summary="删除招生计划")
def delete_plan(plan_id: int, db: Session = Depends(get_db)) -> MessageResponse:
    crud_service.delete_plan(db, plan_id)
    return MessageResponse(message="deleted")
