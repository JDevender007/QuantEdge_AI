"""Provider tests with hand-made fixture payloads (not market data)."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from quantedge.core.exceptions import ProviderError
from quantedge.data.providers.csv_provider import CsvFileProvider
from quantedge.data.providers.yahoo import YahooChartProvider, parse_chart_payload, to_yahoo_symbol

IST = ZoneInfo("Asia/Kolkata")
INGEST = datetime(2026, 1, 10, tzinfo=UTC)


def _epoch(y, m, d):
    return int(datetime(y, m, d, tzinfo=IST).timestamp())


def _fixture_payload():
    return {
        "chart": {
            "error": None,
            "result": [
                {
                    "meta": {"timezone": "Asia/Kolkata", "symbol": "TEST.NS"},
                    "timestamp": [_epoch(2026, 1, 5), _epoch(2026, 1, 6)],
                    "indicators": {
                        "quote": [
                            {
                                "open": [100.0, 101.0],
                                "high": [102.0, 103.0],
                                "low": [99.0, 100.0],
                                "close": [101.0, None],
                                "volume": [1000, 2000],
                            }
                        ],
                        "adjclose": [{"adjclose": [99.5, None]}],
                    },
                    "events": {
                        "dividends": {str(_epoch(2026, 1, 6)): {"amount": 2.5}},
                        "splits": {str(_epoch(2026, 1, 5)): {"numerator": 2, "denominator": 1}},
                    },
                }
            ],
        }
    }


def test_to_yahoo_symbol_mapping():
    assert to_yahoo_symbol("RELIANCE", "NSE") == "RELIANCE.NS"
    assert to_yahoo_symbol("RELIANCE", "BSE") == "RELIANCE.BO"
    assert to_yahoo_symbol("^NSEI", "NSE") == "^NSEI"


def test_parse_chart_payload_bars_and_actions():
    bars, actions = parse_chart_payload(_fixture_payload(), "TEST", "NSE", "1d", INGEST)
    assert len(bars) == 2
    # Midnight IST 2026-01-05 == 2026-01-04 18:30 UTC
    assert bars[0].timestamp == datetime(2026, 1, 4, 18, 30, tzinfo=UTC)
    assert bars[0].close == 101.0
    assert bars[0].adj_close == 99.5
    assert bars[1].close is None  # missing values preserved for validator, not hidden
    assert bars[0].data_frequency == "1d"
    assert {(a.action_type) for a in actions} == {"dividend", "split"}
    assert actions[0].ratio == "2:1"


def test_parse_chart_payload_error_raises():
    with pytest.raises(ProviderError):
        parse_chart_payload({"chart": {"error": "boom", "result": None}}, "X", "NSE", "1d", INGEST)


class _FakeResponse:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


class _FakeSession:
    def __init__(self, response):
        self._response = response

    def get(self, url, params=None, timeout=None):
        return self._response


def test_yahoo_http_error_raises_provider_error():
    provider = YahooChartProvider(session=_FakeSession(_FakeResponse(429, text="slow down")))
    with pytest.raises(ProviderError, match="429"):
        provider.get_historical_data("RELIANCE", "1d", period="1y")


def test_yahoo_provider_via_fake_session():
    provider = YahooChartProvider(session=_FakeSession(_FakeResponse(200, _fixture_payload())))
    bars = provider.get_historical_data("TEST.NS", "1d", period="1y")
    assert bars[0].symbol == "TEST"


def test_csv_provider_roundtrip(tmp_path):
    (tmp_path / "TEST_1d.csv").write_text(
        "timestamp,open,high,low,close,volume\n"
        "2026-01-05,100,102,99,101,1000\n"
        "2026-01-06,101,103,100,102,1200\n",
        encoding="utf-8",
    )
    provider = CsvFileProvider(tmp_path)
    bars = provider.get_historical_data("TEST", "1d")
    assert len(bars) == 2
    assert bars[0].timestamp == datetime(2026, 1, 4, 18, 30, tzinfo=UTC)
    assert provider.get_instruments()[0].symbol == "TEST"
    with pytest.raises(ProviderError, match="not found"):
        provider.get_historical_data("MISSING", "1d")
