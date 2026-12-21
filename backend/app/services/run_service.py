from typing import Any
from pathlib import Path
import json

from app.services.candidate_index import index_candidates

from sqlalchemy import func, insert, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services.engine_port import (
    EngineInput,
    EngineOutput,
    EnginePriorState,
    EngineRuleParams,
    EngineRunner,
    SnapshotDataset,
)
from app.models import Admission, AdmissionLog, CandidateResult, Run, RunPlanState, TransferLog
from app.models.base import utcnow
from app.schemas.common import PaginatedResponse
from app.schemas.run import (
    AdmissionLogOut,
    AdmissionOut,
    RuleParamsIn,
    RunCreate,
    RunDetailOut,
    RunOut,
    TransferLogOut,
    ValidateRequest,
    ValidateResponse,
)
from app.services.exceptions import DomainValidationError, NotFoundError
from app.services.snapshot_service import (
    compute_data_version,
    compute_result_hash,
    load_dataset_from_db,
    load_snapshot,
    load_snapshot_meta,
    save_snapshot,
)
from app.services.validation_service import validate_dataset
from app.services.team_engine import engine_issues


def _has_candidate_index(db: Session, run_id: int) -> bool:
    return (
        db.scalar(
            select(CandidateResult.candidate_id).where(CandidateResult.run_id == run_id).limit(1)
        )
        is not None
    )


def _match_school_ids(schools: list[dict[str, Any]], keyword: str, school_type: str | None = None) -> list[int]:
    kw = keyword.strip().lower()
    return [
        s["id"]
        for s in schools
        if (school_type is None or s.get("school_type") == school_type)
        and (kw in (s.get("name") or "").lower() or kw in (s.get("code") or "").lower())
    ]


def validate_before_run(db: Session, req: ValidateRequest, settings: Settings) -> ValidateResponse:
    if req.dataset is not None:
        dataset = SnapshotDataset(
            year=req.year,
            schools=req.dataset.schools,
            candidates=req.dataset.candidates,
            plans=req.dataset.plans,
            quota_allocations=req.dataset.quota_allocations,
            qualifications=req.dataset.qualifications,
            volunteers=req.dataset.volunteers,
        )
    else:
        dataset = load_dataset_from_db(db, req.year)
    report = validate_dataset(dataset, req.rule_params, max_total_score=settings.max_total_score)
    if report.valid:
        report.errors = engine_issues(dataset, EngineRuleParams(**req.rule_params.model_dump()))
        report.valid = not report.errors
    return report


def _load_detail_ledger(db: Session, parent_run: Run) -> EnginePriorState:
    plan_states = db.scalars(
        select(RunPlanState)
        .where(RunPlanState.run_id == parent_run.id)
        .order_by(RunPlanState.batch, RunPlanState.plan_id, RunPlanState.id)
    ).all()
    transfers = db.scalars(
        select(TransferLog)
        .where(TransferLog.run_id == parent_run.id)
        .order_by(TransferLog.id)
    ).all()

    return EnginePriorState(
        completed_batches=list(parent_run.executed_batches or []),
        resolved_rule_params=dict(parent_run.rule_params or {}),
        plan_states=[
            {
                "plan_id": ps.plan_id,
                "quota_allocation_id": ps.quota_allocation_id,
                "school_id": ps.school_id,
                "junior_id": ps.junior_id,
                "batch": ps.batch,
                "initial_quota": ps.initial_quota,
                "transferred_in": ps.transferred_in,
                "transferred_out": ps.transferred_out,
                "admitted_count": ps.admitted_count,
                "remaining_quota": ps.remaining_quota,
                "rolled_over": ps.rolled_over,
            }
            for ps in plan_states
        ],
        transfer_logs=[
            {
                "school_id": t.school_id,
                "from_batch": t.from_batch,
                "to_batch": t.to_batch,
                "from_plan_id": t.from_plan_id,
                "to_plan_id": t.to_plan_id,
                "from_junior_id": t.from_junior_id,
                "amount": t.amount,
                "note": t.note,
            }
            for t in transfers
        ],
    )


