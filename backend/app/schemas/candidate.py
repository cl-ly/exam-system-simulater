from pydantic import AliasChoices, computed_field
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UpdatePayload


class CandidateCreate(BaseModel):
    year: int = Field(default=2026, ge=2000, le=2100)
    exam_no: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=64)
    junior_id: int = Field(gt=0)
    total_score: int = Field(ge=0)
    tie_rank: int = Field(validation_alias=AliasChoices('tie_seq', 'tie_rank'), ge=1)


class CandidateUpdate(UpdatePayload):
    exam_no: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=64)
    junior_id: int | None = Field(default=None, gt=0)
    total_score: int | None = Field(default=None, ge=0)
    tie_rank: int | None = Field(validation_alias=AliasChoices('tie_seq', 'tie_rank'), default=None, ge=1)



class CandidateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    year: int
    exam_no: str
    name: str
    junior_id: int
    junior_name: str | None = None
    total_score: int
    tie_rank: int
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def tie_seq(self) -> int:
        return self.tie_rank
