"""data_io 服务编排：导入落库、生成落库与结果导出。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.data_io.generator import GeneratedData
from app.data_io.importer import ROW, ParsedImport
from app.models import (
    Admission,
    Candidate,
    Plan,
    Qualification,
    QuotaAllocation,
    Run,
    School,
    Volunteer,
)
from app.schemas.common import ValidationIssue
from app.services.exceptions import ConflictError, DomainValidationError, NotFoundError

MODEL_FOR_ENTITY = {
    "schools": School,
    "candidates": Candidate,
    "plans": Plan,
    "quota_allocations": QuotaAllocation,
    "qualifications": Qualification,
    "volunteers": Volunteer,
}
_BULK_CHUNK = 10_000


def load_dataset(db: Session, year: int) -> dict[str, list[dict[str, Any]]]:
    schools = db.scalars(select(School)).all()
    candidates = db.scalars(select(Candidate).where(Candidate.year == year)).all()
    plans = db.scalars(select(Plan).where(Plan.year == year)).all()
    plan_ids = [p.id for p in plans]
    allocations = (
        db.scalars(select(QuotaAllocation).where(QuotaAllocation.plan_id.in_(plan_ids))).all()
        if plan_ids
        else []
    )
    quals = db.scalars(select(Qualification).where(Qualification.year == year)).all()
    vols = db.scalars(select(Volunteer).where(Volunteer.year == year)).all()
    return {
        "schools": [_dict(s) for s in schools],
        "candidates": [_dict(c) for c in candidates],
        "plans": [_dict(p) for p in plans],
        "quota_allocations": [_dict(q) for q in allocations],
        "qualifications": [_dict(q) for q in quals],
        "volunteers": [_dict(v) for v in vols],
    }


def _dict(obj: Any) -> dict[str, Any]:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


def import_rows(db: Session, parsed: ParsedImport, year: int) -> int:
    if parsed.issues:
        raise DomainValidationError("导入校验失败")
    rows = parsed.rows
    if not rows:
        return 0

    model = MODEL_FOR_ENTITY[parsed.entity]
    year_entities = {"candidates", "plans", "qualifications", "volunteers"}
    for record in rows:
        payload = {k: v for k, v in record.items() if k != ROW}
        if parsed.entity in year_entities:
            payload.setdefault("year", year)
        db.add(model(**payload))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainValidationError(
            "导入写入失败：数据约束冲突",
            issues=[
                ValidationIssue(
                    entity=parsed.entity,
                    field="file",
                    code="INTEGRITY_CONFLICT",
                    message="写入数据库时发生唯一约束或外键冲突，已整批回滚",
                )
            ],
        ) from exc
    return len(rows)


def _bulk_insert(db: Session, model: Any, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    if len(rows) <= 2_000:
        db.add_all([model(**r) for r in rows])
        return
    for i in range(0, len(rows), _BULK_CHUNK):
        db.bulk_insert_mappings(model, rows[i : i + _BULK_CHUNK])


def _reset_pg_sequences(db: Session) -> None:
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    for table in ("school", "candidate", "plan", "quota_allocation", "qualification", "volunteer"):
        db.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table}), 1), true)"
            )
        )


def persist_generated(db: Session, data: GeneratedData) -> None:
    """替换基础表；若已有模拟运行引用基础数据则拒绝覆盖。"""
    run_count = db.scalar(select(func.count()).select_from(Run)) or 0
    if run_count > 0:
        raise ConflictError("已有模拟运行记录引用当前基础数据，无法覆盖；请先清理运行记录或改用 persist=false")
    try:
        for model in (Volunteer, Qualification, QuotaAllocation, Plan, Candidate, School):
            db.query(model).delete()
        db.flush()

        _bulk_insert(db, School, data.schools)
        db.flush()
        _bulk_insert(db, Candidate, data.candidates)
        _bulk_insert(db, Plan, data.plans)
        db.flush()
        _bulk_insert(db, QuotaAllocation, data.quota_allocations)
        _bulk_insert(db, Qualification, data.qualifications)
        _bulk_insert(db, Volunteer, data.volunteers)
        db.flush()
        _reset_pg_sequences(db)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("存在关联记录，无法覆盖当前基础数据") from exc


def collect_export(db: Session, run_id: int) -> dict[str, list[list[Any]]]:
    run = db.get(Run, run_id)
    if run is None:
        raise NotFoundError("运行记录不存在")

    schools = {s.id: s for s in db.scalars(select(School)).all()}
    candidates = {
        c.id: c for c in db.scalars(select(Candidate).where(Candidate.year == run.year)).all()
    }
    plans = {p.id: p for p in db.scalars(select(Plan).where(Plan.year == run.year)).all()}

    admissions = db.scalars(
        select(Admission).where(Admission.run_id == run_id).order_by(Admission.id)
    ).all()
    headers = {
        "录取名单": ["考号", "姓名", "中考总分", "批次", "录取高中", "志愿号", "同分序号", "梯度"],
        "计划完成表": ["计划ID", "高中", "批次", "类别", "初始名额", "转入", "转出", "录取数", "剩余"],
        "结转流水": ["高中", "源批次", "目标批次", "名额数", "初中", "备注"],
        "统计汇总": ["指标", "数值"],
    }
    admission_rows = [headers["录取名单"]]
    for a in admissions:
        cand = candidates.get(a.candidate_id)
        school = schools.get(a.school_id)
        admission_rows.append([
            cand.exam_no if cand else "",
            cand.name if cand else "",
            a.candidate_score,
            a.batch,
            school.name if school else "",
            a.vol_order,
            a.candidate_tie_rank,
            a.band_index if a.band_index is not None else "",
        ])

    from app.data_io.query_bridge import build_plan_completion, build_summary_rows, build_transfer_rows

    return {
        "录取名单": admission_rows,
        "计划完成表": [headers["计划完成表"]] + build_plan_completion(db, run_id, plans, schools),
        "结转流水": [headers["结转流水"]] + build_transfer_rows(db, run_id, schools),
        "统计汇总": [headers["统计汇总"]] + build_summary_rows(db, run_id),
    }


def inversion_analysis(db: Session, run_id: int) -> dict[str, Any]:
    run = db.get(Run, run_id)
    if run is None:
        raise NotFoundError("运行记录不存在")
    from app.data_io.query_bridge import build_inversion

    return build_inversion(db, run_id, run.year)
