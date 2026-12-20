"""data_io 接口的请求与响应模型。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Scale = Literal["small", "medium", "large"]


class ImportResult(BaseModel):
    entity: str
    imported: int
    message: str
    total: int


class GenerateRequest(BaseModel):
    scale: Scale = "small"
    seed: int = Field(default=2026, ge=1, le=999999)
    year: int = Field(default=2026, ge=2000, le=2100)
    persist: bool = Field(default=True, description="是否写入数据库；false 仅返回摘要")


class GenerateSummary(BaseModel):
    schools: int
    high_schools: int
    junior_schools: int
    candidates: int
    plans: int
    quota_allocations: int
    qualifications: int
    volunteers: int


class GenerateResult(BaseModel):
    scale: Scale
    seed: int
    year: int
    data_hash: str
    summary: GenerateSummary
    persisted: bool


class InversionItem(BaseModel):
    school_id: int
    school_code: str
    school_name: str
    batch: int
    quota_min_score: int
    unified_min_score: int
    gap: int


class InversionSummary(BaseModel):
    run_id: int
    total_pairs: int
    inverted_count: int
    items: list[InversionItem]


class ExportFormat(BaseModel):
    format: Literal["xlsx", "csv"] = "xlsx"


# 导入错误行：与前端 {row, field, code, message} 契约一致
class ImportIssue(BaseModel):
    row: int
    field: str
    code: str
    message: str
