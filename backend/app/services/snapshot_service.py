from collections import OrderedDict, defaultdict
import hashlib
import json
import os
from pathlib import Path
import struct
from threading import Lock, get_ident
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.engine_port import EngineOutput, SnapshotDataset
from app.models import Candidate, Plan, Qualification, QuotaAllocation, School, Volunteer

_VOL_MAGIC = b"VOL1"
_VOL_HEADER = struct.Struct("<4sqqII")
_VOL_INDEX_ENTRY = struct.Struct("<QII")
_VOL_ROW_ENTRY = struct.Struct("<IIQ")
_META_CACHE_MAX = 16
_meta_cache: OrderedDict[tuple[str, int, int], dict[str, Any]] = OrderedDict()
_meta_lock = Lock()
_rebuild_lock = Lock()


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


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    tmp = target.with_name(f".{target.name}.{os.getpid()}.{get_ident()}.tmp")
    try:
        tmp.write_bytes(data)
        tmp.replace(target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _build_meta_entry(
    *,
    schools: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    rule_params: dict[str, Any],
    data_version: str,
    total_candidates: int,
) -> dict[str, Any]:
    return {
        "schools": schools,
        "plans": plans,
        "school_map": {s["id"]: s for s in schools},
        "plan_map": {p["id"]: p for p in plans},
        "rule_params": rule_params,
        "data_version": data_version,
        "total_candidates": total_candidates,
    }


def _cache_meta(key: tuple[str, int, int], entry: dict[str, Any]) -> None:
    with _meta_lock:
        _meta_cache[key] = entry
        _meta_cache.move_to_end(key)
        while len(_meta_cache) > _META_CACHE_MAX:
            _meta_cache.popitem(last=False)


def _write_meta_sidecar(
    snapshot_file: Path,
    mtime_ns: int,
    size: int,
    *,
    schools: list[dict[str, Any]],
    plans: list[dict[str, Any]],
    rule_params: dict[str, Any],
    data_version: str,
    total_candidates: int,
) -> None:
    payload = {
        "source_mtime_ns": mtime_ns,
        "source_size": size,
        "data_version": data_version,
        "rule_params": rule_params,
        "total_candidates": total_candidates,
        "schools": schools,
        "plans": plans,
    }
    try:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        _atomic_write_bytes(snapshot_file.with_suffix(".meta.json"), raw)
    except OSError:
        pass


def _write_volunteers_sidecar(
    snapshot_file: Path,
    mtime_ns: int,
    size: int,
    volunteers: list[dict[str, Any]],
) -> None:
    grouped: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    for v in volunteers:
        grouped[int(v["candidate_id"])].append(
            (int(v["batch"]), int(v["vol_order"]), int(v["target_school_id"]))
        )
    sorted_cids = sorted(grouped)
    total_vols = sum(len(grouped[cid]) for cid in sorted_cids)
    buf = bytearray(
        _VOL_HEADER.size
        + len(sorted_cids) * _VOL_INDEX_ENTRY.size
        + total_vols * _VOL_ROW_ENTRY.size
    )
    _VOL_HEADER.pack_into(buf, 0, _VOL_MAGIC, mtime_ns, size, len(sorted_cids), total_vols)
    idx_pos = _VOL_HEADER.size
    row_pos = idx_pos + len(sorted_cids) * _VOL_INDEX_ENTRY.size
    row_offset = 0
    for cid in sorted_cids:
        items = grouped[cid]
        items.sort(key=lambda x: (x[0], x[1]))
        _VOL_INDEX_ENTRY.pack_into(buf, idx_pos, cid, row_offset, len(items))
        idx_pos += _VOL_INDEX_ENTRY.size
        for batch, vol_order, target_school_id in items:
            _VOL_ROW_ENTRY.pack_into(buf, row_pos, batch, vol_order, target_school_id)
            row_pos += _VOL_ROW_ENTRY.size
        row_offset += len(items)
    try:
        _atomic_write_bytes(snapshot_file.with_suffix(".vols.bin"), bytes(buf))
    except OSError:
        pass


def _rebuild_sidecars_from_snapshot(path: Path, mtime_ns: int, size: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    key = (str(path.resolve()), mtime_ns, size)
    with _rebuild_lock:
        with _meta_lock:
            cached = _meta_cache.get(key)
        vols_path = path.with_suffix(".vols.bin")
        if cached is not None and vols_path.exists():
            return cached, []

        raw = json.loads(path.read_text(encoding="utf-8"))
        ds = raw["dataset"]
        schools = ds.get("schools", [])
        plans = ds.get("plans", [])
        rule_params = raw.get("rule_params", {})
        data_version = raw.get("data_version", "")
        total_candidates = len(ds.get("candidates", []))
        volunteers = ds.get("volunteers", [])

        _write_meta_sidecar(
            path,
            mtime_ns,
            size,
            schools=schools,
            plans=plans,
            rule_params=rule_params,
            data_version=data_version,
            total_candidates=total_candidates,
        )
        _write_volunteers_sidecar(path, mtime_ns, size, volunteers)
        entry = _build_meta_entry(
            schools=schools,
            plans=plans,
            rule_params=rule_params,
            data_version=data_version,
            total_candidates=total_candidates,
        )
        _cache_meta(key, entry)
        return entry, volunteers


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
    if len(dataset.candidates) > 1000:
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    else:
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2).encode("utf-8")
    _atomic_write_bytes(file_path, encoded)

    st = file_path.stat()
    _write_meta_sidecar(
        file_path,
        st.st_mtime_ns,
        st.st_size,
        schools=dataset.schools,
        plans=dataset.plans,
        rule_params=rule_params,
        data_version=data_version,
        total_candidates=len(dataset.candidates),
    )
    _write_volunteers_sidecar(file_path, st.st_mtime_ns, st.st_size, dataset.volunteers)
    _cache_meta(
        (str(file_path.resolve()), st.st_mtime_ns, st.st_size),
        _build_meta_entry(
            schools=dataset.schools,
            plans=dataset.plans,
            rule_params=rule_params,
            data_version=data_version,
            total_candidates=len(dataset.candidates),
        ),
    )
    return str(file_path)


def load_snapshot_meta(snapshot_path: str) -> dict[str, Any]:
    path = Path(snapshot_path)
    st = path.stat()
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    with _meta_lock:
        cached = _meta_cache.get(key)
        if cached is not None:
            _meta_cache.move_to_end(key)
            return cached

    meta_path = path.with_suffix(".meta.json")
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if (
                meta.get("source_mtime_ns") == st.st_mtime_ns
                and meta.get("source_size") == st.st_size
            ):
                entry = _build_meta_entry(
                    schools=meta["schools"],
                    plans=meta["plans"],
                    rule_params=meta.get("rule_params", {}),
                    data_version=meta.get("data_version", ""),
                    total_candidates=int(meta.get("total_candidates", 0)),
                )
                _cache_meta(key, entry)
                return entry
        except (OSError, ValueError, KeyError):
            pass

    entry, _ = _rebuild_sidecars_from_snapshot(path, st.st_mtime_ns, st.st_size)
    return entry


def _read_candidate_volunteers_from_bin(
    vols_path: Path, mtime_ns: int, size: int, candidate_id: int
) -> list[tuple[int, int, int]] | None:
    try:
        with vols_path.open("rb") as f:
            hdr = f.read(_VOL_HEADER.size)
            if len(hdr) != _VOL_HEADER.size:
                return None
            magic, src_mtime, src_size, cand_count, _vol_count = _VOL_HEADER.unpack(hdr)
            if magic != _VOL_MAGIC or src_mtime != mtime_ns or src_size != size:
                return None
            lo, hi = 0, cand_count - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                f.seek(_VOL_HEADER.size + mid * _VOL_INDEX_ENTRY.size)
                cid, offset, count = _VOL_INDEX_ENTRY.unpack(f.read(_VOL_INDEX_ENTRY.size))
                if cid == candidate_id:
                    rows_start = _VOL_HEADER.size + cand_count * _VOL_INDEX_ENTRY.size
                    f.seek(rows_start + offset * _VOL_ROW_ENTRY.size)
                    raw_rows = f.read(count * _VOL_ROW_ENTRY.size)
                    return list(_VOL_ROW_ENTRY.iter_unpack(raw_rows))
                if cid < candidate_id:
                    lo = mid + 1
                else:
                    hi = mid - 1
            return []
    except (OSError, struct.error):
        return None


def load_candidate_volunteers(snapshot_path: str, candidate_id: int) -> list[tuple[int, int, int]]:
    path = Path(snapshot_path)
    st = path.stat()
    vols_path = path.with_suffix(".vols.bin")
    if vols_path.exists():
        found = _read_candidate_volunteers_from_bin(vols_path, st.st_mtime_ns, st.st_size, candidate_id)
        if found is not None:
            return found

    _, volunteers = _rebuild_sidecars_from_snapshot(path, st.st_mtime_ns, st.st_size)
    if vols_path.exists():
        found = _read_candidate_volunteers_from_bin(vols_path, st.st_mtime_ns, st.st_size, candidate_id)
        if found is not None:
            return found
    return sorted(
        (
            (int(v["batch"]), int(v["vol_order"]), int(v["target_school_id"]))
            for v in volunteers
            if int(v["candidate_id"]) == candidate_id
        ),
        key=lambda x: (x[0], x[1]),
    )


def load_snapshot(snapshot_path: str) -> tuple[SnapshotDataset, dict[str, Any], str]:
    path = Path(snapshot_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    dataset = SnapshotDataset.model_validate(raw["dataset"])
    return dataset, raw.get("rule_params", {}), raw["data_version"]
