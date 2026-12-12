"""PaperBroker (Phase 11): simulated fills with costs/slippage/liquidity.

Fills happen in on_bar() at the bar's open (market), limit/stop triggers
inside the bar range, partial fills capped by participation. Duplicate
client_order_id submissions return the existing order (idempotency) and
never create a second order. A disconnected broker fills nothing and
rejects submissions with BrokerError - the manager records this as an
incident rather than retrying blindly.
"""

from __future__ import annotations

from dataclasses import dataclass

from quantedge.backtesting.cost_model import CostConfig, calculate_costs
from quantedge.backtesting.execution_simulator import max_fill_quantity
from quantedge.backtesting.slippage_model import fill_price
from quantedge.core.exceptions import BrokerError
from quantedge.execution.base_broker import ORDER_TYPES, BaseBroker, Order


@dataclass
class PaperPosition:
    symbol: str
    quantity: int  # signed
    avg_price: float
    entry_costs_inr: float = 0.0


class PaperBroker(BaseBroker):
    name = "paper"

    def __init__(
        self,
        initial_cash_inr: float,
        cost_config: CostConfig,
        mode: str = "delivery",
        allow_short: bool = False,
    ):
        self.initial_cash_inr = float(initial_cash_inr)
        self.cash_inr = float(initial_cash_inr)
        self.costs = cost_config
        self.mode = mode
        self.allow_short = allow_short
        self.connected = True
        self.positions: dict[str, PaperPosition] = {}
        self.orders: dict[str, Order] = {}  # by internal order_id
        self._by_client_id: dict[str, str] = {}
        self._seq = 0
        self.closed_trades: list[dict] = []
        self.journal: list[dict] = []
        self.duplicate_prevented_count = 0
        self.last_prices: dict[str, float] = {}

    # ---- connection ----
    def authenticate(self) -> bool:
        self.connected = True
        return True

    def set_connected(self, connected: bool) -> None:
        self.connected = bool(connected)
        self.journal.append({"type": "CONNECTION", "connected": self.connected})

    # ---- order placement ----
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
    ) -> Order:
        if not self.connected:
            raise BrokerError("broker_disconnected: cannot place orders while disconnected")
        if client_order_id in self._by_client_id:
            self.duplicate_prevented_count += 1
            existing = self.orders[self._by_client_id[client_order_id]]
            self.journal.append(
                {
                    "type": "DUPLICATE_PREVENTED",
                    "client_order_id": client_order_id,
                    "order_id": existing.order_id,
                    "timestamp": str(timestamp),
                }
            )
            return existing
        if side not in ("buy", "sell"):
            raise BrokerError(f"invalid side {side!r}")
        if order_type not in ORDER_TYPES:
            raise BrokerError(f"invalid order_type {order_type!r}")
        if quantity <= 0:
            raise BrokerError("quantity must be positive")
        self._seq += 1
        order = Order(
            order_id=f"PB-{self._seq:06d}",
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            quantity=int(quantity),
            order_type=order_type,
            limit_price=limit_price,
            stop_price=stop_price,
            created_at=timestamp,
            updated_at=timestamp,
        )
        # placement-time validation -> REJECTED status (auditable), not an exception
        reject = self._placement_rejection(order)
        if reject:
            order.status = "REJECTED"
            order.reject_reason = reject
        self.orders[order.order_id] = order
        self._by_client_id[client_order_id] = order.order_id
        self.journal.append(
            {
                "type": "ORDER_PLACED",
                "order_id": order.order_id,
                "client_order_id": client_order_id,
                "symbol": symbol,
                "side": side,
                "quantity": int(quantity),
                "order_type": order_type,
                "status": order.status,
                "timestamp": str(timestamp),
            }
        )
        return order

    def _placement_rejection(self, order: Order) -> str | None:
        ref = order.limit_price or order.stop_price or self.last_prices.get(order.symbol)
        if order.order_type == "LIMIT" and order.limit_price is None:
            return "limit_order_without_price"
        if order.order_type == "STOP_LOSS" and order.stop_price is None:
            return "stop_order_without_price"
        if order.side == "sell" and not self.allow_short:
            held = self.positions.get(order.symbol)
            held_qty = held.quantity if held and held.quantity > 0 else 0
            needed = order.quantity
            # protective sell orders for an open long position are fine up to held qty
            if needed > held_qty and order.order_type == "MARKET":
                return "insufficient_holdings"
            if needed > held_qty and order.order_type in ("LIMIT", "STOP_LOSS"):
                return "insufficient_holdings_for_protective_order"
        if order.side == "buy" and ref:
            est = calculate_costs("buy", order.quantity, float(ref), self.mode, self.costs)
            if (
                order.quantity * float(ref) + est.total_inr > self.cash_inr
                and order.order_type == "MARKET"
            ):
                return "insufficient_cash_at_placement"
        return None

    # ---- fills ----
    def on_bar(self, symbol: str, bar) -> list[dict]:
        """Process one bar (dict-like with open/high/low/close/volume). Returns fill events."""
        if not self.connected:
            return []
        events: list[dict] = []
        for order in list(self.orders.values()):
            if order.symbol != symbol or order.status not in ("PENDING", "PARTIALLY_FILLED"):
                continue
            fill = self._try_fill(order, bar)
            if fill:
                events.append(fill)
        return events

    def _try_fill(self, order: Order, bar) -> dict | None:
        open_p, high, low = float(bar["open"]), float(bar["high"]), float(bar["low"])
        vol = bar.get("volume")
        ref = None
        if order.order_type == "MARKET":
            ref = open_p
        elif order.order_type == "LIMIT":
            if order.side == "buy" and low <= order.limit_price:
                ref = min(order.limit_price, open_p)
            elif order.side == "sell" and high >= order.limit_price:
                ref = max(order.limit_price, open_p)
        elif order.order_type == "STOP_LOSS":
            if order.side == "sell" and low <= order.stop_price:
                ref = open_p if open_p < order.stop_price else order.stop_price
            elif order.side == "buy" and high >= order.stop_price:
                ref = open_p if open_p > order.stop_price else order.stop_price
        if ref is None:
            return None
        price = fill_price(ref, order.side, self.costs)
        qty = max_fill_quantity(order.remaining, vol, self.costs)
        if qty <= 0:
            return None
        # cash / holdings feasibility at actual fill price
        if order.side == "buy":
            while qty > 0:
                c = calculate_costs("buy", qty, price, self.mode, self.costs)
                if qty * price + c.total_inr <= self.cash_inr:
                    break
                qty -= 1
            if qty <= 0:
                order.status = "CANCELLED"
                order.reject_reason = "insufficient_cash_at_fill"
                return {
                    "type": "ORDER_CANCELLED",
                    "order_id": order.order_id,
                    "reason": "insufficient_cash_at_fill",
                }
        else:
            held = self.positions.get(order.symbol)
            held_qty = held.quantity if held and held.quantity > 0 else 0
            if qty > held_qty:
                qty = held_qty
            if qty <= 0:
                order.status = "CANCELLED"
                order.reject_reason = "no_holdings_at_fill"
                return {
                    "type": "ORDER_CANCELLED",
                    "order_id": order.order_id,
                    "reason": "no_holdings_at_fill",
                }
        return self._apply_fill(order, qty, price, bar.get("timestamp"))

    def _apply_fill(self, order: Order, qty: int, price: float, timestamp) -> dict:
        costs = calculate_costs(order.side, qty, price, self.mode, self.costs)
        signed = qty if order.side == "buy" else -qty
        self.cash_inr -= signed * price + costs.total_inr
        if order.avg_fill_price is None:
            order.avg_fill_price = price
        else:
            order.avg_fill_price = (order.avg_fill_price * order.filled_quantity + price * qty) / (
                order.filled_quantity + qty
            )
        order.filled_quantity += qty
        order.fills.append(
            {
                "timestamp": str(timestamp),
                "quantity": int(qty),
                "price": float(price),
                "costs_inr": float(costs.total_inr),
            }
        )
        order.updated_at = timestamp
        order.status = "FILLED" if order.remaining == 0 else "PARTIALLY_FILLED"
        self._update_position(order.symbol, signed, price, costs.total_inr, order, timestamp)
        event = {
            "type": "FILL" if order.remaining == 0 else "PARTIAL_FILL",
            "order_id": order.order_id,
            "client_order_id": order.client_order_id,
            "symbol": order.symbol,
            "quantity": int(qty),
            "price": float(price),
            "costs_inr": float(costs.total_inr),
            "timestamp": str(timestamp),
        }
        self.journal.append(event)
        return event

    def _update_position(self, symbol, signed_qty, price, costs_total, order, timestamp):
        pos = self.positions.get(symbol)
        if pos is None:
            if signed_qty != 0:
                self.positions[symbol] = PaperPosition(
                    symbol, int(signed_qty), float(price), float(costs_total)
                )
            return
        if (pos.quantity > 0) == (signed_qty > 0) or pos.quantity == 0:
            total = pos.quantity + signed_qty
            if total != 0:
                pos.avg_price = (pos.avg_price * pos.quantity + price * signed_qty) / total
            pos.quantity = int(total)
            pos.entry_costs_inr += costs_total
            if pos.quantity == 0:
                del self.positions[symbol]
            return
        # closing (partial or full) against the position
        closing = min(abs(pos.quantity), abs(signed_qty))
        direction = 1 if pos.quantity > 0 else -1
        pnl = (
            direction * closing * (price - pos.avg_price)
            - pos.entry_costs_inr * (closing / abs(pos.quantity))
            - costs_total
        )
        self.closed_trades.append(
            {
                "symbol": symbol,
                "quantity": int(closing),
                "direction": direction,
                "entry_price": float(pos.avg_price),
                "exit_price": float(price),
                "entry_costs_inr": float(pos.entry_costs_inr * (closing / abs(pos.quantity))),
                "exit_costs_inr": float(costs_total),
                "pnl_inr": float(pnl),
                "exit_time": str(timestamp),
                "exit_reason": order.order_type,
                "client_order_id": order.client_order_id,
            }
        )
        pos.quantity += signed_qty
        pos.entry_costs_inr *= (
            (abs(pos.quantity) / (abs(pos.quantity) + closing)) if pos.quantity != 0 else 0.0
        )
        if pos.quantity == 0:
            del self.positions[symbol]

    def execute_at_price(
        self,
        client_order_id: str,
        symbol: str,
        side: str,
        quantity: int,
        reference_price: float,
        timestamp=None,
    ) -> Order:
        """Immediate simulated fill at a reference price (live-mode fills and
        intraday forced exits). Still idempotent by client_order_id."""
        if not self.connected:
            raise BrokerError("broker_disconnected: cannot execute while disconnected")
        if client_order_id in self._by_client_id:
            self.duplicate_prevented_count += 1
            return self.orders[self._by_client_id[client_order_id]]
        order = self.place_order(
            client_order_id, symbol, side, quantity, "MARKET", timestamp=timestamp
        )
        if order.status == "REJECTED":
            return order
        price = fill_price(float(reference_price), side, self.costs)
        if side == "sell" and not self.allow_short:
            held = self.positions.get(symbol)
            held_qty = held.quantity if held and held.quantity > 0 else 0
            qty = min(quantity, held_qty)
            if qty <= 0:
                order.status = "CANCELLED"
                order.reject_reason = "no_holdings_at_fill"
                return order
        else:
            qty = int(quantity)
        self._apply_fill(order, qty, price, timestamp)
        if order.remaining > 0 and qty < quantity:
            order.status = "CANCELLED"
            order.reject_reason = "partial_holdings_immediate_fill"
        return order

    # ---- queries / modifications ----
    def get_balance(self, last_closes: dict[str, float] | None = None) -> dict:
        closes = {**self.last_prices, **(last_closes or {})}
        holdings_value = sum(
            pos.quantity * closes.get(sym, pos.avg_price) for sym, pos in self.positions.items()
        )
        return {
            "cash_inr": float(self.cash_inr),
            "holdings_value_inr": float(holdings_value),
            "equity_inr": float(self.cash_inr + holdings_value),
            "initial_cash_inr": float(self.initial_cash_inr),
        }

    def get_positions(self) -> list[dict]:
        return [
            {
                "symbol": s,
                "quantity": p.quantity,
                "avg_price": p.avg_price,
                "entry_costs_inr": p.entry_costs_inr,
            }
            for s, p in sorted(self.positions.items())
        ]

    def get_holdings(self) -> list[dict]:
        return [p for p in self.get_positions() if p["quantity"] > 0]

    def get_orders(self, status: str | None = None) -> list[Order]:
        orders = list(self.orders.values())
        return [o for o in orders if status is None or o.status == status]

    def get_order_status(self, order_id: str) -> Order:
        if order_id in self.orders:
            return self.orders[order_id]
        if order_id in self._by_client_id:
            return self.orders[self._by_client_id[order_id]]
        raise BrokerError(f"unknown order {order_id!r}")

    def cancel_order(self, order_id: str) -> Order:
        order = self.get_order_status(order_id)
        if order.status in ("PENDING", "PARTIALLY_FILLED"):
            order.status = "CANCELLED"
            self.journal.append(
                {
                    "type": "ORDER_CANCELLED",
                    "order_id": order.order_id,
                    "client_order_id": order.client_order_id,
                }
            )
        return order

    def modify_order(
        self, order_id: str, stop_price: float | None = None, limit_price: float | None = None
    ) -> Order:
        order = self.get_order_status(order_id)
        if order.status not in ("PENDING", "PARTIALLY_FILLED"):
            raise BrokerError(f"cannot modify order in status {order.status}")
        if stop_price is not None:
            order.stop_price = float(stop_price)
        if limit_price is not None:
            order.limit_price = float(limit_price)
        self.journal.append(
            {
                "type": "ORDER_MODIFIED",
                "order_id": order.order_id,
                "stop_price": order.stop_price,
                "limit_price": order.limit_price,
            }
        )
        return order

    def set_last_price(self, symbol: str, price: float) -> None:
        self.last_prices[symbol] = float(price)

    # ---- snapshot / restore (paper clock persistence) ----
    def snapshot(self) -> dict:
        return {
            "initial_cash_inr": float(self.initial_cash_inr),
            "cash_inr": float(self.cash_inr),
            "mode": self.mode,
            "allow_short": bool(self.allow_short),
            "seq": int(self._seq),
            "duplicate_prevented_count": int(self.duplicate_prevented_count),
            "last_prices": dict(self.last_prices),
            "positions": {
                s: {
                    "quantity": int(p.quantity),
                    "avg_price": float(p.avg_price),
                    "entry_costs_inr": float(p.entry_costs_inr),
                }
                for s, p in self.positions.items()
            },
            "orders": [
                {
                    "order_id": o.order_id,
                    "client_order_id": o.client_order_id,
                    "symbol": o.symbol,
                    "side": o.side,
                    "quantity": int(o.quantity),
                    "order_type": o.order_type,
                    "limit_price": o.limit_price,
                    "stop_price": o.stop_price,
                    "status": o.status,
                    "filled_quantity": int(o.filled_quantity),
                    "avg_fill_price": o.avg_fill_price,
                    "created_at": str(o.created_at),
                    "updated_at": str(o.updated_at),
                    "fills": list(o.fills),
                    "reject_reason": o.reject_reason,
                }
                for o in self.get_orders()
            ],
            "closed_trades": list(self.closed_trades),
        }

    def load_snapshot(self, data: dict) -> None:
        from quantedge.execution.paper_broker import PaperPosition

        self.cash_inr = float(data["cash_inr"])
        self._seq = int(data.get("seq", 0))
        self.duplicate_prevented_count = int(data.get("duplicate_prevented_count", 0))
        self.last_prices = {str(k): float(v) for k, v in (data.get("last_prices") or {}).items()}
        self.positions = {
            s: PaperPosition(
                s, int(v["quantity"]), float(v["avg_price"]), float(v.get("entry_costs_inr", 0.0))
            )
            for s, v in (data.get("positions") or {}).items()
        }
        self.orders = {}
        self._by_client_id = {}
        for raw in data.get("orders", []):
            order = Order(
                order_id=str(raw["order_id"]),
                client_order_id=str(raw["client_order_id"]),
                symbol=str(raw["symbol"]),
                side=str(raw["side"]),
                quantity=int(raw["quantity"]),
                order_type=str(raw.get("order_type", "MARKET")),
                limit_price=raw.get("limit_price"),
                stop_price=raw.get("stop_price"),
                status=str(raw.get("status", "PENDING")),
                filled_quantity=int(raw.get("filled_quantity", 0)),
                avg_fill_price=raw.get("avg_fill_price"),
                created_at=raw.get("created_at"),
                updated_at=raw.get("updated_at"),
                fills=list(raw.get("fills", [])),
                reject_reason=raw.get("reject_reason"),
            )
            self.orders[order.order_id] = order
            self._by_client_id[order.client_order_id] = order.order_id
        self.closed_trades = list(data.get("closed_trades", []))
