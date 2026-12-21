from collections import defaultdict
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.models import Admission, AdmissionLog, CandidateResult, Run, RunPlanState, TransferLog
from app.schemas.common import NO_ADMISSION_LABEL, PaginatedResponse
from app.schemas.query import (
    BatchStatOut,
    CandidateRunDetailOut,
    CandidateRunSummaryOut,
    CandidateTraceItemOut,
    CandidateVolunteerItemOut,
    HighSchoolRunDetailOut,
    HighSchoolRunSummaryOut,
    InversionItemOut,
    JuniorSchoolQuotaStatOut,
    JuniorSchoolRunDetailOut,
    JuniorSchoolRunSummaryOut,
    LastAdmittedOrNone,
    LastAdmittedOut,
    PlanItemStatOut,
    PlanJuniorAllocationStatOut,
    PlanRunDetailOut,
    PlanRunStatOut,
    RunOverviewStatsOut,
    RunStatsOut,
    ScoreBucketOut,
)
from app.schemas.run import AdmissionOut, TransferLogOut
from app.services.engine_port import SnapshotDataset
from app.services.exceptions import NotFoundError
from app.services.run_service import get_run_or_404
from app.services.snapshot_service import (
    load_candidate_volunteers,
    load_snapshot,
    load_snapshot_meta,
)


def _rate(num: int, denom: int) -> float:
    return round(num / denom, 4) if denom > 0 else 0.0


def _has_candidate_index(db: Session, run_id: int) -> bool:
    return (
        db.scalar(
            select(CandidateResult.candidate_id).where(CandidateResult.run_id == run_id).limit(1)
        )
        is not None
    )


def _fetch_last_admitted_map(
    db: Session, run_id: int, admission_ids: list[int]
) -> dict[int, LastAdmittedOut]:
    unique_ids = sorted({int(i) for i in admission_ids if i is not None})
    if not unique_ids:
        return {}
    rows = db.execute(
        select(
            Admission.id,
            Admission.candidate_id,
            Admission.candidate_score,
            Admission.vol_order,
            Admission.candidate_tie_rank,
            Admission.admit_order,
            Admission.plan_admit_order,
            CandidateResult.exam_no,
            CandidateResult.name,
        )
        .outerjoin(
            CandidateResult,
            (CandidateResult.run_id == Admission.run_id)
            & (CandidateResult.candidate_id == Admission.candidate_id),
        )
        .where(Admission.id.in_(unique_ids))
    ).all()
    out: dict[int, LastAdmittedOut] = {}
    for row in rows:
        out[int(row.id)] = LastAdmittedOut(
            candidate_id=int(row.candidate_id),
            exam_no=row.exam_no or str(row.candidate_id),
            name=row.name or "",
            total_score=int(row.candidate_score),
            vol_order=int(row.vol_order),
            tie_rank=int(row.candidate_tie_rank),
            admit_order=int(row.admit_order),
            plan_admit_order=int(row.plan_admit_order),
        )
    return out


def _match_school_ids(schools: list[dict[str, Any]], keyword: str, school_type: str | None = None) -> list[int]:
    kw = keyword.strip().lower()
    return [
        s["id"]
        for s in schools
        if (school_type is None or s.get("school_type") == school_type)
        and (kw in (s.get("name") or "").lower() or kw in (s.get("code") or "").lower())
    ]


def compute_admission_metrics(
    admissions: list[dict[str, Any]],
    cand_map: dict[int, dict[str, Any]],
) -> tuple[int | None, int | None, LastAdmittedOrNone]:
    if not admissions:
        return NO_ADMISSION_LABEL, NO_ADMISSION_LABEL, NO_ADMISSION_LABEL

    min_score = min(a["candidate_score"] for a in admissions)
    min_score_tie_rank = max(
        a["candidate_tie_rank"] for a in admissions if a["candidate_score"] == min_score
    )

    # Second-batch plan_admit_order restarts for each junior allocation.
    # Only the global ledger sequence is comparable across allocations.
    last_adm = max(admissions, key=lambda a: a["admit_order"])

    cand = cand_map.get(last_adm["candidate_id"], {})
    last_out = LastAdmittedOut(
        candidate_id=last_adm["candidate_id"],
        exam_no=cand.get("exam_no", str(last_adm["candidate_id"])),
        name=cand.get("name", ""),
        total_score=last_adm["candidate_score"],
        vol_order=last_adm["vol_order"],
        tie_rank=last_adm["candidate_tie_rank"],
        admit_order=last_adm["admit_order"],
        plan_admit_order=last_adm["plan_admit_order"],
    )
    return min_score, min_score_tie_rank, last_out


def _admission_row_to_dict(a: Admission) -> dict[str, Any]:
    return {
        "id": a.id,
        "run_id": a.run_id,
        "candidate_id": a.candidate_id,
        "school_id": a.school_id,
        "plan_id": a.plan_id,
        "quota_allocation_id": a.quota_allocation_id,
        "junior_id": a.junior_id,
        "batch": a.batch,
        "vol_order": a.vol_order,
        "band_index": a.band_index,
        "admit_order": a.admit_order,
        "plan_admit_order": a.plan_admit_order,
        "candidate_score": a.candidate_score,
        "candidate_tie_rank": a.candidate_tie_rank,
        "assess_rank": a.assess_rank,
    }


def _to_admission_out(
    a: Admission,
    cand_map: dict[int, dict[str, Any]],
    school_map: dict[int, dict[str, Any]],
) -> AdmissionOut:
    out = AdmissionOut.model_validate(a)
    cand = cand_map.get(a.candidate_id)
    if cand:
        out.candidate_exam_no = cand["exam_no"]
        out.candidate_name = cand["name"]
    hs = school_map.get(a.school_id)
    js = school_map.get(a.junior_id)
    out.school_name = hs["name"] if hs else None
    out.junior_name = js["name"] if js else None
    return out


def _to_transfer_out(t: TransferLog, school_map: dict[int, dict[str, Any]]) -> TransferLogOut:
    out = TransferLogOut.model_validate(t)
    hs = school_map.get(t.school_id)
    out.school_name = hs["name"] if hs else None
    if t.from_junior_id is not None:
        js = school_map.get(t.from_junior_id)
        out.from_junior_name = js["name"] if js else None
    return out


