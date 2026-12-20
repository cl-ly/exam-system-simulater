"""导出与倒挂分析的只读查询辅助。"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Admission, Plan, Run, RunPlanState, School, TransferLog


def build_plan_completion(
    db: Session, run_id: int, plans: dict[int, Plan], schools: dict[int, School]
) -> list[list[Any]]:
    states = db.scalars(select(RunPlanState).where(RunPlanState.run_id == run_id).order_by(RunPlanState.id)).all()
    out: list[list[Any]] = []
    for st in states:
        school = schools.get(st.school_id)
        plan = plans.get(st.plan_id)
        out.append([
            st.plan_id, school.name if school else "", st.batch,
            plan.category if plan else "", st.initial_quota,
            st.transferred_in, st.transferred_out, st.admitted_count, st.remaining_quota,
        ])
    return out


def build_transfer_rows(db: Session, run_id: int, schools: dict[int, School]) -> list[list[Any]]:
    logs = db.scalars(select(TransferLog).where(TransferLog.run_id == run_id).order_by(TransferLog.id)).all()
    out: list[list[Any]] = []
    for t in logs:
        school = schools.get(t.school_id)
        junior = schools.get(t.from_junior_id) if t.from_junior_id else None
        out.append([
            school.name if school else "", t.from_batch, t.to_batch, t.amount,
            junior.name if junior else "", t.note or "",
        ])
    return out


def build_summary_rows(db: Session, run_id: int) -> list[list[Any]]:
    run = db.get(Run, run_id)
    if run is None:
        return []
    admitted = db.scalar(select(func.count()).select_from(Admission).where(Admission.run_id == run_id)) or 0
    return [
        ["运行ID", run_id],
        ["年度", run.year],
        ["模式", run.mode],
        ["数据版本", run.data_version],
        ["结果哈希", run.result_hash or ""],
        ["录取人数", admitted],
        ["校验状态", "通过" if run.invariants and all(run.invariants.values()) else "未校验"],
    ]


def build_inversion(db: Session, run_id: int) -> dict[str, Any]:
    """按高中比较第二批名额分配与第三批统招最低录取分。"""
    plans = {p.id: p for p in db.scalars(select(Plan)).all()}
    schools = {s.id: s for s in db.scalars(select(School)).all()}
    admissions = db.scalars(select(Admission).where(Admission.run_id == run_id)).all()

    min_by_plan: dict[tuple[int, int], int] = {}
    for a in admissions:
        plan = plans.get(a.plan_id)
        if plan is None:
            continue
        key = (a.school_id, plan.batch)
        min_by_plan[key] = min(min_by_plan.get(key, a.candidate_score), a.candidate_score)

    pairs = set()
    for (school_id, batch) in min_by_plan:
        if batch in (2, 3):
            pairs.add(school_id)

    items: list[dict[str, Any]] = []
    for school_id in sorted(pairs):
        quota_min = min_by_plan.get((school_id, 2))
        unified_min = min_by_plan.get((school_id, 3))
        if quota_min is None or unified_min is None:
            continue
        school = schools.get(school_id)
        if quota_min > unified_min:
            items.append({
                "school_id": school_id,
                "school_code": school.code if school else "",
                "school_name": school.name if school else "",
                "batch": 2,
                "quota_min_score": quota_min,
                "unified_min_score": unified_min,
                "gap": quota_min - unified_min,
            })
    return {
        "run_id": run_id,
        "total_pairs": len(pairs),
        "inverted_count": len(items),
        "items": items,
    }
