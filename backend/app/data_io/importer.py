"""文件解析、逐行转换与带行号校验。

导入流程：解析文件为二维表 -> 表头校验 -> 逐行转换为内部字段（引用 code 解析为 id）
-> 单字段与跨行业务校验 -> 返回规范化记录与 {row, field, code, message} 错误。
"""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from openpyxl import load_workbook

from app.data_io.fields import INTERNAL_FIELD, TEMPLATE_COLUMNS, normalize_entity
from app.data_io.schemas import ImportIssue
from app.schemas.plan import BATCH_CATEGORY_MAP
from app.schemas.volunteer import BATCH_VOLUNTEER_LIMIT

MAX_SCORE = 810
ROW = "_row"


@dataclass
class ParsedImport:
    entity: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    issues: list[ImportIssue] = field(default_factory=list)


def issue(row: int, field_name: str, code: str, message: str) -> ImportIssue:
    return ImportIssue(row=row, field=field_name, code=code, message=message)


def parse_csv(content: bytes) -> list[list[str]]:
    text = content.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text))
    return [[str(cell).strip() for cell in row] for row in reader]


def parse_xlsx(content: bytes) -> list[list[str]]:
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    table: list[list[str]] = []
    for row in ws.iter_rows(values_only=True):
        if row is None or all(cell is None for cell in row):
            continue
        table.append(["" if cell is None else str(cell).strip() for cell in row])
    wb.close()
    return table


def read_table(filename: str, content: bytes) -> list[list[str]]:
    lower = (filename or "").lower()
    if lower.endswith(".xlsx"):
        return parse_xlsx(content)
    if lower.endswith(".csv"):
        return parse_csv(content)
    raise ValueError("INVALID_FORMAT:请选择 CSV 或 XLSX 文件")


def _to_int(value: str) -> int | None:
    s = str(value).strip()
    return int(s) if s.isdigit() else None


def _to_bool(value: str) -> bool:
    return str(value).strip().lower() in ("1", "true", "是", "yes", "y")


def _normalize_status(value: str) -> bool:
    # 统一转小写再比，兼容模板里的 true/false、pass、1/0、是/否。
    return str(value).strip().lower() in ("pass", "1", "true", "是", "yes", "y")


def _category(value: str) -> str | None:
    s = str(value).strip().upper()
    return {"SELF": "SELF_ENROLL", "QUOTA_POOL": "QUOTA"}.get(s, s or None)


@dataclass
class References:
    school_by_code: dict[str, int] = field(default_factory=dict)
    candidate_by_exam: dict[str, int] = field(default_factory=dict)
    pool_by_school: dict[int, int] = field(default_factory=dict)
    school_by_id: dict[int, str] = field(default_factory=dict)
    code_by_school_id: dict[int, str] = field(default_factory=dict)

    @classmethod
    def from_rows(cls, dataset: dict[str, list[dict[str, Any]]]) -> "References":
        ref = cls()
        for s in dataset.get("schools", []):
            if s.get("code"):
                ref.school_by_code[str(s["code"])] = s["id"]
                ref.code_by_school_id[s["id"]] = str(s["code"])
        for c in dataset.get("candidates", []):
            if c.get("exam_no"):
                ref.candidate_by_exam[str(c["exam_no"])] = c["id"]
        for p in dataset.get("plans", []):
            if p.get("batch") == 2 and p.get("school_id") not in ref.pool_by_school:
                ref.pool_by_school[p["school_id"]] = p["id"]
        return ref


INT_COLUMNS = {
    "unified_batch", "total_score", "tie_seq", "batch",
    "initial_quota", "control_line", "rank", "seq",
}


