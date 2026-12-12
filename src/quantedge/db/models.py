"""Database schema (Phase 3).

Core operational tables are created now. Tables for signals/orders/models
workflows are added in their phases (no dead schema pretending features
exist). `create_all` is the Phase 3 migration mechanism; Alembic arrives
when the schema first evolves incompatibly.

Portability: identical models run on PostgreSQL (production target) and
SQLite (local lightweight default/tests) via SQLAlchemy.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class InstrumentRow(Base):
    __tablename__ = "instruments"
    __table_args__ = (UniqueConstraint("symbol", "exchange", name="uq_instrument_symbol_exchange"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(64), index=True)
    exchange: Mapped[str] = mapped_column(String(16), index=True)
    instrument_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    instrument_type: Mapped[str] = mapped_column(String(32), default="unknown")
    name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    provider_symbol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class HistoricalBarRow(Base):
    __tablename__ = "historical_bars"
    __table_args__ = (
        UniqueConstraint("instrument_id", "timestamp", name="uq_bars_instrument_timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    adj_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[int | None] = mapped_column(Integer, nullable=True)
    turnover: Mapped[float | None] = mapped_column(Float, nullable=True)
    vwap: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_source: Mapped[str] = mapped_column(String(64))
    data_frequency: Mapped[str] = mapped_column(String(16))
    ingestion_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MarketCalendarRow(Base):
    __tablename__ = "market_calendar"
    __table_args__ = (UniqueConstraint("exchange", "trade_date", name="uq_calendar_exchange_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exchange: Mapped[str] = mapped_column(String(16), index=True)
    trade_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    is_trading_day: Mapped[bool] = mapped_column(default=True)
    holiday_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    source: Mapped[str] = mapped_column(String(128), default="")


class DatasetRow(Base):
    __tablename__ = "datasets"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_dataset_name_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    version: Mapped[str] = mapped_column(String(64))
    symbol: Mapped[str] = mapped_column(String(64), index=True)
    data_frequency: Mapped[str] = mapped_column(String(16))
    provider: Mapped[str] = mapped_column(String(64))
    parquet_path: Mapped[str] = mapped_column(String(512))
    rows_count: Mapped[int] = mapped_column(Integer)
    first_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ingestion_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    quality_status: Mapped[str] = mapped_column(String(32), default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class FeaturesMetadataRow(Base):
    __tablename__ = "features_metadata"
    __table_args__ = (UniqueConstraint("feature_name", "version", name="uq_feature_name_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    feature_name: Mapped[str] = mapped_column(String(128), index=True)
    version: Mapped[str] = mapped_column(String(32))
    category: Mapped[str] = mapped_column(String(64))
    formula: Mapped[str] = mapped_column(String(512))
    input_fields: Mapped[dict] = mapped_column(JSON, default=dict)
    lookback_window: Mapped[str] = mapped_column(String(128), default="")
    availability_time: Mapped[str] = mapped_column(String(128), default="bar_close")
    missing_handling: Mapped[str] = mapped_column(String(128), default="NaN during warmup")
    expected_range: Mapped[str] = mapped_column(String(256), default="")
    strategy_compatibility: Mapped[str] = mapped_column(String(256), default="")


class ExperimentRow(Base):
    """Schema-only in Phase 3; experiment tracking workflow arrives Phase 5."""

    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(256), index=True)
    git_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    random_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="created")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ModelRow(Base):
    """Schema-only in Phase 3; model registry workflow arrives Phase 5."""

    __tablename__ = "models"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_model_name_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(256), index=True)
    version: Mapped[str] = mapped_column(String(64))
    stage: Mapped[str] = mapped_column(String(32), default="experimental")
    artifact_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
