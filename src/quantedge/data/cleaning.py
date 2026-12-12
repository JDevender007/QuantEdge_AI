"""Cleaning/normalization for canonical bar frames (Phase 2).

Cleaning is explicit and counted — nothing is dropped silently:
  * rows with any missing OHLC are dropped (counted)
  * exact duplicate rows are dropped (counted)
  * rows are sorted chronologically
Conflicting duplicates (same timestamp, different OHLC) are KEPT so the
validator can critical-fail them instead of guessing which value is right.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from quantedge.data.schemas import CANONICAL_COLUMNS


@dataclass
class CleaningReport:
    rows_before: int
    rows_after: int
    dropped_missing_ohlc: int = 0
    dropped_exact_duplicates: int = 0

    def to_dict(self) -> dict:
        return {
            "rows_before": self.rows_before,
            "rows_after": self.rows_after,
            "dropped_missing_ohlc": self.dropped_missing_ohlc,
            "dropped_exact_duplicates": self.dropped_exact_duplicates,
        }


def bars_to_frame(bars: list) -> pd.DataFrame:
    """Provider Bar records -> canonical DataFrame with stable dtypes."""
    if not bars:
        return pd.DataFrame(columns=CANONICAL_COLUMNS)
    df = pd.DataFrame([b.to_dict() for b in bars], columns=CANONICAL_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["ingestion_timestamp"] = pd.to_datetime(df["ingestion_timestamp"], utc=True)
    df["volume"] = df["volume"].astype("Int64")
    return df


def clean_bars(df: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    report = CleaningReport(rows_before=len(df), rows_after=len(df))
    cleaned = df.copy()

    before = len(cleaned)
    cleaned = cleaned.dropna(subset=["open", "high", "low", "close"]).copy()
    report.dropped_missing_ohlc = before - len(cleaned)

    before = len(cleaned)
    cleaned = cleaned.drop_duplicates(subset=CANONICAL_COLUMNS, keep="first").copy()
    report.dropped_exact_duplicates = before - len(cleaned)

    cleaned = cleaned.sort_values("timestamp", kind="stable").reset_index(drop=True)
    report.rows_after = len(cleaned)
    return cleaned, report
