from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.school import SchoolCreate, SchoolOut, SchoolType, SchoolUpdate
from app.services import crud_service

router = APIRouter(prefix="/schools", tags=["schools"])


@router.get("", response_model=PaginatedResponse[SchoolOut], summary="分页查询学校（高中/初中）")
def list_schools(
    type_filter: SchoolType | None = Query(default=None, alias="type"),
    school_type: SchoolType | None = Query(default=None),
    unified_batch: int | None = Query(default=None, ge=3, le=4),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SchoolOut]:
    return crud_service.list_schools(
        db,
        school_type=school_type or type_filter,
        unified_batch=unified_batch,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


@router.get("/{school_id}", response_model=SchoolOut, summary="获取学校详情")
def get_school(school_id: int, db: Session = Depends(get_db)) -> SchoolOut:
    return crud_service.get_school(db, school_id)


@router.post("", response_model=SchoolOut, status_code=status.HTTP_201_CREATED, summary="新增学校")
def create_school(payload: SchoolCreate, db: Session = Depends(get_db)) -> SchoolOut:
    return crud_service.create_school(db, payload)


@router.put("/{school_id}", response_model=SchoolOut, summary="更新学校")
def update_school(school_id: int, payload: SchoolUpdate, db: Session = Depends(get_db)) -> SchoolOut:
    return crud_service.update_school(db, school_id, payload)


@router.delete("/{school_id}", response_model=MessageResponse, summary="删除学校")
def delete_school(school_id: int, db: Session = Depends(get_db)) -> MessageResponse:
    crud_service.delete_school(db, school_id)
    return MessageResponse(message="deleted")
