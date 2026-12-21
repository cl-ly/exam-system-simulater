"""数据与仿真接口：模板、导入、生成与结果导出。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.api.concurrency import guard_analysis
from app.api.deps import get_db
from app.data_io import service
from app.data_io.exporter import build_export
from app.data_io.generator import generate
from app.data_io.importer import parse_import
from app.data_io.schemas import GenerateRequest, GenerateResult, ImportIssue, ImportResult, InversionSummary
from app.data_io.templates import build_template
from app.data_io.validators import validate_rows

router = APIRouter(prefix="/data", tags=["data-io"])

_DIRTY_CANDIDATES_CSV = (
    "\ufeffexam_no,name,junior_code,total_score,tie_seq\r\n"
    "20269901,样例甲,J999,850,1\r\n"
    "20269902,样例乙,J1,690,1\r\n"
    "20269902,样例丙,J1,690,1\r\n"
).encode("utf-8")


def _error_response(issues: list[ImportIssue], status_code: int = 422) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "code": "VALIDATION_ERROR",
            "message": "导入校验失败",
            "errors": [i.model_dump() for i in issues],
        },
    )


def _split_value_error(exc: ValueError, fallback_code: str, field: str) -> ImportIssue:
    raw = str(exc)
    if ":" in raw:
        code, message = raw.split(":", 1)
        return ImportIssue(row=1, field=field, code=code.strip(), message=message.strip())
    return ImportIssue(row=1, field=field, code=fallback_code, message=raw)


@router.get("/template/{entity}", summary="下载导入模板（CSV/XLSX）")
def download_template(
    entity: str,
    format: str = Query(default="xlsx"),
) -> Response:
    try:
        data, filename, mime = build_template(entity, format)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"code": "INVALID_REQUEST", "message": str(exc)})
    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import", response_model=None, summary="导入基础数据（逐行校验）")
def import_data(
    entity: str = Form(...),
    file: UploadFile | None = File(default=None),
    year: int = Form(default=2026),
    demo_dirty: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> Any:
    dataset = service.load_dataset(db, year)
    if demo_dirty == "true":
        parsed = parse_import("candidates", "demo_dirty.csv", _DIRTY_CANDIDATES_CSV, dataset)
        parsed.issues.extend(validate_rows(parsed.entity, parsed.rows, dataset))
        return _error_response(parsed.issues)

    if file is None:
        return _error_response([ImportIssue(row=0, field="file", code="MISSING_FILE", message="请选择非空文件")])
    content = file.file.read()
    try:
        parsed = parse_import(entity, file.filename or "", content, dataset)
    except ValueError as exc:
        return _error_response([_split_value_error(exc, "INVALID_INPUT", "file")])

    parsed.issues.extend(validate_rows(parsed.entity, parsed.rows, dataset))
    if parsed.issues:
        return _error_response(parsed.issues)
    count = service.import_rows(db, parsed, year)
    return ImportResult(
        entity=parsed.entity,
        imported=count,
        message=f"已导入 {count} 条记录",
        total=count + len(dataset.get(parsed.entity, [])),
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
        scale=payload.scale,
        seed=payload.seed,
        year=payload.year,
        data_hash=data.data_hash(),
        summary=data.summary(),
        persisted=payload.persist,
    )


@router.get("/inversion/{run_id}", dependencies=[Depends(guard_analysis)], response_model=InversionSummary, summary="名额分配倒挂分析")
def inversion(run_id: int, db: Session = Depends(get_db)) -> InversionSummary:
    return InversionSummary.model_validate(service.inversion_analysis(db, run_id))


export_router = APIRouter(tags=["export"])


@export_router.get("/export/{run_id}", dependencies=[Depends(guard_analysis)], summary="导出运行结果（xlsx/csv）")
def export_run(
    run_id: int,
    format: str = Query(default="xlsx"),
    db: Session = Depends(get_db),
) -> Response:
    sections = service.collect_export(db, run_id)
    try:
        data, mime, ext = build_export(sections, format)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"code": "INVALID_FORMAT", "message": str(exc)})
    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="run_{run_id}.{ext}"'},
    )
