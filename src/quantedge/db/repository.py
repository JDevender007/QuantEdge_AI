"""Repository functions: instrument/bar upserts and Parquet->DB sync.

Upserts are insert-if-new by natural key (portable across SQLite/PostgreSQL
without dialect-specific ON CONFLICT). Phase 3 volumes are small; a bulk
dialect-native upsert is a Phase 3+ optimization if bar counts grow large.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantedge.core.logging import get_logger
from quantedge.data.storage import ParquetStore
from quantedge.db.models import DatasetRow, FeaturesMetadataRow, HistoricalBarRow, InstrumentRow
from quantedge.features.feature_pipeline import FeatureSpec

log = get_logger(__name__)


def get_or_create_instrument(
    session: Session,
    symbol: str,
    exchange: str,
    instrument_type: str = "unknown",
    name: str | None = None,
    provider_symbol: str | None = None,
) -> InstrumentRow:
    row = session.scalar(
        select(InstrumentRow).where(
            InstrumentRow.symbol == symbol, InstrumentRow.exchange == exchange
        )
    )
    if row is None:
        row = InstrumentRow(
            symbol=symbol,
            exchange=exchange,
            instrument_type=instrument_type,
            name=name,
            provider_symbol=provider_symbol,
        )
        session.add(row)
        session.flush()
    return row


def upsert_bars(session: Session, instrument: InstrumentRow, bars: pd.DataFrame) -> int:
    """Insert only bars whose timestamp is not already stored. Returns insert count."""
    if bars.empty:
        return 0
    existing = set(
        session.scalars(
            select(HistoricalBarRow.timestamp).where(
                HistoricalBarRow.instrument_id == instrument.id
            )
        ).all()
    )
    # Normalize existing timestamps to aware UTC for comparison safety.
    existing_norm = {_as_utc(t) for t in existing}
    new_rows: list[HistoricalBarRow] = []
    seen: set[datetime] = set()
    for _, r in bars.iterrows():
        ts = _as_utc(pd.to_datetime(r["timestamp"]).to_pydatetime())
        if ts in existing_norm or ts in seen:
            continue
        seen.add(ts)
        new_rows.append(
            HistoricalBarRow(
                instrument_id=instrument.id,
                timestamp=ts,
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                adj_close=None if pd.isna(r.get("adj_close")) else float(r["adj_close"]),
                volume=None if pd.isna(r.get("volume")) else int(r["volume"]),
                turnover=None if pd.isna(r.get("turnover")) else float(r["turnover"]),
                vwap=None if pd.isna(r.get("vwap")) else float(r["vwap"]),
                data_source=str(r["data_source"]),
                data_frequency=str(r["data_frequency"]),
                ingestion_timestamp=_as_utc(
                    pd.to_datetime(r["ingestion_timestamp"]).to_pydatetime()
                ),
            )
        )
    session.add_all(new_rows)
    session.flush()
    return len(new_rows)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def register_dataset(
    session: Session,
    *,
    name: str,
    version: str,
    symbol: str,
    data_frequency: str,
    provider: str,
    parquet_path: Path,
    frame: pd.DataFrame,
    quality_status: str = "unknown",
) -> DatasetRow:
    row = session.scalar(
        select(DatasetRow).where(DatasetRow.name == name, DatasetRow.version == version)
    )
    ingestion = (
        _as_utc(pd.to_datetime(frame["ingestion_timestamp"].iloc[0]).to_pydatetime())
        if len(frame)
        else datetime.now(UTC)
    )
    values = dict(
        symbol=symbol,
        data_frequency=data_frequency,
        provider=provider,
        parquet_path=str(parquet_path),
        rows_count=int(len(frame)),
        first_timestamp=_as_utc(pd.to_datetime(frame["timestamp"].min()).to_pydatetime())
        if len(frame)
        else None,
        last_timestamp=_as_utc(pd.to_datetime(frame["timestamp"].max()).to_pydatetime())
        if len(frame)
        else None,
        ingestion_timestamp=ingestion,
        quality_status=quality_status,
    )
    if row is None:
        row = DatasetRow(name=name, version=version, **values)
        session.add(row)
    else:
        for key, val in values.items():
            setattr(row, key, val)
    session.flush()
    return row


def register_feature_metadata(
    session: Session, specs: list[FeatureSpec], version: str = "v1"
) -> int:
    """Upsert feature registry entries. Returns number of specs processed."""
    count = 0
    for spec in specs:
        row = session.scalar(
            select(FeaturesMetadataRow).where(
                FeaturesMetadataRow.feature_name == spec.name,
                FeaturesMetadataRow.version == version,
            )
        )
        values = dict(
            category=spec.category,
            formula=spec.formula,
            input_fields=dict(spec.inputs),
            lookback_window=spec.lookback,
            availability_time=spec.availability,
            missing_handling=spec.missing_handling,
            expected_range=spec.expected_range,
            strategy_compatibility=spec.strategy_compatibility,
        )
        if row is None:
            session.add(FeaturesMetadataRow(feature_name=spec.name, version=version, **values))
        else:
            for key, val in values.items():
                setattr(row, key, val)
        count += 1
    session.flush()
    return count


def sync_processed_parquet(
    session: Session, store: ParquetStore, universe_by_symbol: dict[str, dict] | None = None
) -> dict:
    """Sync every processed bars parquet file into instruments/bars/datasets."""
    summary: dict = {"files": [], "total_bars_inserted": 0, "total_bars_existing": 0}
    universe_by_symbol = universe_by_symbol or {}
    for path in store.processed_files():
        stem = path.stem
        safe_symbol, _, frequency = stem.rpartition("_")
        symbol = (
            "^" + safe_symbol.removeprefix("IDX_")
            if safe_symbol.startswith("IDX_")
            else safe_symbol
        )
        frame = pd.read_parquet(path, engine="pyarrow")
        if frame.empty:
            continue
        meta = universe_by_symbol.get(symbol, {})
        instrument = get_or_create_instrument(
            session,
            symbol=symbol,
            exchange=str(frame.iloc[0].get("exchange", "NSE")),
            instrument_type=str(
                meta.get("instrument_type", "benchmark" if symbol.startswith("^") else "equity")
            ),
            name=meta.get("name"),
            provider_symbol=meta.get("yahoo_symbol"),
        )
        inserted = upsert_bars(session, instrument, frame)
        provider = str(frame.iloc[0].get("data_source", "unknown"))
        version = _as_utc(
            pd.to_datetime(frame["ingestion_timestamp"].iloc[0]).to_pydatetime()
        ).strftime("%Y%m%d")
        register_dataset(
            session,
            name=f"{symbol}_{frequency}",
            version=version,
            symbol=symbol,
            data_frequency=frequency,
            provider=provider,
            parquet_path=path,
            frame=frame,
            quality_status="validated_phase2",
        )
        summary["files"].append(
            {
                "symbol": symbol,
                "frequency": frequency,
                "rows_in_file": int(len(frame)),
                "bars_inserted": inserted,
            }
        )
        summary["total_bars_inserted"] += inserted
        summary["total_bars_existing"] += int(len(frame)) - inserted
        log.info("synced %s %s: inserted=%d", symbol, frequency, inserted)
    session.commit()
    return summary
