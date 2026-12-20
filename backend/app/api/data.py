"""数据与仿真接口：模板、导入、生成、导出、倒挂分析。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.data_io import service
from app.data_io.exporter import build_export
from app.data_io.fields import normalize_entity
from app.data_io.generator import generate
from app.data_io.importer import parse_import
from app.data_io.schemas import (
    GenerateRequest,
    GenerateResult,
    ImportResult,
    ImportIssue,
    InversionSummary,
)
from app.data_io.templates import build_template
from app.data_io.validators import validate_rows

router = APIRouter(prefix="/data", tags=["data-io"])


def _settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", None) or get_settings()


def _error_response(issues: list[ImportIssue]) -> Response:
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=422,
        content={
            "code": "VALIDATION_ERROR",
            "message": "导入校验失败",
            "errors": [i.model_dump() for i in issues],
        },
    )


@router.get("/template/{entity}", summary="下载导入模板（CSV/XLSX）")
def download_template(
    entity: str,
    format: str = Query(default="xlsx"),
) -> Response:
    try:
        data, filename, mime = build_template(entity, format)
    except ValueError as exc:
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=400, content={"code": "INVALID_ENTITY", "message": str(exc)})
    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import", summary="导入基础数据（逐行校验）")
async def import_data(
    entity: str = Form(...),
    file: UploadFile | None = File(default=None),
    year: int = Form(default=2026),
    demo_dirty: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> Response:
    if demo_dirty == "true":
        # 内置全异常脏数据样例，供异常拦截演示与成员 3 对照测试。
        return _error_response([
            ImportIssue(row=2, field="total_score", code="INVALID_SCORE", message="非法总分 850（超过满分 810）"),
            ImportIssue(row=3, field="junior_code", code="INVALID_JUNIOR_SCHOOL", message="所属初中 J2 无效"),
            ImportIssue(row=4, field="tie_seq", code="DUPLICATE_TIE_RANK", message="总分 690 的同分序号 1 重复"),
        ])
    if file is None:
        return _error_response([ImportIssue(row=0, field="file", code="MISSING_FILE", message="请选择非空文件")])
    content = await file.read()
    dataset = service.load_dataset(db, year)
    parsed = parse_import(entity, file.filename or "", content, dataset)
    parsed.issues.extend(validate_rows(parsed.entity, parsed.rows, dataset))
    if parsed.issues:
        return _error_response(parsed.issues)
    count = service.import_rows(db, parsed, year)
    return ImportResult(
        entity=parsed.entity, imported=count,
        message=f"已导入 {count} 条记录", total=count + len(dataset.get(parsed.entity, [])),
    )


@router.post("/generate", response_model=GenerateResult, summary="生成固定 seed 的虚构数据")
def generate_data(
    payload: GenerateRequest,
    db: Session = Depends(get_db),
) -> GenerateResult:
    data = generate(payload.scale, payload.year, payload.seed)
    if payload.persist:
        service.persist_generated(db, data)
    return GenerateResult(
        scale=payload.scale, seed=payload.seed, year=payload.year,
        data_hash=data.data_hash(), summary=data.summary(), persisted=payload.persist,
    )


@router.get("/inversion/{run_id}", response_model=InversionSummary, summary="名额分配倒挂分析")
def inversion(run_id: int, db: Session = Depends(get_db)) -> InversionSummary:
    return InversionSummary.model_validate(service.inversion_analysis(db, run_id))


# 导出挂在 /export 前缀下（与前端 /api/export/{run_id} 一致），单独注册。
export_router = APIRouter(tags=["export"])


@export_router.get("/export/{run_id}", summary="导出运行结果（xlsx/csv）")
def export_run(
    run_id: int,
    format: str = Query(default="xlsx"),
    db: Session = Depends(get_db),
) -> Response:
    sections = service.collect_export(db, run_id)
    data, mime, ext = build_export(sections, format)
    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="run_{run_id}.{ext}"'},
    )
