"""Minimal ORM tables persisting scenario runs & cached simulation summaries."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db import Base


class RunRecord(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    seed: Mapped[int] = mapped_column(Integer, index=True)
    n_orders: Mapped[int] = mapped_column(Integer)
    n_riders: Mapped[int] = mapped_column(Integer)
    weather: Mapped[str] = mapped_column(String(24))
    baseline_cpd: Mapped[float | None] = mapped_column(Float, nullable=True)
    optimised_cpd: Mapped[float | None] = mapped_column(Float, nullable=True)
    saving_inr: Mapped[float | None] = mapped_column(Float, nullable=True)
    saving_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
