"""基础数据导入模板生成。"""
from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font

from app.data_io.fields import TEMPLATE_COLUMNS, normalize_entity

# 表头保持前端模板列顺序，CSV 复用同一列定义。
CSV_MIME = "text/csv; charset=utf-8"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

FILENAME = {
    "schools": "schools",
    "candidates": "candidates",
    "plans": "plans",
    "quota_allocations": "quota_allocations",
    "qualifications": "qualifications",
    "volunteers": "volunteers",
}


def build_csv(entity: str) -> tuple[bytes, str]:
    key = normalize_entity(entity)
    header = ",".join(TEMPLATE_COLUMNS[key])
    # BOM 保证 Excel 正确识别 UTF-8 中文表头。
    return ("\ufeff" + header + "\r\n").encode("utf-8"), f"{FILENAME[key]}.csv"


def build_xlsx(entity: str) -> tuple[bytes, str]:
    key = normalize_entity(entity)
    wb = Workbook()
    ws = wb.active
    ws.title = key[:31]
    ws.append(list(TEMPLATE_COLUMNS[key]))
    for cell in ws[1]:
        cell.font = Font(bold=True)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue(), f"{FILENAME[key]}.xlsx"


def build_template(entity: str, fmt: str) -> tuple[bytes, str, str]:
    fmt = (fmt or "xlsx").lower()
    if fmt == "csv":
        data, name = build_csv(entity)
        return data, name, CSV_MIME
    if fmt == "xlsx":
        data, name = build_xlsx(entity)
        return data, name, XLSX_MIME
    raise ValueError(f"不支持的格式: {fmt}")
