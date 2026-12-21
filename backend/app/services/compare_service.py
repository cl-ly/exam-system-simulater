import copy
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services.engine_port import EngineInput, EngineRuleParams, EngineRunner, SnapshotDataset
from app.models import Admission, AdmissionLog, Run, RunPlanState
from app.models.base import utcnow
from app.schemas.compare import (
    CandidateDiffOut,
    CandidateOutcomeOut,
    CaseCompareRequest,
    CaseCompareResponse,
    CaseCompareSummaryOut,
    PlanDiffOut,
)
from app.schemas.query import CandidateTraceItemOut
from app.schemas.run import RuleParamsIn
from app.services.exceptions import DomainValidationError, NotFoundError
from app.services.query_service import _admission_row_to_dict, _build_plan_stats_from_data
from app.services.run_service import get_run_or_404, persist_engine_output
from app.services.snapshot_service import (
    compute_data_version,
    compute_result_hash,
    load_snapshot,
    save_snapshot,
)
from app.services.validation_service import validate_dataset


def _build_outcome(
    adm: dict[str, Any] | None, school_map: dict[int, dict[str, Any]]
) -> CandidateOutcomeOut:
    if adm is None:
        return CandidateOutcomeOut(admitted=False)
    hs = school_map.get(adm["school_id"], {})
    return CandidateOutcomeOut(
        admitted=True,
        batch=adm["batch"],
        school_id=adm["school_id"],
        school_name=hs.get("name"),
        plan_id=adm["plan_id"],
        vol_order=adm["vol_order"],
    )


def _classify_change(before: CandidateOutcomeOut, after: CandidateOutcomeOut) -> str:
    if (
        before.admitted == after.admitted
        and before.batch == after.batch
        and before.school_id == after.school_id
        and before.plan_id == after.plan_id
        and before.vol_order == after.vol_order
    ):
        return "UNCHANGED"
    if not before.admitted and after.admitted:
        return "UNADMITTED_TO_ADMITTED"
    if before.admitted and not after.admitted:
        return "ADMITTED_TO_UNADMITTED"
    assert before.batch is not None and after.batch is not None
    if after.batch < before.batch:
        return "BATCH_UPGRADED"
    if after.batch > before.batch:
        return "BATCH_DOWNGRADED"
    if before.school_id != after.school_id:
        return "SCHOOL_CHANGED"
    return "VOL_ORDER_CHANGED"


def _to_trace_items(
    logs: list[dict[str, Any]], school_map: dict[int, dict[str, Any]]
) -> list[CandidateTraceItemOut]:
    return [
        CandidateTraceItemOut(
            seq=lg["seq"],
            batch=lg["batch"],
            band_index=lg.get("band_index"),
            vol_order=lg.get("vol_order"),
            target_school_id=lg.get("target_school_id"),
            target_school_name=(
                school_map.get(lg["target_school_id"], {}).get("name")
                if lg.get("target_school_id") is not None
                else None
            ),
            plan_id=lg.get("plan_id"),
            action=lg["action"],
            reason_code=lg["reason_code"],
            reason_detail=lg.get("reason_detail"),
            remaining_before=lg.get("remaining_before"),
            remaining_after=lg.get("remaining_after"),
        )
        for lg in sorted(logs, key=lambda x: x["seq"])
    ]


