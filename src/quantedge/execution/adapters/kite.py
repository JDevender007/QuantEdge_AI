"""Zerodha Kite Connect adapter (Phase 12) - NON-LIVE by default.

Verified against official docs (kite.trade/docs/connect/v3, fetched
2026-12-12): token exchange via SHA-256 checksum, access_token expires
06:00 next day (regulatory), X-Kite-Version: 3 + Authorization token
header, order varieties/products, tag (max 20 chars) + guid dedupe,
order statuses, historical candles by instrument_token.

Safety contract:
- Credentials come from constructor args or env (KITE_API_KEY /
  KITE_ACCESS_TOKEN / KITE_API_SECRET) - never hardcoded, never logged.
- place/modify require BOTH allow_live_orders=True AND
  QUANTEDGE_ALLOW_LIVE_ORDERS=1. Default: BrokerError, no HTTP call.
- Cancel is always allowed (safety action) but still needs credentials.
- Before submitting, the adapter reconciles by tag: if an order with
  our tag already exists today, it returns that order instead of
  placing a duplicate. On transport failure during POST it reconciles
  by tag before reporting uncertainty - never blind-retries.
- No method in this class was exercised against a real account in
  Phase 12 (no credentials); unit tests use a fake session.
"""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime

from quantedge.core.exceptions import BrokerError
from quantedge.data.schemas import Bar
from quantedge.execution.base_broker import BaseBroker, Order

_INTERVAL_MAP = {
    "1m": "minute",
    "3m": "3minute",
    "5m": "5minute",
    "15m": "15minute",
    "30m": "30minute",
    "60m": "60minute",
    "1d": "day",
}
_STATUS_MAP = {
    "COMPLETE": "FILLED",
    "CANCELLED": "CANCELLED",
    "REJECTED": "REJECTED",
}


def _map_status(raw_status: str, filled: int, pending: int) -> str:
    if raw_status in _STATUS_MAP:
        return _STATUS_MAP[raw_status]
    if filled > 0 and pending > 0:
        return "PARTIALLY_FILLED"
    return "PENDING"  # OPEN, PUT ORDER REQ RECEIVED, ...PENDING variants


def _tag_for(client_order_id: str) -> str:
    return hashlib.sha256(client_order_id.encode("utf-8")).hexdigest()[:20]


