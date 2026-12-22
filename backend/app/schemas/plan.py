from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from app.schemas.common import UpdatePayload

PlanCategory = Literal["SELF_ENROLL", "QUOTA", "UNIFIED"]
BATCH_CATEGORY_MAP: dict[int, PlanCategory] = {
    1: "SELF_ENROLL",
    2: "QUOTA",
    3: "UNIFIED",
    4: "UNIFIED",
}



class PlanCategoryInput(BaseModel):
    @field_validator('category', check_fields=False, mode='before', json_schema_input_type=Literal['SELF', 'QUOTA_POOL', 'UNIFIED', 'SELF_ENROLL', 'QUOTA'] | None)
    @classmethod
    def normalize_category(cls, value):
        return {'SELF': 'SELF_ENROLL', 'QUOTA_POOL': 'QUOTA'}.get(value, value) if isinstance(value, str) else value


class PlanCreate(PlanCategoryInput):
    year: int = Field(default=2026, ge=2000, le=2100)
    school_id: int = Field(gt=0)
    batch: Literal[1, 2, 3, 4]
    category: PlanCategory | None = None
    initial_quota: int = Field(ge=0)
    control_line: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_category(self) -> "PlanCreate":
        expected = BATCH_CATEGORY_MAP[self.batch]
        if self.category is None:
            self.category = expected
        elif self.category != expected:
            raise ValueError(f"批次 {self.batch} 的计划类别必须为 {expected}")
        return self


class PlanUpdate(PlanCategoryInput, UpdatePayload):
    nullable_fields = frozenset({"control_line"})
    school_id: int | None = Field(default=None, gt=0)
    batch: Literal[1, 2, 3, 4] | None = None
    category: PlanCategory | None = None
    initial_quota: int | None = Field(default=None, ge=0)
    control_line: int | None = Field(default=None, ge=0)


class PlanBatchControlLine(BaseModel):
    year: int = Field(default=2026, ge=2000, le=2100)
    control_line: int = Field(ge=0)
    batch: Literal[1, 2, 3, 4] | None = None
    mode: Literal["RAISE_ONLY", "SET_ALL"] = "RAISE_ONLY"


class PlanBatchControlLineOut(BaseModel):
    updated: int
    control_line: int
    batch: int | None = None
    mode: Literal["RAISE_ONLY", "SET_ALL"]


class PlanOut(BaseModel):
    @field_serializer('category', when_used='json')
    def public_category(self, value: str) -> str:
        return {'SELF_ENROLL': 'SELF', 'QUOTA': 'QUOTA_POOL'}.get(value, value)

    model_config = ConfigDict(from_attributes=True)

    id: int
    year: int
    school_id: int
    school_code: str | None = None
    school_name: str | None = None
    batch: int
    category: str
    initial_quota: int
    control_line: int | None
    allocated_quota_sum: int | None = None
    created_at: datetime
    updated_at: datetime


class QuotaAllocationCreate(BaseModel):
    plan_id: int = Field(gt=0)
    junior_id: int = Field(gt=0)
    initial_quota: int = Field(ge=0)


class QuotaAllocationUpdate(UpdatePayload):
    plan_id: int | None = Field(default=None, gt=0)
    school_id: int | None = Field(default=None, gt=0)
    junior_id: int | None = Field(default=None, gt=0)
    initial_quota: int | None = Field(default=None, gt=0)


class QuotaAllocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    school_id: int
    school_name: str | None = None
    junior_id: int
    junior_name: str | None = None
    initial_quota: int
    created_at: datetime
    updated_at: datetime
