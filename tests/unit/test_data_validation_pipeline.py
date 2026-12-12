"""Validator/cleaning/pipeline/storage tests using a stub provider."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from quantedge.core.exceptions import ConfigError
from quantedge.data.cleaning import bars_to_frame, clean_bars
from quantedge.data.pipeline import IngestionPipeline
from quantedge.data.providers.base import BaseProvider, ProviderCapabilities
from quantedge.data.schemas import Bar, Instrument
from quantedge.data.storage import ParquetStore
from quantedge.data.universe import load_universe
from quantedge.data.validators import validate_bars
from quantedge.main import main

IST = ZoneInfo("Asia/Kolkata")
INGEST = datetime(2026, 1, 12, tzinfo=UTC)


def _bar(day_offset: int, close: float | None = 101.0, high: float | None = None) -> Bar:
    ts = datetime(2026, 1, 5, tzinfo=IST) + timedelta(days=day_offset)
    return Bar(
        timestamp=ts.astimezone(UTC),
        exchange="NSE",
        symbol="TEST",
        open=100.0,
        high=high if high is not None else 102.0,
        low=99.0,
        close=close,
        adj_close=close,
        volume=1000,
        data_source="stub",
        data_frequency="1d",
        ingestion_timestamp=INGEST,
    )


class StubProvider(BaseProvider):
    name = "stub"

    def __init__(self, bars):
        self._bars = bars

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(name=self.name, frequencies=("1d",))

    def get_instruments(self, symbols=None):
        return [Instrument(symbol="TEST", exchange="NSE")]

    def get_historical_data(self, symbol, frequency="1d", start=None, end=None, period=None):
        return list(self._bars)


def test_valid_bars_pass():
    df = bars_to_frame([_bar(0), _bar(1), _bar(2)])
    report = validate_bars(df, "TEST", "1d")
    assert report.status in ("pass", "pass_with_warnings")
    assert report.critical_reasons == []


def test_invalid_ohlc_is_critical():
    df = bars_to_frame([_bar(0, close=105.0, high=102.0)])  # close above high
    report = validate_bars(df, "TEST", "1d")
    assert report.status == "critical_fail"
    assert report.invalid_ohlc == 1


def test_out_of_order_detected():
    df = bars_to_frame([_bar(2), _bar(0), _bar(1)])
    report = validate_bars(df, "TEST", "1d")
    assert report.out_of_order >= 1


def test_cleaning_counts_drops():
    bars = [_bar(0), _bar(0), _bar(1, close=None), _bar(2)]
    df = bars_to_frame(bars)
    cleaned, cleaning = clean_bars(df)
    assert cleaning.dropped_missing_ohlc == 1
    assert cleaning.dropped_exact_duplicates == 1
    assert len(cleaned) == 2
    assert validate_bars(cleaned, "TEST", "1d").status != "critical_fail"


def test_conflicting_duplicate_survives_cleaning_and_fails():
    bars = [_bar(0, close=101.0), _bar(0, close=103.0, high=104.0), _bar(1)]
    cleaned, _ = clean_bars(bars_to_frame(bars))
    report = validate_bars(cleaned, "TEST", "1d")
    assert report.status == "critical_fail"
    assert report.duplicate_timestamps == 1


def test_pipeline_end_to_end(tmp_path):
    bars = [_bar(0), _bar(0), _bar(1, close=None), _bar(2), _bar(3)]
    store = ParquetStore(tmp_path / "data")
    pipeline = IngestionPipeline(StubProvider(bars), store, tmp_path / "reports")
    result = pipeline.ingest_symbol(
        Instrument(symbol="TEST", exchange="NSE"), ingestion_timestamp=INGEST
    )
    assert result.status == "ok"
    assert result.rows_raw == 5
    assert result.rows_processed == 3  # 1 missing-close + 1 exact dupe removed
    assert result.report["cleaning"]["dropped_missing_ohlc"] == 1

    loaded = store.load_processed("TEST", "1d")
    assert len(loaded) == 3
    assert list(loaded["timestamp"]) == sorted(loaded["timestamp"])


def test_pipeline_rejects_invalid_ohlc_without_processed(tmp_path):
    bars = [_bar(0, close=105.0, high=102.0)]
    store = ParquetStore(tmp_path / "data")
    pipeline = IngestionPipeline(StubProvider(bars), store, tmp_path / "reports")
    result = pipeline.ingest_symbol(
        Instrument(symbol="TEST", exchange="NSE"), ingestion_timestamp=INGEST
    )
    assert result.status == "failed"
    assert result.processed_path is None
    assert store.processed_files() == []


def test_pipeline_quality_report_written(tmp_path):
    pipeline = IngestionPipeline(
        StubProvider([_bar(0)]), ParquetStore(tmp_path / "data"), tmp_path / "reports"
    )
    result = pipeline.ingest_symbol(
        Instrument(symbol="TEST", exchange="NSE"), ingestion_timestamp=INGEST
    )
    path = pipeline.write_quality_report([result], INGEST)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["summary"]["symbols_ok"] == 1


def test_shipped_universe_loads():
    from quantedge.core.config import default_config_dir

    universe = load_universe(default_config_dir())
    instruments = universe.instruments()
    symbols = {i.symbol for i in instruments}
    assert "^NSEI" in symbols
    assert {"RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK"} <= symbols


def test_cli_data_validate_empty_dir_fails(tmp_path, capsys):
    rc = main(["data", "validate", "--data-dir", str(tmp_path)])
    assert rc == 2
    assert "no processed parquet" in capsys.readouterr().err


def test_cli_data_validate_ok(tmp_path, capsys):
    store = ParquetStore(tmp_path)
    pipeline = IngestionPipeline(StubProvider([_bar(0), _bar(1)]), store, tmp_path / "reports")
    result = pipeline.ingest_symbol(
        Instrument(symbol="TEST", exchange="NSE"), ingestion_timestamp=INGEST
    )
    assert result.status == "ok"
    rc = main(["data", "validate", "--data-dir", str(tmp_path)])
    assert rc == 0


def test_bad_universe_rejected(tmp_path):
    cfg = tmp_path
    (cfg / "universe.yaml").write_text("as_of: '2026-01-01'\nsymbols: []\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_universe(cfg)