class KiteConnectBroker(BaseBroker):
    name = "kite_connect"

    def __init__(
        self,
        api_key: str | None = None,
        access_token: str | None = None,
        api_secret: str | None = None,
        session=None,
        base_url: str = "https://api.kite.trade",
        timeout: int = 15,
        allow_live_orders: bool = False,
        product: str = "CNC",
        instrument_tokens: dict[str, int] | None = None,
    ):
        self.api_key = api_key or os.environ.get("KITE_API_KEY", "")
        self.access_token = access_token or os.environ.get("KITE_ACCESS_TOKEN", "")
        self.api_secret = api_secret or os.environ.get("KITE_API_SECRET", "")
        self._session = session
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.allow_live_orders = bool(allow_live_orders)
        self.product = product
        self.instrument_tokens = dict(instrument_tokens or {})
        self.profile: dict | None = None

    # ---------- plumbing ----------
    def _require_credentials(self) -> None:
        if not self.api_key or not self.access_token:
            raise BrokerError(
                "missing Kite credentials: set KITE_API_KEY and KITE_ACCESS_TOKEN "
                "environment variables (never in code/Git)"
            )

    def _live_enabled(self) -> bool:
        return self.allow_live_orders and os.environ.get("QUANTEDGE_ALLOW_LIVE_ORDERS") == "1"

    def _require_live(self, action: str) -> None:
        if not self._live_enabled():
            raise BrokerError(
                f"live {action} disabled: requires allow_live_orders=True AND "
                "QUANTEDGE_ALLOW_LIVE_ORDERS=1 (Phase 12 non-live default)"
            )

    def _headers(self) -> dict:
        return {
            "X-Kite-Version": "3",
            "Authorization": f"token {self.api_key}:{self.access_token}",
        }

    def _http(self):
        if self._session is None:
            import requests

            self._session = requests.Session()
        return self._session

    def _request(
        self, method: str, path: str, data: dict | None = None, params: dict | None = None
    ):
        self._require_credentials()
        url = f"{self.base_url}{path}"
        session = self._http()
        fn = getattr(session, method.lower())
        try:
            resp = fn(
                url,
                headers=self._headers(),
                data=data if method in ("post", "put", "delete") else None,
                params=params,
                timeout=self.timeout,
            )
        except Exception as exc:
            raise BrokerError(f"Kite transport failure on {method.upper()} {path}: {exc}") from exc
        try:
            payload = resp.json()
        except ValueError as exc:
            raise BrokerError(
                f"Kite non-JSON response on {path} (HTTP {resp.status_code})"
            ) from exc
        if resp.status_code != 200 or payload.get("status") != "success":
            message = (
                payload.get("message") or payload.get("error_type") or f"HTTP {resp.status_code}"
            )
            raise BrokerError(f"Kite API error on {path}: {message}")
        return payload.get("data")

    # ---------- auth ----------
    def authenticate(self) -> bool:
        data = self._request("get", "/user/profile")
        self.profile = data if isinstance(data, dict) else {}
        return True

    def exchange_request_token(self, request_token: str) -> dict:
        """Complete the documented login flow: checksum = sha256(api_key+request_token+api_secret).

        The resulting access_token is held in memory only; the caller is
        responsible for placing it in the environment (never commit it).
        """
        if not self.api_key or not self.api_secret:
            raise BrokerError(
                "KITE_API_KEY and KITE_API_SECRET env vars are required for token exchange"
            )
        checksum = hashlib.sha256(
            f"{self.api_key}{request_token}{self.api_secret}".encode()
        ).hexdigest()
        session = self._http()
        try:
            resp = session.post(
                f"{self.base_url}/session/token",
                headers={"X-Kite-Version": "3"},
                data={
                    "api_key": self.api_key,
                    "request_token": request_token,
                    "checksum": checksum,
                },
                timeout=self.timeout,
            )
            payload = resp.json()
        except Exception as exc:
            raise BrokerError(f"Kite token exchange transport failure: {exc}") from exc
        if resp.status_code != 200 or payload.get("status") != "success":
            raise BrokerError(
                f"Kite token exchange failed: {payload.get('message') or resp.status_code}"
            )
        data = payload.get("data") or {}
        self.access_token = str(data.get("access_token") or "")
        self.profile = data
        return {
            "user_id": data.get("user_id"),
            "exchanges": data.get("exchanges"),
            "products": data.get("products"),
            "login_time": data.get("login_time"),
        }

    # ---------- account ----------
    def get_balance(self) -> dict:
        data = self._request("get", "/user/margins/equity") or {}
        available = data.get("available") or {}
        return {
            "cash_inr": float(available.get("cash", 0.0)),
            "equity_inr": float(data.get("net", 0.0)),
            "live_balance_inr": float(available.get("live_balance", 0.0)),
            "segment_enabled": bool(data.get("enabled", False)),
        }

    def get_positions(self) -> list[dict]:
        data = self._request("get", "/portfolio/positions") or {}
        net = data.get("net") or []
        return [
            {
                "symbol": p.get("tradingsymbol"),
                "exchange": p.get("exchange"),
                "quantity": int(p.get("quantity", 0)),
                "avg_price": float(p.get("average_price", 0.0)),
                "product": p.get("product"),
                "pnl_inr": float(p.get("pnl", 0.0)),
            }
            for p in net
            if int(p.get("quantity", 0)) != 0
        ]

    def get_holdings(self) -> list[dict]:
        data = self._request("get", "/portfolio/holdings") or []
        return [
            {
                "symbol": h.get("tradingsymbol"),
                "exchange": h.get("exchange"),
                "quantity": int(h.get("quantity", 0)),
                "avg_price": float(h.get("average_price", 0.0)),
                "last_price": float(h.get("last_price", 0.0)),
                "pnl_inr": float(h.get("pnl", 0.0)),
            }
            for h in data
        ]

    # ---------- orders ----------
    def _map_order(self, raw: dict, client_order_id: str | None = None) -> Order:
        filled = int(raw.get("filled_quantity", 0) or 0)
        pending = int(raw.get("pending_quantity", 0) or 0)
        order = Order(
            order_id=str(raw.get("order_id")),
            client_order_id=client_order_id or str(raw.get("tag") or raw.get("order_id")),
            symbol=str(raw.get("tradingsymbol")),
            side="buy" if str(raw.get("transaction_type")).upper() == "BUY" else "sell",
            quantity=int(raw.get("quantity", 0) or 0),
            order_type=str(raw.get("order_type") or "MARKET"),
            limit_price=float(raw["price"]) if raw.get("price") else None,
            stop_price=float(raw["trigger_price"]) if raw.get("trigger_price") else None,
            status=_map_status(str(raw.get("status", "")), filled, pending),
            filled_quantity=filled,
            avg_fill_price=float(raw["average_price"]) if raw.get("average_price") else None,
        )
        return order

    def get_orders(self, status: str | None = None) -> list[Order]:
        data = self._request("get", "/orders") or []
        orders = [self._map_order(r) for r in data]
        if status:
            orders = [o for o in orders if o.status == status]
        return orders

    def get_order_status(self, order_id: str) -> Order:
        data = self._request("get", f"/orders/{order_id}") or []
        if not data:
            raise BrokerError(f"unknown Kite order {order_id!r}")
        return self._map_order(data[-1])

    def _find_order_by_tag(self, tag: str) -> Order | None:
        try:
            orders = self.get_orders()
        except BrokerError:
            return None
        for order in orders:
            if order.client_order_id == tag:
                return order
        return None

    def place_order(
        self,
        client_order_id: str,
        symbol: str,
        side: str,
        quantity: int,
        order_type: str = "MARKET",
        limit_price: float | None = None,
        stop_price: float | None = None,
        timestamp=None,
        exchange: str = "NSE",
        product: str | None = None,
    ) -> Order:
        self._require_live("order placement")
        self._require_credentials()
        tag = _tag_for(client_order_id)
        existing = self._find_order_by_tag(tag)
        if existing is not None:
            return existing  # reconcile-before-submit: never place a duplicate
        kite_type = {"MARKET": "MARKET", "LIMIT": "LIMIT", "STOP_LOSS": "SL-M"}[order_type]
        payload: dict = {
            "tradingsymbol": symbol,
            "exchange": exchange,
            "transaction_type": "BUY" if side == "buy" else "SELL",
            "order_type": kite_type,
            "quantity": int(quantity),
            "product": product or self.product,
            "validity": "DAY",
            "tag": tag,
        }
        if kite_type == "LIMIT":
            payload["price"] = float(limit_price)
        elif kite_type == "SL-M":
            payload["trigger_price"] = float(stop_price)
        else:
            payload["market_protection"] = -1
        try:
            data = self._request("post", "/orders/regular", data=payload)
        except BrokerError:
            # Uncertain submission: reconcile by tag BEFORE any claim/retry.
            found = self._find_order_by_tag(tag)
            if found is not None:
                return found
            raise BrokerError(
                "order submission uncertain and tag not found in orderbook; "
                "check Kite orderbook before any retry"
            ) from None
        order_id = str((data or {}).get("order_id"))
        return Order(
            order_id=order_id,
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            quantity=int(quantity),
            order_type=order_type,
            limit_price=limit_price,
            stop_price=stop_price,
            status="PENDING",
        )

    def modify_order(
        self, order_id: str, stop_price: float | None = None, limit_price: float | None = None
    ) -> Order:
        self._require_live("order modification")
        current = self.get_order_status(order_id)
        payload: dict = {"quantity": current.quantity, "validity": "DAY"}
        if stop_price is not None:
            payload["order_type"] = "SL-M"
            payload["trigger_price"] = float(stop_price)
        elif limit_price is not None:
            payload["order_type"] = "LIMIT"
            payload["price"] = float(limit_price)
        else:
            payload["order_type"] = current.order_type
        self._request("put", f"/orders/regular/{order_id}", data=payload)
        return self.get_order_status(order_id)

    def cancel_order(self, order_id: str) -> Order:
        # Safety action: allowed even when new orders are gated, but needs credentials.
        self._require_credentials()
        self._request("delete", f"/orders/regular/{order_id}")
        return self.get_order_status(order_id)

    # ---------- market data ----------
    def get_quote(self, symbol: str, exchange: str = "NSE") -> dict:
        data = self._request("get", "/quote", params={"i": f"{exchange}:{symbol}"}) or {}
        return data.get(f"{exchange}:{symbol}") or {}

    def resolve_instrument_token(self, symbol: str, exchange: str = "NSE") -> int:
        key = f"{exchange}:{symbol}"
        if key in self.instrument_tokens:
            return int(self.instrument_tokens[key])
        if symbol in self.instrument_tokens:
            return int(self.instrument_tokens[symbol])
        raise BrokerError(
            f"no instrument_token for {key}: supply instrument_tokens mapping "
            "(download the Kite instruments dump /instruments and cache tokens locally)"
        )

    def get_historical_data(
        self,
        symbol: str,
        frequency: str = "1d",
        start=None,
        end=None,
        period: str | None = None,
        exchange: str = "NSE",
    ) -> list[Bar]:
        if frequency not in _INTERVAL_MAP:
            raise BrokerError(
                f"unsupported interval {frequency!r}; expected {sorted(_INTERVAL_MAP)}"
            )
        token = self.resolve_instrument_token(symbol, exchange)
        params: dict = {"continuous": "0", "oi": "0"}
        if start is not None:
            params["from"] = (
                start.strftime("%Y-%m-%d %H:%M:%S") if hasattr(start, "strftime") else str(start)
            )
        if end is not None:
            params["to"] = (
                end.strftime("%Y-%m-%d %H:%M:%S") if hasattr(end, "strftime") else str(end)
            )
        data = self._request(
            "get", f"/instruments/historical/{token}/{_INTERVAL_MAP[frequency]}", params=params
        )
        candles = (data or {}).get("candles") or []
        bars: list[Bar] = []
        ingestion = datetime.now(UTC)
        for row in candles:
            ts_raw, o, h, lo, c, v = row[:6]
            ts = datetime.fromisoformat(str(ts_raw))
            if ts.tzinfo is None:
                from zoneinfo import ZoneInfo

                ts = ts.replace(tzinfo=ZoneInfo("Asia/Kolkata"))
            bars.append(
                Bar(
                    timestamp=ts.astimezone(UTC),
                    exchange=exchange,
                    symbol=symbol,
                    open=float(o),
                    high=float(h),
                    low=float(lo),
                    close=float(c),
                    volume=int(v) if v is not None else None,
                    data_source="kite_connect",
                    data_frequency=frequency,
                    ingestion_timestamp=ingestion,
                )
            )
        return bars
