"""Local CSV file provider.

Reads manually downloaded files (e.g. official NSE/BSE downloads) from a
directory as ``<SYMBOL>_<frequency>.csv`` with columns:
``timestamp,open,high,low,close,volume`` (``adj_close,turnover,vwap``
optional, case-insensitive). Naive timestamps are interpreted as
Asia/Kolkata exchange time and converted to canonical UTC.
This is the drop-in path for replacing Yahoo with official files later.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from quantedge.core.exceptions import ProviderError
from quantedge.data.providers.base import BaseProvider, ProviderCapabilities
from quantedge.data.schemas import SUPPORTED_FREQUENCIES, Bar, Instrument

IST = ZoneInfo("Asia/Kolkata")


class CsvFileProvider(BaseProvider):
    name = "csv_file"

    def __init__(self, root: Path | str):
        self._root = Path(root)
        if not self._root.is_dir():
            raise ProviderError(f"CSV provider root is not a directory: {self._root}")

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.name,
            frequencies=SUPPORTED_FREQUENCIES,
            historical=True,
            latest_quote=False,
            corporate_actions=False,
            market_depth=False,
            notes="Local files only; no network, no live quotes.",
        )

    def _path_for(self, symbol: str, frequency: str) -> Path:
        return self._root / f"{symbol}_{frequency}.csv"

    def get_instruments(self, symbols: list[str] | None = None) -> list[Instrument]:
        instruments: list[Instrument] = []
        for path in sorted(self._root.glob("*.csv")):
            stem = path.stem  # e.g. RELIANCE_1d
            symbol = stem.rsplit("_", 1)[0] if "_" in stem else stem
            if symbols and symbol not in symbols:
                continue
            instruments.append(Instrument(symbol=symbol, exchange="NSE", provider_symbol=stem))
        return instruments

    def get_historical_data(
        self,
        symbol: str,
        frequency: str = "1d",
        start: date | None = None,
        end: date | None = None,
        period: str | None = None,
    ) -> list[Bar]:
        path = self._path_for(symbol, frequency)
        if not path.is_file():
            raise ProviderError(f"CSV file not found: {path}")
        df = pd.read_csv(path)
        df.columns = [str(c).strip().lower() for c in df.columns]
        required = {"timestamp", "open", "high", "low", "close"}
        missing = required - set(df.columns)
        if missing:
            raise ProviderError(f"{path} missing columns {sorted(missing)}; has {list(df.columns)}")

        stamps = pd.to_datetime(df["timestamp"], errors="raise")
        ingestion = datetime.now(UTC)
        bars: list[Bar] = []
        for idx, row in df.iterrows():
            ts = stamps.loc[idx]
            ts_py = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts
            if ts_py.tzinfo is None:
                ts_py = ts_py.replace(tzinfo=IST)
            ts_utc = ts_py.astimezone(UTC)
            if start is not None and ts_utc.date() < start:
                continue
            if end is not None and ts_utc.date() > end:
                continue

            def _optional(row_, col: str):
                if col not in df.columns:
                    return None
                val = row_[col]
                return None if pd.isna(val) else float(val)

            volume = _optional(row, "volume")
            bars.append(
                Bar(
                    timestamp=ts_utc,
                    exchange="NSE",
                    symbol=symbol,
                    open=_optional(row, "open"),
                    high=_optional(row, "high"),
                    low=_optional(row, "low"),
                    close=_optional(row, "close"),
                    adj_close=_optional(row, "adj_close"),
                    volume=int(volume) if volume is not None else None,
                    turnover=_optional(row, "turnover"),
                    vwap=_optional(row, "vwap"),
                    data_source=self.name,
                    data_frequency=frequency,
                    ingestion_timestamp=ingestion,
                )
            )
        bars.sort(key=lambda b: b.timestamp)
        return bars
