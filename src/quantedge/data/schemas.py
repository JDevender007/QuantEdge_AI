"""Canonical market-data records.

Every provider returns these standardized records. Timestamps are always
timezone-aware: exchange interpretation in Asia/Kolkata, canonical storage
in UTC. Naive datetimes are rejected here so naive/aware mixing is impossible
at the type boundary; raw-data problems (null closes etc.) are represented
with None optionals and caught by the validator, not hidden by the schema.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from quantedge.core.exceptions import DataQualityError

CANONICAL_COLUMNS = [
    "timestamp",
    "exchange",
    "symbol",
    "instrument_token",
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
    "turnover",
    "vwap",
    "data_source",
    "data_frequency",
    "ingestion_timestamp",
]

SUPPORTED_FREQUENCIES = ("1m", "5m", "15m", "60m", "1d", "1wk")


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise DataQualityError(f"{field_name} must be timezone-aware, got naive {value!r}")


@dataclass(frozen=True)
class Bar:
    """One OHLCV bar with provenance. Prices/volume may be None only for
    genuinely missing provider values; the validator flags those."""

    timestamp: datetime  # canonical UTC
    exchange: str
    symbol: str
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    data_source: str
    data_frequency: str
    ingestion_timestamp: datetime  # canonical UTC
    adj_close: float | None = None
    volume: int | None = None
    turnover: float | None = None
    vwap: float | None = None
    instrument_token: str | None = None

    def __post_init__(self) -> None:
        _require_aware(self.timestamp, "timestamp")
        _require_aware(self.ingestion_timestamp, "ingestion_timestamp")
        if self.data_frequency not in SUPPORTED_FREQUENCIES:
            raise DataQualityError(
                f"Unsupported data_frequency {self.data_frequency!r}; "
                f"expected one of {SUPPORTED_FREQUENCIES}"
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "timestamp": self.timestamp,
            "exchange": self.exchange,
            "symbol": self.symbol,
            "instrument_token": self.instrument_token,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "adj_close": self.adj_close,
            "volume": self.volume,
            "turnover": self.turnover,
            "vwap": self.vwap,
            "data_source": self.data_source,
            "data_frequency": self.data_frequency,
            "ingestion_timestamp": self.ingestion_timestamp,
        }


@dataclass(frozen=True)
class Instrument:
    symbol: str
    exchange: str
    instrument_type: Literal["equity", "benchmark", "index", "unknown"] = "unknown"
    name: str | None = None
    provider_symbol: str | None = None  # provider-native symbol, e.g. RELIANCE.NS
    instrument_token: str | None = None


@dataclass(frozen=True)
class CorporateAction:
    symbol: str
    action_type: str  # dividend | split | bonus | rights | ...
    effective_date: datetime  # tz-aware UTC
    amount: float | None = None  # dividend per share (INR)
    ratio: str | None = None  # e.g. split "2:1" numerator:denominator
    source: str = ""
    raw: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Quote:
    symbol: str
    exchange: str
    price: float
    timestamp: datetime  # tz-aware UTC
    data_source: str
    bid: float | None = None
    ask: float | None = None
