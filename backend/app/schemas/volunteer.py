from pydantic import AliasChoices, computed_field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import UpdatePayload

BATCH_VOLUNTEER_LIMIT: dict[int, int] = {1: 1, 2: 3, 3: 6, 4: 6}


class VolunteerCreate(BaseModel):
    year: int = Field(default=2026, ge=2000, le=2100)
    candidate_id: int = Field(gt=0)
    batch: Literal[1, 2, 3, 4]
    vol_order: int = Field(validation_alias=AliasChoices('seq', 'vol_order'), ge=1)
    target_school_id: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_order_limit(self) -> "VolunteerCreate":
        limit = BATCH_VOLUNTEER_LIMIT[self.batch]
        if self.vol_order > limit:
            raise ValueError(f"第 {self.batch} 批志愿序号不能超过 {limit}")
        return self


class VolunteerUpdate(UpdatePayload):
    candidate_id: int | None = Field(default=None, gt=0)
    batch: Literal[1, 2, 3, 4] | None = None
    vol_order: int | None = Field(validation_alias=AliasChoices('seq', 'vol_order'), default=None, ge=1)
    target_school_id: int | None = Field(default=None, gt=0)


class VolunteerBatchItem(BaseModel, extra="forbid"):
    vol_order: int = Field(validation_alias=AliasChoices('seq', 'vol_order'), ge=1)
    target_school_id: int = Field(gt=0)


class VolunteerBatchReplace(BaseModel, extra="forbid"):
    year: int = Field(default=2026, ge=2000, le=2100)
    items: list[VolunteerBatchItem]



class VolunteerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    year: int
    candidate_id: int
    candidate_exam_no: str | None = None
    candidate_name: str | None = None
    batch: int
    vol_order: int
    target_school_id: int
    target_school_code: str | None = None
    target_school_name: str | None = None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def seq(self) -> int:
        return self.vol_order
