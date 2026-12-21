"""运行结果导出：流式 xlsx 与 UTF-8 BOM csv。"""
from __future__ import annotations

import csv
import io
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_MIME = "text/csv; charset=utf-8"


def build_xlsx(sections: dict[str, list[list[Any]]]) -> bytes:
    wb = Workbook(write_only=True)
    bold = Font(bold=True)
    for name, rows in sections.items():
        ws = wb.create_sheet(title=name[:31])
        for idx, row in enumerate(rows):
            if idx == 0:
                cells = []
                for val in row:
                    cell = WriteOnlyCell(ws, value=val)
                    cell.font = bold
                    cells.append(cell)
                ws.append(cells)
            else:
                ws.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_csv(sections: dict[str, list[list[Any]]]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    for name, rows in sections.items():
        writer.writerow([f"# {name}"])
        for row in rows:
            writer.writerow(list(row))
        writer.writerow([])
    return ("\ufeff" + out.getvalue()).encode("utf-8")


def build_export(sections: dict[str, list[list[Any]]], fmt: str) -> tuple[bytes, str, str]:
    fmt = (fmt or "xlsx").lower()
    if fmt == "xlsx":
        return build_xlsx(sections), XLSX_MIME, "xlsx"
    if fmt == "csv":
        return build_csv(sections), CSV_MIME, "csv"
    raise ValueError(f"不支持的格式: {fmt}")
