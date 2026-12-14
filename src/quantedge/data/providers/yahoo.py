"""Yahoo Finance chart-API provider (initial Phase 2 research source).

Reality check (verified live 2026-12-11): the unofficial chart endpoint
``query2.finance.yahoo.com/v8/finance/chart/<symbol>`` returns 200 from this
machine for ``^NSEI`` and ``RELIANCE.NS`` with daily bars. It is NOT an
official documented API: no SLA, rate limits unknown, may require cookies/
crumbs later, and Yahoo data terms restrict redistribution/commercial use.
Therefore: local research only, raw files stay git-ignored, and this adapter
is disposable behind BaseProvider — see docs/data_sources.md.

Daily bar timestamps from Yahoo are midnight Asia/Kolkata of the trading
day; they are converted to canonical UTC (previous day 18:30 UTC).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from quantedge.core.exceptions import ProviderError
from quantedge.data.providers.base import BaseProvider, ProviderCapabilities
from quantedge.data.schemas import (
    SUPPORTED_FREQUENCIES,
    Bar,
    CorporateAction,
    Instrument,
    Quote,
)

IST = ZoneInfo("Asia/Kolkata")
_INTERVAL_MAP = {"1m": "1m", "5m": "5m", "15m": "15m", "60m": "60m", "1d": "1d", "1wk": "1wk"}
_VALID_RANGES = {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"}


def to_yahoo_symbol(symbol: str, exchange: str = "NSE") -> str:
    """Map a canonical symbol to Yahoo's symbol (RELIANCE.NS / RELIANCE.BO)."""
    if symbol.startswith("^"):  # index, e.g. ^NSEI, ^NSEBANK
        return symbol
    if exchange.upper() == "BSE":
        return f"{symbol}.BO"
    return f"{symbol}.NS"


def _epoch_to_utc(epoch: int, tz: ZoneInfo) -> datetime:
    return datetime.fromtimestamp(epoch, tz=tz).astimezone(UTC)


def parse_chart_payload(
    payload: dict,
    canonical_symbol: str,
    exchange: str,
    frequency: str,
    ingestion_timestamp: datetime,
) -> tuple[list[Bar], list[CorporateAction]]:
    """Pure parser for a Yahoo chart payload -> (bars, corporate actions).

    Separated from HTTP so it is unit-testable with fixture payloads.
    Bars keep None for missing provider values; validators flag them.
    """
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise ProviderError(f"Yahoo chart error for {canonical_symbol}: {chart['error']}")
    results = chart.get("result") or []
    if not results:
        raise ProviderError(f"Yahoo chart returned no result for {canonical_symbol}")
    result = results[0]
    meta = result.get("meta") or {}
    tz_name = str(meta.get("timezone") or "Asia/Kolkata")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:  # unknown tz label -> exchange timezone is the safe default
        tz = IST

    timestamps: list[int] = result.get("timestamp") or []
    indicators = result.get("indicators") or {}
    quote_block = (indicators.get("quote") or [{}])[0]
    adj_block = (indicators.get("adjclose") or [{}])[0] if indicators.get("adjclose") else {}
    adj_values = adj_block.get("adjclose") or []

    def col(name: str, idx: int):
        values = quote_block.get(name) or []
        return values[idx] if idx < len(values) else None

    bars: list[Bar] = []
    for idx, epoch in enumerate(timestamps):
        adj = adj_values[idx] if idx < len(adj_values) else None
        volume = col("volume", idx)
        bars.append(
            Bar(
                timestamp=_epoch_to_utc(int(epoch), tz),
                exchange=exchange,
                symbol=canonical_symbol,
                open=col("open", idx),
                high=col("high", idx),
                low=col("low", idx),
                close=col("close", idx),
                adj_close=adj,
                volume=int(volume) if volume is not None else None,
                turnover=None,
                vwap=None,
                data_source="yahoo_finance_chart",
                data_frequency=frequency,
                ingestion_timestamp=ingestion_timestamp,
            )
        )

    actions: list[CorporateAction] = []
    events = result.get("events") or {}
    for epoch_str, div in (events.get("dividends") or {}).items():
        actions.append(
            CorporateAction(
                symbol=canonical_symbol,
                action_type="dividend",
                effective_date=_epoch_to_utc(int(epoch_str), tz),
                amount=float(div["amount"]) if div.get("amount") is not None else None,
                source="yahoo_finance_chart",
                raw=dict(div),
            )
        )
    for epoch_str, split in (events.get("splits") or {}).items():
        num, den = split.get("numerator"), split.get("denominator")
        actions.append(
            CorporateAction(
                symbol=canonical_symbol,
                action_type="split",
                effective_date=_epoch_to_utc(int(epoch_str), tz),
                ratio=f"{num}:{den}" if num is not None and den is not None else None,
                source="yahoo_finance_chart",
                raw=dict(split),
            )
        )
    actions.sort(key=lambda a: a.effective_date)
    return bars, actions


