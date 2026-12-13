"""Event-driven backtesting engine (Phase 10).

Loop order per timestamp (all events causal):
  1. roll daily/weekly equity baselines
  2. fill pending entries at this bar's open (slippage/spread/liquidity)
  3. manage open-position exits on this bar (gap-aware stop/target,
     stop-first ambiguity, trailing update at close, timeout, forced exit)
  4. mark-to-market closes
  5. evaluate signals generated at this bar through the risk engine;
     approvals become pending orders for the NEXT bar
  6. record equity curve

No order ever fills at a price unavailable after its signal timestamp.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time as dtime
from zoneinfo import ZoneInfo

import pandas as pd

from quantedge.backtesting.cost_model import CostConfig, calculate_costs
from quantedge.backtesting.execution_simulator import max_fill_quantity
from quantedge.backtesting.portfolio_simulator import Portfolio, Position
from quantedge.backtesting.slippage_model import fill_price
from quantedge.risk.engine import RiskContext, RiskEngine
from quantedge.strategies.base import Signal

IST = ZoneInfo("Asia/Kolkata")


def _parse_hhmm(value: str) -> dtime:
    h, m = str(value).split(":")
    return dtime(int(h), int(m))


@dataclass
class Order:
    client_order_id: str
    symbol: str
    side: str
    quantity_total: int
    quantity_filled: int = 0
    status: str = "PENDING"  # PENDING|PARTIALLY_FILLED|FILLED|CANCELLED
    signal: Signal | None = None
    fills: list = field(default_factory=list)

    @property
    def remaining(self) -> int:
        return self.quantity_total - self.quantity_filled


class EventDrivenBacktester:
    def __init__(
        self,
        *,
        bars_by_symbol: dict[str, pd.DataFrame],
        signals_by_symbol: dict[str, list[Signal]],
        risk_engine: RiskEngine,
        portfolio: Portfolio,
        cost_config: CostConfig,
        mode: str = "delivery",
        trailing_start_r: float | None = 1.0,
        trailing_atr_mult: float = 2.0,
        atr_col: str = "atr_14",
        forced_exit: str = "15:15",
        research_override: bool = False,
        model_approved: bool = True,
    ):
        self.bars_by_symbol = {
            s: df.sort_values("timestamp", kind="stable").reset_index(drop=True)
            for s, df in bars_by_symbol.items()
        }
        self.signals_by_symbol = signals_by_symbol
        self.risk_engine = risk_engine
        self.portfolio = portfolio
        self.costs = cost_config
        self.mode = mode
        self.trailing_start_r = trailing_start_r
        self.trailing_atr_mult = trailing_atr_mult
        self.atr_col = atr_col
        self.forced_exit_time = _parse_hhmm(forced_exit)
        self.research_override = research_override
        self.model_approved = model_approved
        self.events: list[dict] = []
        self.orders: dict[str, Order] = {}
        self._order_counter = 0

    def _event(self, kind: str, ts, symbol: str, detail: dict) -> None:
        self.events.append({"timestamp": str(ts), "type": kind, "symbol": symbol, **detail})

    def _new_order(self, signal: Signal, side: str, quantity: int) -> Order:
        self._order_counter += 1
        order = Order(
            client_order_id=f"OE-{self._order_counter:06d}",
            symbol=signal.symbol,
            side=side,
            quantity_total=int(quantity),
            signal=signal,
        )
        self.orders[order.client_order_id] = order
        return order

    def run(self) -> dict:
        # timeline: timestamp -> [(symbol, bar_idx)]
        timeline: dict[pd.Timestamp, list[tuple[str, int]]] = {}
        for symbol, df in self.bars_by_symbol.items():
            for idx, ts in enumerate(df["timestamp"]):
                timeline.setdefault(pd.Timestamp(ts), []).append((symbol, idx))
        signals_at: dict[tuple[str, int], Signal] = {}
        for symbol, sigs in self.signals_by_symbol.items():
            for sig in sigs:
                if sig.bar_index is not None:
                    signals_at[(symbol, int(sig.bar_index))] = sig

        pending: list[Order] = []
        last_closes: dict[str, float] = {}
        equity_rows: list[dict] = []
        current_date = None
        current_week = None
        day_start_equity = self.portfolio.initial_equity_inr
        week_start_equity = self.portfolio.initial_equity_inr

        for ts in sorted(timeline.keys()):
            local = ts.tz_convert(IST) if ts.tzinfo else ts
            date_key = local.date()
            week_key = local.isocalendar()[:2]
            if date_key != current_date:
                current_date = date_key
                day_start_equity = self.portfolio.equity(last_closes)
            if week_key != current_week:
                current_week = week_key
                week_start_equity = self.portfolio.equity(last_closes)

            todays = sorted(timeline[ts])

            # 1) fill pending entries at this bar's open
            still_pending: list[Order] = []
            for order in pending:
                symbol = order.symbol
                bar = next((i for s, i in todays if s == symbol), None)
                sig = order.signal
                if bar is None:
                    still_pending.append(order)
                    continue
                bar_ts = self.bars_by_symbol[symbol]["timestamp"].iloc[bar]
                if self.mode == "intraday":
                    sig_date = pd.Timestamp(sig.timestamp).tz_convert(IST).date()
                    if pd.Timestamp(bar_ts).tz_convert(IST).date() != sig_date:
                        order.status = "CANCELLED"
                        self._event(
                            "ORDER_CANCELLED",
                            ts,
                            symbol,
                            {"order_id": order.client_order_id, "reason": "intraday_expiry"},
                        )
                        continue
                df = self.bars_by_symbol[symbol]
                open_price = float(df["open"].iloc[bar])
                side = "buy" if sig.direction == 1 else "sell"
                price = fill_price(open_price, side, self.costs)
                fillable = max_fill_quantity(
                    order.remaining,
                    df["volume"].iloc[bar] if "volume" in df.columns else None,
                    self.costs,
                )
                if fillable <= 0:
                    still_pending.append(order)
                    continue
                # cash affordability at actual fill price (gap-ups can shrink fills)
                qty = fillable
                while qty > 0:
                    costs = calculate_costs(side, qty, price, self.mode, self.costs)
                    if (
                        qty * price + costs.total_inr <= self.portfolio.cash_inr
                        or sig.direction == -1
                    ):
                        break
                    qty -= 1
                if qty <= 0:
                    order.status = "CANCELLED"
                    self._event(
                        "ORDER_CANCELLED",
                        ts,
                        symbol,
                        {"order_id": order.client_order_id, "reason": "insufficient_cash_at_fill"},
                    )
                    continue
                costs = calculate_costs(side, qty, price, self.mode, self.costs)
                signed_qty = qty if sig.direction == 1 else -qty
                template = Position(
                    symbol=symbol,
                    quantity=0,
                    entry_price=price,
                    entry_time=bar_ts,
                    stop_ref=sig.stop_ref,
                    target_ref=sig.target_ref,
                    max_holding_bars=sig.expected_holding_bars,
                    strategy_id=sig.strategy_id,
                    entry_bar_index=int(bar),
                )
                self.portfolio.apply_entry_fill(template, signed_qty, price, costs.total_inr)
                order.quantity_filled += qty
                order.fills.append(
                    {"time": str(bar_ts), "quantity": int(qty), "price": float(price)}
                )
                order.status = "FILLED" if order.remaining == 0 else "PARTIALLY_FILLED"
                self._event(
                    "FILL" if order.remaining == 0 else "PARTIAL_FILL",
                    ts,
                    symbol,
                    {
                        "order_id": order.client_order_id,
                        "quantity": int(qty),
                        "price": float(price),
                        "costs_inr": float(costs.total_inr),
                    },
                )
                if order.remaining > 0:
                    still_pending.append(order)
            pending = still_pending

            # 2) exits on this bar
            for symbol, idx in todays:
                pos = self.portfolio.positions.get(symbol)
                if pos is None:
                    continue
                df = self.bars_by_symbol[symbol]
                pos.bars_held += 1
                open_p = float(df["open"].iloc[idx])
                high = float(df["high"].iloc[idx])
                low = float(df["low"].iloc[idx])
                close = float(df["close"].iloc[idx])
                exit_price = None
                reason = None
                if pos.quantity > 0:
                    if open_p <= pos.stop_ref:
                        exit_price, reason = open_p, "STOP_LOSS_GAP"
                    elif low <= pos.stop_ref:
                        exit_price, reason = pos.stop_ref, "STOP_LOSS"
                    elif open_p >= pos.target_ref:
                        exit_price, reason = open_p, "TAKE_PROFIT_GAP"
                    elif high >= pos.target_ref:
                        exit_price, reason = pos.target_ref, "TAKE_PROFIT"
                else:
                    if open_p >= pos.stop_ref:
                        exit_price, reason = open_p, "STOP_LOSS_GAP"
                    elif high >= pos.stop_ref:
                        exit_price, reason = pos.stop_ref, "STOP_LOSS"
                    elif open_p <= pos.target_ref:
                        exit_price, reason = open_p, "TAKE_PROFIT_GAP"
                    elif low <= pos.target_ref:
                        exit_price, reason = pos.target_ref, "TAKE_PROFIT"
                if exit_price is None and self.mode == "intraday":
                    ist_time = pd.Timestamp(df["timestamp"].iloc[idx]).tz_convert(IST).time()
                    if ist_time >= self.forced_exit_time:
                        exit_price, reason = close, "FORCED_EXIT"
                if exit_price is None and pos.bars_held >= pos.max_holding_bars:
                    exit_price, reason = close, "TIMEOUT"
                if exit_price is not None:
                    exit_side = "sell" if pos.quantity > 0 else "buy"
                    exit_costs = calculate_costs(
                        exit_side, abs(pos.quantity), exit_price, self.mode, self.costs
                    )
                    trade = self.portfolio.apply_exit(
                        symbol,
                        float(exit_price),
                        exit_costs.total_inr,
                        df["timestamp"].iloc[idx],
                        reason,
                    )
                    self._event(
                        "EXIT",
                        ts,
                        symbol,
                        {
                            "reason": reason,
                            "price": float(exit_price),
                            "pnl_inr": trade["pnl_inr"] if trade else None,
                        },
                    )
                    continue
                # trailing stop update at close (applies next bar)
                if self.trailing_start_r is not None and self.atr_col in df.columns:
                    atr_val = df[self.atr_col].iloc[idx]
                    # ATR may be on the adjusted scale (features v4): convert to raw.
                    if "adj_close" in df.columns:
                        _adj = df["adj_close"].iloc[idx]
                        if _adj is not None and not pd.isna(_adj) and float(_adj) > 0 and close > 0:
                            atr_val = (
                                float(atr_val) * (close / float(_adj))
                                if atr_val is not None and not pd.isna(atr_val)
                                else atr_val
                            )
                    if atr_val is not None and not pd.isna(atr_val) and float(atr_val) > 0:
                        risk = abs(pos.entry_price - pos.stop_ref)
                        if (
                            pos.quantity > 0
                            and (close - pos.entry_price) >= self.trailing_start_r * risk
                        ):
                            pos.stop_ref = max(
                                pos.stop_ref, close - self.trailing_atr_mult * float(atr_val)
                            )
                        elif (
                            pos.quantity < 0
                            and (pos.entry_price - close) >= self.trailing_start_r * risk
                        ):
                            pos.stop_ref = min(
                                pos.stop_ref, close + self.trailing_atr_mult * float(atr_val)
                            )

            # 3) mark closes
            for symbol, idx in todays:
                last_closes[symbol] = float(self.bars_by_symbol[symbol]["close"].iloc[idx])

            # 4) signals at this bar -> risk gate -> pending orders
            for symbol, idx in todays:
                sig = signals_at.get((symbol, idx))
                if sig is None:
                    continue
                equity_now = self.portfolio.equity(last_closes)
                self.risk_engine.record_equity(equity_now)
                df = self.bars_by_symbol[symbol]
                prev_close = float(df["close"].iloc[idx - 1]) if idx > 0 else None
                pending_symbols = frozenset(o.symbol for o in pending)
                context = RiskContext(
                    timestamp=pd.Timestamp(df["timestamp"].iloc[idx]).to_pydatetime(),
                    equity_inr=equity_now,
                    cash_inr=self.portfolio.cash_inr,
                    open_positions=self.portfolio.open_positions_for_risk(),
                    pending_symbols=pending_symbols,
                    daily_pnl_inr=equity_now - day_start_equity,
                    day_start_equity_inr=day_start_equity,
                    weekly_pnl_inr=equity_now - week_start_equity,
                    week_start_equity_inr=week_start_equity,
                    gross_exposure_inr=self.portfolio.gross_exposure(last_closes),
                    last_bar_timestamp=pd.Timestamp(df["timestamp"].iloc[idx]).to_pydatetime(),
                    mode=self.mode,
                    prev_close=prev_close,
                    model_approved=self.model_approved,
                    research_override=self.research_override,
                )
                decision = self.risk_engine.evaluate(sig, context)
                self._event(
                    "SIGNAL", ts, symbol, {"direction": sig.direction, "bar_index": int(idx)}
                )
                if decision.approved:
                    side = "buy" if sig.direction == 1 else "sell"
                    order = self._new_order(sig, side, decision.quantity)
                    pending.append(order)
                    self._event(
                        "ORDER_PENDING",
                        ts,
                        symbol,
                        {
                            "order_id": order.client_order_id,
                            "quantity": decision.quantity,
                            "limiting_factor": decision.sizing.limiting_factor
                            if decision.sizing
                            else None,
                        },
                    )
                else:
                    self._event("RISK_REJECTION", ts, symbol, {"reasons": list(decision.reasons)})

            # 5) equity curve
            equity_now = self.portfolio.equity(last_closes)
            equity_rows.append(
                {
                    "timestamp": ts,
                    "equity_inr": float(equity_now),
                    "cash_inr": float(self.portfolio.cash_inr),
                    "gross_exposure_inr": float(self.portfolio.gross_exposure(last_closes)),
                    "gross_exposure_pct": float(
                        self.portfolio.gross_exposure(last_closes) / equity_now
                    )
                    if equity_now > 0
                    else 0.0,
                    "open_positions": int(len(self.portfolio.positions)),
                    "daily_pnl_inr": float(equity_now - day_start_equity),
                }
            )

        # force-close anything still open at the last available close
        final_ts = max(timeline.keys()) if timeline else None
        for symbol, pos in list(self.portfolio.positions.items()):
            last_price = last_closes.get(symbol, pos.entry_price)
            exit_side = "sell" if pos.quantity > 0 else "buy"
            exit_costs = calculate_costs(
                exit_side, abs(pos.quantity), last_price, self.mode, self.costs
            )
            exit_time = final_ts if final_ts is not None else pos.entry_time
            trade = self.portfolio.apply_exit(
                symbol, float(last_price), exit_costs.total_inr, exit_time, "END_OF_DATA"
            )
            if trade:
                self._event(
                    "EXIT",
                    exit_time,
                    symbol,
                    {
                        "reason": "END_OF_DATA",
                        "price": float(last_price),
                        "pnl_inr": trade["pnl_inr"],
                    },
                )

        return {
            "trades": self.portfolio.closed_trades,
            "equity_curve": pd.DataFrame(equity_rows),
            "events": self.events,
            "orders": {
                oid: {
                    "symbol": o.symbol,
                    "side": o.side,
                    "quantity_total": o.quantity_total,
                    "quantity_filled": o.quantity_filled,
                    "status": o.status,
                    "fills": o.fills,
                }
                for oid, o in self.orders.items()
            },
            "portfolio": self.portfolio,
        }
