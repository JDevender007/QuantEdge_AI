"""Kite adapter tests with a fake HTTP session (no network, no credentials)."""

from __future__ import annotations

import hashlib

import pytest

from quantedge.core.exceptions import BrokerError
from quantedge.execution.adapters.kite import KiteConnectBroker, _tag_for


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {"status": "success", "data": {}}

    def json(self):
        return self._payload


class FakeSession:
    """Records calls; routes by (method, path-suffix)."""

    def __init__(self, routes=None, fail_post_once=False):
        self.routes = routes or {}
        self.calls: list[dict] = []
        self.fail_post_once = fail_post_once

    def _handle(self, method, url, **kw):
        self.calls.append(
            {
                "method": method,
                "url": url,
                **{k: v for k, v in kw.items() if k in ("data", "params", "headers")},
            }
        )
        if method == "post" and self.fail_post_once:
            self.fail_post_once = False
            raise ConnectionError("simulated transport failure")
        for suffix, payload in self.routes.items():
            if url.rstrip("/").endswith(suffix):
                return FakeResponse(200, payload)
        return FakeResponse(404, {"status": "error", "message": "not found"})

    def get(self, url, **kw):
        return self._handle("get", url, **kw)

    def post(self, url, **kw):
        return self._handle("post", url, **kw)

    def put(self, url, **kw):
        return self._handle("put", url, **kw)

    def delete(self, url, **kw):
        return self._handle("delete", url, **kw)


def _broker(session, **kw):
    return KiteConnectBroker(
        api_key="AK", access_token="AT", api_secret="AS", session=session, **kw
    )


def test_live_gate_blocks_place_order_without_http():
    session = FakeSession()
    broker = _broker(session)  # allow_live_orders defaults False
    with pytest.raises(BrokerError, match="live order placement disabled"):
        broker.place_order("c1", "RELIANCE", "buy", 1, "MARKET")
    assert session.calls == []  # refused before any HTTP


def test_authenticate_profile_and_balance_mapping():
    session = FakeSession(
        {
            "/user/profile": {
                "status": "success",
                "data": {"user_id": "XX0000", "exchanges": ["NSE"]},
            },
            "/user/margins/equity": {
                "status": "success",
                "data": {
                    "enabled": True,
                    "net": 99725.0,
                    "available": {"cash": 245431.6, "live_balance": 99725.05},
                },
            },
        }
    )
    broker = _broker(session)
    assert broker.authenticate() is True
    bal = broker.get_balance()
    assert bal["cash_inr"] == pytest.approx(245431.6)
    assert bal["equity_inr"] == pytest.approx(99725.0)


def test_token_exchange_checksum(monkeypatch):
    session = FakeSession(
        {
            "/session/token": {
                "status": "success",
                "data": {
                    "access_token": "NEWTOKEN",
                    "user_id": "XX0000",
                    "exchanges": ["NSE"],
                    "products": ["CNC"],
                    "login_time": "2026-12-12 09:00:00",
                },
            },
        }
    )
    broker = _broker(session)
    out = broker.exchange_request_token("REQ123")
    sent = session.calls[-1]["data"]
    expected = hashlib.sha256(b"AKREQ123AS").hexdigest()
    assert sent["checksum"] == expected
    assert broker.access_token == "NEWTOKEN"
    assert out["user_id"] == "XX0000"


def test_place_order_reconciles_by_tag_without_duplicate(monkeypatch):
    monkeypatch.setenv("QUANTEDGE_ALLOW_LIVE_ORDERS", "1")
    tag = _tag_for("client-42")
    session = FakeSession(
        {
            "/orders": {
                "status": "success",
                "data": [
                    {
                        "order_id": "111",
                        "tradingsymbol": "RELIANCE",
                        "exchange": "NSE",
                        "transaction_type": "BUY",
                        "order_type": "MARKET",
                        "status": "OPEN",
                        "quantity": 5,
                        "filled_quantity": 0,
                        "pending_quantity": 5,
                        "tag": tag,
                    }
                ],
            },
        }
    )
    broker = _broker(session, allow_live_orders=True)
    order = broker.place_order("client-42", "RELIANCE", "buy", 5, "MARKET")
    assert order.order_id == "111"
    assert all(c["method"] == "get" for c in session.calls)  # no POST was made


def test_place_order_payload_when_live_enabled(monkeypatch):
    monkeypatch.setenv("QUANTEDGE_ALLOW_LIVE_ORDERS", "1")
    session = FakeSession(
        {
            "/orders": {"status": "success", "data": []},
            "/orders/regular": {"status": "success", "data": {"order_id": "999"}},
        }
    )
    broker = _broker(session, allow_live_orders=True)
    order = broker.place_order("client-7", "RELIANCE", "buy", 3, "MARKET")
    assert order.order_id == "999" and order.status == "PENDING"
    post = [c for c in session.calls if c["method"] == "post"][0]
    assert post["url"].endswith("/orders/regular")
    assert post["data"]["tradingsymbol"] == "RELIANCE"
    assert post["data"]["transaction_type"] == "BUY"
    assert post["data"]["tag"] == _tag_for("client-7")
    assert len(post["data"]["tag"]) == 20


def test_transport_failure_reconciles_then_reports_uncertain(monkeypatch):
    monkeypatch.setenv("QUANTEDGE_ALLOW_LIVE_ORDERS", "1")
    tag = _tag_for("client-uncertain")
    session = FakeSession(
        {
            "/orders": {
                "status": "success",
                "data": [
                    {
                        "order_id": "555",
                        "tradingsymbol": "RELIANCE",
                        "exchange": "NSE",
                        "transaction_type": "BUY",
                        "order_type": "MARKET",
                        "status": "COMPLETE",
                        "quantity": 2,
                        "filled_quantity": 2,
                        "pending_quantity": 0,
                        "tag": tag,
                    }
                ],
            },
        },
        fail_post_once=True,
    )
    broker = _broker(session, allow_live_orders=True)
    order = broker.place_order("client-uncertain", "RELIANCE", "buy", 2, "MARKET")
    assert order.order_id == "555" and order.status == "FILLED"


def test_historical_requires_token_and_parses_candles():
    session = FakeSession(
        {
            "/instruments/historical/5633/day": {
                "status": "success",
                "data": {
                    "candles": [["2026-12-11T09:15:00+0530", 100.0, 102.0, 99.0, 101.0, 5000]]
                },
            },
        }
    )
    broker = _broker(session, instrument_tokens={"NSE:RELIANCE": 5633})
    bars = broker.get_historical_data(
        "RELIANCE",
        "1d",
        start=__import__("datetime").datetime(2026, 12, 11),
        end=__import__("datetime").datetime(2026, 12, 12),
    )
    assert len(bars) == 1 and bars[0].close == 101.0 and bars[0].data_source == "kite_connect"
    assert bars[0].timestamp.hour == 3  # 09:15 IST -> 03:45 UTC
    with pytest.raises(BrokerError, match="no instrument_token"):
        _broker(FakeSession()).get_historical_data("TCS", "1d")


def test_missing_credentials_raise():
    broker = KiteConnectBroker(api_key="", access_token="", session=FakeSession())
    with pytest.raises(BrokerError, match="missing Kite credentials"):
        broker.authenticate()
