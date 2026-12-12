"""Portfolio state for the event-driven backtester (Phase 10).

Cash accounting: buys spend cash (notional + costs), sells receive cash
(notional - costs); shorts are signed-quantity positions (proceeds in).
Realized PnL on exit = signed_qty*(exit-entry) - entry_costs - exit_costs.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Position:
    symbol: str
    quantity: int  # signed: + long, - short
    entry_price: float
    entry_time: object
    stop_ref: float
    target_ref: float
    max_holding_bars: int
    strategy_id: str
    entry_costs_inr: float = 0.0
    bars_held: int = 0
    entry_bar_index: int = 0


class Portfolio:
    def __init__(self, initial_equity_inr: float):
        self.initial_equity_inr = float(initial_equity_inr)
        self.cash_inr = float(initial_equity_inr)
        self.positions: dict[str, Position] = {}
        self.closed_trades: list[dict] = []
        self.realized_pnl_total_inr = 0.0
        self.realized_by_date: dict[str, float] = {}
        self.total_costs_inr = 0.0

    def equity(self, last_closes: dict[str, float]) -> float:
        value = self.cash_inr
        for symbol, pos in self.positions.items():
            price = last_closes.get(symbol, pos.entry_price)
            value += pos.quantity * price
        return float(value)

    def gross_exposure(self, last_closes: dict[str, float]) -> float:
        total = 0.0
        for symbol, pos in self.positions.items():
            price = last_closes.get(symbol, pos.entry_price)
            total += abs(pos.quantity) * price
        return float(total)

    def open_positions_for_risk(self) -> dict[str, dict]:
        return {
            sym: {"quantity": abs(pos.quantity), "entry_price": pos.entry_price}
            for sym, pos in self.positions.items()
        }

    def apply_entry_fill(
        self,
        position_template: Position,
        fill_qty_signed: int,
        fill_price: float,
        entry_costs_inr: float,
    ) -> None:
        self.cash_inr -= fill_qty_signed * fill_price + entry_costs_inr
        self.total_costs_inr += entry_costs_inr
        existing = self.positions.get(position_template.symbol)
        if existing is None:
            position_template.quantity = int(fill_qty_signed)
            position_template.entry_price = float(fill_price)
            position_template.entry_costs_inr = float(entry_costs_inr)
            self.positions[position_template.symbol] = position_template
        else:
            total_qty = existing.quantity + fill_qty_signed
            if total_qty != 0:
                existing.entry_price = (
                    existing.entry_price * existing.quantity + fill_price * fill_qty_signed
                ) / total_qty
            existing.quantity = int(total_qty)
            existing.entry_costs_inr += entry_costs_inr

    def apply_exit(
        self, symbol: str, exit_price: float, exit_costs_inr: float, exit_time, reason: str
    ) -> dict | None:
        pos = self.positions.pop(symbol, None)
        if pos is None:
            return None
        self.cash_inr += pos.quantity * exit_price - exit_costs_inr
        self.total_costs_inr += exit_costs_inr
        pnl = pos.quantity * (exit_price - pos.entry_price) - pos.entry_costs_inr - exit_costs_inr
        self.realized_pnl_total_inr += pnl
        date_key = (
            exit_time.date().isoformat() if hasattr(exit_time, "date") else str(exit_time)[:10]
        )
        self.realized_by_date[date_key] = self.realized_by_date.get(date_key, 0.0) + pnl
        risk = abs(pos.entry_price - pos.stop_ref) * abs(pos.quantity)
        trade = {
            "symbol": symbol,
            "strategy_id": pos.strategy_id,
            "quantity": int(abs(pos.quantity)),
            "direction": 1 if pos.quantity > 0 else -1,
            "entry_time": str(pos.entry_time),
            "entry_price": float(pos.entry_price),
            "exit_time": str(exit_time),
            "exit_price": float(exit_price),
            "exit_reason": reason,
            "holding_bars": int(pos.bars_held),
            "entry_costs_inr": float(pos.entry_costs_inr),
            "exit_costs_inr": float(exit_costs_inr),
            "pnl_inr": float(pnl),
            "r_multiple": float(pnl / risk) if risk > 0 else None,
        }
        self.closed_trades.append(trade)
        return trade
