from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Plan(TimestampMixin, Base):
    __tablename__ = "plan"
    __table_args__ = (
        UniqueConstraint("year", "school_id", "batch", name="uq_plan_year_school_batch"),
        CheckConstraint("batch IN (1, 2, 3, 4)", name="plan_batch_valid"),
        CheckConstraint("category IN ('SELF_ENROLL', 'QUOTA', 'UNIFIED')", name="plan_category_valid"),
        CheckConstraint("initial_quota >= 0", name="plan_initial_quota_non_negative"),
        CheckConstraint("control_line IS NULL OR control_line >= 0", name="plan_control_line_non_negative"),
        Index("ix_plan_year_batch", "year", "batch"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, default=2026, index=True)
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    initial_quota: Mapped[int] = mapped_column(Integer, nullable=False)
    control_line: Mapped[int | None] = mapped_column(Integer, nullable=True)

    school = relationship("School", foreign_keys=[school_id])
    quota_allocations = relationship(
        "QuotaAllocation", back_populates="plan", cascade="all, delete-orphan"
    )


class QuotaAllocation(TimestampMixin, Base):
    __tablename__ = "quota_allocation"
    __table_args__ = (
        UniqueConstraint("plan_id", "junior_id", name="uq_quota_allocation_plan_junior"),
        CheckConstraint("initial_quota >= 0", name="quota_allocation_non_negative"),
        Index("ix_quota_allocation_school_junior", "school_id", "junior_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plan.id", ondelete="CASCADE"), nullable=False, index=True
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    junior_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    initial_quota: Mapped[int] = mapped_column(Integer, nullable=False)

    plan = relationship("Plan", back_populates="quota_allocations")
    school = relationship("School", foreign_keys=[school_id])
    junior_school = relationship("School", foreign_keys=[junior_id])
