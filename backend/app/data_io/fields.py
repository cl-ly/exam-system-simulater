"""6 类基础数据的模板列、别名与引用字段。"""
from __future__ import annotations

TEMPLATE_COLUMNS: dict[str, tuple[str, ...]] = {
    "schools": ("code", "name", "type", "unified_batch", "self_recruit_flag"),
    "candidates": ("exam_no", "name", "junior_code", "total_score", "tie_seq"),
    "plans": ("school_code", "batch", "category", "initial_quota", "control_line"),
    "quota_allocations": ("school_code", "junior_code", "initial_quota"),
    "qualifications": ("exam_no", "school_code", "status", "rank"),
    "volunteers": ("exam_no", "batch", "seq", "target_school_code"),
}

ENTITY_ALIASES: dict[str, str] = {
    "school": "schools",
    "candidate": "candidates",
    "plan": "plans",
    "quota-allocation": "quota_allocations",
    "quota_allocation": "quota_allocations",
    "qualification": "qualifications",
    "volunteer": "volunteers",
}


def normalize_entity(raw: str) -> str:
    key = (raw or "").strip().replace("-", "_")
    key = ENTITY_ALIASES.get(key, key)
    if key not in TEMPLATE_COLUMNS:
        raise ValueError(f"未知实体: {raw}")
    return key


# 模板列 -> 模型/校验内部字段
INTERNAL_FIELD: dict[str, dict[str, str]] = {
    "schools": {
        "type": "school_type",
    },
    "candidates": {
        "junior_code": "junior_id",
        "tie_seq": "tie_rank",
    },
    "plans": {
        "school_code": "school_id",
    },
    "quota_allocations": {
        "school_code": "school_id",
        "junior_code": "junior_id",
    },
    "qualifications": {
        "exam_no": "candidate_id",
        "school_code": "school_id",
        "status": "qualified",
        "rank": "assess_rank",
    },
    "volunteers": {
        "exam_no": "candidate_id",
        "seq": "vol_order",
        "target_school_code": "target_school_id",
    },
}
