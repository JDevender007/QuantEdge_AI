"""Order manager (Phase 11): risk-gated submission + bracket (OCO) handling.

Flow: Signal -> RiskEngine.evaluate -> (approved) MARKET entry order ->
on fills, place STOP_LOSS + LIMIT (target) protective orders -> first
fill cancels its sibling. Trailing stop modifies the stop order.
Duplicate submissions are prevented by deterministic client order IDs
at both manager and broker layers.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass

from quantedge.core.exceptions import BrokerError
from quantedge.execution.paper_broker import PaperBroker
from quantedge.risk.engine import RiskContext, RiskEngine
from quantedge.strategies.base import Signal


@dataclass
class Bracket:
    entry_client_id: str
    symbol: str
    direction: int
    stop_price: float
    target_price: float
    stop_order_id: str | None = None
    target_order_id: str | None = None
    status: str = "PENDING_ENTRY"  # PENDING_ENTRY|OPEN|CLOSED|CANCELLED
    quantity: int = 0
    max_holding_bars: int = 20
    holding_bars: int = 0


class OrderManager:
    def __init__(
        self,
        broker: PaperBroker,
        risk_engine: RiskEngine,
        trailing_start_r: float | None = 1.0,
        trailing_atr_mult: float = 2.0,
    ):
        self.broker = broker
        self.risk = risk_engine
        self.trailing_start_r = trailing_start_r
        self.trailing_atr_mult = trailing_atr_mult
        self.brackets: dict[str, Bracket] = {}  # entry client id -> bracket
        self.events: list[dict] = []
        self.rejections: list[dict] = []

    def client_id_for(self, signal: Signal) -> str:
        ts = (
            signal.timestamp.isoformat()
            if hasattr(signal.timestamp, "isoformat")
            else str(signal.timestamp)
        )
        return f"{signal.strategy_id}:{signal.symbol}:{ts}:{signal.direction}"

    def submit_signal(self, signal: Signal, context: RiskContext) -> dict:
        """Risk-gate then place the market entry. Returns a summary dict."""
        decision = self.risk.evaluate(signal, context)
        client_id = self.client_id_for(signal)
        if not decision.approved:
            record = {
                "type": "RISK_REJECTION",
                "client_order_id": client_id,
                "symbol": signal.symbol,
                "reasons": list(decision.reasons),
                "timestamp": str(signal.timestamp),
            }
            self.events.append(record)
            self.rejections.append(record)
            return {"submitted": False, "decision": decision, "client_order_id": client_id}
        side = "buy" if signal.direction == 1 else "sell"
        try:
            order = self.broker.place_order(
                client_order_id=client_id,
                symbol=signal.symbol,
                side=side,
                quantity=decision.quantity,
                order_type="MARKET",
                timestamp=signal.timestamp,
            )
        except BrokerError as exc:
            record = {
                "type": "BROKER_REJECTION",
                "client_order_id": client_id,
                "symbol": signal.symbol,
                "reason": str(exc),
                "timestamp": str(signal.timestamp),
            }
            self.events.append(record)
            self.rejections.append(record)
            return {
                "submitted": False,
                "decision": decision,
                "client_order_id": client_id,
                "broker_error": str(exc),
            }
        self.brackets[client_id] = Bracket(
            entry_client_id=client_id,
            symbol=signal.symbol,
            direction=signal.direction,
            stop_price=signal.stop_ref,
            target_price=signal.target_ref,
            quantity=decision.quantity,
            max_holding_bars=int(signal.expected_holding_bars),
        )
        self.events.append(
            {
                "type": "ORDER_SUBMITTED",
                "client_order_id": client_id,
                "order_id": order.order_id,
                "status": order.status,
                "quantity": decision.quantity,
                "timestamp": str(signal.timestamp),
            }
        )
        return {
            "submitted": True,
            "decision": decision,
            "client_order_id": client_id,
            "order": order,
        }

    def cancel_all_pending(self, reason: str = "kill_switch") -> int:
        """Cancel every pending/partial broker order (used by kill switch)."""
        count = 0
        for order in self.broker.get_orders():
            if order.status in ("PENDING", "PARTIALLY_FILLED"):
                self.broker.cancel_order(order.order_id)
                count += 1
                self.events.append(
                    {"type": "ORDER_CANCELLED", "order_id": order.order_id, "reason": reason}
                )
        for bracket in self.brackets.values():
            if bracket.status in ("PENDING_ENTRY", "OPEN"):
                bracket.status = "CANCELLED"
        return count

    def on_bar(self, symbol: str, bar, feature_row=None) -> list[dict]:
        """After broker.on_bar: attach brackets, resolve OCO, trail stops."""
        events: list[dict] = []
        # 1) entries filled -> attach protective orders
        for client_id, bracket in list(self.brackets.items()):
            if bracket.symbol != symbol or bracket.status != "PENDING_ENTRY":
                continue
            try:
                entry_order = self.broker.get_order_status(client_id)
            except BrokerError:
                continue
            if entry_order.filled_quantity <= 0:
                if entry_order.status in ("CANCELLED", "REJECTED"):
                    bracket.status = "CANCELLED"
                continue
            if entry_order.remaining > 0:
                continue  # protective orders only once fully filled (no oversell)
            exit_side = "sell" if bracket.direction == 1 else "buy"
            stop_order = self.broker.place_order(
                client_order_id=f"{client_id}:stop",
                symbol=symbol,
                side=exit_side,
                quantity=entry_order.filled_quantity,
                order_type="STOP_LOSS",
                stop_price=bracket.stop_price,
                timestamp=bar.get("timestamp"),
            )
            target_order = self.broker.place_order(
                client_order_id=f"{client_id}:target",
                symbol=symbol,
                side=exit_side,
                quantity=entry_order.filled_quantity,
                order_type="LIMIT",
                limit_price=bracket.target_price,
                timestamp=bar.get("timestamp"),
            )
            bracket.stop_order_id = stop_order.order_id
            bracket.target_order_id = target_order.order_id
            bracket.status = "OPEN"
            bracket.quantity = entry_order.filled_quantity
            events.append(
                {
                    "type": "BRACKET_ATTACHED",
                    "client_order_id": client_id,
                    "stop_order_id": stop_order.order_id,
                    "target_order_id": target_order.order_id,
                }
            )
        # 2) OCO resolution + trailing
        for client_id, bracket in list(self.brackets.items()):
            if bracket.symbol != symbol or bracket.status != "OPEN":
                continue
            stop_order = self.broker.get_order_status(bracket.stop_order_id)
            target_order = self.broker.get_order_status(bracket.target_order_id)
            if stop_order.status == "FILLED" and target_order.status != "FILLED":
                self.broker.cancel_order(target_order.order_id)
                bracket.status = "CLOSED"
                events.append(
                    {"type": "BRACKET_CLOSED", "client_order_id": client_id, "exit": "STOP_LOSS"}
                )
                continue
            if target_order.status == "FILLED" and stop_order.status != "FILLED":
                self.broker.cancel_order(stop_order.order_id)
                bracket.status = "CLOSED"
                events.append(
                    {"type": "BRACKET_CLOSED", "client_order_id": client_id, "exit": "TAKE_PROFIT"}
                )
                continue
            if stop_order.status == "CANCELLED" or target_order.status == "CANCELLED":
                # externally cancelled (e.g. kill switch): never modify dead orders
                bracket.status = "CANCELLED"
                events.append(
                    {
                        "type": "BRACKET_CANCELLED",
                        "client_order_id": client_id,
                        "stop_status": stop_order.status,
                        "target_status": target_order.status,
                    }
                )
                continue
            bracket.holding_bars += 1
            if bracket.holding_bars >= bracket.max_holding_bars:
                self.force_exit(symbol, float(bar["close"]), bar.get("timestamp"), reason="TIMEOUT")
                events.append(
                    {"type": "BRACKET_CLOSED", "client_order_id": client_id, "exit": "TIMEOUT"}
                )
                continue
            if feature_row is not None and self.trailing_start_r is not None:
                pos = self.broker.positions.get(symbol)
                atr = feature_row.get("atr_14") if hasattr(feature_row, "get") else None
                if pos is not None and atr is not None and not _is_nan(atr) and float(atr) > 0:
                    close = float(bar["close"])
                    risk = abs(pos.avg_price - bracket.stop_price)
                    if (
                        bracket.direction == 1
                        and (close - pos.avg_price) >= self.trailing_start_r * risk
                    ):
                        new_stop = max(
                            bracket.stop_price, close - self.trailing_atr_mult * float(atr)
                        )
                        if new_stop > bracket.stop_price:
                            bracket.stop_price = new_stop
                            self.broker.modify_order(stop_order.order_id, stop_price=new_stop)
                            events.append(
                                {
                                    "type": "TRAILING_STOP_UPDATED",
                                    "client_order_id": client_id,
                                    "new_stop": float(new_stop),
                                }
                            )
                    elif (
                        bracket.direction == -1
                        and (pos.avg_price - close) >= self.trailing_start_r * risk
                    ):
                        new_stop = min(
                            bracket.stop_price, close + self.trailing_atr_mult * float(atr)
                        )
                        if new_stop < bracket.stop_price:
                            bracket.stop_price = new_stop
                            self.broker.modify_order(stop_order.order_id, stop_price=new_stop)
                            events.append(
                                {
                                    "type": "TRAILING_STOP_UPDATED",
                                    "client_order_id": client_id,
                                    "new_stop": float(new_stop),
                                }
                            )
        self.events.extend(events)
        return events

    def force_exit(
        self, symbol: str, reference_price: float, timestamp, reason: str = "FORCED_EXIT"
    ) -> dict | None:
        """Cancel bracket orders and market-exit the full position at reference price."""
        pos = self.broker.positions.get(symbol)
        if pos is None or pos.quantity == 0:
            return None
        for bracket in self.brackets.values():
            if bracket.symbol != symbol or bracket.status != "OPEN":
                continue
            for oid in (bracket.stop_order_id, bracket.target_order_id):
                if oid:
                    with contextlib.suppress(BrokerError):
                        self.broker.cancel_order(oid)
            bracket.status = "CLOSED"
        side = "sell" if pos.quantity > 0 else "buy"
        client_id = f"forceexit:{symbol}:{timestamp}:{reason}"
        order = self.broker.execute_at_price(
            client_id, symbol, side, abs(pos.quantity), float(reference_price), timestamp=timestamp
        )
        event = {
            "type": "FORCED_EXIT",
            "symbol": symbol,
            "order_id": order.order_id,
            "reason": reason,
            "timestamp": str(timestamp),
        }
        self.events.append(event)
        return event

    def snapshot(self) -> dict:
        return {
            "brackets": [
                {
                    "entry_client_id": b.entry_client_id,
                    "symbol": b.symbol,
                    "direction": int(b.direction),
                    "stop_price": float(b.stop_price),
                    "target_price": float(b.target_price),
                    "stop_order_id": b.stop_order_id,
                    "target_order_id": b.target_order_id,
                    "status": b.status,
                    "quantity": int(b.quantity),
                    "max_holding_bars": int(b.max_holding_bars),
                    "holding_bars": int(b.holding_bars),
                }
                for b in self.brackets.values()
            ]
        }

    def load_snapshot(self, data: dict) -> None:
        self.brackets = {}
        for raw in data.get("brackets", []):
            bracket = Bracket(
                entry_client_id=str(raw["entry_client_id"]),
                symbol=str(raw["symbol"]),
                direction=int(raw["direction"]),
                stop_price=float(raw["stop_price"]),
                target_price=float(raw["target_price"]),
                stop_order_id=raw.get("stop_order_id"),
                target_order_id=raw.get("target_order_id"),
                status=str(raw.get("status", "PENDING_ENTRY")),
                quantity=int(raw.get("quantity", 0)),
                max_holding_bars=int(raw.get("max_holding_bars", 20)),
                holding_bars=int(raw.get("holding_bars", 0)),
            )
            self.brackets[bracket.entry_client_id] = bracket


def _is_nan(value) -> bool:
    return value is None or (isinstance(value, float) and value != value)
