"""大规模压测：3000 与 15 万考生的生成、哈希、入库与投档耗时。"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.data_io.generator import GeneratedData, generate, generate_population
from app.engine.runner import run_full

pytestmark = pytest.mark.perf

SCALE_CONFIG = {
    3000: (50, 20, 3000),
    150_000: (500, 150, 150_000),
}
RESULTS_PATH = Path(__file__).resolve().parents[2] / "data" / "perf_results.json"


def _build(n_cand: int) -> GeneratedData:
    n_junior, n_high, _ = SCALE_CONFIG[n_cand]
    return generate_population(2026, 2026, n_junior, n_high, n_cand)


def _to_engine_snapshot(data: GeneratedData) -> dict:
    cat_map = {"SELF_ENROLL": "SELF", "QUOTA": "QUOTA_POOL", "UNIFIED": "UNIFIED"}
    return {
        "schools": [
            {
                "id": s["id"],
                "code": s["code"],
                "name": s["name"],
                "type": s["school_type"],
                "unified_batch": s["unified_batch"],
                "self_recruit_flag": s["self_recruit_flag"],
            }
            for s in data.schools
        ],
        "candidates": [
            {
                "id": c["id"],
                "year": c["year"],
                "exam_no": c["exam_no"],
                "name": c["name"],
                "junior_id": c["junior_id"],
                "total_score": c["total_score"],
                "tie_seq": c["tie_rank"],
            }
            for c in data.candidates
        ],
        "plans": [
            {
                "id": p["id"],
                "year": p["year"],
                "school_id": p["school_id"],
                "batch": p["batch"],
                "category": cat_map[p["category"]],
                "initial_quota": p["initial_quota"],
                "control_line": p["control_line"],
            }
            for p in data.plans
        ],
        "quota_allocations": [
            {
                "id": a["id"],
                "year": data.year,
                "plan_id": a["plan_id"],
                "school_id": a["school_id"],
                "junior_id": a["junior_id"],
                "initial_quota": a["initial_quota"],
            }
            for a in data.quota_allocations
        ],
        "qualifications": [
            {
                "id": q["id"],
                "year": q["year"],
                "candidate_id": q["candidate_id"],
                "school_id": q["school_id"],
                "status": "PASS" if q["qualified"] else "FAIL",
                "rank": q["assess_rank"],
            }
            for q in data.qualifications
        ],
        "volunteers": [
            {
                "id": v["id"],
                "year": v["year"],
                "candidate_id": v["candidate_id"],
                "batch": v["batch"],
                "seq": v["vol_order"],
                "target_school_id": v["target_school_id"],
            }
            for v in data.volunteers
        ],
    }


def _record(results: dict, n_cand: int, phase: str, value: float | str | int | bool) -> None:
    results.setdefault(str(n_cand), {})[phase] = round(value, 4) if isinstance(value, float) else value


@pytest.mark.parametrize("n_cand", [3000, 150_000])
def test_generation_and_hash_perf(n_cand: int) -> None:
    start = time.perf_counter()
    data = _build(n_cand)
    gen_time = time.perf_counter() - start
    assert len(data.candidates) == n_cand

    start = time.perf_counter()
    digest = data.data_hash()
    hash_time = time.perf_counter() - start
    assert len(digest) == 64

    results = _load_results()
    _record(results, n_cand, "generate_s", gen_time)
    _record(results, n_cand, "hash_s", hash_time)
    _record(results, n_cand, "total_quota", sum(p["initial_quota"] for p in data.plans))
    _record(results, n_cand, "sha256", digest)
    _dump_results(results)
    print(f"\n[{n_cand}] 生成 {gen_time:.2f}s, 哈希 {hash_time:.2f}s, sha256={digest[:12]}")


@pytest.mark.parametrize("n_cand", [3000])
def test_persist_and_simulate_perf(db_session: Session, n_cand: int) -> None:
    from app.data_io.service import persist_generated

    data = _build(n_cand)
    start = time.perf_counter()
    persist_generated(db_session, data)
    persist_time = time.perf_counter() - start

    snap = _to_engine_snapshot(data)
    rules = {"line_min": 492, "line_g1": 712, "line_delta": 40, "control_line_op": ">=", "g1_mode": "MANUAL"}
    start = time.perf_counter()
    res = run_full(snap, rules)
    sim_time = time.perf_counter() - start
    assert all(res["invariants"].values())

    results = _load_results()
    _record(results, n_cand, "persist_sqlite_wal_s", persist_time)
    _record(results, n_cand, "engine_simulate_s", sim_time)
    _record(results, n_cand, "admitted", len(res["admissions"]))
    _record(results, n_cand, "invariants_ok", True)
    _dump_results(results)
    print(f"\n[{n_cand}] 批量入库(SQLite WAL) {persist_time:.2f}s, 引擎投档 {sim_time:.2f}s, 录取 {len(res['admissions'])}")


@pytest.mark.parametrize("scale", ["small"])
def test_canonical_reproducible(scale: str) -> None:
    assert generate(scale, 2026, 2026).data_hash() == generate(scale, 2026, 2026).data_hash()


def _load_results() -> dict:
    if RESULTS_PATH.exists():
        try:
            return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}
    return {}


def _dump_results(results: dict) -> None:
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
