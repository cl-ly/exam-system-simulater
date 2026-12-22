"""Idempotent seed loader for the 16-candidate baseline dataset."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.session import init_db_engine
from app.models import (
    Candidate,
    Plan,
    Qualification,
    QuotaAllocation,
    School,
    Volunteer,
)

CAT_MAP = {"SELF": "SELF_ENROLL", "QUOTA_POOL": "QUOTA", "UNIFIED": "UNIFIED"}
DEFAULT_DATASET_PATH = Path(__file__).resolve().parents[2] / "tests" / "golden" / "small_dataset.json"


def seed_small_dataset(engine: Engine, dataset_path: Path | None = None) -> int:
    path = dataset_path or DEFAULT_DATASET_PATH
    if not path.is_file():
        return 0

    data = json.loads(path.read_text(encoding="utf-8"))
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with factory() as db:
        if db.query(School).count() > 0:
            return 0

        for s in data["schools"]:
            db.add(
                School(
                    id=s["id"],
                    code=s["code"],
                    name=s["name"],
                    school_type=s["type"],
                    high_school_tier=("DEMONSTRATION" if s["unified_batch"] == 3 else "REGULAR")
                    if s["type"] == "HIGH"
                    else None,
                    unified_batch=s["unified_batch"],
                    self_recruit_flag=s["self_recruit_flag"],
                )
            )
        db.flush()

        for c in data["candidates"]:
            db.add(
                Candidate(
                    id=c["id"],
                    year=c["year"],
                    exam_no=c["exam_no"],
                    name=c["name"],
                    junior_id=c["junior_id"],
                    total_score=c["total_score"],
                    tie_rank=c["tie_seq"],
                )
            )
        db.flush()

        for p in data["plans"]:
            db.add(
                Plan(
                    id=p["id"],
                    year=p["year"],
                    school_id=p["school_id"],
                    batch=p["batch"],
                    category=CAT_MAP[p["category"]],
                    initial_quota=p["initial_quota"],
                    control_line=p["control_line"],
                )
            )
        db.flush()

        for qa in data["quota_allocations"]:
            db.add(
                QuotaAllocation(
                    id=qa["id"],
                    plan_id=qa["plan_id"],
                    school_id=qa["school_id"],
                    junior_id=qa["junior_id"],
                    initial_quota=qa["initial_quota"],
                )
            )
        db.flush()

        for q in data["qualifications"]:
            db.add(
                Qualification(
                    id=q["id"],
                    year=q["year"],
                    candidate_id=q["candidate_id"],
                    school_id=q["school_id"],
                    qualified=q["status"] == "PASS",
                    assess_rank=q["rank"],
                )
            )
        db.flush()

        for v in data["volunteers"]:
            db.add(
                Volunteer(
                    id=v["id"],
                    year=v["year"],
                    candidate_id=v["candidate_id"],
                    batch=v["batch"],
                    vol_order=v["seq"],
                    target_school_id=v["target_school_id"],
                )
            )

        db.commit()
        return len(data["candidates"])


def main() -> None:
    cfg = get_settings()
    engine = init_db_engine(cfg)
    try:
        if not DEFAULT_DATASET_PATH.is_file():
            print(f"未找到基准数据集: {DEFAULT_DATASET_PATH}")
            return
        inserted = seed_small_dataset(engine, DEFAULT_DATASET_PATH)
        if inserted > 0:
            print(f"已写入默认 {inserted} 人演示集。")
        else:
            print("数据库已有学校数据，跳过默认演示数据写入。")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