class YahooChartProvider(BaseProvider):
    """Historical bars via the Yahoo chart endpoint. See module docstring
    for the unofficial-endpoint limitations; treat as replaceable."""

    name = "yahoo_finance_chart"

    def __init__(self, session=None, timeout: int = 20, host: str = "query2.finance.yahoo.com"):
        self._session = session  # injectable for tests; defaults to requests lazily
        self._timeout = timeout
        self._host = host

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            name=self.name,
            frequencies=tuple(f for f in SUPPORTED_FREQUENCIES if f in _INTERVAL_MAP),
            historical=True,
            latest_quote=True,
            corporate_actions=True,
            market_depth=False,
            notes="Unofficial endpoint; research use only; may be rate-limited/blocked.",
        )

    def _http_get(self, url: str, params: dict) -> dict:
        if self._session is None:
            import requests  # lazy: keeps import cheap, matches Phase 2 dep

            self._session = requests.Session()
            self._session.headers.update(
                {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) QuantEdgeAI/0.1 research"}
            )
        try:
            resp = self._session.get(url, params=params, timeout=self._timeout)
        except Exception as exc:
            raise ProviderError(f"Yahoo request failed for {url}: {exc}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"Yahoo HTTP {resp.status_code} for {url}: {resp.text[:200]!r}")
        try:
            return resp.json()
        except ValueError as exc:
            raise ProviderError(f"Yahoo returned non-JSON for {url}") from exc

    def _chart_url(self, yahoo_symbol: str) -> str:
        return f"https://{self._host}/v8/finance/chart/{quote(yahoo_symbol, safe='')}"

    def get_instruments(self, symbols: list[str] | None = None) -> list[Instrument]:
        if not symbols:
            raise ProviderError(
                "YahooChartProvider.get_instruments requires explicit symbols in Phase 2 "
                "(no reliable constituent listing endpoint); use config/universe.yaml."
            )
        instruments: list[Instrument] = []
        for sym in symbols:
            yahoo_symbol = (
                sym
                if sym.endswith((".NS", ".BO")) or sym.startswith("^")
                else to_yahoo_symbol(sym, "NSE")
            )
            if yahoo_symbol.startswith("^"):
                canonical = yahoo_symbol
                itype = "benchmark"
            else:
                canonical = yahoo_symbol.rsplit(".", 1)[0]
                itype = "equity"
            instruments.append(
                Instrument(
                    symbol=canonical,
                    exchange="NSE",
                    instrument_type=itype,  # type: ignore[arg-type]
                    provider_symbol=yahoo_symbol,
                )
            )
        return instruments

    def get_historical_data(
        self,
        symbol: str,
        frequency: str = "1d",
        start: date | None = None,
        end: date | None = None,
        period: str | None = None,
    ) -> list[Bar]:
        if frequency not in _INTERVAL_MAP:
            raise ProviderError(
                f"Unsupported frequency {frequency!r}; expected {sorted(_INTERVAL_MAP)}"
            )
        yahoo_symbol = (
            symbol
            if symbol.endswith((".NS", ".BO")) or symbol.startswith("^")
            else to_yahoo_symbol(symbol, "NSE")
        )
        canonical = yahoo_symbol if yahoo_symbol.startswith("^") else yahoo_symbol.rsplit(".", 1)[0]
        exchange = "BSE" if yahoo_symbol.endswith(".BO") else "NSE"

        params: dict[str, object] = {
            "interval": _INTERVAL_MAP[frequency],
            "events": "div,split",
            "includeAdjustedClose": "true",
        }
        if start is not None or end is not None:
            if start is not None:
                params["period1"] = int(
                    datetime.combine(start, datetime.min.time(), tzinfo=IST).timestamp()
                )
            else:
                params["range"] = period or "1y"
            if end is not None:
                params["period2"] = int(
                    datetime.combine(end, datetime.min.time(), tzinfo=IST).timestamp()
                )
            elif start is not None:
                # Yahoo rejects period1 without period2 ("endDate = -1")
                params["period2"] = int(datetime.now(UTC).timestamp())
        else:
            chosen = period or "1y"
            if chosen not in _VALID_RANGES:
                raise ProviderError(
                    f"Unsupported period {chosen!r}; expected one of {sorted(_VALID_RANGES)}"
                )
            params["range"] = chosen

        payload = self._http_get(self._chart_url(yahoo_symbol), params)
        bars, _ = parse_chart_payload(payload, canonical, exchange, frequency, datetime.now(UTC))
        if not bars:
            raise ProviderError(f"Yahoo returned zero bars for {symbol} ({yahoo_symbol})")
        return bars

    def get_corporate_actions(
        self, symbol: str, start: date | None = None, end: date | None = None
    ) -> list[CorporateAction]:
        # Reuse one chart fetch (events are included in the payload).
        yahoo_symbol = (
            symbol
            if symbol.endswith((".NS", ".BO")) or symbol.startswith("^")
            else to_yahoo_symbol(symbol, "NSE")
        )
        canonical = yahoo_symbol if yahoo_symbol.startswith("^") else yahoo_symbol.rsplit(".", 1)[0]
        payload = self._http_get(
            self._chart_url(yahoo_symbol),
            {"interval": "1d", "range": "max", "events": "div,split"},
        )
        _, actions = parse_chart_payload(payload, canonical, "NSE", "1d", datetime.now(UTC))
        if start is not None:
            actions = [a for a in actions if a.effective_date.date() >= start]
        if end is not None:
            actions = [a for a in actions if a.effective_date.date() <= end]
        return actions

    def get_latest_quote(self, symbol: str) -> Quote:
        yahoo_symbol = (
            symbol
            if symbol.endswith((".NS", ".BO")) or symbol.startswith("^")
            else to_yahoo_symbol(symbol, "NSE")
        )
        canonical = yahoo_symbol if yahoo_symbol.startswith("^") else yahoo_symbol.rsplit(".", 1)[0]
        payload = self._http_get(self._chart_url(yahoo_symbol), {"interval": "1d", "range": "1d"})
        result = ((payload.get("chart") or {}).get("result") or [{}])[0]
        meta = result.get("meta") or {}
        price = meta.get("regularMarketPrice")
        epoch = meta.get("regularMarketTime")
        if price is None or epoch is None:
            raise ProviderError(f"Yahoo quote missing price/time for {symbol}")
        return Quote(
            symbol=canonical,
            exchange="NSE",
            price=float(price),
            timestamp=_epoch_to_utc(int(epoch), IST),
            data_source=self.name,
        )
