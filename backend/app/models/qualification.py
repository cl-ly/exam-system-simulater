from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Qualification(TimestampMixin, Base):
    __tablename__ = "qualification"
    __table_args__ = (
        UniqueConstraint("year", "candidate_id", "school_id", name="uq_qual_year_candidate_school"),
        UniqueConstraint("year", "school_id", "assess_rank", name="uq_qual_year_school_rank"),
        CheckConstraint("assess_rank IS NULL OR assess_rank >= 1", name="qual_assess_rank_positive"),
        Index("ix_qual_year_school", "year", "school_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, default=2026, index=True)
    candidate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("candidate.id", ondelete="CASCADE"), nullable=False, index=True
    )
    school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    qualified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assess_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)

    candidate = relationship("Candidate", foreign_keys=[candidate_id])
    school = relationship("School", foreign_keys=[school_id])
