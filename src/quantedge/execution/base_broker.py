"""Broker-independent interface (Phase 11). Live adapters must follow the
same contract; this build ships PaperBroker only. Live trading remains
disabled and no credentials are handled anywhere in this codebase."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from quantedge.core.exceptions import BrokerError

ORDER_TYPES = {"MARKET", "LIMIT", "STOP_LOSS"}
ORDER_STATUSES = {"PENDING", "PARTIALLY_FILLED", "FILLED", "CANCELLED", "REJECTED"}


@dataclass
class Order:
    order_id: str
    client_order_id: str
    symbol: str
    side: str  # buy|sell
    quantity: int
    order_type: str = "MARKET"
    limit_price: float | None = None
    stop_price: float | None = None
    status: str = "PENDING"
    filled_quantity: int = 0
    avg_fill_price: float | None = None
    created_at: object = None
    updated_at: object = None
    fills: list = field(default_factory=list)
    reject_reason: str | None = None

    @property
    def remaining(self) -> int:
        return self.quantity - self.filled_quantity


class BaseBroker(ABC):
    name: str = "base"

    @abstractmethod
    def authenticate(self) -> bool: ...

    @abstractmethod
    def get_balance(self) -> dict: ...

    @abstractmethod
    def get_positions(self) -> list[dict]: ...

    @abstractmethod
    def get_holdings(self) -> list[dict]:
        return self.get_positions()

    @abstractmethod
    def get_orders(self, status: str | None = None) -> list[Order]: ...

    @abstractmethod
    def get_order_status(self, order_id: str) -> Order: ...

    @abstractmethod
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
    ) -> Order: ...

    @abstractmethod
    def modify_order(
        self, order_id: str, stop_price: float | None = None, limit_price: float | None = None
    ) -> Order: ...

    @abstractmethod
    def cancel_order(self, order_id: str) -> Order: ...

    def get_quote(self, symbol: str) -> dict:
        raise BrokerError(f"{self.name}: quotes not supported")

    def get_market_depth(self, symbol: str) -> dict:
        raise BrokerError(f"{self.name}: market depth not supported (no tick/depth feed)")
