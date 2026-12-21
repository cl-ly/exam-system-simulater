from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Volunteer(TimestampMixin, Base):
    __tablename__ = "volunteer"
    __table_args__ = (
        UniqueConstraint(
            "year", "candidate_id", "batch", "vol_order", name="uq_vol_year_cand_batch_order"
        ),
        UniqueConstraint(
            "year", "candidate_id", "batch", "target_school_id", name="uq_vol_year_cand_batch_school"
        ),
        CheckConstraint("batch IN (1, 2, 3, 4)", name="vol_batch_valid"),
        CheckConstraint(
            "(batch = 1 AND vol_order = 1) OR "
            "(batch = 2 AND vol_order BETWEEN 1 AND 3) OR "
            "(batch IN (3, 4) AND vol_order BETWEEN 1 AND 6)",
            name="vol_order_within_batch_limit",
        ),
        Index("ix_vol_year_batch_order", "year", "batch", "vol_order"),
        Index("ix_vol_year_candidate", "year", "candidate_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, default=2026, index=True)
    candidate_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("candidate.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    vol_order: Mapped[int] = mapped_column(Integer, nullable=False)
    target_school_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("school.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    candidate = relationship("Candidate", foreign_keys=[candidate_id])
    target_school = relationship("School", foreign_keys=[target_school_id])
