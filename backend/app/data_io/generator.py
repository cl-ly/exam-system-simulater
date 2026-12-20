"""固定 seed 的三档虚构数据生成器。

LCG 保证同 seed 同配置产出完全一致的数据（哈希一致）。
数据全部虚构，不含真实隐私。规模：
- small:  2 初中 / 4 高中 / 16 考生（对应 golden small16）
- medium: 50 初中 / 20 高中 / 2000 考生
- large:  500 初中 / 150 高中 / 150000 考生
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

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
        canonical = json.dumps(self.as_dataset(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _school(record_id: int, code: str, name: str, stype: str,
            unified_batch: int | None = None, tier: str | None = None) -> dict[str, Any]:
    return {
        "id": record_id,
        "code": code,
        "name": name,
        "school_type": stype,
        "high_school_tier": tier,
        "unified_batch": unified_batch,
        "self_recruit_flag": stype == "HIGH" and unified_batch == 3,
    }


def _plan(record_id: int, year: int, school_id: int, batch: int,
          category: str, quota: int, control_line: int = 492) -> dict[str, Any]:
    return {
        "id": record_id, "year": year, "school_id": school_id, "batch": batch,
        "category": category, "initial_quota": quota, "control_line": control_line,
    }


def generate_small(year: int) -> GeneratedData:
    """16 人固定样例，结构与 golden small16 对齐（种子无关）。"""
    schools = [
        _school(1, "J1", "越秀第一中学（初中）", "JUNIOR"),
        _school(2, "J2", "海珠第二中学（初中）", "JUNIOR"),
        _school(3, "H1", "广雅示范高中", "HIGH", 3, "DEMONSTRATION"),
        _school(4, "H2", "执信实验高中", "HIGH", 3, "DEMONSTRATION"),
        _school(5, "H3", "东山公办高中", "HIGH", 4, "REGULAR"),
        _school(6, "H4", "南沙示范高中", "HIGH", 3, "DEMONSTRATION"),
    ]
    plans = [
        _plan(1, year, 3, 1, "SELF_ENROLL", 2),
        _plan(2, year, 3, 2, "QUOTA", 6),
        _plan(3, year, 3, 3, "UNIFIED", 2),
        _plan(4, year, 4, 2, "QUOTA", 4),
        _plan(5, year, 4, 3, "UNIFIED", 3),
        _plan(6, year, 5, 4, "UNIFIED", 2),
        _plan(7, year, 6, 3, "UNIFIED", 1),
    ]
    allocations = [
        {"id": 1, "plan_id": 2, "school_id": 3, "junior_id": 1, "initial_quota": 3},
        {"id": 2, "plan_id": 2, "school_id": 3, "junior_id": 2, "initial_quota": 3},
        {"id": 3, "plan_id": 4, "school_id": 4, "junior_id": 1, "initial_quota": 2},
        {"id": 4, "plan_id": 4, "school_id": 4, "junior_id": 2, "initial_quota": 2},
    ]
    raw = [
        ("20260001", "林晨", 1, 730, 1), ("20260002", "陈甲", 1, 712, 1),
        ("20260003", "林乙", 2, 710, 1), ("20260004", "周悦", 2, 700, 1),
        ("20260005", "赵敏", 1, 690, 1), ("20260006", "黄珊", 2, 685, 1),
        ("20260007", "吴桐", 1, 660, 1), ("20260008", "郑宇", 2, 655, 1),
        ("20260009", "孙浩", 1, 640, 2), ("20260010", "钱进", 2, 640, 1),
        ("20260011", "冯洁", 1, 620, 1), ("20260012", "蒋平", 2, 600, 1),
        ("20260013", "沈楠", 1, 560, 1), ("20260014", "韩露", 2, 540, 1),
        ("20260015", "杨帆", 1, 500, 1), ("20260016", "朱琳", 2, 480, 1),
    ]
    candidates = [
        {"id": i, "year": year, "exam_no": no, "name": name, "junior_id": jid,
         "total_score": score, "tie_rank": tie}
        for i, (no, name, jid, score, tie) in enumerate(raw, start=1)
    ]
    quals = [
        {"id": 1, "year": year, "candidate_id": 2, "school_id": 3, "qualified": True, "assess_rank": 1},
        {"id": 2, "year": year, "candidate_id": 1, "school_id": 3, "qualified": True, "assess_rank": 2},
    ]
    # 志愿目标须有对应批次计划：3 号校有 1/2/3 批，4 号校有 2/3 批，6 号校有 3 批，5 号校有 4 批。
    volunteers = [
        {"id": 1, "year": year, "candidate_id": 2, "batch": 1, "vol_order": 1, "target_school_id": 3},
        {"id": 2, "year": year, "candidate_id": 1, "batch": 1, "vol_order": 1, "target_school_id": 3},
        {"id": 3, "year": year, "candidate_id": 3, "batch": 2, "vol_order": 1, "target_school_id": 4},
        {"id": 4, "year": year, "candidate_id": 5, "batch": 2, "vol_order": 1, "target_school_id": 3},
        {"id": 5, "year": year, "candidate_id": 3, "batch": 3, "vol_order": 1, "target_school_id": 3},
        {"id": 6, "year": year, "candidate_id": 3, "batch": 3, "vol_order": 2, "target_school_id": 4},
        {"id": 7, "year": year, "candidate_id": 4, "batch": 4, "vol_order": 1, "target_school_id": 5},
    ]
    return GeneratedData(year, schools, candidates, plans, allocations, quals, volunteers)


def generate_population(
    year: int, seed: int, n_junior: int, n_high: int, n_cand: int
) -> GeneratedData:
    """按指定规模生成：结构清晰、引用合法、志愿序号连续。

    供 medium/large 档位与自定义规模压测（如 3000 考生）共用。
    """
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

    juniors = []
    for i in range(1, n_junior + 1):
        sid = nid()
        juniors.append(sid)
        schools.append(_school(sid, f"J{i}", f"模拟初中{i}", "JUNIOR"))

    third: list[int] = []
    fourth: list[int] = []
    for i in range(1, n_high + 1):
        sid = nid()
        # 约 80% 为第三批高中，其余为第四批。
        batch = 3 if i <= int(n_high * 0.8) else 4
        schools.append(_school(sid, f"H{i}", f"模拟高中{i}", "HIGH", batch,
                               "DEMONSTRATION" if batch == 3 else "REGULAR"))
        if batch == 3:
            third.append(sid)
            p_self = nid()
            plans.append(_plan(p_self, year, sid, 1, "SELF_ENROLL", 10))
            p_pool = nid()
            plans.append(_plan(p_pool, year, sid, 2, "QUOTA", min(50, n_junior)))
            for jid in juniors[: min(50, n_junior)]:
                allocations.append(
                    {"id": nid(), "plan_id": p_pool, "school_id": sid,
                     "junior_id": jid, "initial_quota": 1}
                )
            plans.append(_plan(nid(), year, sid, 3, "UNIFIED", 40))
        else:
            fourth.append(sid)
            plans.append(_plan(nid(), year, sid, 4, "UNIFIED", 100))
    if not fourth:
        sid = nid()
        fourth.append(sid)
        schools.append(_school(sid, "H4", "模拟第四批高中", "HIGH", 4, "REGULAR"))
        plans.append(_plan(nid(), year, sid, 4, "UNIFIED", 100))

    score_tie: dict[int, int] = {}
    qual_rank: dict[int, int] = {}
    for i in range(1, n_cand + 1):
        cid = nid()
        score = 450 + rng.draw(361)
        tie = score_tie.get(score, 0) + 1
        score_tie[score] = tie
        candidates.append({
            "id": cid, "year": year, "exam_no": f"{year}0000{i}",
            "name": f"模拟考生{i}", "junior_id": juniors[rng.draw(len(juniors))],
            "total_score": score, "tie_rank": tie,
        })

        start = rng.draw(len(third))
        primary = third[start]
        if rng.draw(5) == 0:
            rank = qual_rank.get(primary, 0) + 1
            qual_rank[primary] = rank
            qualifications.append(
                {"id": nid(), "year": year, "candidate_id": cid, "school_id": primary,
                 "qualified": True, "assess_rank": rank}
            )
            volunteers.append(
                {"id": nid(), "year": year, "candidate_id": cid, "batch": 1,
                 "vol_order": 1, "target_school_id": primary}
            )
        volunteers.append(
            {"id": nid(), "year": year, "candidate_id": cid, "batch": 2,
             "vol_order": 1, "target_school_id": primary}
        )
        for j in range(3):
            volunteers.append({
                "id": nid(), "year": year, "candidate_id": cid, "batch": 3,
                "vol_order": j + 1, "target_school_id": third[(start + j) % len(third)],
            })
        volunteers.append({
            "id": nid(), "year": year, "candidate_id": cid, "batch": 4,
            "vol_order": 1, "target_school_id": fourth[rng.draw(len(fourth))],
        })

    return GeneratedData(year, schools, candidates, plans, allocations, qualifications, volunteers)


def generate_large_scale(year: int, seed: int, scale: str) -> GeneratedData:
    """medium / large 档位：规模从 SCALE_SIZE 查表后交给 generate_population。"""
    n_junior, n_high, n_cand = SCALE_SIZE[scale]
    return generate_population(year, seed, n_junior, n_high, n_cand)


def generate(scale: str, year: int, seed: int) -> GeneratedData:
    if scale == "small":
        return generate_small(year)
    if scale in ("medium", "large"):
        return generate_large_scale(year, seed, scale)
    raise ValueError(f"未知档位: {scale}")
