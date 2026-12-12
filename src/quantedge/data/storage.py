"""Storage: raw CSV (never overwritten) + processed Parquet (Phase 2).

Raw files land in data/raw/<provider>/<SYMBOL>_<freq>_<ingestion-stamp>.csv
with a unique name per run, so an earlier raw snapshot is never overwritten.
Processed files land in data/processed/bars/<SYMBOL>_<freq>.parquet with a
JSON metadata sidecar (provider, ingestion time, row counts, date range).
All of data/ except README/.gitkeep is git-ignored: no market data in Git.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from quantedge.data.schemas import CANONICAL_COLUMNS


def _safe_symbol(symbol: str) -> str:
    return symbol.replace("^", "IDX_").replace("/", "_")


class ParquetStore:
    def __init__(self, data_dir: Path | str):
        self.data_dir = Path(data_dir)

    def raw_dir(self, provider: str) -> Path:
        return self.data_dir / "raw" / provider

    def processed_path(self, symbol: str, frequency: str) -> Path:
        return self.data_dir / "processed" / "bars" / f"{_safe_symbol(symbol)}_{frequency}.parquet"

    def save_raw(
        self,
        df: pd.DataFrame,
        provider: str,
        symbol: str,
        frequency: str,
        ingestion_timestamp: datetime,
    ) -> Path:
        """Write a uniquely-named raw CSV snapshot; never overwrites."""
        directory = self.raw_dir(provider)
        directory.mkdir(parents=True, exist_ok=True)
        stamp = ingestion_timestamp.astimezone(UTC).strftime("%Y%m%dT%H%M%S")
        path = directory / f"{_safe_symbol(symbol)}_{frequency}_{stamp}.csv"
        if path.exists():  # same-second rerun: keep both snapshots
            path = directory / f"{_safe_symbol(symbol)}_{frequency}_{stamp}_2.csv"
        df.to_csv(path, index=False)
        return path

    def save_processed(
        self,
        df: pd.DataFrame,
        symbol: str,
        frequency: str,
        provider: str,
        ingestion_timestamp: datetime,
        extra_meta: dict | None = None,
    ) -> Path:
        path = self.processed_path(symbol, frequency)
        path.parent.mkdir(parents=True, exist_ok=True)
        ordered = df[CANONICAL_COLUMNS]
        ordered.to_parquet(path, engine="pyarrow", index=False)
        meta = {
            "symbol": symbol,
            "data_frequency": frequency,
            "provider": provider,
            "rows": int(len(ordered)),
            "first_timestamp": str(ordered["timestamp"].min()) if len(ordered) else None,
            "last_timestamp": str(ordered["timestamp"].max()) if len(ordered) else None,
            "ingestion_timestamp": ingestion_timestamp.astimezone(UTC).isoformat(),
            "columns": CANONICAL_COLUMNS,
        }
        if extra_meta:
            meta.update(extra_meta)
        path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return path

    def load_processed(self, symbol: str, frequency: str) -> pd.DataFrame:
        path = self.processed_path(symbol, frequency)
        if not path.is_file():
            raise FileNotFoundError(f"No processed parquet for {symbol} {frequency}: {path}")
        return pd.read_parquet(path, engine="pyarrow")

    def processed_files(self) -> list[Path]:
        bars_dir = self.data_dir / "processed" / "bars"
        if not bars_dir.is_dir():
            return []
        return sorted(bars_dir.glob("*.parquet"))
