from typing import Any

from sqlalchemy import func, insert, select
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
from app.models import Admission, AdmissionLog, Run, RunPlanState, TransferLog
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
    save_snapshot,
)
from app.services.validation_service import validate_dataset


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
    return validate_dataset(dataset, req.rule_params, max_total_score=settings.max_total_score)


def _load_prior_state(db: Session, parent_run: Run) -> EnginePriorState:
    plan_states = db.scalars(
        select(RunPlanState)
        .where(RunPlanState.run_id == parent_run.id)
        .order_by(RunPlanState.batch, RunPlanState.plan_id, RunPlanState.id)
    ).all()
    admissions = db.scalars(
        select(Admission)
        .where(Admission.run_id == parent_run.id)
        .order_by(Admission.admit_order)
    ).all()
    logs = db.scalars(
        select(AdmissionLog)
        .where(AdmissionLog.run_id == parent_run.id)
        .order_by(AdmissionLog.seq)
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
        admissions=[
            {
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
            for a in admissions
        ],
        admission_logs=[
            {
                "seq": log.seq,
                "candidate_id": log.candidate_id,
                "batch": log.batch,
                "band_index": log.band_index,
                "vol_order": log.vol_order,
                "target_school_id": log.target_school_id,
                "plan_id": log.plan_id,
                "action": log.action,
                "reason_code": log.reason_code,
                "reason_detail": log.reason_detail,
                "remaining_before": log.remaining_before,
                "remaining_after": log.remaining_after,
            }
            for log in logs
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


def persist_engine_output(db: Session, run_id: int, output: EngineOutput) -> None:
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
        rule_params_in = RuleParamsIn(
            L=parent_rules.get("L", settings.default_control_line_l),
            G1=parent_rules.get("G1"),
            delta=parent_rules.get("delta", settings.default_delta),
            g1_mode=parent_rules.get("g1_mode", "FIXED"),
            control_line_op=parent_rules.get("control_line_op", ">="),
        )
        for key in req.rule_params.model_fields_set:
            if getattr(req.rule_params, key) != getattr(rule_params_in, key):
                error = DomainValidationError("续跑不得修改父运行规则参数")
                error.code = "RULES_CHANGED"
                raise error
        prior_state = _load_prior_state(db, parent_run)
    else:
        dataset = load_dataset_from_db(db, year)
        validation = validate_dataset(dataset, rule_params_in, max_total_score=settings.max_total_score)
        if not validation.valid:
            raise DomainValidationError("运行前校验未通过", issues=validation.errors)
        data_version = compute_data_version(dataset)

    run = Run(
        name=req.name,
        year=year,
        mode=req.mode,
        target_batch=req.target_batch,
        executed_batches=[],
        parent_run_id=req.parent_run_id,
        status="RUNNING",
        rule_params=rule_params_in.model_dump(),
        data_version=data_version,
        snapshot_path="",
        is_compare_case=False,
    )
    db.add(run)
    db.flush()

    snapshot_path = save_snapshot(
        settings.snapshot_dir,
        run.id,
        dataset,
        rule_params_in.model_dump(),
        data_version,
    )
    run.snapshot_path = snapshot_path
    db.commit()

    engine_input = EngineInput(
        dataset=dataset,
        rule_params=EngineRuleParams(**rule_params_in.model_dump()),
        mode=req.mode,
        target_batch=req.target_batch,
        prior_state=prior_state,
    )

    try:
        output = engine_runner(engine_input)
        result_hash = compute_result_hash(output)
        persist_engine_output(db, run.id, output)
        run.rule_params = output.resolved_rule_params
        run.executed_batches = output.executed_batches
        run.invariants = output.invariants
        run.result_hash = result_hash
        run.status = "COMPLETED"
        run.finished_at = utcnow()
        db.commit()
    except Exception as exc:
        db.rollback()
        failed_run = db.get(Run, run.id)
        if failed_run is not None:
            failed_run.status = "FAILED"
            failed_run.error_message = str(exc)
            failed_run.finished_at = utcnow()
            db.commit()
        raise

    db.refresh(run)
    return get_run_detail(db, run.id)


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


def get_run_detail(db: Session, run_id: int) -> RunDetailOut:
    run = get_run_or_404(db, run_id)
    dataset, _, _ = load_snapshot(run.snapshot_path)
    total_candidates = len(dataset.candidates)
    admitted_candidates = db.scalar(select(func.count(Admission.id)).where(Admission.run_id == run_id)) or 0
    total_initial_quota = (
        db.scalar(select(func.coalesce(func.sum(RunPlanState.initial_quota), 0)).where(RunPlanState.run_id == run_id))
        or 0
    )
    total_remaining_quota = (
        db.scalar(
            select(func.coalesce(func.sum(RunPlanState.remaining_quota), 0)).where(RunPlanState.run_id == run_id)
        )
        or 0
    )
    names = {s['id']: s['name'] for s in dataset.schools}
    ledger = _load_prior_state(db, run)
    for state in ledger.plan_states:
        state.update(school_name=names.get(state['school_id']), junior_name=names.get(state['junior_id']),
                     initial=state['initial_quota'], admitted=state['admitted_count'], remain=state['remaining_quota'],
                     effective=state['initial_quota'] + state['transferred_in'])
    for t in ledger.transfer_logs:
        t.update(school_name=names.get(t['school_id']), source_batch=t['from_batch'], target_batch=t['to_batch'], reason=t['note'])
    base = RunOut.model_validate(run).model_dump()
    return RunDetailOut(
        **base, plan_states=ledger.plan_states, transfer_logs=ledger.transfer_logs,
        invariants=run.invariants or {},
        total_candidates=total_candidates,
        admitted_candidates=admitted_candidates,
        unadmitted_candidates=max(total_candidates - admitted_candidates, 0),
        total_initial_quota=total_initial_quota,
        total_remaining_quota=total_remaining_quota,
    )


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
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[AdmissionOut]:
    run = get_run_or_404(db, run_id)
    dataset, _, _ = load_snapshot(run.snapshot_path)
    cand_map = {c["id"]: c for c in dataset.candidates}
    school_map = {s["id"]: s for s in dataset.schools}

    stmt = select(Admission).where(Admission.run_id == run_id)
    count_stmt = select(func.count(Admission.id)).where(Admission.run_id == run_id)
    if batch is not None:
        stmt = stmt.where(Admission.batch == batch)
        count_stmt = count_stmt.where(Admission.batch == batch)
    if school_id is not None:
        stmt = stmt.where(Admission.school_id == school_id)
        count_stmt = count_stmt.where(Admission.school_id == school_id)
    if junior_id is not None:
        stmt = stmt.where(Admission.junior_id == junior_id)
        count_stmt = count_stmt.where(Admission.junior_id == junior_id)
    if plan_id is not None:
        stmt = stmt.where(Admission.plan_id == plan_id)
        count_stmt = count_stmt.where(Admission.plan_id == plan_id)

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(Admission.admit_order).offset((page - 1) * page_size).limit(page_size)
    ).all()

    items: list[AdmissionOut] = []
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
    dataset, _, _ = load_snapshot(run.snapshot_path)
    cand_map = {c["id"]: c for c in dataset.candidates}
    school_map = {s["id"]: s for s in dataset.schools}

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

    items: list[AdmissionLogOut] = []
    for r in rows:
        out = AdmissionLogOut.model_validate(r)
        cand = cand_map.get(r.candidate_id)
        if cand:
            out.candidate_exam_no = cand["exam_no"]
            out.candidate_name = cand["name"]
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
    dataset, _, _ = load_snapshot(run.snapshot_path)
    school_map = {s["id"]: s for s in dataset.schools}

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
