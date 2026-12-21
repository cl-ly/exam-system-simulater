from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.plan import QuotaAllocationCreate, QuotaAllocationOut, QuotaAllocationUpdate
from app.services import crud_service

router = APIRouter(prefix="/quota-allocations", tags=["quota-allocations"])


@router.get("", response_model=PaginatedResponse[QuotaAllocationOut], summary="分页查询名额分配")
def list_quota_allocations(
    year: int | None = Query(default=None),
    plan_id: int | None = Query(default=None),
    school_id: int | None = Query(default=None),
    junior_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[QuotaAllocationOut]:
    return crud_service.list_quota_allocations(
        db,
        year=year,
        plan_id=plan_id,
        school_id=school_id,
        junior_id=junior_id,
        page=page,
        page_size=page_size,
    )


@router.get("/{allocation_id}", response_model=QuotaAllocationOut, summary="获取名额分配详情")
def get_quota_allocation(allocation_id: int, db: Session = Depends(get_db)) -> QuotaAllocationOut:
    return crud_service.get_quota_allocation(db, allocation_id)


@router.post(
    "",
    response_model=QuotaAllocationOut,
    status_code=status.HTTP_201_CREATED,
    summary="新增名额分配",
)
def create_quota_allocation(
    payload: QuotaAllocationCreate, db: Session = Depends(get_db)
) -> QuotaAllocationOut:
    return crud_service.create_quota_allocation(db, payload)


@router.put("/{allocation_id}", response_model=QuotaAllocationOut, summary="更新名额分配")
def update_quota_allocation(
    allocation_id: int, payload: QuotaAllocationUpdate, db: Session = Depends(get_db)
) -> QuotaAllocationOut:
    return crud_service.update_quota_allocation(db, allocation_id, payload)


@router.delete("/{allocation_id}", response_model=MessageResponse, summary="删除名额分配")
def delete_quota_allocation(allocation_id: int, db: Session = Depends(get_db)) -> MessageResponse:
    crud_service.delete_quota_allocation(db, allocation_id)
    return MessageResponse(message="deleted")
