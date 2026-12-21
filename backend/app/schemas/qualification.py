from typing import Literal
from pydantic import AliasChoices, computed_field, field_validator
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import UpdatePayload


class QualificationCreate(BaseModel):
    @field_validator('qualified', mode="before", json_schema_input_type=bool | Literal["PASS", "FAIL"])
    @classmethod
    def parse_status(cls, value):
        if isinstance(value, str) and value in ('PASS', 'FAIL'):
            return value == 'PASS'
        return value

    year: int = Field(default=2026, ge=2000, le=2100)
    candidate_id: int = Field(gt=0)
    school_id: int = Field(gt=0)
    qualified: bool = Field(default=True, validation_alias=AliasChoices('status', 'qualified'))
    assess_rank: int | None = Field(validation_alias=AliasChoices('rank', 'assess_rank'), default=None, ge=1)

    @model_validator(mode="after")
    def validate_rank(self) -> "QualificationCreate":
        if self.qualified and self.assess_rank is None:
            raise ValueError("通过自主招生资格时必须提供校内考核排名 assess_rank")
        return self


class QualificationUpdate(UpdatePayload):
    nullable_fields = frozenset({"assess_rank"})
    candidate_id: int | None = Field(default=None, gt=0)
    school_id: int | None = Field(default=None, gt=0)

    @field_validator('qualified', mode="before", json_schema_input_type=bool | Literal["PASS", "FAIL"])
    @classmethod
    def parse_status(cls, value):
        if isinstance(value, str) and value in ('PASS', 'FAIL'):
            return value == 'PASS'
        return value

    qualified: bool | None = Field(default=None, validation_alias=AliasChoices('status', 'qualified'))
    assess_rank: int | None = Field(validation_alias=AliasChoices('rank', 'assess_rank'), default=None, ge=1)



class QualificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    year: int
    candidate_id: int
    candidate_exam_no: str | None = None
    candidate_name: str | None = None
    school_id: int
    school_name: str | None = None
    qualified: bool
    assess_rank: int | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def rank(self) -> int | None:
        return self.assess_rank

    @computed_field
    @property
    def status(self) -> str:
        return 'PASS' if self.qualified else 'FAIL'
