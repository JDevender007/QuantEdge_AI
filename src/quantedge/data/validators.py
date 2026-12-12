"""Data-quality validation for canonical bar frames (Phase 2).

Critical failures (block processed output / later training):
  missing OHLC values, invalid OHLC relations, negative prices,
  negative volume, duplicate timestamps.
Warnings (reported, not blocking):
  out-of-order rows, missing weekday sessions (holidays not excluded yet),
  extreme daily jumps (>20%), null optional columns.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import pandas as pd

from quantedge.data.schemas import CANONICAL_COLUMNS
from quantedge.data.trading_calendar import weekday_sessions

IST = ZoneInfo("Asia/Kolkata")
_EXTREME_JUMP = 0.20


@dataclass
class ValidationReport:
    symbol: str
    data_frequency: str
    total_records: int
    status: str = "pass"  # pass | pass_with_warnings | critical_fail (set by validate_bars)
    duplicate_timestamps: int = 0
    conflicting_duplicates: int = 0
    exact_duplicate_rows: int = 0
    missing_values: dict[str, int] = field(default_factory=dict)
    invalid_ohlc: int = 0
    negative_price: int = 0
    negative_volume: int = 0
    out_of_order: int = 0
    missing_weekday_sessions: int = 0
    missing_session_dates_sample: list[str] = field(default_factory=list)
    extreme_jumps: int = 0
    first_timestamp: str | None = None
    last_timestamp: str | None = None
    critical_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "data_frequency": self.data_frequency,
            "total_records": self.total_records,
            "status": self.status,
            "duplicate_timestamps": self.duplicate_timestamps,
            "conflicting_duplicates": self.conflicting_duplicates,
            "exact_duplicate_rows": self.exact_duplicate_rows,
            "missing_values": self.missing_values,
            "invalid_ohlc": self.invalid_ohlc,
            "negative_price": self.negative_price,
            "negative_volume": self.negative_volume,
            "out_of_order": self.out_of_order,
            "missing_weekday_sessions": self.missing_weekday_sessions,
            "missing_session_dates_sample": self.missing_session_dates_sample,
            "extreme_jumps": self.extreme_jumps,
            "first_timestamp": self.first_timestamp,
            "last_timestamp": self.last_timestamp,
            "critical_reasons": self.critical_reasons,
            "warnings": self.warnings,
        }


def validate_bars(df: pd.DataFrame, symbol: str, data_frequency: str) -> ValidationReport:
    """Validate a canonical-columns DataFrame. Never mutates the input."""
    report = ValidationReport(symbol=symbol, data_frequency=data_frequency, total_records=len(df))
    if df.empty:
        report.status = "critical_fail"
        report.critical_reasons.append("empty dataset")
        return report

    missing_cols = [c for c in CANONICAL_COLUMNS if c not in df.columns]
    if missing_cols:
        report.status = "critical_fail"
        report.critical_reasons.append(f"missing canonical columns: {missing_cols}")
        return report

    ts = pd.to_datetime(df["timestamp"])
    report.first_timestamp = str(ts.min())
    report.last_timestamp = str(ts.max())

    report.missing_values = {
        col: int(df[col].isna().sum())
        for col in ("open", "high", "low", "close", "volume", "adj_close")
    }

    dup_mask = ts.duplicated(keep=False)
    report.duplicate_timestamps = int(ts[dup_mask].nunique())
    report.exact_duplicate_rows = int(df.duplicated(subset=CANONICAL_COLUMNS).sum())
    if report.duplicate_timestamps:
        conflict = (
            df[dup_mask]
            .groupby(df.loc[dup_mask, "timestamp"])[["open", "high", "low", "close"]]
            .nunique()
            .gt(1)
            .any(axis=1)
            .sum()
        )
        report.conflicting_duplicates = int(conflict)

    report.out_of_order = int((ts.diff() < pd.Timedelta(0)).sum())

    complete = df.dropna(subset=["open", "high", "low", "close"])
    if not complete.empty:
        invalid = (
            (complete["high"] < complete["low"])
            | (complete["high"] < complete["open"])
            | (complete["high"] < complete["close"])
            | (complete["low"] > complete["open"])
            | (complete["low"] > complete["close"])
        )
        report.invalid_ohlc = int(invalid.sum())
        negative = (complete[["open", "high", "low", "close"]] <= 0).any(axis=1)
        report.negative_price = int(negative.sum())

    if "volume" in df.columns:
        report.negative_volume = int((df["volume"] < 0).sum())

    # Missing weekday sessions (daily only; holidays not excluded in Phase 2).
    if data_frequency == "1d":
        local_dates = {t.astimezone(IST).date() for t in ts}
        expected = weekday_sessions(min(local_dates), max(local_dates))
        missing_sessions = [d for d in expected if d not in local_dates]
        report.missing_weekday_sessions = len(missing_sessions)
        report.missing_session_dates_sample = [d.isoformat() for d in missing_sessions[:10]]

    if data_frequency == "1d" and len(complete) > 1:
        ordered = complete.sort_values("timestamp")["close"].astype(float)
        jumps = ordered.pct_change().abs()
        report.extreme_jumps = int((jumps > _EXTREME_JUMP).sum())

    critical: list[str] = []
    if any(report.missing_values[c] > 0 for c in ("open", "high", "low", "close")):
        critical.append("missing OHLC values")
    if report.invalid_ohlc:
        critical.append(f"invalid OHLC relationships: {report.invalid_ohlc}")
    if report.negative_price:
        critical.append(f"non-positive prices: {report.negative_price}")
    if report.negative_volume:
        critical.append(f"negative volume: {report.negative_volume}")
    if report.duplicate_timestamps:
        critical.append(f"duplicate timestamps: {report.duplicate_timestamps}")

    warnings: list[str] = []
    if report.out_of_order:
        warnings.append("rows out of chronological order (cleaning sorts them)")
    if report.missing_weekday_sessions:
        warnings.append(
            "missing weekday sessions detected; exchange holidays are not "
            "excluded yet (official calendar pending)"
        )
    if report.extreme_jumps:
        warnings.append(f"{report.extreme_jumps} daily moves >20% (verify vs splits/news)")
    if report.missing_values.get("volume", 0):
        warnings.append("missing volume values (common for indices)")

    report.critical_reasons = critical
    report.warnings = warnings
    report.status = "critical_fail" if critical else ("pass_with_warnings" if warnings else "pass")
    return report
