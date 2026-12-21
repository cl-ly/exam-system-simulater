"""导出数据的只读查询辅助。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Admission, Plan, Run, RunPlanState, School, TransferLog


def build_plan_completion(
    db: Session, run_id: int, plans: dict[int, Plan], schools: dict[int, School]
) -> list[list[Any]]:
    states = db.scalars(
        select(RunPlanState).where(RunPlanState.run_id == run_id).order_by(RunPlanState.id)
    ).all()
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
    logs = db.scalars(
        select(TransferLog).where(TransferLog.run_id == run_id).order_by(TransferLog.id)
    ).all()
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
    admitted = db.scalar(
        select(func.count()).select_from(Admission).where(Admission.run_id == run_id)
    ) or 0
    return [
        ["运行ID", run_id],
        ["年度", run.year],
        ["模式", run.mode],
        ["数据版本", run.data_version],
        ["结果哈希", run.result_hash or ""],
        ["录取人数", admitted],
        ["校验状态", "通过" if run.invariants and all(run.invariants.values()) else "未校验"],
    ]
