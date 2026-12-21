"""固定 seed 的三档虚构数据生成器。"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from app.engine.plan_split import split_total_quota

SCALE_SIZE = {
    "small": (2, 4, 16),
    "medium": (50, 20, 2000),
    "large": (500, 150, 150_000),
}


class LCG:
    """与前端 demo.js 一致的线性同余发生器。"""

    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def draw(self, limit: int) -> int:
        self.state = (self.state * 1664525 + 1013904223) & 0xFFFFFFFF
        return int((self.state / 4294967296) * limit)


@dataclass
class GeneratedData:
    year: int
    schools: list[dict[str, Any]]
    candidates: list[dict[str, Any]]
    plans: list[dict[str, Any]]
    quota_allocations: list[dict[str, Any]]
    qualifications: list[dict[str, Any]]
    volunteers: list[dict[str, Any]]

    def as_dataset(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "schools": self.schools,
            "candidates": self.candidates,
            "plans": self.plans,
            "quota_allocations": self.quota_allocations,
            "qualifications": self.qualifications,
            "volunteers": self.volunteers,
        }

    def summary(self) -> dict[str, int]:
        high = sum(1 for s in self.schools if s["school_type"] == "HIGH")
        junior = sum(1 for s in self.schools if s["school_type"] == "JUNIOR")
        return {
            "schools": len(self.schools),
            "high_schools": high,
            "junior_schools": junior,
            "candidates": len(self.candidates),
            "plans": len(self.plans),
            "quota_allocations": len(self.quota_allocations),
            "qualifications": len(self.qualifications),
            "volunteers": len(self.volunteers),
        }

    def data_hash(self) -> str:
        canonical = json.dumps(
            self.as_dataset(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _school(
    record_id: int,
    code: str,
    name: str,
    stype: str,
    unified_batch: int | None = None,
    tier: str | None = None,
    self_recruit_flag: bool = False,
) -> dict[str, Any]:
    return {
        "id": record_id,
        "code": code,
        "name": name,
        "school_type": stype,
        "high_school_tier": tier,
        "unified_batch": unified_batch,
        "self_recruit_flag": self_recruit_flag,
    }


def _plan(
    record_id: int,
    year: int,
    school_id: int,
    batch: int,
    category: str,
    quota: int,
    control_line: int = 492,
) -> dict[str, Any]:
    return {
        "id": record_id,
        "year": year,
        "school_id": school_id,
        "batch": batch,
        "category": category,
        "initial_quota": quota,
        "control_line": control_line,
    }


def generate_small(year: int) -> GeneratedData:
    """与 backend/tests/golden/small_dataset.json 对齐的 16 人基准集。"""
    schools = [
        _school(1, "J1", "越秀第一中学（初中）", "JUNIOR"),
        _school(2, "J2", "海珠第二中学（初中）", "JUNIOR"),
        _school(3, "H1", "广雅示范高中", "HIGH", 3, "DEMONSTRATION", True),
        _school(4, "H2", "执信实验高中", "HIGH", 3, "DEMONSTRATION", False),
        _school(5, "H3", "东山公办高中", "HIGH", 4, "REGULAR", False),
        _school(6, "H4", "南沙示范高中", "HIGH", 3, "DEMONSTRATION", False),
    ]
    plans = [
        _plan(1, year, 3, 1, "SELF_ENROLL", 2, 632),
        _plan(2, year, 3, 2, "QUOTA", 2, 492),
        _plan(3, year, 3, 3, "UNIFIED", 1, 492),
        _plan(4, year, 4, 3, "UNIFIED", 1, 492),
        _plan(5, year, 6, 2, "QUOTA", 2, 492),
        _plan(6, year, 6, 3, "UNIFIED", 1, 492),
        _plan(7, year, 5, 4, "UNIFIED", 3, 492),
    ]
    allocations = [
        {"id": 1, "plan_id": 2, "school_id": 3, "junior_id": 1, "initial_quota": 1},
        {"id": 2, "plan_id": 2, "school_id": 3, "junior_id": 2, "initial_quota": 1},
        {"id": 3, "plan_id": 5, "school_id": 6, "junior_id": 1, "initial_quota": 1},
        {"id": 4, "plan_id": 5, "school_id": 6, "junior_id": 2, "initial_quota": 1},
    ]
    raw_candidates = [
        (1, "20260001", "林晨", 1, 730, 1),
        (2, "20260002", "陈思", 1, 722, 1),
        (3, "20260003", "高远", 2, 718, 1),
        (4, "20260004", "周悦", 2, 715, 1),
        (5, "20260005", "王宇", 1, 712, 1),
        (6, "20260006", "张敏", 2, 711, 1),
        (7, "20260007", "林乙", 2, 710, 1),
        (8, "20260008", "陈甲", 1, 690, 1),
        (9, "20260009", "吴浩", 2, 690, 2),
        (10, "20260010", "郑琪", 1, 672, 1),
        (11, "20260011", "黄涛", 2, 671, 1),
        (12, "20260012", "刘晴", 1, 632, 1),
        (13, "20260013", "何俊", 2, 592, 1),
        (14, "20260014", "徐畅", 1, 552, 1),
        (15, "20260015", "马宁", 2, 492, 1),
        (16, "20260016", "赵阳", 1, 491, 1),
    ]
    candidates = [
        {
            "id": cid,
            "year": year,
            "exam_no": no,
            "name": name,
            "junior_id": jid,
            "total_score": score,
            "tie_rank": tie,
        }
        for cid, no, name, jid, score, tie in raw_candidates
    ]
    quals = [
        {"id": 1, "year": year, "candidate_id": 1, "school_id": 3, "qualified": True, "assess_rank": 1},
        {"id": 2, "year": year, "candidate_id": 2, "school_id": 3, "qualified": True, "assess_rank": 2},
        {"id": 3, "year": year, "candidate_id": 16, "school_id": 3, "qualified": True, "assess_rank": 3},
    ]
    raw_vols = [
        (1, 1, 1, 1, 3), (2, 16, 1, 1, 3),
        (3, 5, 2, 1, 3), (4, 6, 2, 1, 3), (5, 10, 2, 1, 6),
        (6, 1, 3, 1, 3), (7, 2, 3, 1, 3), (8, 3, 3, 1, 3), (9, 4, 3, 1, 3),
        (10, 5, 3, 1, 3), (11, 7, 3, 1, 3), (12, 7, 3, 2, 4), (13, 8, 3, 1, 4),
        (14, 9, 3, 1, 3), (15, 11, 3, 1, 3), (16, 11, 3, 2, 6), (17, 12, 3, 1, 6),
        (18, 13, 3, 1, 6), (19, 14, 4, 1, 5), (20, 15, 4, 1, 5),
    ]
    volunteers = [
        {
            "id": vid,
            "year": year,
            "candidate_id": cid,
            "batch": batch,
            "vol_order": order,
            "target_school_id": sid,
        }
        for vid, cid, batch, order, sid in raw_vols
    ]
    return GeneratedData(year, schools, candidates, plans, allocations, quals, volunteers)


def generate_population(
    year: int, seed: int, n_junior: int, n_high: int, n_cand: int
) -> GeneratedData:
    """按指定规模生成：计划按 10%/50%/40% 切分并覆盖全部初中。"""
    if n_junior < 1 or n_high < 1 or n_cand < 1:
        raise ValueError("规模参数须为正整数")
    rng = LCG(seed)
    next_id = [1]

    def nid() -> int:
        value = next_id[0]
        next_id[0] += 1
        return value

    schools: list[dict[str, Any]] = []
    plans: list[dict[str, Any]] = []
    allocations: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    qualifications: list[dict[str, Any]] = []
    volunteers: list[dict[str, Any]] = []

    juniors: list[int] = []
    for i in range(1, n_junior + 1):
        sid = nid()
        juniors.append(sid)
        schools.append(_school(sid, f"J{i}", f"模拟初中{i}", "JUNIOR"))

    total_seats = max(n_high * 10, int(n_cand * 0.95))
    per_school = max(10, total_seats // n_high)
    remainder_seats = max(0, total_seats - per_school * n_high)

    third: list[int] = []
    fourth: list[int] = []
    for i in range(1, n_high + 1):
        sid = nid()
        batch = 3 if i <= max(1, int(n_high * 0.8)) else 4
        school_total = per_school + (1 if i <= remainder_seats else 0)
        schools.append(
            _school(
                sid,
                f"H{i}",
                f"模拟高中{i}",
                "HIGH",
                batch,
                "DEMONSTRATION" if batch == 3 else "REGULAR",
                self_recruit_flag=(batch == 3),
            )
        )
        if batch == 3:
            third.append(sid)
            split = split_total_quota(
                school_total, unified_batch=3, self_recruit=True, quota_enabled=True
            )
            plans.append(_plan(nid(), year, sid, 1, "SELF_ENROLL", split["self"]))
            p_pool = nid()
            plans.append(_plan(p_pool, year, sid, 2, "QUOTA", split["quota"]))
            base_q = split["quota"] // n_junior
            rem_q = split["quota"] % n_junior
            offset = (i - 1) % n_junior
            for j_idx in range(n_junior):
                q = base_q + (1 if (j_idx - offset) % n_junior < rem_q else 0)
                if q > 0:
                    allocations.append({
                        "id": nid(),
                        "plan_id": p_pool,
                        "school_id": sid,
                        "junior_id": juniors[j_idx],
                        "initial_quota": q,
                    })
            plans.append(_plan(nid(), year, sid, 3, "UNIFIED", split["unified"]))
        else:
            fourth.append(sid)
            plans.append(_plan(nid(), year, sid, 4, "UNIFIED", school_total))

    if not fourth:
        sid = nid()
        fourth.append(sid)
        schools.append(_school(sid, f"H{n_high + 1}", "模拟第四批高中", "HIGH", 4, "REGULAR", False))
        plans.append(_plan(nid(), year, sid, 4, "UNIFIED", per_school))

    score_tie: dict[int, int] = {}
    qual_rank: dict[int, int] = {}
    for i in range(1, n_cand + 1):
        cid = nid()
        score = 450 + rng.draw(361)
        tie = score_tie.get(score, 0) + 1
        score_tie[score] = tie
        candidates.append({
            "id": cid,
            "year": year,
            "exam_no": f"{year}{i:06d}",
            "name": f"模拟考生{i}",
            "junior_id": juniors[rng.draw(len(juniors))],
            "total_score": score,
            "tie_rank": tie,
        })

        start = rng.draw(len(third))
        primary = third[start]
        if rng.draw(10) == 0:
            rank = qual_rank.get(primary, 0) + 1
            qual_rank[primary] = rank
            qualifications.append({
                "id": nid(),
                "year": year,
                "candidate_id": cid,
                "school_id": primary,
                "qualified": True,
                "assess_rank": rank,
            })
            volunteers.append({
                "id": nid(),
                "year": year,
                "candidate_id": cid,
                "batch": 1,
                "vol_order": 1,
                "target_school_id": primary,
            })
        volunteers.append({
            "id": nid(),
            "year": year,
            "candidate_id": cid,
            "batch": 2,
            "vol_order": 1,
            "target_school_id": primary,
        })
        n_v3 = min(3, len(third))
        for j in range(n_v3):
            volunteers.append({
                "id": nid(),
                "year": year,
                "candidate_id": cid,
                "batch": 3,
                "vol_order": j + 1,
                "target_school_id": third[(start + j) % len(third)],
            })
        volunteers.append({
            "id": nid(),
            "year": year,
            "candidate_id": cid,
            "batch": 4,
            "vol_order": 1,
            "target_school_id": fourth[rng.draw(len(fourth))],
        })

    return GeneratedData(year, schools, candidates, plans, allocations, qualifications, volunteers)


def generate_large_scale(year: int, seed: int, scale: str) -> GeneratedData:
    n_junior, n_high, n_cand = SCALE_SIZE[scale]
    return generate_population(year, seed, n_junior, n_high, n_cand)


def generate(scale: str, year: int, seed: int) -> GeneratedData:
    if scale == "small":
        return generate_small(year)
    if scale in ("medium", "large"):
        return generate_large_scale(year, seed, scale)
    raise ValueError(f"未知档位: {scale}")
