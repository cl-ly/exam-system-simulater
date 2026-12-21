from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Candidate(TimestampMixin, Base):
    __tablename__ = "candidate"
    __table_args__ = (
        UniqueConstraint("year", "exam_no", name="uq_candidate_year_exam_no"),
        UniqueConstraint("year", "total_score", "tie_rank", name="uq_candidate_year_score_tie"),
        CheckConstraint("total_score >= 0", name="candidate_score_non_negative"),
        CheckConstraint("tie_rank >= 1", name="candidate_tie_rank_positive"),
        Index("ix_candidate_year_junior", "year", "junior_id"),
        Index("ix_candidate_year_score_tie", "year", "total_score", "tie_rank"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, default=2026, index=True)
    exam_no: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    junior_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    total_score: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    tie_rank: Mapped[int] = mapped_column(Integer, nullable=False)

    junior_school = relationship("School", foreign_keys=[junior_id])