def parse_import(
    entity_raw: str,
    filename: str,
    content: bytes,
    dataset: dict[str, list[dict[str, Any]]],
) -> ParsedImport:
    key = normalize_entity(entity_raw)
    result = ParsedImport(entity=key)
    table = read_table(filename, content)
    if not table:
        result.issues.append(issue(1, "file", "EMPTY_FILE", "文件没有内容"))
        return result

    expected = TEMPLATE_COLUMNS[key]
    header = [str(h).strip() for h in table[0]]
    if header != list(expected):
        result.issues.append(
            issue(1, "header", "INVALID_HEADER", "请使用模板表头 " + ",".join(expected))
        )
        return result

    ref = References.from_rows(dataset)
    mapping = INTERNAL_FIELD.get(key, {})

    for index, raw_row in enumerate(table[1:], start=2):
        cells = list(raw_row) + [""] * len(expected)
        cells = [str(c).strip() for c in cells[: len(expected)]]
        if all(c == "" for c in cells):
            continue
        values = dict(zip(expected, cells))
        record: dict[str, Any] = {}
        row_ok = True

        for column in expected:
            raw = values.get(column, "")
            target = mapping.get(column, column)

            if column in INT_COLUMNS:
                if raw == "" and column in ("control_line", "rank", "unified_batch"):
                    record[target] = None
                    continue
                num = _to_int(raw)
                if num is None:
                    result.issues.append(issue(index, column, "INVALID_NUMBER", f"{column} 必须为整数"))
                    row_ok = False
                else:
                    record[target] = num
                continue

            if column == "self_recruit_flag":
                record[target] = _to_bool(raw)
                continue
            if column == "status":
                record[target] = _normalize_status(raw)
                continue
            if column == "category":
                record[target] = _category(raw)
                continue
            if column in ("school_code", "junior_code", "target_school_code"):
                sid = ref.school_by_code.get(raw)
                if sid is None:
                    result.issues.append(issue(index, column, "INVALID_SCHOOL_CODE", f"学校编号不存在: {raw}"))
                    row_ok = False
                else:
                    record[target] = sid
                    if key == "quota_allocations" and column == "school_code":
                        # 名额分配须落到该高中的第二批计划（QuotaAllocation.plan_id）。
                        plan_id = ref.pool_by_school.get(sid)
                        if plan_id is None:
                            result.issues.append(
                                issue(index, column, "INVALID_QUOTA_ALLOCATION", f"高中 {raw} 无第二批名额分配计划")
                            )
                            row_ok = False
                        else:
                            record["plan_id"] = plan_id
                continue
            if column == "exam_no":
                # candidates 表 exam_no 自身即考号；qualifications/volunteers 引用已有考生，
                # 经 INTERNAL_FIELD 映射到候选模型的 candidate_id。
                if key == "candidates":
                    if raw == "":
                        result.issues.append(issue(index, column, "EMPTY_FIELD", "考号不能为空"))
                        row_ok = False
                    record[target] = raw
                else:
                    cid = ref.candidate_by_exam.get(raw)
                    if cid is None:
                        result.issues.append(issue(index, column, "INVALID_EXAM_NO", f"考生编号不存在: {raw}"))
                        row_ok = False
                    else:
                        record[target] = cid
                continue
            if column in ("code", "name"):
                if raw == "":
                    result.issues.append(issue(index, column, "EMPTY_FIELD", f"{column} 不能为空"))
                    row_ok = False
                record[target] = raw
                continue
            record[target] = raw

        _refine_record(key, record, index, result.issues)
        if row_ok:
            record[ROW] = index
            result.rows.append(record)

    if not result.rows and not result.issues:
        result.issues.append(issue(1, "file", "EMPTY_FILE", "文件没有数据行"))
    return result


def _refine_record(key: str, record: dict[str, Any], index: int, issues: list[ImportIssue]) -> None:
    """单记录内的字段规范化与枚举校验。"""
    if key == "schools":
        stype = str(record.get("school_type", "")).upper()
        if stype not in ("HIGH", "JUNIOR"):
            issues.append(issue(index, "type", "INVALID_SCHOOL_TYPE", "学校类型须为 HIGH 或 JUNIOR"))
            return
        record["school_type"] = stype
        if stype == "HIGH":
            if record.get("unified_batch") not in (3, 4):
                issues.append(issue(index, "unified_batch", "INVALID_SCHOOL", "高中统招批次须为 3 或 4"))
            else:
                record["high_school_tier"] = (
                    "DEMONSTRATION" if record.get("unified_batch") == 3 else "REGULAR"
                )
        else:
            record["unified_batch"] = None
            record["high_school_tier"] = None

    if key == "candidates":
        score = record.get("total_score")
        if score is not None and not (0 <= score <= MAX_SCORE):
            issues.append(issue(index, "total_score", "INVALID_SCORE", f"总分须在 0..{MAX_SCORE}"))
        tie = record.get("tie_rank")
        if tie is not None and tie < 1:
            issues.append(issue(index, "tie_seq", "INVALID_TIE_RANK", "同分序号须 >= 1"))

    if key == "plans":
        batch = record.get("batch")
        if batch not in BATCH_CATEGORY_MAP:
            issues.append(issue(index, "batch", "INVALID_PLAN_COMBINATION", "批次须为 1..4"))
        else:
            expected = BATCH_CATEGORY_MAP[batch]
            if record.get("category") and record["category"] != expected:
                issues.append(
                    issue(index, "category", "INVALID_PLAN_COMBINATION", f"批次 {batch} 类别应为 {expected}")
                )
            record["category"] = expected
        quota = record.get("initial_quota")
        if quota is not None and quota < 0:
            issues.append(issue(index, "initial_quota", "INVALID_QUOTA", "初始名额不能为负"))

    if key == "volunteers":
        batch = record.get("batch")
        seq = record.get("vol_order")
        if batch in BATCH_VOLUNTEER_LIMIT and seq is not None:
            limit = BATCH_VOLUNTEER_LIMIT[batch]
            if not (1 <= seq <= limit):
                issues.append(
                    issue(index, "seq", "VOLUNTEER_LIMIT_EXCEEDED", f"第 {batch} 批志愿序号应在 1..{limit}")
                )

    if key == "quota_allocations":
        quota = record.get("initial_quota")
        if quota is not None and quota < 0:
            issues.append(issue(index, "initial_quota", "INVALID_QUOTA", "名额不能为负"))
