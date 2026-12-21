from typing import Literal

from pydantic import BaseModel, computed_field

from app.schemas.common import IntOrNoAdmission, StrOrNoAdmission
from app.schemas.run import AdmissionOut, TransferLogOut


class LastAdmittedOut(BaseModel):
    candidate_id: int
    exam_no: str
    name: str
    total_score: int
    vol_order: int
    tie_rank: int
    admit_order: int
    plan_admit_order: int


LastAdmittedOrNone = LastAdmittedOut | None


class CandidateTraceItemOut(BaseModel):
    seq: int
    batch: int
    band_index: int | None
    vol_order: int | None
    target_school_id: int | None
    target_school_name: str | None
    plan_id: int | None
    action: Literal["ADMIT", "SKIP"]
    reason_code: str
    reason_detail: str | None
    remaining_before: int | None
    remaining_after: int | None


class CandidateVolunteerItemOut(BaseModel):
    batch: int
    vol_order: int
    target_school_id: int
    target_school_code: str | None
    target_school_name: str | None


class CandidateRunSummaryOut(BaseModel):
    plan_scope: str | None = None
    ref_plan_id: int | None = None
    candidate_id: int
    exam_no: str
    name: str
    junior_id: int
    junior_name: str
    total_score: int
    tie_rank: int
    admitted: bool
    admitted_batch: int | None
    admitted_school_id: int | None
    admitted_school_name: str | None
    admitted_plan_id: int | None
    admitted_vol_order: int | None
    last_reason_code: str | None
    last_reason_detail: str | None


    @computed_field
    @property
    def admit_school_name(self) -> str | None:
        return self.admitted_school_name


    @computed_field
    @property
    def admit_school_id(self) -> int | None:
        return self.admitted_school_id


    @computed_field
    @property
    def admit_batch(self) -> int | None:
        return self.admitted_batch


    @computed_field
    @property
    def admit_vol_seq(self) -> int | None:
        return self.admitted_vol_order


    @computed_field
    @property
    def reason_code(self) -> str | None:
        return self.last_reason_code


    @computed_field
    @property
    def tie_seq(self) -> int | None:
        return self.tie_rank


class CandidateRunDetailOut(CandidateRunSummaryOut):
    volunteers: list[CandidateVolunteerItemOut]
    traces: list[CandidateTraceItemOut]


class PlanJuniorAllocationStatOut(BaseModel):
    quota_allocation_id: int | None
    junior_id: int
    junior_code: str
    junior_name: str
    initial_quota: int
    transferred_out: int
    admitted_count: int
    remaining_quota: int
    completion_rate: float
    min_score: IntOrNoAdmission
    min_score_tie_rank: IntOrNoAdmission
    last_admitted: LastAdmittedOrNone


class PlanRunStatOut(BaseModel):
    original_quota: int
    init_adjust_in: int
    init_adjust_out: int
    plan_id: int
    school_id: int
    school_code: str
    school_name: str
    batch: int
    category: str
    control_line: int | None
    initial_quota: int
    transferred_in: int
    transferred_out: int
    effective_quota: int
    admitted_count: int
    remaining_quota: int
    completion_rate: float
    min_score: IntOrNoAdmission
    min_score_tie_rank: IntOrNoAdmission
    last_admitted: LastAdmittedOrNone
    last_admitted_score: IntOrNoAdmission
    last_admitted_vol_order: IntOrNoAdmission
    last_admitted_tie_rank: IntOrNoAdmission
    last_admitted_exam_no: StrOrNoAdmission
    junior_allocations: list[PlanJuniorAllocationStatOut] = []


class PlanRunDetailOut(PlanRunStatOut):
    admissions: list[AdmissionOut]
    transfers_out: list[TransferLogOut]
    transfers_in: list[TransferLogOut]


class HighSchoolRunSummaryOut(BaseModel):
    school_id: int
    school_code: str
    school_name: str
    high_school_tier: str | None
    unified_batch: int | None
    initial_quota: int
    transferred_in: int
    transferred_out: int
    effective_quota: int
    admitted_count: int
    remaining_quota: int
    completion_rate: float
    min_score: IntOrNoAdmission
    last_admitted: LastAdmittedOrNone
    plans: list[PlanRunStatOut]


class HighSchoolRunDetailOut(HighSchoolRunSummaryOut):
    admissions: list[AdmissionOut]
    transfers: list[TransferLogOut]


class JuniorSchoolQuotaStatOut(BaseModel):
    plan_id: int
    high_school_id: int
    high_school_code: str
    high_school_name: str
    initial_quota: int
    transferred_out: int
    admitted_count: int
    remaining_quota: int
    min_score: IntOrNoAdmission
    last_admitted: LastAdmittedOrNone


class JuniorSchoolRunSummaryOut(BaseModel):
    junior_id: int
    junior_code: str
    junior_name: str
    candidate_count: int
    admitted_count: int
    unadmitted_count: int
    admission_rate: float
    batch2_quota_total: int
    batch2_admitted_count: int
    batch2_remaining_quota: int
    batch2_transferred_out: int


class JuniorSchoolRunDetailOut(JuniorSchoolRunSummaryOut):
    quota_stats: list[JuniorSchoolQuotaStatOut]
    candidates: list[CandidateRunSummaryOut]


class ScoreBucketOut(BaseModel):
    label: str
    min_score: int
    max_score: int
    total_candidates: int
    admitted_candidates: int


class BatchStatOut(BaseModel):
    batch: int
    initial_quota: int
    transferred_in: int
    transferred_out: int
    effective_quota: int
    admitted_count: int
    remaining_quota: int
    completion_rate: float
    min_score: IntOrNoAdmission
    last_admitted: LastAdmittedOrNone


class RunOverviewStatsOut(BaseModel):
    total_candidates: int
    admitted_candidates: int
    unadmitted_candidates: int
    admission_rate: float
    total_initial_quota: int
    total_transferred_in: int
    total_transferred_out: int
    total_effective_quota: int
    total_admitted_quota: int
    total_remaining_quota: int
    completion_rate: float


class PlanItemStatOut(BaseModel):
    plan_scope: Literal["PLAN", "QUOTA_ALLOC"]
    ref_plan_id: int
    plan_id: int
    batch: int
    category: str
    school_id: int
    school_code: str
    school_name: str
    junior_id: int | None = None
    junior_name: str = "-"
    initial_quota: int
    transferred_in: int = 0
    transferred_out: int = 0
    effective_quota: int
    admitted_count: int
    remaining_quota: int
    completion_rate: float
    min_score: IntOrNoAdmission
    min_score_tie_rank: IntOrNoAdmission
    last_admitted: LastAdmittedOrNone


class InversionItemOut(BaseModel):
    school_id: int
    school_code: str
    school_name: str
    junior_id: int
    junior_code: str
    junior_name: str
    quota_min_score: int
    unified_min_score: int
    diff: int


class RunStatsOut(BaseModel):
    rule_params: dict
    inversions: list[dict]
    run_id: int
    year: int
    mode: str
    data_version: str
    result_hash: str | None
    overview: RunOverviewStatsOut
    score_distribution: list[ScoreBucketOut]
    by_batch: list[BatchStatOut]
    by_school: list[HighSchoolRunSummaryOut]
    by_plan: list[PlanRunStatOut]
