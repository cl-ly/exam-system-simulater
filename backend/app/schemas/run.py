from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import ValidationIssue

RunMode = Literal["FULL", "BATCH"]
RunStatus = Literal["SUCCESS", "PENDING", "RUNNING", "COMPLETED", "FAILED"]


class RuleParamsIn(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def accept_console_rules(cls, value):
        if not isinstance(value, dict):
            return value
        params = dict(value)
        for name, alias in (("L", "line_min"), ("G1", "line_g1"), ("delta", "line_delta")):
            if alias in params:
                params.setdefault(name, params[alias])
        if params.get("g1_mode") == "MANUAL":
            params["g1_mode"] = "FIXED"
        elif params.get("g1_mode") == "AUTO_TOP10":
            params["g1_mode"] = "AUTO_TOP_10"
        return params

    L: int = Field(default=492, ge=0, description="全市公办高中最低控制线")
    G1: int | None = Field(default=712, ge=0, description="第一梯度线，AUTO_TOP_10 模式下可省略")
    delta: int = Field(default=40, gt=0, description="梯度间隔")
    g1_mode: Literal["FIXED", "AUTO_TOP_10"] = "FIXED"
    control_line_op: Literal[">=", ">"] = ">="


class ValidateDatasetPayload(BaseModel):
    schools: list[dict[str, Any]] = Field(default_factory=list)
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    plans: list[dict[str, Any]] = Field(default_factory=list)
    quota_allocations: list[dict[str, Any]] = Field(default_factory=list)
    qualifications: list[dict[str, Any]] = Field(default_factory=list)
    volunteers: list[dict[str, Any]] = Field(default_factory=list)


class ValidateRequest(BaseModel):
    year: int = Field(default=2026, ge=2000, le=2100)
    rule_params: RuleParamsIn = Field(default_factory=RuleParamsIn)
    dataset: ValidateDatasetPayload | None = Field(
        default=None, description="可选；为空时校验当前数据库该年度数据"
    )


class ValidateSummary(BaseModel):
    schools: int
    high_schools: int
    junior_schools: int
    candidates: int
    plans: int
    quota_allocations: int
    qualifications: int
    volunteers: int


class ValidateResponse(BaseModel):
    valid: bool
    errors: list[ValidationIssue]
    summary: ValidateSummary


class RunCreate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    year: int = Field(default=2026, ge=2000, le=2100)
    mode: RunMode = "FULL"
    target_batch: Literal[1, 2, 3, 4] | None = None
    parent_run_id: int | None = Field(default=None, gt=0)
    rule_params: RuleParamsIn = Field(default_factory=RuleParamsIn)

    @model_validator(mode="after")
    def validate_mode_fields(self) -> "RunCreate":
        if self.mode == "FULL":
            if self.parent_run_id is not None:
                raise ValueError("FULL 模式不支持指定 parent_run_id")
            if self.target_batch is not None:
                if self.target_batch != 4:
                    raise ValueError("FULL 模式只能执行到第四批")
                self.target_batch = None
        else:
            if self.target_batch is None:
                raise ValueError("BATCH 模式必须指定 target_batch (1-4)")
            if self.target_batch == 1 and self.parent_run_id is not None:
                raise ValueError("第一批按批执行不应指定 parent_run_id")
            if self.target_batch > 1 and self.parent_run_id is None:
                raise ValueError("第二至四批按批执行必须提供上一批 parent_run_id")
        return self


from pydantic import field_serializer


class RunOut(BaseModel):
    @field_serializer('status', when_used='json')
    def public_status(self, value: str) -> str:
        return 'SUCCESS' if value == 'COMPLETED' else value

    @field_serializer('rule_params', when_used='json')
    def public_rules(self, rules: dict) -> dict:
        return dict(rules, line_min=rules.get('L'), line_g1=rules.get('G1'), line_delta=rules.get('delta'),
                    g1_mode='AUTO_TOP10' if rules.get('g1_mode') == 'AUTO_TOP_10' else 'MANUAL')

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None
    year: int
    mode: RunMode
    target_batch: int | None
    executed_batches: list[int]
    parent_run_id: int | None
    status: RunStatus
    rule_params: dict[str, Any]
    data_version: str
    snapshot_path: str
    result_hash: str | None
    is_compare_case: bool
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


class RunDetailOut(RunOut):
    plan_states: list[dict[str, Any]]
    transfer_logs: list[dict[str, Any]]
    invariants: dict[str, bool]
    total_candidates: int
    admitted_candidates: int
    unadmitted_candidates: int
    total_initial_quota: int
    total_remaining_quota: int
    batch_admitted: list[int] | None = None
    plan_states_total: int | None = None
    transfer_logs_total: int | None = None


class RunPlanStateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    plan_id: int
    quota_allocation_id: int | None
    school_id: int
    school_name: str | None = None
    junior_id: int | None
    junior_name: str | None = None
    batch: int
    initial_quota: int
    transferred_in: int
    transferred_out: int
    effective_quota: int
    admitted_count: int
    remaining_quota: int
    rolled_over: bool


class AdmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    candidate_id: int
    candidate_exam_no: str | None = None
    candidate_name: str | None = None
    school_id: int
    school_name: str | None = None
    plan_id: int
    quota_allocation_id: int | None
    junior_id: int
    junior_name: str | None = None
    batch: int
    vol_order: int
    band_index: int | None
    admit_order: int
    plan_admit_order: int
    candidate_score: int
    candidate_tie_rank: int
    assess_rank: int | None


class AdmissionLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    seq: int
    candidate_id: int
    candidate_exam_no: str | None = None
    candidate_name: str | None = None
    batch: int
    band_index: int | None
    vol_order: int | None
    target_school_id: int | None
    target_school_name: str | None = None
    plan_id: int | None
    action: Literal["ADMIT", "SKIP"]
    reason_code: str
    reason_detail: str | None
    remaining_before: int | None
    remaining_after: int | None


class TransferLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    school_id: int
    school_name: str | None = None
    from_batch: int
    to_batch: int
    from_plan_id: int
    to_plan_id: int
    from_junior_id: int | None
    from_junior_name: str | None = None
    amount: int
    note: str | None
    created_at: datetime
