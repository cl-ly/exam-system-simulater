from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.volunteer import VolunteerCreate, VolunteerOut, VolunteerUpdate
from app.services import crud_service

router = APIRouter(prefix="/volunteers", tags=["volunteers"])


@router.get("", response_model=PaginatedResponse[VolunteerOut], summary="分页查询志愿")
def list_volunteers(
    year: int | None = Query(default=None),
    candidate_id: int | None = Query(default=None),
    batch: int | None = Query(default=None, ge=1, le=4),
    target_school_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[VolunteerOut]:
    return crud_service.list_volunteers(
        db,
        year=year,
        candidate_id=candidate_id,
        batch=batch,
        target_school_id=target_school_id,
        page=page,
        page_size=page_size,
    )


@router.get("/{volunteer_id}", response_model=VolunteerOut, summary="获取志愿详情")
def get_volunteer(volunteer_id: int, db: Session = Depends(get_db)) -> VolunteerOut:
    return crud_service.get_volunteer(db, volunteer_id)


@router.post("", response_model=VolunteerOut, status_code=status.HTTP_201_CREATED, summary="新增志愿")
def create_volunteer(payload: VolunteerCreate, db: Session = Depends(get_db)) -> VolunteerOut:
    return crud_service.create_volunteer(db, payload)


@router.put("/{volunteer_id}", response_model=VolunteerOut, summary="更新志愿")
def update_volunteer(
    volunteer_id: int, payload: VolunteerUpdate, db: Session = Depends(get_db)
) -> VolunteerOut:
    return crud_service.update_volunteer(db, volunteer_id, payload)


@router.delete("/{volunteer_id}", response_model=MessageResponse, summary="删除志愿并自动前移后续序号")
def delete_volunteer(volunteer_id: int, db: Session = Depends(get_db)) -> MessageResponse:
    crud_service.delete_volunteer(db, volunteer_id)
    return MessageResponse(message="deleted")
