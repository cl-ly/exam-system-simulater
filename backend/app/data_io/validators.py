"""导入跨行与跨表校验。"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.data_io.importer import ROW, issue
from app.data_io.schemas import ImportIssue


def validate_rows(
    entity: str,
    imported: list[dict[str, Any]],
    dataset: dict[str, list[dict[str, Any]]],
) -> list[ImportIssue]:
    if not imported:
        return []
    checker = {
        "schools": _check_schools,
        "candidates": _check_candidates,
        "plans": _check_plans,
        "quota_allocations": _check_quota,
        "qualifications": _check_qualifications,
        "volunteers": _check_volunteers,
    }.get(entity)
    if checker is None:
        return []
    return checker(imported, dataset)


def _new_only(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if ROW in r]


def _check_schools(rows: list[dict[str, Any]], ds: dict[str, Any]) -> list[ImportIssue]:
    codes: dict[str, int | None] = {}
    for s in ds.get("schools", []):
        if s.get("code"):
            codes[str(s["code"])] = None
    out: list[ImportIssue] = []
    for r in _new_only(rows):
        code = str(r.get("code", ""))
        if code in codes:
            out.append(issue(r[ROW], "code", "DUPLICATE_SCHOOL_CODE", f"学校编号重复: {code}"))
        codes[code] = r.get(ROW)
    return out


def _check_candidates(rows: list[dict[str, Any]], ds: dict[str, Any]) -> list[ImportIssue]:
    out: list[ImportIssue] = []
    exam_seen: dict[str, int | None] = {}
    tie_seen: dict[tuple[int, int], int | None] = {}
    for c in ds.get("candidates", []):
        if c.get("exam_no"):
            exam_seen[str(c["exam_no"])] = None
        if isinstance(c.get("total_score"), int) and isinstance(c.get("tie_rank"), int):
            tie_seen[(c["total_score"], c["tie_rank"])] = None

    valid_juniors = {s.get("id") for s in ds.get("schools", []) if s.get("school_type") == "JUNIOR"}
    for r in _new_only(rows):
        exam = str(r.get("exam_no", ""))
        if exam in exam_seen:
            out.append(issue(r[ROW], "exam_no", "DUPLICATE_CANDIDATE", f"考生编号重复: {exam}"))
        exam_seen[exam] = r[ROW]

        if r.get("junior_id") not in valid_juniors:
            out.append(issue(r[ROW], "junior_code", "INVALID_JUNIOR_SCHOOL", "所属初中无效"))

        score, tie = r.get("total_score"), r.get("tie_rank")
        if isinstance(score, int) and isinstance(tie, int):
            key = (score, tie)
            if key in tie_seen:
                out.append(
                    issue(
                        r[ROW],
                        "tie_seq",
                        "DUPLICATE_TIE_RANK",
                        f"同分序号冲突: 总分 {score} 的同分序号 {tie} 已存在",
                    )
                )
            tie_seen[key] = r[ROW]
    return out


def _check_plans(rows: list[dict[str, Any]], ds: dict[str, Any]) -> list[ImportIssue]:
    out: list[ImportIssue] = []
    school_batches = {(p.get("school_id"), p.get("batch")) for p in ds.get("plans", [])}
    high_by_batch = {
        s.get("id"): s.get("unified_batch")
        for s in ds.get("schools", [])
        if s.get("school_type") == "HIGH"
    }
    for r in _new_only(rows):
        school_id = r.get("school_id")
        if school_id not in high_by_batch:
            out.append(issue(r[ROW], "school_code", "INVALID_SCHOOL_TYPE", "计划目标必须为高中"))
            continue
        sb = (school_id, r.get("batch"))
        if sb in school_batches:
            out.append(issue(r[ROW], "batch", "DUPLICATE_PLAN", "同一学校同一批次计划重复"))
        school_batches.add(sb)

        ub = high_by_batch.get(school_id)
        batch = r.get("batch")
        if ub == 4 and batch in (1, 2, 3):
            out.append(issue(r[ROW], "batch", "INVALID_PLAN_COMBINATION", "第四批高中不得设置一至三批计划"))
        if ub == 3 and batch == 4:
            out.append(issue(r[ROW], "batch", "INVALID_PLAN_COMBINATION", "第三批高中不得设置第四批计划"))
    return out


def _check_quota(rows: list[dict[str, Any]], ds: dict[str, Any]) -> list[ImportIssue]:
    out: list[ImportIssue] = []
    pair_seen = {(q.get("plan_id"), q.get("junior_id")) for q in ds.get("quota_allocations", [])}
    allocated: dict[Any, int] = defaultdict(int)
    for q in ds.get("quota_allocations", []):
        if isinstance(q.get("initial_quota"), int):
            allocated[q.get("plan_id")] += q["initial_quota"]

    valid_juniors = {s.get("id") for s in ds.get("schools", []) if s.get("school_type") == "JUNIOR"}
    plans = {p.get("id"): p for p in ds.get("plans", [])}
    for r in _new_only(rows):
        if r.get("junior_id") not in valid_juniors:
            out.append(issue(r[ROW], "junior_code", "INVALID_JUNIOR_SCHOOL", "分配目标必须为初中"))
        pair = (r.get("plan_id"), r.get("junior_id"))
        if pair in pair_seen:
            out.append(issue(r[ROW], "junior_code", "DUPLICATE_QUOTA_ALLOCATION", "同一计划对初中的名额重复"))
        pair_seen.add(pair)
        pool = plans.get(r.get("plan_id"))
        if pool is None or pool.get("batch") != 2:
            out.append(issue(r[ROW], "school_code", "INVALID_QUOTA_ALLOCATION", "名额分配须关联第二批计划"))
        elif isinstance(r.get("initial_quota"), int):
            allocated[r["plan_id"]] += r["initial_quota"]
            if allocated[r["plan_id"]] > pool.get("initial_quota", 0):
                out.append(
                    issue(
                        r[ROW],
                        "initial_quota",
                        "QUOTA_EXCEEDS_POOL",
                        f"名额分配之和超过计划总名额 {pool.get('initial_quota', 0)}",
                    )
                )
    return out


def _check_qualifications(rows: list[dict[str, Any]], ds: dict[str, Any]) -> list[ImportIssue]:
    out: list[ImportIssue] = []
    cand_school = {(q.get("candidate_id"), q.get("school_id")) for q in ds.get("qualifications", [])}
    school_rank = {
        (q.get("school_id"), q["assess_rank"])
        for q in ds.get("qualifications", [])
        if q.get("qualified") and isinstance(q.get("assess_rank"), int)
    }
    batch1_schools = {p.get("school_id") for p in ds.get("plans", []) if p.get("batch") == 1}
    high_schools = {s.get("id") for s in ds.get("schools", []) if s.get("school_type") == "HIGH"}
    for r in _new_only(rows):
        sid = r.get("school_id")
        if sid not in high_schools or sid not in batch1_schools:
            out.append(issue(r[ROW], "school_code", "INVALID_QUALIFICATION", "该高中无第一批自主招生计划"))
        cs = (r.get("candidate_id"), sid)
        if cs in cand_school:
            out.append(issue(r[ROW], "school_code", "DUPLICATE_QUALIFICATION", "考生自招资格重复"))
        cand_school.add(cs)
        if r.get("qualified") and isinstance(r.get("assess_rank"), int):
            sr = (sid, r["assess_rank"])
            if sr in school_rank:
                out.append(issue(r[ROW], "rank", "DUPLICATE_ASSESS_RANK", "校内考核排名重复"))
            school_rank.add(sr)
        elif r.get("qualified") and r.get("assess_rank") is None:
            out.append(issue(r[ROW], "rank", "INVALID_QUALIFICATION", "通过自招须提供考核排名"))
    return out


def _check_volunteers(rows: list[dict[str, Any]], ds: dict[str, Any]) -> list[ImportIssue]:
    out: list[ImportIssue] = []
    orders: dict[tuple[Any, int], list[int]] = defaultdict(list)
    schools_by_batch = {(p.get("school_id"), p.get("batch")) for p in ds.get("plans", [])}
    school_seen: dict[tuple[Any, int], set[Any]] = defaultdict(set)
    for v in ds.get("volunteers", []):
        key = (v.get("candidate_id"), v.get("batch"))
        if isinstance(v.get("vol_order"), int):
            orders[key].append(v["vol_order"])
        school_seen[key].add(v.get("target_school_id"))

    new_rows = _new_only(rows)
    touched_keys: set[tuple[Any, int]] = set()
    first_row: dict[tuple[Any, int], int] = {}
    for r in new_rows:
        key = (r.get("candidate_id"), r.get("batch"))
        touched_keys.add(key)
        first_row.setdefault(key, r[ROW])
        seq = r.get("vol_order")
        if isinstance(seq, int):
            orders[key].append(seq)
        target = r.get("target_school_id")
        if (target, r.get("batch")) not in schools_by_batch:
            out.append(issue(r[ROW], "target_school_code", "INVALID_VOLUNTEER_PLAN", "目标高中该批次无招生计划"))
        if target in school_seen[key]:
            out.append(issue(r[ROW], "target_school_code", "DUPLICATE_VOLUNTEER", "同批次重复填报同一高中"))
        school_seen[key].add(target)

    for key in touched_keys:
        seqs = orders[key]
        row = first_row.get(key, 1)
        if len(seqs) != len(set(seqs)):
            out.append(issue(row, "seq", "DUPLICATE_VOLUNTEER_ORDER", "同批次志愿序号重复"))
        elif seqs and sorted(seqs) != list(range(1, len(seqs) + 1)):
            out.append(issue(row, "seq", "VOLUNTEER_ORDER_GAP", f"志愿序号不连续: {sorted(seqs)}"))
    return out
