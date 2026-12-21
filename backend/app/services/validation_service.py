from collections import defaultdict
from typing import Any

from app.services.engine_port import SnapshotDataset
from app.schemas.common import ValidationIssue
from app.schemas.plan import BATCH_CATEGORY_MAP
from app.schemas.run import RuleParamsIn, ValidateResponse, ValidateSummary
from app.schemas.volunteer import BATCH_VOLUNTEER_LIMIT


def _school_type(school: dict[str, Any]) -> Any:
    st = school.get("school_type")
    return st if st is not None else school.get("type")


def validate_dataset(
    dataset: SnapshotDataset,
    rule_params: RuleParamsIn,
    max_total_score: int = 810,
) -> ValidateResponse:
    errors: list[ValidationIssue] = []

    def add_error(entity: str, record_id: str | int | None, field: str, code: str, message: str) -> None:
        errors.append(
            ValidationIssue(
                entity=entity,
                record_id=record_id,
                field=field,
                code=code,
                message=message,
            )
        )

    for entity in ("schools", "candidates", "plans"):
        if not getattr(dataset, entity):
            add_error(entity, None, entity, "EMPTY_DATASET", f"运行所需数据为空: {entity}")
    for entity in ("schools", "candidates", "plans", "quota_allocations",
                   "qualifications", "volunteers"):
        seen_ids = set()
        for row in getattr(dataset, entity):
            key = row.get("id")
            if type(key) is not int or key <= 0 or key in seen_ids:
                add_error(entity, None, "id", "INVALID_ID", "主键必须是唯一正整数")
            else:
                seen_ids.add(key)

    # 1. Rule params
    if rule_params.L < 0 or rule_params.L > max_total_score:
        add_error("rule_params", None, "L", "INVALID_RULE_PARAMS", f"最低控制线 L 超出范围 [0, {max_total_score}]")
    if rule_params.delta <= 0:
        add_error("rule_params", None, "delta", "INVALID_RULE_PARAMS", "梯度间隔 delta 必须大于 0")
    if rule_params.g1_mode == "FIXED":
        if rule_params.G1 is None:
            add_error("rule_params", None, "G1", "INVALID_RULE_PARAMS", "FIXED 模式必须指定 G1")
        elif rule_params.G1 < rule_params.L:
            add_error("rule_params", None, "G1", "INVALID_RULE_PARAMS", "第一梯度线 G1 不得低于最低控制线 L")
        elif rule_params.G1 > max_total_score:
            add_error("rule_params", None, "G1", "INVALID_RULE_PARAMS", f"第一梯度线 G1 超出上限 {max_total_score}")

    # 2. Schools
    schools_by_id: dict[Any, dict[str, Any]] = {}
    school_codes: set[str] = set()
    high_school_count = 0
    junior_school_count = 0

    for idx, s in enumerate(dataset.schools):
        sid = s.get("id", idx)
        code = s.get("code")
        stype = _school_type(s)
        unified_batch = s.get("unified_batch")
        flag = s.get("self_recruit_flag")

        if not code:
            add_error("school", sid, "code", "INVALID_SCHOOL", "学校编号不能为空")
        elif code in school_codes:
            add_error("school", sid, "code", "DUPLICATE_SCHOOL_CODE", f"学校编号重复: {code}")
        else:
            school_codes.add(code)

        if not str(s.get("name", "")).strip():
            add_error("school", sid, "name", "MISSING_NAME", "学校名称不能为空")
        if flag not in (True, False, None):
            add_error("school", sid, "self_recruit_flag", "INVALID_SCHOOL", "自招标记必须为布尔值")
        if flag is True and unified_batch != 3:
            add_error("school", sid, "self_recruit_flag", "INVALID_SELF", "只有第三批高中可设置自招")

        if stype not in ("HIGH", "JUNIOR"):
            add_error("school", sid, "school_type", "INVALID_SCHOOL", f"非法学校类型: {stype}")
        elif stype == "HIGH":
            high_school_count += 1
            if unified_batch not in (3, 4):
                add_error("school", sid, "unified_batch", "INVALID_SCHOOL", "高中 unified_batch 必须为 3 或 4")
        else:
            junior_school_count += 1
            if unified_batch is not None:
                add_error("school", sid, "unified_batch", "INVALID_SCHOOL", "初中不应设置 unified_batch")

        schools_by_id[sid] = s

    # 3. Candidates
    candidates_by_id: dict[Any, dict[str, Any]] = {}
    seen_exam_nos: set[str] = set()
    seen_score_tie: dict[tuple[int, int], Any] = {}

    for idx, c in enumerate(dataset.candidates):
        cid = c.get("id", idx)
        exam_no = c.get("exam_no")
        junior_id = c.get("junior_id")
        score = c.get("total_score")
        tie_rank = c.get("tie_rank")
        if tie_rank is None:
            tie_rank = c.get("tie_seq")

        if not exam_no:
            add_error("candidate", cid, "exam_no", "INVALID_CANDIDATE", "考生编号不能为空")
        elif exam_no in seen_exam_nos:
            add_error("candidate", cid, "exam_no", "DUPLICATE_CANDIDATE", f"考生编号重复: {exam_no}")
        else:
            seen_exam_nos.add(exam_no)
        if not str(c.get("name", "")).strip():
            add_error("candidate", cid, "name", "MISSING_NAME", "考生姓名不能为空")

        junior = schools_by_id.get(junior_id)
        if junior is None or _school_type(junior) != "JUNIOR":
            add_error("candidate", cid, "junior_id", "INVALID_JUNIOR_SCHOOL", f"所属初中无效: {junior_id}")

        score_valid = isinstance(score, int) and not isinstance(score, bool) and 0 <= score <= max_total_score
        if not score_valid:
            add_error("candidate", cid, "total_score", "INVALID_SCORE", f"非法总分: {score} (允许 0..{max_total_score})")

        tie_valid = isinstance(tie_rank, int) and not isinstance(tie_rank, bool) and tie_rank >= 1
        if not tie_valid:
            add_error("candidate", cid, "tie_rank", "INVALID_TIE_RANK", f"非法同分序号: {tie_rank}")

        if score_valid and tie_valid:
            key = (score, tie_rank)
            if key in seen_score_tie:
                add_error(
                    "candidate",
                    cid,
                    "tie_rank",
                    "DUPLICATE_TIE_RANK",
                    f"同分序号冲突: 总分 {score} 的同分序号 {tie_rank} 已被考生 {seen_score_tie[key]} 占用",
                )
            else:
                seen_score_tie[key] = cid

        candidates_by_id[cid] = c

    # 4. Plans
    plans_by_id: dict[Any, dict[str, Any]] = {}
    plans_by_school_batches: dict[Any, set[int]] = defaultdict(set)
    seen_school_batch: set[tuple[Any, Any]] = set()

    for idx, p in enumerate(dataset.plans):
        pid = p.get("id", idx)
        school_id = p.get("school_id")
        batch = p.get("batch")
        category = p.get("category")
        category = {"SELF": "SELF_ENROLL", "QUOTA_POOL": "QUOTA"}.get(category, category)
        quota = p.get("initial_quota")
        control_line = p.get("control_line")

        school = schools_by_id.get(school_id)
        if school is None or _school_type(school) != "HIGH":
            add_error("plan", pid, "school_id", "INVALID_PLAN_COMBINATION", f"计划关联高中无效: {school_id}")
        if batch not in (1, 2, 3, 4):
            add_error("plan", pid, "batch", "INVALID_PLAN_COMBINATION", f"非法批次: {batch}")
        else:
            expected_cat = BATCH_CATEGORY_MAP[batch]
            if category is not None and category != expected_cat:
                add_error(
                    "plan",
                    pid,
                    "category",
                    "INVALID_PLAN_COMBINATION",
                    f"批次 {batch} 计划类别应为 {expected_cat}，实际为 {category}",
                )
            sb_key = (school_id, batch)
            if sb_key in seen_school_batch:
                add_error(
                    "plan",
                    pid,
                    "batch",
                    "DUPLICATE_PLAN",
                    f"学校 {school_id} 在第 {batch} 批存在重复计划",
                )
            else:
                seen_school_batch.add(sb_key)
                plans_by_school_batches[school_id].add(batch)

            if (batch == 1 and school is not None
                    and school.get("self_recruit_flag") is False):
                add_error(
                    "plan",
                    pid,
                    "batch",
                    "INVALID_PLAN_COMBINATION",
                    f"高中 {school_id} 未设置自招资格，不能设置第一批自招计划",
                )

            if school is not None and _school_type(school) == "HIGH":
                ub = school.get("unified_batch")
                if ub == 4 and batch in (1, 2, 3):
                    add_error(
                        "plan",
                        pid,
                        "batch",
                        "INVALID_PLAN_COMBINATION",
                        f"第四批高中 {school_id} 不允许设置第 {batch} 批计划",
                    )
                if ub == 3 and batch == 4:
                    add_error(
                        "plan",
                        pid,
                        "batch",
                        "INVALID_PLAN_COMBINATION",
                        f"第三批高中 {school_id} 不允许设置第四批计划",
                    )

        if not (isinstance(quota, int) and not isinstance(quota, bool) and quota >= 0):
            add_error("plan", pid, "initial_quota", "INVALID_QUOTA", f"初始名额非法: {quota}")

        if control_line is not None:
            if not (isinstance(control_line, int) and not isinstance(control_line, bool) and 0 <= control_line <= max_total_score):
                add_error("plan", pid, "control_line", "INVALID_CONTROL_LINE", f"计划控制线非法: {control_line}")
            elif control_line < rule_params.L:
                add_error(
                    "plan",
                    pid,
                    "control_line",
                    "CONTROL_LINE_BELOW_L",
                    f"计划控制线 {control_line} 不得低于全市最低控制线 {rule_params.L}",
                )

        plans_by_id[pid] = p

    for school_id, batches in plans_by_school_batches.items():
        if 3 in batches and 4 in batches:
            add_error(
                "plan",
                school_id,
                "batch",
                "INVALID_PLAN_COMBINATION",
                f"高中 {school_id} 不能同时设置第三批与第四批统招计划",
            )
        if (1 in batches or 2 in batches) and 3 not in batches:
            add_error(
                "plan",
                school_id,
                "batch",
                "INVALID_PLAN_COMBINATION",
                f"高中 {school_id} 存在一/二批计划但缺少第三批统招计划，无法承接余额结转",
            )

    # 5. Quota allocations
    alloc_sum_by_plan: dict[Any, int] = defaultdict(int)
    seen_plan_junior: set[tuple[Any, Any]] = set()

    for idx, qa in enumerate(dataset.quota_allocations):
        qaid = qa.get("id", idx)
        plan_id = qa.get("plan_id")
        school_id = qa.get("school_id")
        junior_id = qa.get("junior_id")
        quota = qa.get("initial_quota")

        plan = plans_by_id.get(plan_id)
        if plan is None:
            add_error("quota_allocation", qaid, "plan_id", "INVALID_QUOTA_ALLOCATION", f"关联计划不存在: {plan_id}")
        elif plan.get("batch") != 2:
            add_error("quota_allocation", qaid, "plan_id", "INVALID_QUOTA_ALLOCATION", "名额分配仅允许关联第二批计划")
        elif school_id is not None and school_id != plan.get("school_id"):
            add_error("quota_allocation", qaid, "school_id", "INVALID_QUOTA_ALLOCATION", "名额分配 school_id 与计划不一致")

        junior = schools_by_id.get(junior_id)
        if junior is None or _school_type(junior) != "JUNIOR":
            add_error("quota_allocation", qaid, "junior_id", "INVALID_QUOTA_ALLOCATION", f"关联初中无效: {junior_id}")

        pj_key = (plan_id, junior_id)
        if pj_key in seen_plan_junior:
            add_error("quota_allocation", qaid, "junior_id", "DUPLICATE_QUOTA_ALLOCATION", f"计划 {plan_id} 对初中 {junior_id} 重复分配")
        else:
            seen_plan_junior.add(pj_key)

        if not (isinstance(quota, int) and not isinstance(quota, bool) and quota >= 1):
            add_error("quota_allocation", qaid, "initial_quota", "INVALID_QUOTA", f"名额分配数应为正整数: {quota}")
        else:
            alloc_sum_by_plan[plan_id] += quota

    for plan_id, total_alloc in alloc_sum_by_plan.items():
        plan = plans_by_id.get(plan_id)
        if plan is not None and isinstance(plan.get("initial_quota"), int):
            if total_alloc > plan["initial_quota"]:
                add_error(
                    "quota_allocation",
                    plan_id,
                    "initial_quota",
                    "QUOTA_EXCEEDS_POOL",
                    f"计划 {plan_id} 初中分配名额之和 ({total_alloc}) 超过第二批总名额 ({plan['initial_quota']})",
                )

    # 6. Qualifications
    seen_qual_cand_school: set[tuple[Any, Any]] = set()
    seen_qual_school_rank: set[tuple[Any, int]] = set()

    for idx, q in enumerate(dataset.qualifications):
        qid = q.get("id", idx)
        cand_id = q.get("candidate_id")
        school_id = q.get("school_id")
        if 1 not in plans_by_school_batches.get(school_id, set()):
            add_error("qualification", qid, "school_id", "INVALID_QUALIFICATION", "缺少对应学校的第一批自招计划")
        qualified = q.get("qualified")
        if qualified is None and q.get("status") in ("PASS", "FAIL"):
            qualified = q.get("status") == "PASS"
        if not isinstance(qualified, bool):
            add_error("qualification", qid, "qualified", "INVALID_QUALIFICATION", "资格状态须为布尔值")
        rank = q.get("assess_rank")
        if rank is None:
            rank = q.get("rank")

        if cand_id not in candidates_by_id:
            add_error("qualification", qid, "candidate_id", "INVALID_QUALIFICATION", f"考生不存在: {cand_id}")

        school = schools_by_id.get(school_id)
        if school is None or _school_type(school) != "HIGH" or school.get("unified_batch") != 3:
            add_error("qualification", qid, "school_id", "INVALID_QUALIFICATION", f"学校 {school_id} 不具备第一批自招资格")

        cs_key = (cand_id, school_id)
        if cs_key in seen_qual_cand_school:
            add_error("qualification", qid, "school_id", "DUPLICATE_QUALIFICATION", f"考生 {cand_id} 在学校 {school_id} 的自招资格重复")
        else:
            seen_qual_cand_school.add(cs_key)

        if qualified is True:
            if not (isinstance(rank, int) and not isinstance(rank, bool) and rank >= 1):
                add_error("qualification", qid, "assess_rank", "INVALID_QUALIFICATION", "合格考生必须提供正整数校内考核排名")
            else:
                sr_key = (school_id, rank)
                if sr_key in seen_qual_school_rank:
                    add_error(
                        "qualification",
                        qid,
                        "assess_rank",
                        "DUPLICATE_ASSESS_RANK",
                        f"学校 {school_id} 校内考核排名 {rank} 重复",
                    )
                else:
                    seen_qual_school_rank.add(sr_key)
        elif rank is not None and not (isinstance(rank, int) and not isinstance(rank, bool) and rank >= 1):
            add_error("qualification", qid, "assess_rank", "INVALID_QUALIFICATION", f"考核排名非法: {rank}")

    # 7. Volunteers
    vols_by_cand_batch: dict[tuple[Any, int], list[dict[str, Any]]] = defaultdict(list)

    for idx, v in enumerate(dataset.volunteers):
        vid = v.get("id", idx)
        cand_id = v.get("candidate_id")
        batch = v.get("batch")
        vol_order = v.get("vol_order")
        if vol_order is None:
            vol_order = v.get("seq")
        target_school_id = v.get("target_school_id")

        if cand_id not in candidates_by_id:
            add_error("volunteer", vid, "candidate_id", "INVALID_VOLUNTEER", f"考生不存在: {cand_id}")

        if batch not in (1, 2, 3, 4):
            add_error("volunteer", vid, "batch", "INVALID_VOLUNTEER", f"非法志愿批次: {batch}")
            continue

        limit = BATCH_VOLUNTEER_LIMIT[batch]
        if not (isinstance(vol_order, int) and not isinstance(vol_order, bool) and 1 <= vol_order <= limit):
            add_error(
                "volunteer",
                vid,
                "vol_order",
                "VOLUNTEER_LIMIT_EXCEEDED",
                f"第 {batch} 批志愿序号 {vol_order} 超出允许范围 1..{limit}",
            )

        target = schools_by_id.get(target_school_id)
        if target is None or _school_type(target) != "HIGH":
            add_error("volunteer", vid, "target_school_id", "INVALID_TARGET_SCHOOL", f"目标高中无效: {target_school_id}")
        elif (target_school_id, batch) not in seen_school_batch:
            add_error(
                "volunteer",
                vid,
                "target_school_id",
                "INVALID_VOLUNTEER_PLAN",
                f"目标高中 {target_school_id} 在第 {batch} 批无招生计划",
            )

        vols_by_cand_batch[(cand_id, batch)].append(v)

    for (cand_id, batch), vlist in vols_by_cand_batch.items():
        seen_schools: set[Any] = set()
        orders: list[int] = []
        for v in vlist:
            vid = v.get("id")
            sid = v.get("target_school_id")
            vo = v.get("vol_order")
            if vo is None:
                vo = v.get("seq")
            if sid in seen_schools:
                add_error(
                    "volunteer",
                    vid,
                    "target_school_id",
                    "DUPLICATE_VOLUNTEER",
                    f"考生 {cand_id} 第 {batch} 批重复填报高中 {sid}",
                )
            else:
                seen_schools.add(sid)
            if isinstance(vo, int) and not isinstance(vo, bool):
                orders.append(vo)

        if len(orders) != len(set(orders)):
            add_error(
                "volunteer",
                cand_id,
                "vol_order",
                "DUPLICATE_VOLUNTEER_ORDER",
                f"考生 {cand_id} 第 {batch} 批存在重复志愿序号",
            )
        elif orders and sorted(orders) != list(range(1, len(orders) + 1)):
            add_error(
                "volunteer",
                cand_id,
                "vol_order",
                "VOLUNTEER_ORDER_GAP",
                f"考生 {cand_id} 第 {batch} 批志愿序号不连续: {sorted(orders)}",
            )

    summary = ValidateSummary(
        schools=len(dataset.schools),
        high_schools=high_school_count,
        junior_schools=junior_school_count,
        candidates=len(dataset.candidates),
        plans=len(dataset.plans),
        quota_allocations=len(dataset.quota_allocations),
        qualifications=len(dataset.qualifications),
        volunteers=len(dataset.volunteers),
    )
    return ValidateResponse(valid=len(errors) == 0, errors=errors, summary=summary)
