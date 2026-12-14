"""Cycle 29: deep-history download wiring (start/end) regression tests.

Covers the Yahoo chart-endpoint fix: `period1` without `period2` makes
Yahoo answer `endDate = -1`, so a `start`-only request must default
`period2` to now. Also covers CLI/pipeline passthrough of --start/--end.
Fixture payloads only - no market data, no network.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from quantedge.data.pipeline import IngestionPipeline
from quantedge.data.providers.base import BaseProvider, ProviderCapabilities
from quantedge.data.providers.yahoo import YahooChartProvider
from quantedge.data.schemas import Bar, Instrument
from quantedge.data.storage import ParquetStore
from quantedge.main import build_parser

IST = ZoneInfo("Asia/Kolkata")
INGEST = datetime(2026, 1, 12, tzinfo=UTC)


def _epoch(y: int, m: int, d: int) -> int:
    return int(datetime(y, m, d, tzinfo=IST).timestamp())


def _one_bar_payload() -> dict:
    return {
        "chart": {
            "error": None,
            "result": [
                {
                    "meta": {"timezone": "Asia/Kolkata", "symbol": "TEST.NS"},
                    "timestamp": [_epoch(2026, 1, 5)],
                    "indicators": {
                        "quote": [
                            {
                                "open": [100.0],
                                "high": [102.0],
                                "low": [99.0],
                                "close": [101.0],
                                "volume": [1000],
                            }
                        ],
                        "adjclose": [{"adjclose": [99.5]}],
                    },
                    "events": {},
                }
            ],
        }
    }


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200

    def json(self):
        return self._payload


class _RecordingSession:
    """Captures the params Yahoo would receive."""

    def __init__(self, payload):
        self._payload = payload
        self.calls: list[dict] = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(dict(params or {}))
        return _FakeResponse(self._payload)


def test_yahoo_start_without_end_sends_period2_now():
    """Regression: period1 alone -> Yahoo `endDate = -1` (cycle 29 fix)."""
    session = _RecordingSession(_one_bar_payload())
    provider = YahooChartProvider(session=session)
    provider.get_historical_data("TEST.NS", "1d", start=date(2010, 1, 1))
    (params,) = session.calls
    assert "period1" in params
    assert "period2" in params, "start-only request must default period2 to now"
    assert params["period2"] > params["period1"]
    assert "range" not in params, "period1/period2 and range are mutually exclusive"


def test_yahoo_start_and_end_send_exact_bounds():
    session = _RecordingSession(_one_bar_payload())
    provider = YahooChartProvider(session=session)
    provider.get_historical_data(
        "TEST.NS", "1d", start=date(2010, 1, 1), end=date(2016, 9, 30)
    )
    (params,) = session.calls
    assert params["period1"] == _epoch(2010, 1, 1)
    assert params["period2"] == _epoch(2016, 9, 30)


def test_yahoo_no_dates_falls_back_to_range():
    session = _RecordingSession(_one_bar_payload())
    provider = YahooChartProvider(session=session)
    provider.get_historical_data("TEST.NS", "1d", period="1y")
    (params,) = session.calls
    assert params["range"] == "1y"
    assert "period1" not in params and "period2" not in params


def test_end_only_still_sends_range_for_lower_bound():
    """end without start keeps Yahoo `range` for the lower bound."""
    session = _RecordingSession(_one_bar_payload())
    provider = YahooChartProvider(session=session)
    provider.get_historical_data("TEST.NS", "1d", end=date(2026, 12, 14), period="5y")
    (params,) = session.calls
    assert params["range"] == "5y"
    assert params["period2"] == _epoch(2026, 12, 14)


class _RecordingProvider(BaseProvider):
    name = "recording"

    def __init__(self, bars):
        self._bars = bars
        self.seen: list[tuple] = []

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(name=self.name, frequencies=("1d",))

    def get_instruments(self, symbols=None):
        return [Instrument(symbol="TEST", exchange="NSE")]

    def get_historical_data(self, symbol, frequency="1d", start=None, end=None, period=None):
        self.seen.append((start, end, frequency))
        return list(self._bars)


def _bar(day_offset: int) -> Bar:
    ts = datetime(2026, 1, 5, tzinfo=IST) + timedelta(days=day_offset)
    return Bar(
        timestamp=ts.astimezone(UTC),
        exchange="NSE",
        symbol="TEST",
        open=100.0,
        high=102.0,
        low=99.0,
        close=101.0,
        adj_close=101.0,
        volume=1000,
        data_source="stub",
        data_frequency="1d",
        ingestion_timestamp=INGEST,
    )


def test_pipeline_forwards_start_end_to_provider(tmp_path):
    provider = _RecordingProvider([_bar(0), _bar(1)])
    pipeline = IngestionPipeline(provider, ParquetStore(tmp_path / "bars"), tmp_path / "reports")
    result = pipeline.ingest_symbol(
        Instrument(symbol="TEST", exchange="NSE"),
        frequency="1d",
        ingestion_timestamp=INGEST,
        start=date(2010, 1, 1),
        end=None,
    )
    assert result.error is None
    assert provider.seen == [(date(2010, 1, 1), None, "1d")]


def test_cli_download_accepts_start_end():
    args = build_parser().parse_args(
        ["data", "download", "--start", "2010-01-01", "--end", "2026-12-14"]
    )
    assert args.start == "2010-01-01"
    assert args.end == "2026-12-14"


def test_cli_download_start_defaults_end_to_none():
    """No --end means provider-side 'now' default, not a parse error."""
    args = build_parser().parse_args(["data", "download", "--start", "2010-01-01"])
    assert args.start == "2010-01-01"
    assert args.end is None
