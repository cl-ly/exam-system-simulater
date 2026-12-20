from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db, get_engine_runner
from app.core.config import Settings
from app.services.engine_port import EngineRunner
from app.schemas.compare import CaseCompareRequest, CaseCompareResponse
from app.services import compare_service

router = APIRouter(prefix="/cases", tags=["cases"])


@router.post(
    "/compare",
    response_model=CaseCompareResponse,
    summary="滑档 A/B 对照分析（同快照仅修改指定考生志愿重跑）",
)
def compare_case(
    payload: CaseCompareRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    engine_runner: EngineRunner = Depends(get_engine_runner),
) -> CaseCompareResponse:
    return compare_service.compare_volunteer_case(db, payload, settings, engine_runner)