def compare_volunteer_case(
    db: Session,
    req: CaseCompareRequest,
    settings: Settings,
    engine_runner: EngineRunner,
) -> CaseCompareResponse:
    base_run = get_run_or_404(db, req.base_run_id)
    if base_run.status != "COMPLETED":
        raise DomainValidationError(f"基准运行 {req.base_run_id} 未完成，无法进行对照分析")

    if base_run.mode != "FULL" or base_run.executed_batches != [1, 2, 3, 4]:
        raise DomainValidationError("滑档对照必须选择完整四批 FULL 运行")
    base_dataset, base_rules, base_data_version = load_snapshot(base_run.snapshot_path)
    cand_map = {c["id"]: c for c in base_dataset.candidates}
    school_map = {s["id"]: s for s in base_dataset.schools}

    if req.target_candidate_id not in cand_map:
        raise NotFoundError(f"基准运行 {req.base_run_id} 快照中不存在考生 {req.target_candidate_id}")

    # Clone snapshot and replace ONLY target candidate's volunteers
    modified_dict = copy.deepcopy(base_dataset.model_dump())
    batches_to_replace = {v.batch for v in req.modified_volunteers} | set(req.clear_batches)

    kept_volunteers: list[dict[str, Any]] = []
    max_vid = max((v.get("id", 0) for v in modified_dict["volunteers"]), default=0)
    for v in modified_dict["volunteers"]:
        if v["candidate_id"] == req.target_candidate_id:
            if req.replace_all_batches or v["batch"] in batches_to_replace:
                continue
        kept_volunteers.append(v)

    for idx, mv in enumerate(
        sorted(req.modified_volunteers, key=lambda x: (x.batch, x.vol_order)), start=1
    ):
        kept_volunteers.append(
            {
                "id": max_vid + idx,
                "year": base_dataset.year,
                "candidate_id": req.target_candidate_id,
                "batch": mv.batch,
                "vol_order": mv.vol_order,
                "target_school_id": mv.target_school_id,
            }
        )

    modified_dict["volunteers"] = sorted(
        kept_volunteers,
        key=lambda x: (x["candidate_id"], x["batch"], x["vol_order"], x["id"]),
    )
    modified_dataset = SnapshotDataset.model_validate(modified_dict)

    rule_params_in = RuleParamsIn(
        control_line_op=base_rules.get("control_line_op", ">="),
        L=base_rules.get("L", settings.default_control_line_l),
        G1=base_rules.get("G1"),
        delta=base_rules.get("delta", settings.default_delta),
        g1_mode=base_rules.get("g1_mode", "FIXED"),
    )
    validation = validate_dataset(
        modified_dataset, rule_params_in, max_total_score=settings.max_total_score
    )
    if not validation.valid:
        raise DomainValidationError("调整后的志愿数据校验未通过", issues=validation.errors)

    compare_data_version = compute_data_version(modified_dataset)
    engine_input = EngineInput(
        dataset=modified_dataset,
        rule_params=EngineRuleParams(**rule_params_in.model_dump()),
        mode="FULL",
    )
    compare_output = engine_runner(engine_input)
    compare_result_hash = compute_result_hash(compare_output)

    compare_run_id: int | None = None
    if req.persist:
        compare_run = Run(
            name=req.compare_name or f"对照-{base_run.id}-考生{req.target_candidate_id}",
            year=base_run.year,
            mode="FULL",
            target_batch=None,
            executed_batches=compare_output.executed_batches,
            invariants=compare_output.invariants,
            parent_run_id=base_run.id,
            status="COMPLETED",
            rule_params=compare_output.resolved_rule_params,
            data_version=compare_data_version,
            snapshot_path="",
            result_hash=compare_result_hash,
            is_compare_case=True,
            finished_at=utcnow(),
        )
        db.add(compare_run)
        db.flush()
        compare_run.snapshot_path = save_snapshot(
            settings.snapshot_dir,
            compare_run.id,
            modified_dataset,
            compare_output.resolved_rule_params,
            compare_data_version,
        )
        persist_engine_output(db, compare_run.id, compare_output, modified_dataset)
        db.commit()
        compare_run_id = compare_run.id

    # Load baseline A persisted results
    base_adms = [
        _admission_row_to_dict(a)
        for a in db.scalars(select(Admission).where(Admission.run_id == base_run.id)).all()
    ]
    base_plan_states = [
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
        for s in db.scalars(select(RunPlanState).where(RunPlanState.run_id == base_run.id)).all()
    ]
    base_logs_rows = db.scalars(
        select(AdmissionLog).where(AdmissionLog.run_id == base_run.id).order_by(AdmissionLog.seq)
    ).all()

    base_adm_map = {a["candidate_id"]: a for a in base_adms}
    after_adm_map = {a["candidate_id"]: a for a in compare_output.admissions}

    base_logs_by_cand: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for lg in base_logs_rows:
        base_logs_by_cand[lg.candidate_id].append(
            {
                "seq": lg.seq,
                "batch": lg.batch,
                "band_index": lg.band_index,
                "vol_order": lg.vol_order,
                "target_school_id": lg.target_school_id,
                "plan_id": lg.plan_id,
                "action": lg.action,
                "reason_code": lg.reason_code,
                "reason_detail": lg.reason_detail,
                "remaining_before": lg.remaining_before,
                "remaining_after": lg.remaining_after,
            }
        )
    after_logs_by_cand: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for lg in compare_output.admission_logs:
        after_logs_by_cand[lg["candidate_id"]].append(lg)

    def make_candidate_diff(cid: int, include_traces: bool) -> CandidateDiffOut:
        c = cand_map[cid]
        before = _build_outcome(base_adm_map.get(cid), school_map)
        after = _build_outcome(after_adm_map.get(cid), school_map)
        return CandidateDiffOut(
            candidate_id=cid,
            exam_no=c["exam_no"],
            name=c["name"],
            total_score=c["total_score"],
            tie_rank=c["tie_rank"],
            before=before,
            after=after,
            change_type=_classify_change(before, after),
            before_traces=_to_trace_items(base_logs_by_cand.get(cid, []), school_map) if include_traces else [],
            after_traces=_to_trace_items(after_logs_by_cand.get(cid, []), school_map) if include_traces else [],
        )

    target_diff = make_candidate_diff(req.target_candidate_id, include_traces=True)

    affected_candidates: list[CandidateDiffOut] = []
    for c in sorted(base_dataset.candidates, key=lambda x: (-x["total_score"], x["tie_rank"], x["id"])):
        cid = c["id"]
        if cid == req.target_candidate_id:
            continue
        diff = make_candidate_diff(cid, include_traces=False)
        if diff.change_type != "UNCHANGED":
            affected_candidates.append(diff)

    base_plan_stats = {
        p.plan_id: p for p in _build_plan_stats_from_data(base_dataset, base_plan_states, base_adms)
    }
    after_plan_stats = {
        p.plan_id: p
        for p in _build_plan_stats_from_data(
            modified_dataset, compare_output.plan_states, compare_output.admissions
        )
    }

    affected_plans: list[PlanDiffOut] = []
    for pid, bp in sorted(base_plan_stats.items(), key=lambda kv: (kv[1].batch, kv[1].school_id, kv[0])):
        ap = after_plan_stats.get(pid)
        if ap is None:
            continue
        if (
            bp.admitted_count != ap.admitted_count
            or bp.remaining_quota != ap.remaining_quota
            or bp.min_score != ap.min_score
            or bp.last_admitted != ap.last_admitted
        ):
            affected_plans.append(
                PlanDiffOut(
                    plan_id=pid,
                    school_id=bp.school_id,
                    school_name=bp.school_name,
                    batch=bp.batch,
                    before_admitted=bp.admitted_count,
                    after_admitted=ap.admitted_count,
                    before_remaining=bp.remaining_quota,
                    after_remaining=ap.remaining_quota,
                    before_min_score=bp.min_score,
                    after_min_score=ap.min_score,
                    before_last_admitted=bp.last_admitted,
                    after_last_admitted=ap.last_admitted,
                )
            )

    summary = CaseCompareSummaryOut(
        target_changed=target_diff.change_type != "UNCHANGED",
        target_change_type=target_diff.change_type,
        affected_other_candidates_count=len(affected_candidates),
        affected_plans_count=len(affected_plans),
        before_total_admitted=len(base_adms),
        after_total_admitted=len(compare_output.admissions),
    )

    return CaseCompareResponse(
        base_run_id=base_run.id,
        compare_run_id=compare_run_id,
        base_data_version=base_data_version,
        compare_data_version=compare_data_version,
        base_result_hash=base_run.result_hash,
        compare_result_hash=compare_result_hash,
        summary=summary,
        target_candidate=target_diff,
        affected_candidates=affected_candidates,
        affected_plans=affected_plans,
    )
