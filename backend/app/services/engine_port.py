from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class EngineRuleParams(BaseModel):
    L: int = Field(default=492, ge=0)
    G1: int | None = Field(default=712, ge=0)
    delta: int = Field(default=40, gt=0)
    g1_mode: Literal["FIXED", "AUTO_TOP_10"] = "FIXED"
    control_line_op: Literal[">=", ">"] = ">="


class SnapshotDataset(BaseModel):
    year: int
    schools: list[dict[str, Any]]
    candidates: list[dict[str, Any]]
    plans: list[dict[str, Any]]
    quota_allocations: list[dict[str, Any]]
    qualifications: list[dict[str, Any]]
    volunteers: list[dict[str, Any]]


class EnginePriorState(BaseModel):
    checkpoint: dict[str, Any] | None = None
    completed_batches: list[int] = Field(default_factory=list)
    resolved_rule_params: dict[str, Any] = Field(default_factory=dict)
    plan_states: list[dict[str, Any]] = Field(default_factory=list)
    admissions: list[dict[str, Any]] = Field(default_factory=list)
    admission_logs: list[dict[str, Any]] = Field(default_factory=list)
    transfer_logs: list[dict[str, Any]] = Field(default_factory=list)


class EngineInput(BaseModel):
    dataset: SnapshotDataset
    rule_params: EngineRuleParams
    mode: Literal["FULL", "BATCH"] = "FULL"
    target_batch: int | None = None
    prior_state: EnginePriorState | None = None


class EngineOutput(BaseModel):
    checkpoint: dict[str, Any] | None = None
    resolved_rule_params: dict[str, Any]
    executed_batches: list[int]
    plan_states: list[dict[str, Any]]
    admissions: list[dict[str, Any]]
    admission_logs: list[dict[str, Any]]
    transfer_logs: list[dict[str, Any]]
    invariants: dict[str, bool] = Field(default_factory=dict)
    invariants_passed: bool = True


class EngineRunner(Protocol):
    def __call__(self, payload: EngineInput) -> EngineOutput: ...


def resolve_engine_runner() -> EngineRunner:
    from app.services.team_engine import simulate
    return simulate