def persist_engine_output(db: Session, run_id: int, output: EngineOutput, dataset: SnapshotDataset) -> None:
    index_candidates(db, run_id, dataset, output.admissions, output.admission_logs)
    if output.plan_states:
        db.execute(
            insert(RunPlanState),
            [
                {
                    "run_id": run_id,
                    "plan_id": ps["plan_id"],
                    "quota_allocation_id": ps.get("quota_allocation_id"),
                    "school_id": ps["school_id"],
                    "junior_id": ps.get("junior_id"),
                    "batch": ps["batch"],
                    "initial_quota": ps["initial_quota"],
                    "transferred_in": ps.get("transferred_in", 0),
                    "transferred_out": ps.get("transferred_out", 0),
                    "admitted_count": ps.get("admitted_count", 0),
                    "remaining_quota": ps["remaining_quota"],
                    "rolled_over": ps.get("rolled_over", False),
                }
                for ps in output.plan_states
            ],
        )

    if output.admissions:
        now = utcnow()
        db.execute(
            insert(Admission),
            [
                {
                    "run_id": run_id,
                    "candidate_id": a["candidate_id"],
                    "school_id": a["school_id"],
                    "plan_id": a["plan_id"],
                    "quota_allocation_id": a.get("quota_allocation_id"),
                    "junior_id": a["junior_id"],
                    "batch": a["batch"],
                    "vol_order": a["vol_order"],
                    "band_index": a.get("band_index"),
                    "admit_order": a["admit_order"],
                    "plan_admit_order": a["plan_admit_order"],
                    "candidate_score": a["candidate_score"],
                    "candidate_tie_rank": a["candidate_tie_rank"],
                    "assess_rank": a.get("assess_rank"),
                    "created_at": now,
                }
                for a in output.admissions
            ],
        )

    if output.admission_logs:
        db.execute(
            insert(AdmissionLog),
            [
                {
                    "run_id": run_id,
                    "seq": log["seq"],
                    "candidate_id": log["candidate_id"],
                    "batch": log["batch"],
                    "band_index": log.get("band_index"),
                    "vol_order": log.get("vol_order"),
                    "target_school_id": log.get("target_school_id"),
                    "plan_id": log.get("plan_id"),
                    "action": log["action"],
                    "reason_code": log["reason_code"],
                    "reason_detail": log.get("reason_detail"),
                    "remaining_before": log.get("remaining_before"),
                    "remaining_after": log.get("remaining_after"),
                }
                for log in output.admission_logs
            ],
        )

    if output.transfer_logs:
        now = utcnow()
        db.execute(
            insert(TransferLog),
            [
                {
                    "run_id": run_id,
                    "school_id": t["school_id"],
                    "from_batch": t["from_batch"],
                    "to_batch": t.get("to_batch", 3),
                    "from_plan_id": t["from_plan_id"],
                    "to_plan_id": t["to_plan_id"],
                    "from_junior_id": t.get("from_junior_id"),
                    "amount": t["amount"],
                    "note": t.get("note"),
                    "created_at": now,
                }
                for t in output.transfer_logs
            ],
        )


