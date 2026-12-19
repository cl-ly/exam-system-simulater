from pydantic import AliasChoices
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import IntOrNoAdmission
from app.schemas.query import CandidateTraceItemOut, LastAdmittedOrNone


class CompareVolunteerItem(BaseModel):
    batch: Literal[1, 2, 3, 4]
    vol_order: int = Field(validation_alias=AliasChoices('seq', 'vol_order'), ge=1)
    target_school_id: int = Field(gt=0)


class CaseCompareRequest(BaseModel):
    base_run_id: int = Field(validation_alias=AliasChoices('run_id', 'base_run_id'), gt=0)
    target_candidate_id: int = Field(validation_alias=AliasChoices('candidate_id', 'target_candidate_id'), gt=0)
    modified_volunteers: list[CompareVolunteerItem] = Field(validation_alias=AliasChoices('adjusted_volunteers', 'modified_volunteers', 'volunteers'), default_factory=list)
    clear_batches: list[Literal[1, 2, 3, 4]] = Field(
        default_factory=list, description="需要清空志愿的批次列表"
    )
    replace_all_batches: bool = Field(
        default=False, description="为 True 时用 modified_volunteers 全量覆盖该考生所有批次志愿"
    )
    persist: bool = Field(default=False, description="是否将对照运行 B 持久化为历史运行记录")
    compare_name: str | None = Field(default=None, max_length=128)


class CandidateOutcomeOut(BaseModel):
    admitted: bool
    batch: int | None = None
    school_id: int | None = None
    school_name: str | None = None
    plan_id: int | None = None
    vol_order: int | None = Field(default=None, validation_alias=AliasChoices('seq', 'vol_order'))


class CandidateDiffOut(BaseModel):
    candidate_id: int
    exam_no: str
    name: str
    total_score: int
    tie_rank: int
    before: CandidateOutcomeOut
    after: CandidateOutcomeOut
    change_type: str
    before_traces: list[CandidateTraceItemOut] = []
    after_traces: list[CandidateTraceItemOut] = []


class PlanDiffOut(BaseModel):
    plan_id: int
    school_id: int
    school_name: str
    batch: int
    before_admitted: int
    after_admitted: int
    before_remaining: int
    after_remaining: int
    before_min_score: IntOrNoAdmission
    after_min_score: IntOrNoAdmission
    before_last_admitted: LastAdmittedOrNone
    after_last_admitted: LastAdmittedOrNone


class CaseCompareSummaryOut(BaseModel):
    target_changed: bool
    target_change_type: str
    affected_other_candidates_count: int
    affected_plans_count: int
    before_total_admitted: int
    after_total_admitted: int


class CaseCompareResponse(BaseModel):
    base_run_id: int = Field(validation_alias=AliasChoices('run_id', 'base_run_id'))
    compare_run_id: int | None
    base_data_version: str
    compare_data_version: str
    base_result_hash: str | None
    compare_result_hash: str
    summary: CaseCompareSummaryOut
    target_candidate: CandidateDiffOut
    affected_candidates: list[CandidateDiffOut]
    affected_plans: list[PlanDiffOut]




