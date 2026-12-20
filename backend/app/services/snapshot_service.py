import hashlib
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.engine_port import EngineOutput, SnapshotDataset
from app.models import Candidate, Plan, Qualification, QuotaAllocation, School, Volunteer


def canonical_json_bytes(data: Any) -> bytes:
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def sha256_canonical(data: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(data)).hexdigest()


def load_dataset_from_db(db: Session, year: int) -> SnapshotDataset:
    schools = db.scalars(select(School).order_by(School.id)).all()
    candidates = db.scalars(
        select(Candidate).where(Candidate.year == year).order_by(Candidate.id)
    ).all()
    plans = db.scalars(
        select(Plan).where(Plan.year == year).order_by(Plan.id)
    ).all()
    plan_ids = [p.id for p in plans]
    quota_allocations = (
        db.scalars(
            select(QuotaAllocation)
            .where(QuotaAllocation.plan_id.in_(plan_ids))
            .order_by(QuotaAllocation.id)
        ).all()
        if plan_ids
        else []
    )
    qualifications = db.scalars(
        select(Qualification).where(Qualification.year == year).order_by(Qualification.id)
    ).all()
    volunteers = db.scalars(
        select(Volunteer)
        .where(Volunteer.year == year)
        .order_by(Volunteer.candidate_id, Volunteer.batch, Volunteer.vol_order, Volunteer.id)
    ).all()

    return SnapshotDataset(
        year=year,
        schools=[
            {
                "id": s.id,
                "code": s.code,
                "name": s.name,
                "school_type": s.school_type,
                "self_recruit_flag": s.self_recruit_flag,
                "high_school_tier": s.high_school_tier,
                "unified_batch": s.unified_batch,
                "campus": s.campus,
            }
            for s in schools
        ],
        candidates=[
            {
                "id": c.id,
                "year": c.year,
                "exam_no": c.exam_no,
                "name": c.name,
                "junior_id": c.junior_id,
                "total_score": c.total_score,
                "tie_rank": c.tie_rank,
            }
            for c in candidates
        ],
        plans=[
            {
                "id": p.id,
                "year": p.year,
                "school_id": p.school_id,
                "batch": p.batch,
                "category": p.category,
                "initial_quota": p.initial_quota,
                "control_line": p.control_line,
            }
            for p in plans
        ],
        quota_allocations=[
            {
                "id": qa.id,
                "plan_id": qa.plan_id,
                "school_id": qa.school_id,
                "junior_id": qa.junior_id,
                "initial_quota": qa.initial_quota,
            }
            for qa in quota_allocations
        ],
        qualifications=[
            {
                "id": q.id,
                "year": q.year,
                "candidate_id": q.candidate_id,
                "school_id": q.school_id,
                "qualified": q.qualified,
                "assess_rank": q.assess_rank,
            }
            for q in qualifications
        ],
        volunteers=[
            {
                "id": v.id,
                "year": v.year,
                "candidate_id": v.candidate_id,
                "batch": v.batch,
                "vol_order": v.vol_order,
                "target_school_id": v.target_school_id,
            }
            for v in volunteers
        ],
    )


def compute_data_version(dataset: SnapshotDataset) -> str:
    return sha256_canonical(dataset.model_dump())


def compute_result_hash(output: EngineOutput) -> str:
    canonical_payload = {
        "executed_batches": sorted(output.executed_batches),
        "resolved_rule_params": output.resolved_rule_params,
        "plan_states": sorted(
            output.plan_states,
            key=lambda x: (x["batch"], x["plan_id"], x.get("junior_id") or 0),
        ),
        "admissions": sorted(
            output.admissions,
            key=lambda x: (x["admit_order"], x["candidate_id"]),
        ),
        "admission_logs": sorted(
            output.admission_logs,
            key=lambda x: x["seq"],
        ),
        "transfer_logs": sorted(
            output.transfer_logs,
            key=lambda x: (
                x["from_batch"],
                x["school_id"],
                x["from_plan_id"],
                x.get("from_junior_id") or 0,
            ),
        ),
    }
    return sha256_canonical(canonical_payload)


def save_snapshot(
    snapshot_dir: str,
    run_id: int,
    dataset: SnapshotDataset,
    rule_params: dict[str, Any],
    data_version: str,
) -> str:
    directory = Path(snapshot_dir)
    directory.mkdir(parents=True, exist_ok=True)
    file_path = directory / f"{run_id}.json"

    payload = {
        "run_id": run_id,
        "data_version": data_version,
        "rule_params": rule_params,
        "dataset": dataset.model_dump(),
    }
    tmp_path = directory / f".{run_id}.json.tmp"
    tmp_path.write_text(json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(file_path)
    return str(file_path)


def load_snapshot(snapshot_path: str) -> tuple[SnapshotDataset, dict[str, Any], str]:
    path = Path(snapshot_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    dataset = SnapshotDataset.model_validate(raw["dataset"])
    return dataset, raw.get("rule_params", {}), raw["data_version"]