def create_and_execute_run(
    db: Session,
    req: RunCreate,
    settings: Settings,
    engine_runner: EngineRunner,
) -> RunDetailOut:
    prior_state: EnginePriorState | None = None
    rule_params_in: RuleParamsIn = req.rule_params
    year = req.year

    if req.parent_run_id is not None:
        parent_run = db.get(Run, req.parent_run_id)
        if parent_run is None:
            raise NotFoundError(f"父运行 {req.parent_run_id} 不存在")
        if parent_run.status != "COMPLETED":
            raise DomainValidationError(f"父运行 {req.parent_run_id} 状态为 {parent_run.status}，无法继续按批执行")
        if parent_run.mode != "BATCH":
            raise DomainValidationError("parent_run_id 必须指向按批执行 (BATCH) 的历史运行")
        expected_parent_batch = (req.target_batch or 1) - 1
        if parent_run.target_batch != expected_parent_batch:
            raise DomainValidationError(
                f"执行第 {req.target_batch} 批要求 parent_run 的 target_batch 为 {expected_parent_batch}，"
                f"实际为 {parent_run.target_batch}"
            )
        dataset, parent_rules, data_version = load_snapshot(parent_run.snapshot_path)
        year = parent_run.year
        rule_params_in = RuleParamsIn.model_validate(parent_run.rule_params or parent_rules)
        for key in req.rule_params.model_fields_set:
            if key == 'G1' and rule_params_in.g1_mode == 'AUTO_TOP_10' and req.rule_params.G1 is None:
                continue
            if getattr(req.rule_params, key) != getattr(rule_params_in, key):
                error = DomainValidationError("续跑不得修改父运行规则参数")
                error.code = "RULES_CHANGED"
                raise error
        path = Path(parent_run.snapshot_path).with_suffix('.state.json')
        checkpoint = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
        prior_state = EnginePriorState(completed_batches=parent_run.executed_batches, checkpoint=checkpoint)
    else:
        dataset = load_dataset_from_db(db, year)
        validation = validate_dataset(dataset, rule_params_in, max_total_score=settings.max_total_score)
        if not validation.valid:
            raise DomainValidationError("运行前校验未通过", issues=validation.errors)
        data_version = compute_data_version(dataset)

    # The dataset is detached; return the connection during CPU-bound execution.
    db.rollback()
    # Validate and execute before allocating a run ID or writing any files.
    output = engine_runner(EngineInput(
        dataset=dataset, rule_params=EngineRuleParams(**rule_params_in.model_dump()),
        mode=req.mode, target_batch=req.target_batch, prior_state=prior_state,
    ))
    run = Run(name=req.name, year=year, mode=req.mode, target_batch=req.target_batch,
              executed_batches=output.executed_batches, parent_run_id=req.parent_run_id,
              status="COMPLETED", rule_params=output.resolved_rule_params,
              data_version=data_version, snapshot_path="", is_compare_case=False,
              invariants=output.invariants, result_hash=compute_result_hash(output), finished_at=utcnow())
    db.add(run)
    try:
        db.flush()
        run.snapshot_path = save_snapshot(settings.snapshot_dir, run.id, dataset,
                                          output.resolved_rule_params, data_version)
        if output.checkpoint is not None:
            path = Path(run.snapshot_path).with_suffix('.state.json')
            path.write_text(json.dumps(output.checkpoint, ensure_ascii=False), encoding='utf-8')
        persist_engine_output(db, run.id, output, dataset)
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(run)
    return get_run_detail(db, run.id, dataset=dataset)


