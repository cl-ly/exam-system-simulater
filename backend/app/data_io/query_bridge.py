"""导出与倒挂分析的只读查询辅助。

所有基础数据（学校/考生/计划）均来自运行快照，不读当前基础表，
确保历史导出的可复现性，不受后续生成/导入污染。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Admission, Run, RunPlanState, TransferLog
from app.services.snapshot_service import load_snapshot


def build_plan_completion(
    db: Session, run_id: int, plans: dict[int, dict[str, Any]], schools: dict[int, dict[str, Any]]
) -> list[list[Any]]:
    states = db.scalars(
        select(RunPlanState).where(RunPlanState.run_id == run_id).order_by(RunPlanState.id)
    ).all()
    out: list[list[Any]] = []
    for st in states:
        school = schools.get(st.school_id) or {}
        plan = plans.get(st.plan_id) or {}
        out.append([
            st.plan_id, school.get("name", ""), st.batch,
            plan.get("category", ""), st.initial_quota,
            st.transferred_in, st.transferred_out, st.admitted_count, st.remaining_quota,
        ])
    return out


def build_transfer_rows(db: Session, run_id: int, schools: dict[int, dict[str, Any]]) -> list[list[Any]]:
    logs = db.scalars(
        select(TransferLog).where(TransferLog.run_id == run_id).order_by(TransferLog.id)
    ).all()
    out: list[list[Any]] = []
    for t in logs:
        school = schools.get(t.school_id) or {}
        junior = schools.get(t.from_junior_id) if t.from_junior_id else None
        out.append([
            school.get("name", ""), t.from_batch, t.to_batch, t.amount,
            (junior or {}).get("name", ""), t.note or "",
        ])
    return out


def build_summary_rows(db: Session, run_id: int) -> list[list[Any]]:
    """统计汇总复用 /api/stats 的同一套口径，避免导出统计缺项。"""
    from app.services.query_service import get_run_stats

    stats = get_run_stats(db, run_id)
    run = db.get(Run, run_id)
    assert run is not None

    rows: list[list[Any]] = [
        ["运行ID", run_id],
        ["年度", run.year],
        ["模式", run.mode],
        ["数据版本", run.data_version],
        ["结果哈希", run.result_hash or ""],
    ]
    o = stats.overview
    rows.extend([
        ["【考生】", ""],
        ["考生总数", o.total_candidates],
        ["录取人数", o.admitted_candidates],
        ["未录取人数", o.unadmitted_candidates],
        ["录取率", o.admission_rate],
        ["【名额】", ""],
        ["初始名额总数", o.total_initial_quota],
        ["转入名额总数", o.total_transferred_in],
        ["转出名额总数", o.total_transferred_out],
        ["有效名额总数", o.total_effective_quota],
        ["录取名额数", o.total_admitted_quota],
        ["剩余名额数", o.total_remaining_quota],
        ["计划完成率", o.completion_rate],
        ["【分批次】", "批次/初始/转入/转出/有效/录取/剩余/完成率/最低分/末位考生"],
    ])
    for b in stats.by_batch:
        last = ""
        if b.last_admitted:
            last = (
                f"{b.last_admitted.exam_no}/志愿{b.last_admitted.vol_order}"
                f"/同分{b.last_admitted.tie_rank}"
            )
        rows.append([
            f"第{b.batch}批", b.initial_quota, b.transferred_in, b.transferred_out,
            b.effective_quota, b.admitted_count, b.remaining_quota,
            b.completion_rate, b.min_score, last,
        ])
    rows.append(["【分数分布】", "分数段/考生数/录取数"])
    for bucket in stats.score_distribution:
        rows.append([bucket.label, bucket.total_candidates, bucket.admitted_candidates])
    rows.append(["【高中汇总】", "学校代码/学校/初始/有效/录取/完成率/最低分"])
    for s in stats.by_school:
        rows.append([
            s.school_code, s.school_name, s.initial_quota, s.effective_quota,
            s.admitted_count, s.completion_rate, s.min_score,
        ])
    rows.append(["校验状态", "通过" if run.invariants and all(run.invariants.values()) else "未校验"])
    return rows


def build_inversion(db: Session, run_id: int) -> dict[str, Any]:
    """按运行快照比较第二批名额分配与第三批统招最低录取分。"""
    run = db.get(Run, run_id)
    if run is None:
        return {"run_id": run_id, "total_pairs": 0, "inverted_count": 0, "items": []}
    dataset, _, _ = load_snapshot(run.snapshot_path)
    plans = {p["id"]: p for p in dataset.plans}
    schools = {s["id"]: s for s in dataset.schools}

    admissions = db.scalars(select(Admission).where(Admission.run_id == run_id)).all()

    min_by_school_batch: dict[tuple[int, int], int] = {}
    school_batches: dict[int, set[int]] = {}
    for a in admissions:
        plan = plans.get(a.plan_id)
        if plan is None or plan.get("batch") not in (2, 3):
            continue
        key = (a.school_id, plan["batch"])
        prev = min_by_school_batch.get(key)
        min_by_school_batch[key] = a.candidate_score if prev is None else min(prev, a.candidate_score)
        school_batches.setdefault(a.school_id, set()).add(plan["batch"])

    paired_schools = sorted(sid for sid, bs in school_batches.items() if {2, 3} <= bs)
    items: list[dict[str, Any]] = []
    for school_id in paired_schools:
        quota_min = min_by_school_batch[(school_id, 2)]
        unified_min = min_by_school_batch[(school_id, 3)]
        if quota_min > unified_min:
            school = schools.get(school_id) or {}
            items.append({
                "school_id": school_id,
                "school_code": school.get("code", ""),
                "school_name": school.get("name", ""),
                "batch": 2,
                "quota_min_score": quota_min,
                "unified_min_score": unified_min,
                "gap": quota_min - unified_min,
            })
    return {
        "run_id": run_id,
        "total_pairs": len(paired_schools),
        "inverted_count": len(items),
        "items": items,
    }
