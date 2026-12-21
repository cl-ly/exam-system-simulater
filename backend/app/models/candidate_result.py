"""Immutable candidate summaries, independent of subsequent edits to live data."""
from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CandidateResult(Base):
    __tablename__ = 'candidate_result'
    run_id: Mapped[int] = mapped_column(ForeignKey('run.id', ondelete='CASCADE'), primary_key=True)
    candidate_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    score: Mapped[int] = mapped_column(Integer)
    tie_rank: Mapped[int]
    junior_id: Mapped[int]
    admitted: Mapped[bool] = mapped_column(Boolean)
    batch: Mapped[int | None]
    school_id: Mapped[int | None]
    name: Mapped[str] = mapped_column(String)
    exam_no: Mapped[str] = mapped_column(String)
    summary: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (Index('ix_candidate_result_rank', run_id, score.desc(), 'tie_rank', 'candidate_id'),)
