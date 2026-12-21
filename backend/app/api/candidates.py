from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db
from app.core.config import Settings
from app.schemas.candidate import CandidateCreate, CandidateOut, CandidateUpdate
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.volunteer import VolunteerBatchReplace, VolunteerOut
from app.services import crud_service

router = APIRouter(prefix="/candidates", tags=["candidates"])


@router.get("", response_model=PaginatedResponse[CandidateOut], summary="分页查询考生")
def list_candidates(
    year: int | None = Query(default=None),
    junior_id: int | None = Query(default=None),
    min_score: int | None = Query(default=None, ge=0),
    max_score: int | None = Query(default=None, ge=0),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=500),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CandidateOut]:
    return crud_service.list_candidates(
        db,
        year=year,
        junior_id=junior_id,
        min_score=min_score,
        max_score=max_score,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


@router.get("/{candidate_id}", response_model=CandidateOut, summary="获取考生详情")
def get_candidate(candidate_id: int, db: Session = Depends(get_db)) -> CandidateOut:
    return crud_service.get_candidate(db, candidate_id)


@router.post("", response_model=CandidateOut, status_code=status.HTTP_201_CREATED, summary="新增考生")
def create_candidate(
    payload: CandidateCreate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> CandidateOut:
    return crud_service.create_candidate(db, payload, settings)


@router.put("/{candidate_id}", response_model=CandidateOut, summary="更新考生")
def update_candidate(
    candidate_id: int,
    payload: CandidateUpdate,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> CandidateOut:
    return crud_service.update_candidate(db, candidate_id, payload, settings)


@router.delete("/{candidate_id}", response_model=MessageResponse, summary="删除考生")
def delete_candidate(candidate_id: int, db: Session = Depends(get_db)) -> MessageResponse:
    crud_service.delete_candidate(db, candidate_id)
    return MessageResponse(message="deleted")


@router.put(
    "/{candidate_id}/volunteers/{batch}",
    response_model=list[VolunteerOut],
    summary="按批次批量替换考生志愿（保证序号连续与去重）",
)
def replace_candidate_volunteers(
    candidate_id: int,
    payload: VolunteerBatchReplace,
    batch: int = Path(ge=1, le=4),
    db: Session = Depends(get_db),
) -> list[VolunteerOut]:
    return crud_service.replace_candidate_batch_volunteers(db, candidate_id, batch, payload)
