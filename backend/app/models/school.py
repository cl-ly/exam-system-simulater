from sqlalchemy import Boolean, CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class School(TimestampMixin, Base):
    __tablename__ = "school"
    __table_args__ = (
        CheckConstraint("school_type IN ('HIGH', 'JUNIOR')", name="school_type_valid"),
        CheckConstraint(
            "(school_type = 'JUNIOR' AND unified_batch IS NULL) OR "
            "(school_type = 'HIGH' AND unified_batch IN (3, 4))",
            name="high_school_unified_batch_valid",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    school_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    high_school_tier: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unified_batch: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    self_recruit_flag: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    campus: Mapped[str | None] = mapped_column(String(64), nullable=True)
