from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utcnow


class Run(Base):
    __tablename__ = "run"
    __table_args__ = (
        CheckConstraint("mode IN ('FULL', 'BATCH')", name="run_mode_valid"),
        CheckConstraint("status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')", name="run_status_valid"),
        CheckConstraint("target_batch IS NULL OR target_batch IN (1, 2, 3, 4)", name="run_target_batch_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, default=2026, index=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="FULL")
    target_batch: Mapped[int | None] = mapped_column(Integer, nullable=True)
    invariants: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    executed_batches: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    parent_run_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("run.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING", index=True)
    rule_params: Mapped[dict] = mapped_column(JSON, nullable=False)
    data_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    snapshot_path: Mapped[str] = mapped_column(String(256), nullable=False)
    result_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_compare_case: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    parent_run = relationship("Run", remote_side=[id], foreign_keys=[parent_run_id])


class RunPlanState(Base):
    __tablename__ = "run_plan_state"
    __table_args__ = (
        CheckConstraint("batch IN (1, 2, 3, 4)", name="rps_batch_valid"),
        CheckConstraint("initial_quota >= 0", name="rps_initial_non_negative"),
        CheckConstraint("transferred_in >= 0", name="rps_in_non_negative"),
        CheckConstraint("transferred_out >= 0", name="rps_out_non_negative"),
        CheckConstraint("admitted_count >= 0", name="rps_admitted_non_negative"),
        CheckConstraint("remaining_quota >= 0", name="rps_remaining_non_negative"),
        CheckConstraint(
            "initial_quota + transferred_in - transferred_out = admitted_count + remaining_quota",
            name="rps_quota_conservation",
        ),
        Index(
            "uq_rps_run_plan_school",
            "run_id",
            "plan_id",
            unique=True,
            sqlite_where=text("junior_id IS NULL"),
            postgresql_where=text("junior_id IS NULL"),
        ),
        Index(
            "uq_rps_run_plan_junior",
            "run_id",
            "plan_id",
            "junior_id",
            unique=True,
            sqlite_where=text("junior_id IS NOT NULL"),
            postgresql_where=text("junior_id IS NOT NULL"),
        ),
        Index("ix_rps_run_batch", "run_id", "batch"),
        Index("ix_rps_run_school", "run_id", "school_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("run.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plan.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quota_allocation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("quota_allocation.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    junior_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    batch: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    initial_quota: Mapped[int] = mapped_column(Integer, nullable=False)
    transferred_in: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transferred_out: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    admitted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remaining_quota: Mapped[int] = mapped_column(Integer, nullable=False)
    rolled_over: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Admission(Base):
    __tablename__ = "admission"
    __table_args__ = (
        UniqueConstraint("run_id", "candidate_id", name="uq_admission_run_candidate"),
        CheckConstraint("batch IN (1, 2, 3, 4)", name="admission_batch_valid"),
        CheckConstraint("vol_order >= 1", name="admission_vol_order_positive"),
        CheckConstraint("admit_order >= 1", name="admission_order_positive"),
        CheckConstraint("plan_admit_order >= 1", name="admission_plan_order_positive"),
        Index("ix_admission_run_plan_order", "run_id", "plan_id", "plan_admit_order"),
        Index("ix_admission_run_school_batch", "run_id", "school_id", "batch"),
        Index("ix_admission_run_junior", "run_id", "junior_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("run.id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("candidate.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plan.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quota_allocation_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("quota_allocation.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    junior_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    vol_order: Mapped[int] = mapped_column(Integer, nullable=False)
    band_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    admit_order: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_admit_order: Mapped[int] = mapped_column(Integer, nullable=False)
    candidate_score: Mapped[int] = mapped_column(Integer, nullable=False)
    candidate_tie_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    assess_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AdmissionLog(Base):
    __tablename__ = "admission_log"
    __table_args__ = (
        CheckConstraint("batch IN (0, 1, 2, 3, 4)", name="log_batch_valid"),
        CheckConstraint("action IN ('ADMIT', 'SKIP')", name="log_action_valid"),
        Index("ix_admission_log_run_candidate_seq", "run_id", "candidate_id", "seq"),
        Index("ix_admission_log_run_plan_seq", "run_id", "plan_id", "seq"),
        Index("ix_admission_log_run_reason", "run_id", "reason_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("run.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    candidate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("candidate.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    band_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vol_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_school_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    plan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("plan.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reason_detail: Mapped[str | None] = mapped_column(String(256), nullable=True)
    remaining_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    remaining_after: Mapped[int | None] = mapped_column(Integer, nullable=True)


class TransferLog(Base):
    __tablename__ = "transfer_log"
    __table_args__ = (
        CheckConstraint("from_batch IN (1, 2)", name="transfer_from_batch_valid"),
        CheckConstraint("to_batch = 3", name="transfer_to_batch_valid"),
        CheckConstraint("amount >= 0", name="transfer_amount_non_negative"),
        Index('uq_transfer_pool', 'run_id', 'from_plan_id', unique=True,
              sqlite_where=text('from_junior_id IS NULL'), postgresql_where=text('from_junior_id IS NULL')),
        Index('uq_transfer_junior', 'run_id', 'from_plan_id', 'from_junior_id', unique=True,
              sqlite_where=text('from_junior_id IS NOT NULL'), postgresql_where=text('from_junior_id IS NOT NULL')),
        Index("ix_transfer_log_run_school", "run_id", "school_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("run.id", ondelete="CASCADE"), nullable=False, index=True
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_batch: Mapped[int] = mapped_column(Integer, nullable=False)
    to_batch: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    from_plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plan.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    to_plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plan.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_junior_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
