"""Ingestion pipeline (Phase 2): provider -> raw -> validate -> clean ->
validate -> processed Parquet + data-quality report.

Fail-closed: if cleaned data still has critical validation failures, no
processed Parquet is written for that symbol and the result status is
``failed``. Every run writes a JSON quality report under
reports/data_quality/ (or <data_dir>/../reports/data_quality).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from quantedge.core.exceptions import ProviderError
from quantedge.core.logging import get_logger
from quantedge.data.cleaning import bars_to_frame, clean_bars
from quantedge.data.providers.base import BaseProvider
from quantedge.data.schemas import Instrument
from quantedge.data.storage import ParquetStore
from quantedge.data.validators import validate_bars

log = get_logger(__name__)


@dataclass
class IngestionResult:
    symbol: str
    status: str  # ok | failed
    rows_raw: int = 0
    rows_processed: int = 0
    raw_path: str | None = None
    processed_path: str | None = None
    report: dict = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "status": self.status,
            "rows_raw": self.rows_raw,
            "rows_processed": self.rows_processed,
            "raw_path": self.raw_path,
            "processed_path": self.processed_path,
            "report": self.report,
            "error": self.error,
        }


class IngestionPipeline:
    def __init__(self, provider: BaseProvider, store: ParquetStore, reports_dir: Path | str):
        self.provider = provider
        self.store = store
        self.reports_dir = Path(reports_dir)

    def ingest_symbol(
        self,
        instrument: Instrument,
        frequency: str = "1d",
        period: str = "1y",
        ingestion_timestamp: datetime | None = None,
        start: date | None = None,
        end: date | None = None,
    ) -> IngestionResult:
        ingested_at = ingestion_timestamp or datetime.now(UTC)
        provider_symbol = instrument.provider_symbol or instrument.symbol
        result = IngestionResult(symbol=instrument.symbol, status="failed")

        try:
            bars = self.provider.get_historical_data(
                symbol=provider_symbol, frequency=frequency, period=period, start=start, end=end
            )
        except ProviderError as exc:
            result.error = str(exc)
            log.error("ingest failed for %s: %s", instrument.symbol, exc)
            return result

        raw_df = bars_to_frame(bars)
        result.rows_raw = len(raw_df)
        if raw_df.empty:
            result.error = "provider returned zero bars"
            return result

        raw_path = self.store.save_raw(
            raw_df, self.provider.name, instrument.symbol, frequency, ingested_at
        )
        result.raw_path = str(raw_path)

        raw_report = validate_bars(raw_df, instrument.symbol, frequency)
        cleaned_df, cleaning = clean_bars(raw_df)
        cleaned_report = validate_bars(cleaned_df, instrument.symbol, frequency)

        result.rows_processed = len(cleaned_df)
        result.report = {
            "raw_validation": raw_report.to_dict(),
            "cleaning": cleaning.to_dict(),
            "cleaned_validation": cleaned_report.to_dict(),
            "provider": self.provider.name,
            "frequency": frequency,
            "period": period,
            "ingestion_timestamp": ingested_at.isoformat(),
        }

        if cleaned_report.status == "critical_fail" or cleaned_df.empty:
            result.error = "critical validation failed after cleaning: " + "; ".join(
                cleaned_report.critical_reasons or ["empty after cleaning"]
            )
            log.error("ingest %s rejected: %s", instrument.symbol, result.error)
            return result

        processed_path = self.store.save_processed(
            cleaned_df,
            symbol=instrument.symbol,
            frequency=frequency,
            provider=self.provider.name,
            ingestion_timestamp=ingested_at,
            extra_meta={
                "cleaning": cleaning.to_dict(),
                "cleaned_validation_status": cleaned_report.status,
            },
        )
        result.processed_path = str(processed_path)
        result.status = "ok"
        log.info(
            "ingested %s: raw=%d processed=%d status=%s",
            instrument.symbol,
            result.rows_raw,
            result.rows_processed,
            cleaned_report.status,
        )
        return result

    def write_quality_report(self, results: list[IngestionResult], run_timestamp: datetime) -> Path:
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        stamp = run_timestamp.astimezone(UTC).strftime("%Y%m%dT%H%M%S")
        path = self.reports_dir / f"ingest_{stamp}_quality.json"
        payload = {
            "run_timestamp": run_timestamp.astimezone(UTC).isoformat(),
            "provider": self.provider.name,
            "summary": {
                "symbols_ok": sum(1 for r in results if r.status == "ok"),
                "symbols_failed": sum(1 for r in results if r.status != "ok"),
                "rows_raw_total": sum(r.rows_raw for r in results),
                "rows_processed_total": sum(r.rows_processed for r in results),
            },
            "results": [r.to_dict() for r in results],
        }
        path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        return path


def run_download(
    provider: BaseProvider,
    instruments: list[Instrument],
    data_dir: Path | str,
    reports_dir: Path | str,
    frequency: str = "1d",
    period: str = "1y",
    symbols: list[str] | None = None,
    start: date | None = None,
    end: date | None = None,
) -> tuple[list[IngestionResult], Path]:
    """Ingest every selected instrument; always write the quality report."""
    selected = [i for i in instruments if not symbols or i.symbol in symbols]
    if not selected:
        raise ProviderError(f"No instruments selected (symbols={symbols})")
    store = ParquetStore(data_dir)
    pipeline = IngestionPipeline(provider, store, reports_dir)
    results = [
        pipeline.ingest_symbol(inst, frequency=frequency, period=period, start=start, end=end)
        for inst in selected
    ]
    report_path = pipeline.write_quality_report(results, datetime.now(UTC))
    return results, report_path
