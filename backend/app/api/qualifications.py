from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.qualification import QualificationCreate, QualificationOut, QualificationUpdate
from app.services import crud_service

router = APIRouter(prefix="/qualifications", tags=["qualifications"])


@router.get("", response_model=PaginatedResponse[QualificationOut], summary="分页查询自主招生资格")
def list_qualifications(
    year: int | None = Query(default=None),
    school_id: int | None = Query(default=None),
    candidate_id: int | None = Query(default=None),
    qualified: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[QualificationOut]:
    return crud_service.list_qualifications(
        db,
        year=year,
        school_id=school_id,
        candidate_id=candidate_id,
        qualified=qualified,
        page=page,
        page_size=page_size,
    )


@router.get("/{qualification_id}", response_model=QualificationOut, summary="获取自主招生资格详情")
def get_qualification(qualification_id: int, db: Session = Depends(get_db)) -> QualificationOut:
    return crud_service.get_qualification(db, qualification_id)


@router.post(
    "",
    response_model=QualificationOut,
    status_code=status.HTTP_201_CREATED,
    summary="新增自主招生资格",
)
def create_qualification(
    payload: QualificationCreate, db: Session = Depends(get_db)
) -> QualificationOut:
    return crud_service.create_qualification(db, payload)


@router.put("/{qualification_id}", response_model=QualificationOut, summary="更新自主招生资格")
def update_qualification(
    qualification_id: int, payload: QualificationUpdate, db: Session = Depends(get_db)
) -> QualificationOut:
    return crud_service.update_qualification(db, qualification_id, payload)


@router.delete("/{qualification_id}", response_model=MessageResponse, summary="删除自主招生资格")
def delete_qualification(qualification_id: int, db: Session = Depends(get_db)) -> MessageResponse:
    crud_service.delete_qualification(db, qualification_id)
    return MessageResponse(message="deleted")