def list_runs(
    db: Session,
    *,
    year: int | None = None,
    mode: str | None = None,
    status: str | None = None,
    include_compare: bool = True,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[RunOut]:
    stmt = select(Run)
    count_stmt = select(func.count(Run.id))

    if year is not None:
        stmt = stmt.where(Run.year == year)
        count_stmt = count_stmt.where(Run.year == year)
    if mode is not None:
        stmt = stmt.where(Run.mode == mode)
        count_stmt = count_stmt.where(Run.mode == mode)
    if status is not None:
        if status == "SUCCESS":
            status = "COMPLETED"
        stmt = stmt.where(Run.status == status)
        count_stmt = count_stmt.where(Run.status == status)
    if not include_compare:
        stmt = stmt.where(Run.is_compare_case.is_(False))
        count_stmt = count_stmt.where(Run.is_compare_case.is_(False))

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(stmt.order_by(Run.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return PaginatedResponse[RunOut](
        items=[RunOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_run_or_404(db: Session, run_id: int) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise NotFoundError(f"模拟运行 {run_id} 不存在")
    return run


def get_run_detail(
    db: Session,
    run_id: int,
    *,
    dataset: SnapshotDataset | None = None,
    include_details: bool = True,
) -> RunDetailOut:
    run = get_run_or_404(db, run_id)
    if dataset is None:
        meta = load_snapshot_meta(run.snapshot_path)
        total_candidates = meta["total_candidates"]
        names = {s["id"]: s["name"] for s in meta["schools"]}
    else:
        total_candidates = len(dataset.candidates)
        names = {s["id"]: s["name"] for s in dataset.schools}

    admitted_candidates = db.scalar(select(func.count(Admission.id)).where(Admission.run_id == run_id)) or 0
    batch_rows = db.execute(
        select(
            RunPlanState.batch,
            func.coalesce(func.sum(RunPlanState.initial_quota), 0),
            func.coalesce(func.sum(RunPlanState.remaining_quota), 0),
            func.coalesce(func.sum(RunPlanState.admitted_count), 0),
            func.count(RunPlanState.id),
        )
        .where(RunPlanState.run_id == run_id)
        .group_by(RunPlanState.batch)
    ).all()
    total_initial_quota = sum(int(r[1]) for r in batch_rows)
    total_remaining_quota = sum(int(r[2]) for r in batch_rows)
    batch_admitted = [0, 0, 0, 0]
    plan_states_total = 0
    for batch, _init, _rem, adm, cnt in batch_rows:
        if 1 <= batch <= 4:
            batch_admitted[batch - 1] = int(adm)
        plan_states_total += int(cnt)
    transfer_logs_total = db.scalar(select(func.count(TransferLog.id)).where(TransferLog.run_id == run_id)) or 0

    if include_details:
        ledger = _load_detail_ledger(db, run)
        plan_states = ledger.plan_states
        transfer_logs = ledger.transfer_logs
        for state in plan_states:
            state.update(
                school_name=names.get(state["school_id"]),
                junior_name=names.get(state["junior_id"]),
                initial=state["initial_quota"],
                admitted=state["admitted_count"],
                remain=state["remaining_quota"],
                effective=state["initial_quota"] + state["transferred_in"],
            )
        for t in transfer_logs:
            t.update(
                school_name=names.get(t["school_id"]),
                junior_name=names.get(t["from_junior_id"]) if t.get("from_junior_id") is not None else "-",
                source_batch=t["from_batch"],
                target_batch=t["to_batch"],
                reason=t["note"],
            )
    else:
        plan_states = []
        transfer_logs = []

    base = RunOut.model_validate(run).model_dump()
    return RunDetailOut(
        **base,
        plan_states=plan_states,
        transfer_logs=transfer_logs,
        invariants=run.invariants or {},
        total_candidates=total_candidates,
        admitted_candidates=admitted_candidates,
        unadmitted_candidates=max(total_candidates - admitted_candidates, 0),
        total_initial_quota=total_initial_quota,
        total_remaining_quota=total_remaining_quota,
        batch_admitted=batch_admitted,
        plan_states_total=plan_states_total,
        transfer_logs_total=transfer_logs_total,
    )


def list_run_plan_states(
    db: Session,
    run_id: int,
    *,
    batch: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[dict[str, Any]]:
    run = get_run_or_404(db, run_id)
    meta = load_snapshot_meta(run.snapshot_path)
    names = {s["id"]: s["name"] for s in meta["schools"]}

    stmt = select(RunPlanState).where(RunPlanState.run_id == run_id)
    count_stmt = select(func.count(RunPlanState.id)).where(RunPlanState.run_id == run_id)
    if batch is not None:
        stmt = stmt.where(RunPlanState.batch == batch)
        count_stmt = count_stmt.where(RunPlanState.batch == batch)
    if keyword and keyword.strip():
        high_ids = _match_school_ids(meta["schools"], keyword, "HIGH")
        junior_ids = _match_school_ids(meta["schools"], keyword, "JUNIOR")
        conds = []
        if high_ids:
            conds.append(RunPlanState.school_id.in_(high_ids))
        if junior_ids:
            conds.append(RunPlanState.junior_id.in_(junior_ids))
        if not conds:
            return PaginatedResponse(items=[], total=0, page=page, page_size=page_size)
        cond = or_(*conds)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(RunPlanState.batch, RunPlanState.plan_id, RunPlanState.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "plan_id": ps.plan_id,
            "quota_allocation_id": ps.quota_allocation_id,
            "school_id": ps.school_id,
            "school_name": names.get(ps.school_id, ""),
            "junior_id": ps.junior_id,
            "junior_name": names.get(ps.junior_id, f"#{ps.junior_id}") if ps.junior_id is not None else "-",
            "batch": ps.batch,
            "initial_quota": ps.initial_quota,
            "transferred_in": ps.transferred_in,
            "transferred_out": ps.transferred_out,
            "admitted_count": ps.admitted_count,
            "remaining_quota": ps.remaining_quota,
            "rolled_over": ps.rolled_over,
            "initial": ps.initial_quota,
            "effective": ps.initial_quota + ps.transferred_in,
            "admitted": ps.admitted_count,
            "remain": ps.remaining_quota,
        }
        for ps in rows
    ]
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


def list_run_transfer_logs_page(
    db: Session,
    run_id: int,
    *,
    school_id: int | None = None,
    from_batch: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[dict[str, Any]]:
    run = get_run_or_404(db, run_id)
    meta = load_snapshot_meta(run.snapshot_path)
    names = {s["id"]: s["name"] for s in meta["schools"]}

    stmt = select(TransferLog).where(TransferLog.run_id == run_id)
    count_stmt = select(func.count(TransferLog.id)).where(TransferLog.run_id == run_id)
    if school_id is not None:
        stmt = stmt.where(TransferLog.school_id == school_id)
        count_stmt = count_stmt.where(TransferLog.school_id == school_id)
    if from_batch is not None:
        stmt = stmt.where(TransferLog.from_batch == from_batch)
        count_stmt = count_stmt.where(TransferLog.from_batch == from_batch)
    if keyword and keyword.strip():
        high_ids = _match_school_ids(meta["schools"], keyword, "HIGH")
        junior_ids = _match_school_ids(meta["schools"], keyword, "JUNIOR")
        conds = []
        if high_ids:
            conds.append(TransferLog.school_id.in_(high_ids))
        if junior_ids:
            conds.append(TransferLog.from_junior_id.in_(junior_ids))
        if not conds:
            return PaginatedResponse(items=[], total=0, page=page, page_size=page_size)
        cond = or_(*conds)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(TransferLog.from_batch, TransferLog.school_id, TransferLog.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "id": t.id,
            "school_id": t.school_id,
            "school_name": names.get(t.school_id, ""),
            "from_batch": t.from_batch,
            "to_batch": t.to_batch,
            "source_batch": t.from_batch,
            "target_batch": t.to_batch,
            "from_plan_id": t.from_plan_id,
            "to_plan_id": t.to_plan_id,
            "from_junior_id": t.from_junior_id,
            "junior_id": t.from_junior_id,
            "junior_name": names.get(t.from_junior_id, f"#{t.from_junior_id}") if t.from_junior_id is not None else "-",
            "amount": t.amount,
            "note": t.note,
            "reason": t.note or "",
        }
        for t in rows
    ]
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


def get_run_snapshot_content(db: Session, run_id: int) -> dict[str, Any]:
    run = get_run_or_404(db, run_id)
    dataset, rule_params, data_version = load_snapshot(run.snapshot_path)
    return {
        "run_id": run.id,
        "data_version": data_version,
        "snapshot_path": run.snapshot_path,
        "rule_params": rule_params,
        "dataset": dataset.model_dump(),
    }


def list_run_admissions(
    db: Session,
    run_id: int,
    *,
    batch: int | None = None,
    school_id: int | None = None,
    junior_id: int | None = None,
    plan_id: int | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[AdmissionOut]:
    run = get_run_or_404(db, run_id)
    has_idx = _has_candidate_index(db, run_id)

    if has_idx:
        school_map = load_snapshot_meta(run.snapshot_path)["school_map"]
        base_stmt = (
            select(Admission, CandidateResult.exam_no, CandidateResult.name)
            .outerjoin(
                CandidateResult,
                (CandidateResult.run_id == Admission.run_id)
                & (CandidateResult.candidate_id == Admission.candidate_id),
            )
            .where(Admission.run_id == run_id)
        )
        if batch is not None:
            base_stmt = base_stmt.where(Admission.batch == batch)
        if school_id is not None:
            base_stmt = base_stmt.where(Admission.school_id == school_id)
        if junior_id is not None:
            base_stmt = base_stmt.where(Admission.junior_id == junior_id)
        if plan_id is not None:
            base_stmt = base_stmt.where(Admission.plan_id == plan_id)
        if keyword and keyword.strip():
            key = keyword.strip().lower()
            base_stmt = base_stmt.where(
                or_(
                    func.lower(CandidateResult.name).contains(key, autoescape=True),
                    func.lower(CandidateResult.exam_no).contains(key, autoescape=True),
                )
            )

        total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
        rows = db.execute(
            base_stmt.order_by(Admission.admit_order).offset((page - 1) * page_size).limit(page_size)
        ).all()
        items: list[AdmissionOut] = []
        for adm, exam_no, name in rows:
            out = AdmissionOut.model_validate(adm)
            out.candidate_exam_no = exam_no
            out.candidate_name = name
            hs = school_map.get(adm.school_id)
            js = school_map.get(adm.junior_id)
            out.school_name = hs["name"] if hs else None
            out.junior_name = js["name"] if js else None
            items.append(out)
        return PaginatedResponse[AdmissionOut](items=items, total=total, page=page, page_size=page_size)

    dataset, _, _ = load_snapshot(run.snapshot_path)
    cand_map = {c["id"]: c for c in dataset.candidates}
    school_map = {s["id"]: s for s in dataset.schools}

    stmt = select(Admission).where(Admission.run_id == run_id)
    if batch is not None:
        stmt = stmt.where(Admission.batch == batch)
    if school_id is not None:
        stmt = stmt.where(Admission.school_id == school_id)
    if junior_id is not None:
        stmt = stmt.where(Admission.junior_id == junior_id)
    if plan_id is not None:
        stmt = stmt.where(Admission.plan_id == plan_id)
    if keyword and keyword.strip():
        kw = keyword.strip().lower()
        matched_ids = [
            c["id"]
            for c in dataset.candidates
            if kw in c["name"].lower() or kw in c["exam_no"].lower()
        ]
        if not matched_ids:
            return PaginatedResponse[AdmissionOut](items=[], total=0, page=page, page_size=page_size)
        stmt = stmt.where(Admission.candidate_id.in_(matched_ids))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Admission.admit_order).offset((page - 1) * page_size).limit(page_size)
    ).all()

    items = []
    for r in rows:
        out = AdmissionOut.model_validate(r)
        cand = cand_map.get(r.candidate_id)
        if cand:
            out.candidate_exam_no = cand["exam_no"]
            out.candidate_name = cand["name"]
        hs = school_map.get(r.school_id)
        js = school_map.get(r.junior_id)
        out.school_name = hs["name"] if hs else None
        out.junior_name = js["name"] if js else None
        items.append(out)

    return PaginatedResponse[AdmissionOut](items=items, total=total, page=page, page_size=page_size)


def list_run_logs(
    db: Session,
    run_id: int,
    *,
    candidate_id: int | None = None,
    batch: int | None = None,
    plan_id: int | None = None,
    action: str | None = None,
    reason_code: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> PaginatedResponse[AdmissionLogOut]:
    run = get_run_or_404(db, run_id)
    has_idx = _has_candidate_index(db, run_id)
    school_map = load_snapshot_meta(run.snapshot_path)["school_map"]

    stmt = select(AdmissionLog).where(AdmissionLog.run_id == run_id)
    count_stmt = select(func.count(AdmissionLog.id)).where(AdmissionLog.run_id == run_id)
    if candidate_id is not None:
        stmt = stmt.where(AdmissionLog.candidate_id == candidate_id)
        count_stmt = count_stmt.where(AdmissionLog.candidate_id == candidate_id)
    if batch is not None:
        stmt = stmt.where(AdmissionLog.batch == batch)
        count_stmt = count_stmt.where(AdmissionLog.batch == batch)
    if plan_id is not None:
        stmt = stmt.where(AdmissionLog.plan_id == plan_id)
        count_stmt = count_stmt.where(AdmissionLog.plan_id == plan_id)
    if action is not None:
        stmt = stmt.where(AdmissionLog.action == action)
        count_stmt = count_stmt.where(AdmissionLog.action == action)
    if reason_code is not None:
        stmt = stmt.where(AdmissionLog.reason_code == reason_code)
        count_stmt = count_stmt.where(AdmissionLog.reason_code == reason_code)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(AdmissionLog.seq).offset((page - 1) * page_size).limit(page_size)
    ).all()

    cand_map: dict[int, tuple[str, str]] = {}
    if rows:
        cids = sorted({r.candidate_id for r in rows})
        if has_idx:
            cand_rows = db.execute(
                select(CandidateResult.candidate_id, CandidateResult.exam_no, CandidateResult.name).where(
                    CandidateResult.run_id == run_id,
                    CandidateResult.candidate_id.in_(cids),
                )
            ).all()
            cand_map = {int(cid): (exam_no, name) for cid, exam_no, name in cand_rows}
        else:
            dataset, _, _ = load_snapshot(run.snapshot_path)
            cand_map = {c["id"]: (c["exam_no"], c["name"]) for c in dataset.candidates}

    items: list[AdmissionLogOut] = []
    for r in rows:
        out = AdmissionLogOut.model_validate(r)
        cand = cand_map.get(r.candidate_id)
        if cand:
            out.candidate_exam_no, out.candidate_name = cand
        if r.target_school_id is not None:
            sc = school_map.get(r.target_school_id)
            out.target_school_name = sc["name"] if sc else None
        items.append(out)

    return PaginatedResponse[AdmissionLogOut](items=items, total=total, page=page, page_size=page_size)


def list_run_transfers(
    db: Session,
    run_id: int,
    *,
    school_id: int | None = None,
    from_batch: int | None = None,
) -> list[TransferLogOut]:
    run = get_run_or_404(db, run_id)
    school_map = load_snapshot_meta(run.snapshot_path)["school_map"]

    stmt = select(TransferLog).where(TransferLog.run_id == run_id)
    if school_id is not None:
        stmt = stmt.where(TransferLog.school_id == school_id)
    if from_batch is not None:
        stmt = stmt.where(TransferLog.from_batch == from_batch)

    rows = db.scalars(stmt.order_by(TransferLog.from_batch, TransferLog.school_id, TransferLog.id)).all()
    items: list[TransferLogOut] = []
    for r in rows:
        out = TransferLogOut.model_validate(r)
        hs = school_map.get(r.school_id)
        out.school_name = hs["name"] if hs else None
        if r.from_junior_id is not None:
            js = school_map.get(r.from_junior_id)
            out.from_junior_name = js["name"] if js else None
        items.append(out)
    return items