def _load_run_context(
    db: Session, run_id: int
) -> tuple[Run, SnapshotDataset, dict[int, dict[str, Any]], dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    run = get_run_or_404(db, run_id)
    dataset, _, _ = load_snapshot(run.snapshot_path)
    school_map = {s["id"]: s for s in dataset.schools}
    cand_map = {c["id"]: c for c in dataset.candidates}
    plan_map = {p["id"]: p for p in dataset.plans}
    return run, dataset, school_map, cand_map, plan_map


def _build_plan_stats_from_data(
    dataset: SnapshotDataset,
    plan_states: list[dict[str, Any]],
    admissions: list[dict[str, Any]],
    *,
    batch_filter: int | None = None,
    school_id_filter: int | None = None,
    category_filter: str | None = None,
) -> list[PlanRunStatOut]:
    school_map = {s["id"]: s for s in dataset.schools}
    cand_map = {c["id"]: c for c in dataset.candidates}

    states_by_plan: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ps in plan_states:
        states_by_plan[ps["plan_id"]].append(ps)

    adms_by_plan: dict[int, list[dict[str, Any]]] = defaultdict(list)
    adms_by_plan_junior: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for a in admissions:
        adms_by_plan[a["plan_id"]].append(a)
        if a["batch"] == 2:
            adms_by_plan_junior[(a["plan_id"], a["junior_id"])].append(a)

    plan_school_batches = {(p["school_id"], p["batch"]) for p in dataset.plans}
    results: list[PlanRunStatOut] = []
    for plan in sorted(dataset.plans, key=lambda p: (p["batch"], p["school_id"], p["id"])):
        if batch_filter is not None and plan["batch"] != batch_filter:
            continue
        if school_id_filter is not None and plan["school_id"] != school_id_filter:
            continue
        if category_filter is not None and plan["category"] != category_filter:
            continue

        pid = plan["id"]
        school = school_map.get(plan["school_id"], {})
        p_states = states_by_plan.get(pid, [])
        p_adms = adms_by_plan.get(pid, [])

        if p_states:
            initial_q = sum(s["initial_quota"] for s in p_states)
            in_q = sum(s["transferred_in"] for s in p_states)
            out_q = sum(s["transferred_out"] for s in p_states)
            admitted_cnt = sum(s["admitted_count"] for s in p_states)
            remain_q = sum(s["remaining_quota"] for s in p_states)
        else:
            initial_q = plan["initial_quota"]
            in_q = 0
            out_q = 0
            admitted_cnt = len(p_adms)
            remain_q = max(initial_q - admitted_cnt, 0)

        if plan["batch"] == 2 and not p_states and (plan["school_id"], 3) in plan_school_batches:
            initial_q = remain_q = 0
        effective_q = initial_q + in_q
        min_score, min_tie, last_adm = compute_admission_metrics(p_adms, cand_map)

        junior_allocs: list[PlanJuniorAllocationStatOut] = []
        if plan["batch"] == 2:
            for st in sorted(
                [s for s in p_states if s.get("junior_id") is not None],
                key=lambda s: s["junior_id"],
            ):
                jid = st["junior_id"]
                js = school_map.get(jid, {})
                j_adms = adms_by_plan_junior.get((pid, jid), [])
                j_min, j_min_tie, j_last = compute_admission_metrics(j_adms, cand_map)
                junior_allocs.append(
                    PlanJuniorAllocationStatOut(
                        quota_allocation_id=st.get("quota_allocation_id"),
                        junior_id=jid,
                        junior_code=js.get("code", str(jid)),
                        junior_name=js.get("name", ""),
                        initial_quota=st["initial_quota"],
                        transferred_out=st["transferred_out"],
                        admitted_count=st["admitted_count"],
                        remaining_quota=st["remaining_quota"],
                        completion_rate=_rate(st["admitted_count"], st["initial_quota"]),
                        min_score=j_min,
                        min_score_tie_rank=j_min_tie,
                        last_admitted=j_last,
                    )
                )

        if isinstance(last_adm, LastAdmittedOut):
            last_score: int | None = last_adm.total_score
            last_vol: int | None = last_adm.vol_order
            last_tie: int | None = last_adm.tie_rank
            last_exam: str | None = last_adm.exam_no
        else:
            last_score = NO_ADMISSION_LABEL
            last_vol = NO_ADMISSION_LABEL
            last_tie = NO_ADMISSION_LABEL
            last_exam = NO_ADMISSION_LABEL

        results.append(
            PlanRunStatOut(
                original_quota=plan["initial_quota"],
                init_adjust_in=max(0, initial_q - plan["initial_quota"]),
                init_adjust_out=max(0, plan["initial_quota"] - initial_q),
                plan_id=pid,
                school_id=plan["school_id"],
                school_code=school.get("code", str(plan["school_id"])),
                school_name=school.get("name", ""),
                batch=plan["batch"],
                category=plan["category"],
                control_line=plan.get("control_line"),
                initial_quota=initial_q,
                transferred_in=in_q,
                transferred_out=out_q,
                effective_quota=effective_q,
                admitted_count=admitted_cnt,
                remaining_quota=remain_q,
                completion_rate=_rate(admitted_cnt, effective_q),
                min_score=min_score,
                min_score_tie_rank=min_tie,
                last_admitted=last_adm,
                last_admitted_score=last_score,
                last_admitted_vol_order=last_vol,
                last_admitted_tie_rank=last_tie,
                last_admitted_exam_no=last_exam,
                junior_allocations=junior_allocs,
            )
        )

    return results


# ---------- Dimension 1: Candidate ----------


def query_run_candidates(
    db: Session,
    run_id: int,
    *,
    junior_id: int | None = None,
    admitted: bool | None = None,
    batch: int | None = None,
    school_id: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[CandidateRunSummaryOut]:
    get_run_or_404(db, run_id)
    row = CandidateResult
    stmt = select(row).where(row.run_id == run_id)
    if db.scalar(select(row.candidate_id).where(row.run_id == run_id).limit(1)) is not None:
        for column, value in [(row.junior_id, junior_id), (row.admitted, admitted),
                              (row.batch, batch), (row.school_id, school_id)]:
            if value is not None:
                stmt = stmt.where(column == value)
        if keyword and keyword.strip():
            key = keyword.strip().lower()
            stmt = stmt.where(or_(func.lower(row.name).contains(key, autoescape=True),
                                  func.lower(row.exam_no).contains(key, autoescape=True)))
        total = db.scalar(select(func.count()).select_from(stmt.subquery()))
        stmt = stmt.order_by(row.score.desc(), row.tie_rank, row.candidate_id)
        rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size))
        return PaginatedResponse[CandidateRunSummaryOut](items=[r.summary for r in rows],
                                                        total=total, page=page, page_size=page_size)

    # Historical runs created before migration 0003 have no immutable result index.
    _, dataset, school_map, _, _ = _load_run_context(db, run_id)
    adm_rows = db.scalars(select(Admission).where(Admission.run_id == run_id)).all()
    adm_by_cand = {a.candidate_id: a for a in adm_rows}

    log_rows = db.scalars(
        select(AdmissionLog).where(AdmissionLog.run_id == run_id).order_by(AdmissionLog.seq)
    ).all()
    last_log_by_cand: dict[int, AdmissionLog] = {}
    for lg in log_rows:
        last_log_by_cand[lg.candidate_id] = lg

    kw = keyword.strip().lower() if keyword else None
    filtered: list[CandidateRunSummaryOut] = []

    for c in sorted(dataset.candidates, key=lambda x: (-x["total_score"], x["tie_rank"], x["id"])):
        cid = c["id"]
        if junior_id is not None and c["junior_id"] != junior_id:
            continue
        if kw and kw not in c["exam_no"].lower() and kw not in c["name"].lower():
            continue

        adm = adm_by_cand.get(cid)
        is_adm = adm is not None
        if admitted is not None and is_adm != admitted:
            continue
        if batch is not None and (adm is None or adm.batch != batch):
            continue
        if school_id is not None and (adm is None or adm.school_id != school_id):
            continue

        js = school_map.get(c["junior_id"], {})
        hs = school_map.get(adm.school_id, {}) if adm else {}
        last_lg = last_log_by_cand.get(cid)
        filtered.append(
            CandidateRunSummaryOut(
                plan_scope=("QUOTA_ALLOC" if adm.quota_allocation_id else "PLAN") if adm else None,
                ref_plan_id=(adm.quota_allocation_id or adm.plan_id) if adm else None,
                candidate_id=cid,
                exam_no=c["exam_no"],
                name=c["name"],
                junior_id=c["junior_id"],
                junior_name=js.get("name", ""),
                total_score=c["total_score"],
                tie_rank=c["tie_rank"],
                admitted=is_adm,
                admitted_batch=adm.batch if adm else None,
                admitted_school_id=adm.school_id if adm else None,
                admitted_school_name=hs.get("name") if adm else None,
                admitted_plan_id=adm.plan_id if adm else None,
                admitted_vol_order=adm.vol_order if adm else None,
                last_reason_code=last_lg.reason_code if last_lg else None,
                last_reason_detail=last_lg.reason_detail if last_lg else None,
            )
        )

    total = len(filtered)
    start = (page - 1) * page_size
    return PaginatedResponse[CandidateRunSummaryOut](
        items=filtered[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
    )


def query_run_candidate_detail(db: Session, run_id: int, candidate_id: int) -> CandidateRunDetailOut:
    run = get_run_or_404(db, run_id)
    if _has_candidate_index(db, run_id):
        cr = db.get(CandidateResult, (run_id, candidate_id))
        if cr is None:
            raise NotFoundError(f"运行 {run_id} 快照中不存在考生 {candidate_id}")
        school_map = load_snapshot_meta(run.snapshot_path)["school_map"]
        adm = db.scalar(
            select(Admission).where(Admission.run_id == run_id, Admission.candidate_id == candidate_id)
        )
        logs = db.scalars(
            select(AdmissionLog)
            .where(AdmissionLog.run_id == run_id, AdmissionLog.candidate_id == candidate_id)
            .order_by(AdmissionLog.seq)
        ).all()
        vol_tuples = load_candidate_volunteers(run.snapshot_path, candidate_id)
        volunteers = [
            CandidateVolunteerItemOut(
                batch=batch,
                vol_order=vol_order,
                target_school_id=target_school_id,
                target_school_code=school_map.get(target_school_id, {}).get("code"),
                target_school_name=school_map.get(target_school_id, {}).get("name"),
            )
            for batch, vol_order, target_school_id in vol_tuples
        ]
        traces = [
            CandidateTraceItemOut(
                seq=lg.seq,
                batch=lg.batch,
                band_index=lg.band_index,
                vol_order=lg.vol_order,
                target_school_id=lg.target_school_id,
                target_school_name=(
                    school_map.get(lg.target_school_id, {}).get("name")
                    if lg.target_school_id is not None
                    else None
                ),
                plan_id=lg.plan_id,
                action=lg.action,
                reason_code=lg.reason_code,
                reason_detail=lg.reason_detail,
                remaining_before=lg.remaining_before,
                remaining_after=lg.remaining_after,
            )
            for lg in logs
        ]
        js = school_map.get(cr.junior_id, {})
        hs = school_map.get(adm.school_id, {}) if adm else {}
        last_lg = logs[-1] if logs else None
        return CandidateRunDetailOut(
            plan_scope=("QUOTA_ALLOC" if adm.quota_allocation_id else "PLAN") if adm else None,
            ref_plan_id=(adm.quota_allocation_id or adm.plan_id) if adm else None,
            candidate_id=cr.candidate_id,
            exam_no=cr.exam_no,
            name=cr.name,
            junior_id=cr.junior_id,
            junior_name=js.get("name", ""),
            total_score=cr.score,
            tie_rank=cr.tie_rank,
            admitted=adm is not None,
            admitted_batch=adm.batch if adm else None,
            admitted_school_id=adm.school_id if adm else None,
            admitted_school_name=hs.get("name") if adm else None,
            admitted_plan_id=adm.plan_id if adm else None,
            admitted_vol_order=adm.vol_order if adm else None,
            last_reason_code=last_lg.reason_code if last_lg else None,
            last_reason_detail=last_lg.reason_detail if last_lg else None,
            volunteers=volunteers,
            traces=traces,
        )

    _, dataset, school_map, cand_map, _ = _load_run_context(db, run_id)
    cand = cand_map.get(candidate_id)
    if cand is None:
        raise NotFoundError(f"运行 {run_id} 快照中不存在考生 {candidate_id}")

    adm = db.scalar(
        select(Admission).where(Admission.run_id == run_id, Admission.candidate_id == candidate_id)
    )
    logs = db.scalars(
        select(AdmissionLog)
        .where(AdmissionLog.run_id == run_id, AdmissionLog.candidate_id == candidate_id)
        .order_by(AdmissionLog.seq)
    ).all()

    volunteers = [
        CandidateVolunteerItemOut(
            batch=v["batch"],
            vol_order=v["vol_order"],
            target_school_id=v["target_school_id"],
            target_school_code=school_map.get(v["target_school_id"], {}).get("code"),
            target_school_name=school_map.get(v["target_school_id"], {}).get("name"),
        )
        for v in sorted(
            [v for v in dataset.volunteers if v["candidate_id"] == candidate_id],
            key=lambda x: (x["batch"], x["vol_order"]),
        )
    ]

    traces = [
        CandidateTraceItemOut(
            seq=lg.seq,
            batch=lg.batch,
            band_index=lg.band_index,
            vol_order=lg.vol_order,
            target_school_id=lg.target_school_id,
            target_school_name=(
                school_map.get(lg.target_school_id, {}).get("name")
                if lg.target_school_id is not None
                else None
            ),
            plan_id=lg.plan_id,
            action=lg.action,
            reason_code=lg.reason_code,
            reason_detail=lg.reason_detail,
            remaining_before=lg.remaining_before,
            remaining_after=lg.remaining_after,
        )
        for lg in logs
    ]

    js = school_map.get(cand["junior_id"], {})
    hs = school_map.get(adm.school_id, {}) if adm else {}
    last_lg = logs[-1] if logs else None

    return CandidateRunDetailOut(
        plan_scope=("QUOTA_ALLOC" if adm.quota_allocation_id else "PLAN") if adm else None,
        ref_plan_id=(adm.quota_allocation_id or adm.plan_id) if adm else None,
        candidate_id=cand["id"],
        exam_no=cand["exam_no"],
        name=cand["name"],
        junior_id=cand["junior_id"],
        junior_name=js.get("name", ""),
        total_score=cand["total_score"],
        tie_rank=cand["tie_rank"],
        admitted=adm is not None,
        admitted_batch=adm.batch if adm else None,
        admitted_school_id=adm.school_id if adm else None,
        admitted_school_name=hs.get("name") if adm else None,
        admitted_plan_id=adm.plan_id if adm else None,
        admitted_vol_order=adm.vol_order if adm else None,
        last_reason_code=last_lg.reason_code if last_lg else None,
        last_reason_detail=last_lg.reason_detail if last_lg else None,
        volunteers=volunteers,
        traces=traces,
    )


# ---------- Dimension 2: Plan ----------


def _load_plan_states_and_admissions(
    db: Session, run_id: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[Admission]]:
    state_rows = db.scalars(select(RunPlanState).where(RunPlanState.run_id == run_id)).all()
    adm_rows = db.scalars(
        select(Admission).where(Admission.run_id == run_id).order_by(Admission.admit_order)
    ).all()
    plan_states = [
        {
            "plan_id": s.plan_id,
            "quota_allocation_id": s.quota_allocation_id,
            "school_id": s.school_id,
            "junior_id": s.junior_id,
            "batch": s.batch,
            "initial_quota": s.initial_quota,
            "transferred_in": s.transferred_in,
            "transferred_out": s.transferred_out,
            "admitted_count": s.admitted_count,
            "remaining_quota": s.remaining_quota,
            "rolled_over": s.rolled_over,
        }
        for s in state_rows
    ]
    admissions = [_admission_row_to_dict(a) for a in adm_rows]
    return plan_states, admissions, adm_rows


def query_run_plans(
    db: Session,
    run_id: int,
    *,
    batch: int | None = None,
    school_id: int | None = None,
    category: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> PaginatedResponse[PlanRunStatOut]:
    _, dataset, _, _, _ = _load_run_context(db, run_id)
    plan_states, admissions, _ = _load_plan_states_and_admissions(db, run_id)
    all_plans = _build_plan_stats_from_data(
        dataset,
        plan_states,
        admissions,
        batch_filter=batch,
        school_id_filter=school_id,
        category_filter=category,
    )
    total = len(all_plans)
    start = (page - 1) * page_size
    return PaginatedResponse[PlanRunStatOut](
        items=all_plans[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
    )


def query_run_plan_items(
    db: Session,
    run_id: int,
    *,
    batch: int | None = None,
    school_id: int | None = None,
    junior_id: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[PlanItemStatOut]:
    run = get_run_or_404(db, run_id)
    has_rps = db.scalar(select(RunPlanState.id).where(RunPlanState.run_id == run_id).limit(1)) is not None
    if not has_rps or not _has_candidate_index(db, run_id):
        _, dataset, _, _, _ = _load_run_context(db, run_id)
        plan_states, admissions, _ = _load_plan_states_and_admissions(db, run_id)
        all_plans = _build_plan_stats_from_data(
            dataset, plan_states, admissions, batch_filter=batch, school_id_filter=school_id
        )
        kw = keyword.strip().lower() if keyword else None
        flat: list[PlanItemStatOut] = []
        for p in all_plans:
            if p.batch == 2 and p.junior_allocations:
                for alloc in p.junior_allocations:
                    if junior_id is not None and alloc.junior_id != junior_id:
                        continue
                    if kw and kw not in p.school_name.lower() and kw not in p.school_code.lower() and kw not in alloc.junior_name.lower() and kw not in alloc.junior_code.lower():
                        continue
                    flat.append(
                        PlanItemStatOut(
                            plan_scope="QUOTA_ALLOC",
                            ref_plan_id=alloc.quota_allocation_id or p.plan_id,
                            plan_id=p.plan_id,
                            batch=2,
                            category="QUOTA_ALLOC",
                            school_id=p.school_id,
                            school_code=p.school_code,
                            school_name=p.school_name,
                            junior_id=alloc.junior_id,
                            junior_name=alloc.junior_name,
                            initial_quota=alloc.initial_quota,
                            transferred_in=0,
                            transferred_out=alloc.transferred_out,
                            effective_quota=alloc.initial_quota,
                            admitted_count=alloc.admitted_count,
                            remaining_quota=alloc.remaining_quota,
                            completion_rate=alloc.completion_rate,
                            min_score=alloc.min_score,
                            min_score_tie_rank=alloc.min_score_tie_rank,
                            last_admitted=alloc.last_admitted,
                        )
                    )
            else:
                if junior_id is not None:
                    continue
                if kw and kw not in p.school_name.lower() and kw not in p.school_code.lower():
                    continue
                flat.append(
                    PlanItemStatOut(
                        plan_scope="PLAN",
                        ref_plan_id=p.plan_id,
                        plan_id=p.plan_id,
                        batch=p.batch,
                        category=p.category,
                        school_id=p.school_id,
                        school_code=p.school_code,
                        school_name=p.school_name,
                        junior_id=None,
                        junior_name="-",
                        initial_quota=p.initial_quota,
                        transferred_in=p.transferred_in,
                        transferred_out=p.transferred_out,
                        effective_quota=p.effective_quota,
                        admitted_count=p.admitted_count,
                        remaining_quota=p.remaining_quota,
                        completion_rate=p.completion_rate,
                        min_score=p.min_score,
                        min_score_tie_rank=p.min_score_tie_rank,
                        last_admitted=p.last_admitted,
                    )
                )
        start = (page - 1) * page_size
        return PaginatedResponse[PlanItemStatOut](
            items=flat[start : start + page_size], total=len(flat), page=page, page_size=page_size
        )

    meta = load_snapshot_meta(run.snapshot_path)
    school_map = meta["school_map"]
    plan_map = meta["plan_map"]

    stmt = select(RunPlanState).where(RunPlanState.run_id == run_id)
    count_stmt = select(func.count(RunPlanState.id)).where(RunPlanState.run_id == run_id)
    if batch is not None:
        stmt = stmt.where(RunPlanState.batch == batch)
        count_stmt = count_stmt.where(RunPlanState.batch == batch)
    if school_id is not None:
        stmt = stmt.where(RunPlanState.school_id == school_id)
        count_stmt = count_stmt.where(RunPlanState.school_id == school_id)
    if junior_id is not None:
        stmt = stmt.where(RunPlanState.junior_id == junior_id)
        count_stmt = count_stmt.where(RunPlanState.junior_id == junior_id)
    if keyword and keyword.strip():
        high_ids = _match_school_ids(meta["schools"], keyword, "HIGH")
        junior_ids = _match_school_ids(meta["schools"], keyword, "JUNIOR")
        conds = []
        if high_ids:
            conds.append(RunPlanState.school_id.in_(high_ids))
        if junior_ids:
            conds.append(RunPlanState.junior_id.in_(junior_ids))
        if not conds:
            return PaginatedResponse[PlanItemStatOut](items=[], total=0, page=page, page_size=page_size)
        cond = or_(*conds)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(
            RunPlanState.batch,
            RunPlanState.school_id,
            RunPlanState.plan_id,
            func.coalesce(RunPlanState.junior_id, 0),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    metrics_by_row_id: dict[int, tuple[int | None, int | None, int | None]] = {}
    last_ids: list[int] = []
    for r in rows:
        if r.admitted_count <= 0:
            metrics_by_row_id[r.id] = (NO_ADMISSION_LABEL, NO_ADMISSION_LABEL, None)
            continue
        cond = [Admission.run_id == run_id, Admission.plan_id == r.plan_id]
        if r.junior_id is not None:
            cond.append(Admission.junior_id == r.junior_id)
        min_score = db.scalar(select(func.min(Admission.candidate_score)).where(*cond))
        if min_score is None:
            metrics_by_row_id[r.id] = (NO_ADMISSION_LABEL, NO_ADMISSION_LABEL, None)
            continue
        min_tie = db.scalar(
            select(func.max(Admission.candidate_tie_rank)).where(
                *cond, Admission.candidate_score == min_score
            )
        )
        last_id = db.scalar(
            select(Admission.id).where(*cond).order_by(Admission.admit_order.desc()).limit(1)
        )
        if last_id is not None:
            last_ids.append(int(last_id))
        metrics_by_row_id[r.id] = (int(min_score), int(min_tie) if min_tie is not None else None, last_id)

    last_map = _fetch_last_admitted_map(db, run_id, last_ids)
    items: list[PlanItemStatOut] = []
    for r in rows:
        hs = school_map.get(r.school_id, {})
        js = school_map.get(r.junior_id, {}) if r.junior_id is not None else {}
        plan = plan_map.get(r.plan_id, {})
        is_alloc = r.batch == 2 and r.junior_id is not None
        effective_q = r.initial_quota if is_alloc else r.initial_quota + r.transferred_in
        min_score, min_tie, last_id = metrics_by_row_id[r.id]
        items.append(
            PlanItemStatOut(
                plan_scope="QUOTA_ALLOC" if is_alloc else "PLAN",
                ref_plan_id=(r.quota_allocation_id if r.quota_allocation_id is not None else r.id)
                if is_alloc
                else r.plan_id,
                plan_id=r.plan_id,
                batch=r.batch,
                category="QUOTA_ALLOC" if is_alloc else plan.get("category", ""),
                school_id=r.school_id,
                school_code=hs.get("code", str(r.school_id)),
                school_name=hs.get("name", ""),
                junior_id=r.junior_id,
                junior_name=js.get("name", f"#{r.junior_id}") if r.junior_id is not None else "-",
                initial_quota=r.initial_quota,
                transferred_in=r.transferred_in,
                transferred_out=r.transferred_out,
                effective_quota=effective_q,
                admitted_count=r.admitted_count,
                remaining_quota=r.remaining_quota,
                completion_rate=_rate(r.admitted_count, effective_q),
                min_score=min_score,
                min_score_tie_rank=min_tie,
                last_admitted=last_map.get(last_id) if last_id is not None else NO_ADMISSION_LABEL,
            )
        )
    return PaginatedResponse[PlanItemStatOut](items=items, total=total, page=page, page_size=page_size)


def query_run_plan_detail(db: Session, run_id: int, plan_id: int) -> PlanRunDetailOut:
    _, dataset, school_map, cand_map, plan_map = _load_run_context(db, run_id)
    if plan_id not in plan_map:
        raise NotFoundError(f"运行 {run_id} 快照中不存在计划 {plan_id}")

    plan_states, admissions, adm_rows = _load_plan_states_and_admissions(db, run_id)
    plan_stats = [
        p
        for p in _build_plan_stats_from_data(dataset, plan_states, admissions)
        if p.plan_id == plan_id
    ]
    stat = plan_stats[0]

    plan_adms = sorted(
        [a for a in adm_rows if a.plan_id == plan_id],
        key=lambda x: x.admit_order,
    )
    transfers = db.scalars(
        select(TransferLog).where(
            TransferLog.run_id == run_id,
            (TransferLog.from_plan_id == plan_id) | (TransferLog.to_plan_id == plan_id),
        )
    ).all()

    return PlanRunDetailOut(
        **stat.model_dump(),
        admissions=[_to_admission_out(a, cand_map, school_map) for a in plan_adms],
        transfers_out=[_to_transfer_out(t, school_map) for t in transfers if t.from_plan_id == plan_id],
        transfers_in=[_to_transfer_out(t, school_map) for t in transfers if t.to_plan_id == plan_id],
    )


# ---------- Dimension 3: High School ----------


def _build_high_school_summaries(
    dataset: SnapshotDataset,
    plan_stats: list[PlanRunStatOut],
    admissions: list[dict[str, Any]],
) -> list[HighSchoolRunSummaryOut]:
    cand_map = {c["id"]: c for c in dataset.candidates}
    plans_by_school: dict[int, list[PlanRunStatOut]] = defaultdict(list)
    for ps in plan_stats:
        plans_by_school[ps.school_id].append(ps)

    adms_by_school: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for a in admissions:
        adms_by_school[a["school_id"]].append(a)

    summaries: list[HighSchoolRunSummaryOut] = []
    for s in sorted(
        [s for s in dataset.schools if s["school_type"] == "HIGH"],
        key=lambda x: (x.get("unified_batch") or 9, x["code"]),
    ):
        sid = s["id"]
        s_plans = sorted(plans_by_school.get(sid, []), key=lambda x: x.batch)
        s_adms = adms_by_school.get(sid, [])
        init_q = sum(p.initial_quota for p in s_plans)
        in_q = sum(p.transferred_in for p in s_plans)
        out_q = sum(p.transferred_out for p in s_plans)
        effective_q = init_q + in_q - out_q
        adm_cnt = sum(p.admitted_count for p in s_plans)
        rem_q = sum(p.remaining_quota for p in s_plans)
        min_score, _, last_adm = compute_admission_metrics(s_adms, cand_map)

        summaries.append(
            HighSchoolRunSummaryOut(
                school_id=sid,
                school_code=s["code"],
                school_name=s["name"],
                high_school_tier=s.get("high_school_tier"),
                unified_batch=s.get("unified_batch"),
                initial_quota=init_q,
                transferred_in=in_q,
                transferred_out=out_q,
                effective_quota=effective_q,
                admitted_count=adm_cnt,
                remaining_quota=rem_q,
                completion_rate=_rate(adm_cnt, effective_q),
                min_score=min_score,
                last_admitted=last_adm,
                plans=s_plans,
            )
        )
    return summaries


def _build_high_schools_sql(
    db: Session,
    run_id: int,
    schools: list[dict[str, Any]],
    all_plans: list[dict[str, Any]],
    school_map: dict[int, dict[str, Any]],
) -> list[HighSchoolRunSummaryOut]:
    if not schools:
        return []
    school_ids = [s["id"] for s in schools]
    plan_school_batches = {(p["school_id"], p["batch"]) for p in all_plans}

    rps_rows = db.execute(
        select(
            RunPlanState.plan_id,
            func.coalesce(func.sum(RunPlanState.initial_quota), 0),
            func.coalesce(func.sum(RunPlanState.transferred_in), 0),
            func.coalesce(func.sum(RunPlanState.transferred_out), 0),
            func.coalesce(func.sum(RunPlanState.admitted_count), 0),
            func.coalesce(func.sum(RunPlanState.remaining_quota), 0),
        )
        .where(RunPlanState.run_id == run_id, RunPlanState.school_id.in_(school_ids))
        .group_by(RunPlanState.plan_id)
    ).all()
    rps_by_plan = {
        int(pid): (int(iq), int(ti), int(to), int(ac), int(rq))
        for pid, iq, ti, to, ac, rq in rps_rows
    }

    adm_sb_rows = db.execute(
        select(
            Admission.school_id,
            Admission.batch,
            func.min(Admission.candidate_score),
            func.max(Admission.admit_order),
        )
        .where(Admission.run_id == run_id, Admission.school_id.in_(school_ids))
        .group_by(Admission.school_id, Admission.batch)
    ).all()
    adm_by_sb: dict[tuple[int, int], tuple[int, int]] = {}
    school_min: dict[int, int] = {}
    school_last_sb: dict[int, tuple[int, int]] = {}
    for sid, batch, min_sc, max_ord in adm_sb_rows:
        sid_i, batch_i, min_i, max_i = int(sid), int(batch), int(min_sc), int(max_ord)
        adm_by_sb[(sid_i, batch_i)] = (min_i, max_i)
        if sid_i not in school_min or min_i < school_min[sid_i]:
            school_min[sid_i] = min_i
        prev = school_last_sb.get(sid_i)
        if prev is None or max_i > prev[0]:
            school_last_sb[sid_i] = (max_i, batch_i)

    sb_last_adm_id: dict[tuple[int, int], int] = {}
    for sid_i, batch_i in adm_by_sb:
        aid = db.scalar(
            select(Admission.id)
            .where(Admission.run_id == run_id, Admission.school_id == sid_i, Admission.batch == batch_i)
            .order_by(Admission.admit_order.desc())
            .limit(1)
        )
        if aid is not None:
            sb_last_adm_id[(sid_i, batch_i)] = int(aid)

    last_map = _fetch_last_admitted_map(db, run_id, list(sb_last_adm_id.values()))
    plans_by_school: dict[int, list[dict[str, Any]]] = defaultdict(list)
    sid_set = set(school_ids)
    for p in all_plans:
        if p["school_id"] in sid_set:
            plans_by_school[p["school_id"]].append(p)

    summaries: list[HighSchoolRunSummaryOut] = []
    for s in schools:
        sid = s["id"]
        s_plans_out: list[PlanRunStatOut] = []
        for plan in sorted(plans_by_school.get(sid, []), key=lambda x: (x["batch"], x["id"])):
            pid = plan["id"]
            b = plan["batch"]
            if pid in rps_by_plan:
                initial_q, in_q, out_q, admitted_cnt, remain_q = rps_by_plan[pid]
            else:
                initial_q = plan["initial_quota"]
                in_q = out_q = admitted_cnt = 0
                remain_q = initial_q
                if b == 2 and (sid, 3) in plan_school_batches:
                    initial_q = remain_q = 0
            effective_q = initial_q + in_q
            sb_metrics = adm_by_sb.get((sid, b))
            min_score = sb_metrics[0] if sb_metrics else NO_ADMISSION_LABEL
            last_id = sb_last_adm_id.get((sid, b))
            last_adm = last_map.get(last_id) if last_id is not None else NO_ADMISSION_LABEL
            if isinstance(last_adm, LastAdmittedOut):
                last_score: int | None = last_adm.total_score
                last_vol: int | None = last_adm.vol_order
                last_tie: int | None = last_adm.tie_rank
                last_exam: str | None = last_adm.exam_no
            else:
                last_score = last_vol = last_tie = last_exam = NO_ADMISSION_LABEL

            s_plans_out.append(
                PlanRunStatOut(
                    original_quota=plan["initial_quota"],
                    init_adjust_in=max(0, initial_q - plan["initial_quota"]),
                    init_adjust_out=max(0, plan["initial_quota"] - initial_q),
                    plan_id=pid,
                    school_id=sid,
                    school_code=s["code"],
                    school_name=s["name"],
                    batch=b,
                    category=plan["category"],
                    control_line=plan.get("control_line"),
                    initial_quota=initial_q,
                    transferred_in=in_q,
                    transferred_out=out_q,
                    effective_quota=effective_q,
                    admitted_count=admitted_cnt,
                    remaining_quota=remain_q,
                    completion_rate=_rate(admitted_cnt, effective_q),
                    min_score=min_score,
                    min_score_tie_rank=NO_ADMISSION_LABEL,
                    last_admitted=last_adm,
                    last_admitted_score=last_score,
                    last_admitted_vol_order=last_vol,
                    last_admitted_tie_rank=last_tie,
                    last_admitted_exam_no=last_exam,
                    junior_allocations=[],
                )
            )

        init_q = sum(p.initial_quota for p in s_plans_out)
        in_q = sum(p.transferred_in for p in s_plans_out)
        out_q = sum(p.transferred_out for p in s_plans_out)
        effective_q = init_q + in_q - out_q
        adm_cnt = sum(p.admitted_count for p in s_plans_out)
        rem_q = sum(p.remaining_quota for p in s_plans_out)
        last_batch = school_last_sb.get(sid, (None, None))[1]
        s_last_id = sb_last_adm_id.get((sid, last_batch)) if last_batch is not None else None
        summaries.append(
            HighSchoolRunSummaryOut(
                school_id=sid,
                school_code=s["code"],
                school_name=s["name"],
                high_school_tier=s.get("high_school_tier"),
                unified_batch=s.get("unified_batch"),
                initial_quota=init_q,
                transferred_in=in_q,
                transferred_out=out_q,
                effective_quota=effective_q,
                admitted_count=adm_cnt,
                remaining_quota=rem_q,
                completion_rate=_rate(adm_cnt, effective_q),
                min_score=school_min.get(sid, NO_ADMISSION_LABEL),
                last_admitted=last_map.get(s_last_id) if s_last_id is not None else NO_ADMISSION_LABEL,
                plans=s_plans_out,
            )
        )
    return summaries


def _filter_high_schools(
    schools: list[dict[str, Any]],
    *,
    unified_batch: int | None = None,
    keyword: str | None = None,
) -> list[dict[str, Any]]:
    kw = keyword.strip().lower() if keyword else None
    filtered = [
        s
        for s in schools
        if s["school_type"] == "HIGH"
        and (unified_batch is None or s.get("unified_batch") == unified_batch)
        and (not kw or kw in s["code"].lower() or kw in s["name"].lower())
    ]
    filtered.sort(key=lambda x: (x.get("unified_batch") or 9, x["code"]))
    return filtered


def query_run_high_schools_fast(
    db: Session,
    run_id: int,
    *,
    unified_batch: int | None = None,
    keyword: str | None = None,
) -> list[HighSchoolRunSummaryOut]:
    run = get_run_or_404(db, run_id)
    if not _has_candidate_index(db, run_id):
        return query_run_high_schools(db, run_id, unified_batch=unified_batch, keyword=keyword)
    meta = load_snapshot_meta(run.snapshot_path)
    schools = _filter_high_schools(meta["schools"], unified_batch=unified_batch, keyword=keyword)
    return _build_high_schools_sql(db, run_id, schools, meta["plans"], meta["school_map"])


def query_run_high_schools_page(
    db: Session,
    run_id: int,
    *,
    unified_batch: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[HighSchoolRunSummaryOut]:
    run = get_run_or_404(db, run_id)
    if not _has_candidate_index(db, run_id):
        rows = query_run_high_schools(db, run_id, unified_batch=unified_batch, keyword=keyword)
        start = (page - 1) * page_size
        return PaginatedResponse(
            items=rows[start : start + page_size], total=len(rows), page=page, page_size=page_size
        )
    meta = load_snapshot_meta(run.snapshot_path)
    schools = _filter_high_schools(meta["schools"], unified_batch=unified_batch, keyword=keyword)
    total = len(schools)
    start = (page - 1) * page_size
    page_schools = schools[start : start + page_size]
    items = _build_high_schools_sql(db, run_id, page_schools, meta["plans"], meta["school_map"])
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


def query_run_high_schools(
    db: Session,
    run_id: int,
    *,
    unified_batch: int | None = None,
    keyword: str | None = None,
) -> list[HighSchoolRunSummaryOut]:
    _, dataset, _, _, _ = _load_run_context(db, run_id)
    plan_states, admissions, _ = _load_plan_states_and_admissions(db, run_id)
    plan_stats = _build_plan_stats_from_data(dataset, plan_states, admissions)
    summaries = _build_high_school_summaries(dataset, plan_stats, admissions)

    kw = keyword.strip().lower() if keyword else None
    result = []
    for item in summaries:
        if unified_batch is not None and item.unified_batch != unified_batch:
            continue
        if kw and kw not in item.school_code.lower() and kw not in item.school_name.lower():
            continue
        result.append(item)
    return result


def query_run_high_school_detail(
    db: Session,
    run_id: int,
    school_id: int,
    *,
    batch: int | None = None,
) -> HighSchoolRunDetailOut:
    _, dataset, school_map, cand_map, _ = _load_run_context(db, run_id)
    school = school_map.get(school_id)
    if school is None or school["school_type"] != "HIGH":
        raise NotFoundError(f"运行 {run_id} 快照中不存在高中 {school_id}")

    plan_states, admissions, adm_rows = _load_plan_states_and_admissions(db, run_id)
    plan_stats = _build_plan_stats_from_data(dataset, plan_states, admissions, school_id_filter=school_id)
    summaries = _build_high_school_summaries(dataset, plan_stats, admissions)
    summary = next(s for s in summaries if s.school_id == school_id)

    school_adms = [
        a for a in adm_rows if a.school_id == school_id and (batch is None or a.batch == batch)
    ]
    transfers = db.scalars(
        select(TransferLog)
        .where(TransferLog.run_id == run_id, TransferLog.school_id == school_id)
        .order_by(TransferLog.from_batch, TransferLog.id)
    ).all()

    return HighSchoolRunDetailOut(
        **summary.model_dump(),
        admissions=[_to_admission_out(a, cand_map, school_map) for a in school_adms],
        transfers=[_to_transfer_out(t, school_map) for t in transfers],
    )


# ---------- Dimension 4: Junior School ----------


def query_run_junior_schools(
    db: Session,
    run_id: int,
    *,
    keyword: str | None = None,
) -> list[JuniorSchoolRunSummaryOut]:
    run = get_run_or_404(db, run_id)
    if _has_candidate_index(db, run_id):
        meta = load_snapshot_meta(run.snapshot_path)
        cand_rows = db.execute(
            select(
                CandidateResult.junior_id,
                func.count().label("total"),
                func.coalesce(
                    func.sum(case((CandidateResult.admitted == True, 1), else_=0)), 0  # noqa: E712
                ).label("admitted"),
            )
            .where(CandidateResult.run_id == run_id)
            .group_by(CandidateResult.junior_id)
        ).all()
        cands_by_junior = {int(jid): (int(tot), int(adm)) for jid, tot, adm in cand_rows}

        b2_rows = db.execute(
            select(
                RunPlanState.junior_id,
                func.coalesce(func.sum(RunPlanState.initial_quota), 0),
                func.coalesce(func.sum(RunPlanState.admitted_count), 0),
                func.coalesce(func.sum(RunPlanState.remaining_quota), 0),
                func.coalesce(func.sum(RunPlanState.transferred_out), 0),
            )
            .where(
                RunPlanState.run_id == run_id,
                RunPlanState.batch == 2,
                RunPlanState.junior_id.is_not(None),
            )
            .group_by(RunPlanState.junior_id)
        ).all()
        b2_by_junior = {
            int(jid): (int(iq), int(ac), int(rq), int(to))
            for jid, iq, ac, rq, to in b2_rows
        }

        kw = keyword.strip().lower() if keyword else None
        results: list[JuniorSchoolRunSummaryOut] = []
        for s in sorted(
            [s for s in meta["schools"] if s["school_type"] == "JUNIOR"],
            key=lambda x: x["code"],
        ):
            if kw and kw not in s["code"].lower() and kw not in s["name"].lower():
                continue
            jid = s["id"]
            cand_cnt, adm_cnt = cands_by_junior.get(jid, (0, 0))
            b2_init, b2_adm, b2_rem, b2_out = b2_by_junior.get(jid, (0, 0, 0, 0))
            results.append(
                JuniorSchoolRunSummaryOut(
                    junior_id=jid,
                    junior_code=s["code"],
                    junior_name=s["name"],
                    candidate_count=cand_cnt,
                    admitted_count=adm_cnt,
                    unadmitted_count=max(cand_cnt - adm_cnt, 0),
                    admission_rate=_rate(adm_cnt, cand_cnt),
                    batch2_quota_total=b2_init,
                    batch2_admitted_count=b2_adm,
                    batch2_remaining_quota=b2_rem,
                    batch2_transferred_out=b2_out,
                )
            )
        return results

    _, dataset, _, _, _ = _load_run_context(db, run_id)
    plan_states, admissions, _ = _load_plan_states_and_admissions(db, run_id)

    cands_by_junior_cnt: dict[int, int] = defaultdict(int)
    for c in dataset.candidates:
        cands_by_junior_cnt[c["junior_id"]] += 1

    adms_by_junior: dict[int, int] = defaultdict(int)
    for a in admissions:
        adms_by_junior[a["junior_id"]] += 1

    b2_by_junior_states: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ps in plan_states:
        if ps["batch"] == 2 and ps.get("junior_id") is not None:
            b2_by_junior_states[ps["junior_id"]].append(ps)

    kw = keyword.strip().lower() if keyword else None
    results = []
    for s in sorted(
        [s for s in dataset.schools if s["school_type"] == "JUNIOR"],
        key=lambda x: x["code"],
    ):
        if kw and kw not in s["code"].lower() and kw not in s["name"].lower():
            continue
        jid = s["id"]
        cand_cnt = cands_by_junior_cnt.get(jid, 0)
        adm_cnt = adms_by_junior.get(jid, 0)
        b2_states = b2_by_junior_states.get(jid, [])
        results.append(
            JuniorSchoolRunSummaryOut(
                junior_id=jid,
                junior_code=s["code"],
                junior_name=s["name"],
                candidate_count=cand_cnt,
                admitted_count=adm_cnt,
                unadmitted_count=max(cand_cnt - adm_cnt, 0),
                admission_rate=_rate(adm_cnt, cand_cnt),
                batch2_quota_total=sum(st["initial_quota"] for st in b2_states),
                batch2_admitted_count=sum(st["admitted_count"] for st in b2_states),
                batch2_remaining_quota=sum(st["remaining_quota"] for st in b2_states),
                batch2_transferred_out=sum(st["transferred_out"] for st in b2_states),
            )
        )
    return results


def query_run_junior_school_detail(
    db: Session,
    run_id: int,
    school_id: int,
    *,
    batch: int | None = None,
    admitted: bool | None = None,
) -> JuniorSchoolRunDetailOut:
    _, dataset, school_map, cand_map, _ = _load_run_context(db, run_id)
    junior = school_map.get(school_id)
    if junior is None or junior["school_type"] != "JUNIOR":
        raise NotFoundError(f"运行 {run_id} 快照中不存在初中 {school_id}")

    summaries = query_run_junior_schools(db, run_id)
    summary = next(s for s in summaries if s.junior_id == school_id)

    plan_states, admissions, _ = _load_plan_states_and_admissions(db, run_id)
    b2_adms_by_plan: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for a in admissions:
        if a["batch"] == 2 and a["junior_id"] == school_id:
            b2_adms_by_plan[a["plan_id"]].append(a)

    quota_stats: list[JuniorSchoolQuotaStatOut] = []
    for st in sorted(
        [s for s in plan_states if s["batch"] == 2 and s.get("junior_id") == school_id],
        key=lambda x: x["school_id"],
    ):
        hs = school_map.get(st["school_id"], {})
        adms = b2_adms_by_plan.get(st["plan_id"], [])
        min_score, _, last_adm = compute_admission_metrics(adms, cand_map)
        quota_stats.append(
            JuniorSchoolQuotaStatOut(
                plan_id=st["plan_id"],
                high_school_id=st["school_id"],
                high_school_code=hs.get("code", str(st["school_id"])),
                high_school_name=hs.get("name", ""),
                initial_quota=st["initial_quota"],
                transferred_out=st["transferred_out"],
                admitted_count=st["admitted_count"],
                remaining_quota=st["remaining_quota"],
                min_score=min_score,
                last_admitted=last_adm,
            )
        )

    cand_page = query_run_candidates(
        db,
        run_id,
        junior_id=school_id,
        batch=batch,
        admitted=admitted,
        page=1,
        page_size=max(len(dataset.candidates), 1),
    )

    return JuniorSchoolRunDetailOut(
        **summary.model_dump(),
        quota_stats=quota_stats,
        candidates=cand_page.items,
    )


# ---------- Inversions ----------


def query_run_inversions(
    db: Session,
    run_id: int,
    *,
    school_id: int | None = None,
    junior_id: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[InversionItemOut]:
    run = get_run_or_404(db, run_id)
    meta = load_snapshot_meta(run.snapshot_path)
    school_map = meta["school_map"]

    b3 = (
        select(
            Admission.school_id.label("school_id"),
            func.min(Admission.candidate_score).label("unified_min"),
        )
        .where(Admission.run_id == run_id, Admission.batch == 3)
        .group_by(Admission.school_id)
        .cte("b3")
    )
    b2 = (
        select(
            Admission.school_id.label("school_id"),
            Admission.junior_id.label("junior_id"),
            func.min(Admission.candidate_score).label("quota_min"),
        )
        .where(Admission.run_id == run_id, Admission.batch == 2)
        .group_by(Admission.school_id, Admission.junior_id)
        .cte("b2")
    )
    diff_col = (b2.c.quota_min - b3.c.unified_min).label("diff")
    stmt = (
        select(
            b2.c.school_id,
            b2.c.junior_id,
            b2.c.quota_min,
            b3.c.unified_min,
            diff_col,
        )
        .join(b3, b2.c.school_id == b3.c.school_id)
        .where(b2.c.quota_min > b3.c.unified_min)
    )
    if school_id is not None:
        stmt = stmt.where(b2.c.school_id == school_id)
    if junior_id is not None:
        stmt = stmt.where(b2.c.junior_id == junior_id)
    if keyword and keyword.strip():
        high_ids = _match_school_ids(meta["schools"], keyword, "HIGH")
        junior_ids = _match_school_ids(meta["schools"], keyword, "JUNIOR")
        conds = []
        if high_ids:
            conds.append(b2.c.school_id.in_(high_ids))
        if junior_ids:
            conds.append(b2.c.junior_id.in_(junior_ids))
        if not conds:
            return PaginatedResponse[InversionItemOut](items=[], total=0, page=page, page_size=page_size)
        stmt = stmt.where(or_(*conds))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(diff_col.desc(), b2.c.school_id, b2.c.junior_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = []
    for r in rows:
        hs = school_map.get(int(r.school_id), {})
        js = school_map.get(int(r.junior_id), {})
        items.append(
            InversionItemOut(
                school_id=int(r.school_id),
                school_code=hs.get("code", str(r.school_id)),
                school_name=hs.get("name", ""),
                junior_id=int(r.junior_id),
                junior_code=js.get("code", str(r.junior_id)),
                junior_name=js.get("name", ""),
                quota_min_score=int(r.quota_min),
                unified_min_score=int(r.unified_min),
                diff=int(r.diff),
            )
        )
    return PaginatedResponse[InversionItemOut](items=items, total=total, page=page, page_size=page_size)


# ---------- Statistics ----------


def _resolve_band_buckets(rule_params: dict[str, Any]) -> list[tuple[str, int, int]]:
    band_lines = rule_params.get("band_lines") or []
    l_line = int(rule_params.get("L", 492))
    g1 = rule_params.get("G1")
    delta = int(rule_params.get("delta", 40))

    if not band_lines and isinstance(g1, int) and g1 >= l_line and delta > 0:
        cur = g1
        lines = []
        while cur > l_line:
            lines.append(cur)
            cur -= delta
        lines.append(l_line)
        band_lines = lines

    sorted_lines = sorted({int(x) for x in band_lines}, reverse=True)
    buckets_def: list[tuple[str, int, int]] = []
    if sorted_lines:
        buckets_def.append((f"第一梯度 (>={sorted_lines[0]})", sorted_lines[0], 10000))
        for idx in range(1, len(sorted_lines)):
            hi = sorted_lines[idx - 1] - 1
            lo = sorted_lines[idx]
            buckets_def.append((f"第{idx + 1}梯度 ({lo}-{hi})", lo, hi))
        buckets_def.append((f"低于控制线 (<{sorted_lines[-1]})", -1, sorted_lines[-1] - 1))
    else:
        buckets_def.append((f">={l_line}", l_line, 10000))
        buckets_def.append((f"<{l_line}", -1, l_line - 1))
    return buckets_def


def _build_score_distribution(
    dataset: SnapshotDataset,
    admitted_ids: set[int],
    rule_params: dict[str, Any],
) -> list[ScoreBucketOut]:
    buckets_def = _resolve_band_buckets(rule_params)
    result: list[ScoreBucketOut] = []
    for label, lo, hi in buckets_def:
        tot = 0
        adm = 0
        for c in dataset.candidates:
            sc = c["total_score"]
            if lo <= sc <= hi:
                tot += 1
                if c["id"] in admitted_ids:
                    adm += 1
        result.append(
            ScoreBucketOut(
                label=label,
                min_score=max(lo, 0),
                max_score=hi if hi < 10000 else 810,
                total_candidates=tot,
                admitted_candidates=adm,
            )
        )
    return result


def _compute_score_distribution_sql(
    db: Session, run_id: int, rule_params: dict[str, Any]
) -> list[ScoreBucketOut]:
    buckets_def = _resolve_band_buckets(rule_params)
    whens = [
        ((CandidateResult.score >= lo) & (CandidateResult.score <= hi), idx)
        for idx, (_label, lo, hi) in enumerate(buckets_def)
    ]
    bucket_col = case(*whens, else_=-1).label("bucket")
    rows = db.execute(
        select(
            bucket_col,
            func.count().label("total"),
            func.coalesce(
                func.sum(case((CandidateResult.admitted == True, 1), else_=0)), 0  # noqa: E712
            ).label("admitted"),
        )
        .where(CandidateResult.run_id == run_id)
        .group_by(bucket_col)
    ).all()
    counts = {int(r.bucket): (int(r.total), int(r.admitted)) for r in rows}
    return [
        ScoreBucketOut(
            label=label,
            min_score=max(lo, 0),
            max_score=hi if hi < 10000 else 810,
            total_candidates=counts.get(idx, (0, 0))[0],
            admitted_candidates=counts.get(idx, (0, 0))[1],
        )
        for idx, (label, lo, hi) in enumerate(buckets_def)
    ]


def get_run_stats_summary(db: Session, run_id: int) -> RunStatsOut:
    run = get_run_or_404(db, run_id)
    if not _has_candidate_index(db, run_id):
        return get_run_stats(db, run_id)

    meta = load_snapshot_meta(run.snapshot_path)
    score_distribution = _compute_score_distribution_sql(db, run_id, run.rule_params or {})
    total_candidates = sum(b.total_candidates for b in score_distribution)
    admitted_candidates = sum(b.admitted_candidates for b in score_distribution)

    rps_rows = db.execute(
        select(
            RunPlanState.plan_id,
            RunPlanState.batch,
            func.coalesce(func.sum(RunPlanState.initial_quota), 0),
            func.coalesce(func.sum(RunPlanState.transferred_in), 0),
            func.coalesce(func.sum(RunPlanState.transferred_out), 0),
            func.coalesce(func.sum(RunPlanState.admitted_count), 0),
            func.coalesce(func.sum(RunPlanState.remaining_quota), 0),
        )
        .where(RunPlanState.run_id == run_id)
        .group_by(RunPlanState.plan_id, RunPlanState.batch)
    ).all()
    rps_plan_ids = {int(r[0]) for r in rps_rows}
    batch_totals: dict[int, list[int]] = {b: [0, 0, 0, 0, 0] for b in (1, 2, 3, 4)}
    for _pid, b, iq, ti, to, ac, rq in rps_rows:
        slot = batch_totals[int(b)]
        slot[0] += int(iq)
        slot[1] += int(ti)
        slot[2] += int(to)
        slot[3] += int(ac)
        slot[4] += int(rq)

    plan_school_batches = {(p["school_id"], p["batch"]) for p in meta["plans"]}
    for plan in meta["plans"]:
        if plan["id"] in rps_plan_ids:
            continue
        b = plan["batch"]
        iq = 0 if (b == 2 and (plan["school_id"], 3) in plan_school_batches) else int(plan["initial_quota"])
        slot = batch_totals[b]
        slot[0] += iq
        slot[4] += iq

    adm_sb_rows = db.execute(
        select(
            Admission.school_id,
            Admission.batch,
            func.min(Admission.candidate_score),
            func.max(Admission.admit_order),
        )
        .where(Admission.run_id == run_id)
        .group_by(Admission.school_id, Admission.batch)
    ).all()
    batch_min: dict[int, int] = {}
    batch_last_school: dict[int, tuple[int, int]] = {}
    for sid, b, min_sc, max_ord in adm_sb_rows:
        b_i, sid_i, min_i, max_i = int(b), int(sid), int(min_sc), int(max_ord)
        if b_i not in batch_min or min_i < batch_min[b_i]:
            batch_min[b_i] = min_i
        prev = batch_last_school.get(b_i)
        if prev is None or max_i > prev[0]:
            batch_last_school[b_i] = (max_i, sid_i)

    batch_last_adm_id: dict[int, int] = {}
    for b_i, (_max_ord, sid_i) in batch_last_school.items():
        aid = db.scalar(
            select(Admission.id)
            .where(Admission.run_id == run_id, Admission.school_id == sid_i, Admission.batch == b_i)
            .order_by(Admission.admit_order.desc())
            .limit(1)
        )
        if aid is not None:
            batch_last_adm_id[b_i] = int(aid)
    last_map = _fetch_last_admitted_map(db, run_id, list(batch_last_adm_id.values()))

    total_init = sum(v[0] for v in batch_totals.values())
    total_in = sum(v[1] for v in batch_totals.values())
    total_out = sum(v[2] for v in batch_totals.values())
    total_eff = total_init + total_in - total_out
    total_adm_q = sum(v[3] for v in batch_totals.values())
    total_rem = sum(v[4] for v in batch_totals.values())

    overview = RunOverviewStatsOut(
        total_candidates=total_candidates,
        admitted_candidates=admitted_candidates,
        unadmitted_candidates=max(total_candidates - admitted_candidates, 0),
        admission_rate=_rate(admitted_candidates, total_candidates),
        total_initial_quota=total_init,
        total_transferred_in=total_in,
        total_transferred_out=total_out,
        total_effective_quota=total_eff,
        total_admitted_quota=total_adm_q,
        total_remaining_quota=total_rem,
        completion_rate=_rate(total_adm_q, total_eff),
    )

    by_batch: list[BatchStatOut] = []
    for b in (1, 2, 3, 4):
        b_init, b_in, b_out, b_adm, b_rem = batch_totals[b]
        b_eff = b_init + b_in
        last_id = batch_last_adm_id.get(b)
        by_batch.append(
            BatchStatOut(
                batch=b,
                initial_quota=b_init,
                transferred_in=b_in,
                transferred_out=b_out,
                effective_quota=b_eff,
                admitted_count=b_adm,
                remaining_quota=b_rem,
                completion_rate=_rate(b_adm, b_eff),
                min_score=batch_min.get(b, NO_ADMISSION_LABEL),
                last_admitted=last_map.get(last_id) if last_id is not None else NO_ADMISSION_LABEL,
            )
        )

    return RunStatsOut(
        rule_params=run.rule_params,
        inversions=[],
        run_id=run.id,
        year=run.year,
        mode=run.mode,
        data_version=run.data_version,
        result_hash=run.result_hash,
        overview=overview,
        score_distribution=score_distribution,
        by_batch=by_batch,
        by_school=[],
        by_plan=[],
    )


def get_run_stats(db: Session, run_id: int) -> RunStatsOut:
    run, dataset, _, cand_map, _ = _load_run_context(db, run_id)
    plan_states, admissions, _ = _load_plan_states_and_admissions(db, run_id)
    by_plan = _build_plan_stats_from_data(dataset, plan_states, admissions)
    by_school = _build_high_school_summaries(dataset, by_plan, admissions)

    admitted_ids = {a["candidate_id"] for a in admissions}
    total_candidates = len(dataset.candidates)
    admitted_candidates = len(admitted_ids)

    total_init = sum(p.initial_quota for p in by_plan)
    total_in = sum(p.transferred_in for p in by_plan)
    total_out = sum(p.transferred_out for p in by_plan)
    total_eff = total_init + total_in - total_out
    total_adm_q = sum(p.admitted_count for p in by_plan)
    total_rem = sum(p.remaining_quota for p in by_plan)

    overview = RunOverviewStatsOut(
        total_candidates=total_candidates,
        admitted_candidates=admitted_candidates,
        unadmitted_candidates=max(total_candidates - admitted_candidates, 0),
        admission_rate=_rate(admitted_candidates, total_candidates),
        total_initial_quota=total_init,
        total_transferred_in=total_in,
        total_transferred_out=total_out,
        total_effective_quota=total_eff,
        total_admitted_quota=total_adm_q,
        total_remaining_quota=total_rem,
        completion_rate=_rate(total_adm_q, total_eff),
    )

    by_batch: list[BatchStatOut] = []
    for b in (1, 2, 3, 4):
        b_plans = [p for p in by_plan if p.batch == b]
        b_adms = [a for a in admissions if a["batch"] == b]
        b_init = sum(p.initial_quota for p in b_plans)
        b_in = sum(p.transferred_in for p in b_plans)
        b_out = sum(p.transferred_out for p in b_plans)
        b_eff = b_init + b_in
        b_adm = sum(p.admitted_count for p in b_plans)
        b_rem = sum(p.remaining_quota for p in b_plans)
        min_score, _, last_adm = compute_admission_metrics(b_adms, cand_map)
        by_batch.append(
            BatchStatOut(
                batch=b,
                initial_quota=b_init,
                transferred_in=b_in,
                transferred_out=b_out,
                effective_quota=b_eff,
                admitted_count=b_adm,
                remaining_quota=b_rem,
                completion_rate=_rate(b_adm, b_eff),
                min_score=min_score,
                last_admitted=last_adm,
            )
        )

    score_distribution = _build_score_distribution(dataset, admitted_ids, run.rule_params or {})

    unified = {p.school_id: p.min_score for p in by_plan if p.batch == 3 and isinstance(p.min_score, int)}
    inversions = []
    for plan in by_plan:
        floor = unified.get(plan.school_id)
        if plan.batch != 2 or floor is None:
            continue
        for alloc in plan.junior_allocations:
            if isinstance(alloc.min_score, int) and alloc.min_score > floor:
                inversions.append(dict(school_name=plan.school_name, junior_name=alloc.junior_name,
                                       quota_min_score=alloc.min_score, unified_min_score=floor,
                                       diff=alloc.min_score - floor))
    return RunStatsOut(
        rule_params=run.rule_params, inversions=inversions,
        run_id=run.id,
        year=run.year,
        mode=run.mode,
        data_version=run.data_version,
        result_hash=run.result_hash,
        overview=overview,
        score_distribution=score_distribution,
        by_batch=by_batch,
        by_school=by_school,
        by_plan=by_plan,
    )
