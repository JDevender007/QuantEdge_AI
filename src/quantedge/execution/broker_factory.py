"""Broker factory (Phases 11-12). Paper is the default; Kite adapter is
non-live by default (dual opt-in required for any order placement)."""

from __future__ import annotations

from quantedge.backtesting.cost_model import CostConfig
from quantedge.core.exceptions import BrokerError
from quantedge.execution.paper_broker import PaperBroker


def get_broker(
    name: str = "paper",
    *,
    initial_cash_inr: float = 100_000.0,
    cost_config: CostConfig | None = None,
    mode: str = "delivery",
    **kwargs,
):
    if name == "paper":
        return PaperBroker(initial_cash_inr, cost_config or CostConfig(), mode=mode)
    if name in ("kite", "kite_connect"):
        from quantedge.execution.adapters.kite import KiteConnectBroker

        return KiteConnectBroker(
            session=kwargs.pop("session", None),
            allow_live_orders=kwargs.pop("allow_live_orders", False),
            **kwargs,
        )
    raise BrokerError(f"Unknown broker {name!r}; expected 'paper' or 'kite'")
