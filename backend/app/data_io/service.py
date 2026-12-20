"""data_io 服务编排：导入落库、生成落库、导出与倒挂分析。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.data_io.generator import GeneratedData, generate
from app.data_io.importer import ROW, ParsedImport
from app.data_io.validators import validate_rows
from app.models import (
    Admission,
    Candidate,
    Plan,
    Qualification,
    QuotaAllocation,
    Run,
    School,
    TransferLog,
    Volunteer,
)
from app.services.exceptions import DomainValidationError

MODEL_FOR_ENTITY = {
    "schools": School,
    "candidates": Candidate,
    "plans": Plan,
    "quota_allocations": QuotaAllocation,
    "qualifications": Qualification,
    "volunteers": Volunteer,
}


def load_dataset(db: Session, year: int) -> dict[str, list[dict[str, Any]]]:
    schools = db.scalars(select(School)).all()
    candidates = db.scalars(select(Candidate).where(Candidate.year == year)).all()
    plans = db.scalars(select(Plan).where(Plan.year == year)).all()
    allocations = db.scalars(select(QuotaAllocation)).all()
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
    """把已校验的行写入数据库； schools 为全局表，其余按 year 过滤。"""
    if parsed.issues:
        raise DomainValidationError(
            "导入校验失败",
            issues=[],  # 由 API 层用 ImportIssue 直接返回，见 data.py
        )
    rows = parsed.rows
    if not rows:
        return 0

    model = MODEL_FOR_ENTITY[parsed.entity]
    year_entities = {"candidates", "plans", "qualifications", "volunteers"}
    for record in rows:
        payload = {k: v for k, v in record.items() if k != ROW}
        if parsed.entity in year_entities:
            payload.setdefault("year", year)
        obj = model(**payload)
        db.add(obj)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainValidationError("导入写入失败：数据约束冲突") from exc
    return len(rows)


def persist_generated(db: Session, data: GeneratedData) -> None:
    """用生成数据替换基础表（不含 run 相关历史表）。"""
    for model in (Volunteer, Qualification, QuotaAllocation, Plan, Candidate, School):
        db.query(model).delete()
    db.flush()

    db.add_all([School(**s) for s in data.schools])
    db.flush()
    db.add_all([Candidate(**c) for c in data.candidates])
    db.add_all([Plan(**p) for p in data.plans])
    db.flush()
    db.add_all([QuotaAllocation(**q) for q in data.quota_allocations])
    db.add_all([Qualification(**q) for q in data.qualifications])
    db.add_all([Volunteer(**v) for v in data.volunteers])
    db.commit()


def collect_export(db: Session, run_id: int) -> dict[str, list[list[Any]]]:
    """组装四类导出数据：录取名单、计划完成表、结转流水、统计汇总。"""
    run = db.get(Run, run_id)
    if run is None:
        raise ValueError("RUN_NOT_FOUND:运行不存在")

    schools = {s.id: s for s in db.scalars(select(School)).all()}
    candidates = {c.id: c for c in db.scalars(select(Candidate)).all()}
    plans = {p.id: p for p in db.scalars(select(Plan)).all()}

    admissions = db.scalars(select(Admission).where(Admission.run_id == run_id).order_by(Admission.id)).all()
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
            cand.exam_no if cand else "", cand.name if cand else "", a.candidate_score,
            a.batch, school.name if school else "", a.vol_order, a.candidate_tie_rank,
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
    """名额分配（第二批）最低分高于统招（第三批）最低分的倒挂分析。"""
    if db.get(Run, run_id) is None:
        raise ValueError("RUN_NOT_FOUND:运行不存在")
    from app.data_io.query_bridge import build_inversion

    return build_inversion(db, run_id)
