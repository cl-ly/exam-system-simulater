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
from app.services.snapshot_service import load_snapshot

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


def _rebase_generated(
    db: Session, data: GeneratedData
) -> tuple[
    list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]],
    list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]],
]:
    """把生成器里的固定 id 重映射到数据库实际 id，避免跨年度主键/引用冲突。

    学校是全局表且 code 唯一：同 code 直接复用，不重复插入；
    其余表按当前最大 id 递增分配，并同步改写全部外键引用。
    """
    max_id = {
        model.__tablename__: db.scalar(select(func.coalesce(func.max(model.id), 0))) or 0
        for model in (School, Candidate, Plan, QuotaAllocation, Qualification, Volunteer)
    }
    school_by_code = {s.code: s.id for s in db.scalars(select(School)).all()}

    school_map: dict[int, int] = {}
    schools: list[dict[str, Any]] = []
    for s in data.schools:
        code = s["code"]
        if code in school_by_code:
            sid = school_by_code[code]
        else:
            max_id["school"] += 1
            sid = max_id["school"]
            school_by_code[code] = sid
            schools.append({**s, "id": sid})
        school_map[s["id"]] = sid

    candidate_map: dict[int, int] = {}
    candidates: list[dict[str, Any]] = []
    for c in data.candidates:
        max_id["candidate"] += 1
        cid = max_id["candidate"]
        candidate_map[c["id"]] = cid
        candidates.append({**c, "id": cid, "junior_id": school_map[c["junior_id"]]})

    plan_map: dict[int, int] = {}
    plans: list[dict[str, Any]] = []
    for p in data.plans:
        max_id["plan"] += 1
        pid = max_id["plan"]
        plan_map[p["id"]] = pid
        plans.append({**p, "id": pid, "school_id": school_map[p["school_id"]]})

    allocations: list[dict[str, Any]] = []
    for a in data.quota_allocations:
        max_id["quota_allocation"] += 1
        allocations.append({
            **a,
            "id": max_id["quota_allocation"],
            "plan_id": plan_map[a["plan_id"]],
            "school_id": school_map[a["school_id"]],
            "junior_id": school_map[a["junior_id"]],
        })

    qualifications: list[dict[str, Any]] = []
    for q in data.qualifications:
        max_id["qualification"] += 1
        qualifications.append({
            **q,
            "id": max_id["qualification"],
            "candidate_id": candidate_map[q["candidate_id"]],
            "school_id": school_map[q["school_id"]],
        })

    volunteers: list[dict[str, Any]] = []
    for v in data.volunteers:
        max_id["volunteer"] += 1
        volunteers.append({
            **v,
            "id": max_id["volunteer"],
            "candidate_id": candidate_map[v["candidate_id"]],
            "target_school_id": school_map[v["target_school_id"]],
        })

    return schools, candidates, plans, allocations, qualifications, volunteers


def persist_generated(db: Session, data: GeneratedData) -> None:
    """只替换 data.year 年度的基础数据，保留其他年度及历史运行。"""
    year = data.year
    run_count = db.scalar(select(func.count()).select_from(Run).where(Run.year == year)) or 0
    if run_count > 0:
        raise ConflictError(
            f"{year} 年度已有模拟运行记录引用当前基础数据，无法覆盖；"
            "请先清理该年度运行记录或改用 persist=false"
        )
    try:
        # 按外键依赖顺序删除：名额分配 -> 资格/志愿 -> 计划 -> 考生。
        # 学校是全局表且被其他年度引用，永不删除，只复用/新增。
        plan_ids = db.scalars(select(Plan.id).where(Plan.year == year)).all()
        if plan_ids:
            db.query(QuotaAllocation).filter(QuotaAllocation.plan_id.in_(plan_ids)).delete(
                synchronize_session=False
            )
        for model in (Volunteer, Qualification):
            db.query(model).filter(model.year == year).delete(synchronize_session=False)
        db.query(Plan).filter(Plan.year == year).delete(synchronize_session=False)
        db.query(Candidate).filter(Candidate.year == year).delete(synchronize_session=False)
        db.flush()

        schools, candidates, plans, allocations, qualifications, volunteers = _rebase_generated(db, data)
        _bulk_insert(db, School, schools)
        db.flush()
        _bulk_insert(db, Candidate, candidates)
        _bulk_insert(db, Plan, plans)
        db.flush()
        _bulk_insert(db, QuotaAllocation, allocations)
        _bulk_insert(db, Qualification, qualifications)
        _bulk_insert(db, Volunteer, volunteers)
        db.flush()
        _reset_pg_sequences(db)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("存在关联记录，无法覆盖当前基础数据") from exc


def collect_export(db: Session, run_id: int) -> dict[str, list[list[Any]]]:
    """按运行快照导出，避免后续生成/导入修改基础数据污染历史结果。"""
    run = db.get(Run, run_id)
    if run is None:
        raise NotFoundError("运行记录不存在")

    dataset, _, _ = load_snapshot(run.snapshot_path)
    schools = {s["id"]: s for s in dataset.schools}
    candidates = {c["id"]: c for c in dataset.candidates}
    plans = {p["id"]: p for p in dataset.plans}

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
        cand = candidates.get(a.candidate_id) or {}
        school = schools.get(a.school_id) or {}
        admission_rows.append([
            cand.get("exam_no", ""),
            cand.get("name", ""),
            a.candidate_score,
            a.batch,
            school.get("name", ""),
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

    return build_inversion(db, run_id)
