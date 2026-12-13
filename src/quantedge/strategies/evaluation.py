"""Prototype trade simulation for Phase 9 strategy evaluation.

This is NOT the Phase 10 event-driven engine. Conventions (documented,
conservative where ambiguous):
- Entry at the NEXT bar's open after the signal bar.
- Same-bar stop+target touch => stop first.
- Trailing stop updates at bar close, applies from the next bar.
- Costs: 2 * cost_per_side_pct round trip (simple-return space).
- One open position per symbol; signals during a trade are skipped.
"""

from __future__ import annotations

from datetime import time as dtime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from quantedge.strategies.base import Signal

IST = ZoneInfo("Asia/Kolkata")


def _hhmm(value: str) -> dtime:
    h, m = str(value).split(":")
    return dtime(int(h), int(m))


def trade_metrics(trades: list[dict]) -> dict:
    if not trades:
        return {
            "trades": 0,
            "win_rate": None,
            "profit_factor": None,
            "expectancy": None,
            "total_net_return_sum_pct": 0.0,
            "avg_win_pct": None,
            "avg_loss_pct": None,
        }
    nets = np.array([t["net_return_pct"] for t in trades], dtype=float)
    gains = nets[nets > 0].sum()
    losses = nets[nets < 0].sum()
    return {
        "trades": int(len(nets)),
        "win_rate": float((nets > 0).mean()),
        "profit_factor": float(gains / abs(losses)) if losses < 0 else None,
        "expectancy": float(nets.mean()),
        "total_net_return_sum_pct": float(nets.sum()),
        "avg_win_pct": float(nets[nets > 0].mean()) if (nets > 0).any() else None,
        "avg_loss_pct": float(nets[nets < 0].mean()) if (nets < 0).any() else None,
        "exit_reasons": pd.Series([t["exit_reason"] for t in trades]).value_counts().to_dict(),
    }


def simulate_daily_trades(
    bars: pd.DataFrame,
    signals: list[Signal],
    cost_per_side: float = 0.001,
    trailing_start_r: float | None = 1.0,
    trailing_atr_mult: float = 2.0,
    atr_col: str = "atr_14",
) -> list[dict]:
    """Daily-bar simulation for swing/positional (one symbol per call ideally;
    signals carry bar_index into `bars` as supplied to generate_signal)."""
    df = bars.reset_index(drop=True)
    n = len(df)
    trades: list[dict] = []
    next_available = 0
    for sig in sorted(signals, key=lambda s: (s.bar_index is None, s.bar_index or 0)):
        if sig.bar_index is None:
            continue
        entry_idx = sig.bar_index + 1
        if entry_idx < next_available or entry_idx >= n:
            continue
        entry_price = float(df["open"].iloc[entry_idx])
        # Planned refs were based on signal-bar close; require sane geometry vs actual entry.
        if sig.direction == 1 and not (sig.stop_ref < entry_price):
            continue
        if sig.direction == -1 and not (entry_price < sig.stop_ref):
            continue
        risk = abs(entry_price - sig.stop_ref)
        if risk <= 0:
            continue
        dynamic_stop = sig.stop_ref
        exit_idx, exit_price, reason = None, None, None
        last_idx = min(entry_idx + sig.expected_holding_bars - 1, n - 1)
        for k in range(entry_idx, last_idx + 1):
            high, low, close = (
                float(df["high"].iloc[k]),
                float(df["low"].iloc[k]),
                float(df["close"].iloc[k]),
            )
            if sig.direction == 1:
                hit_stop = low <= dynamic_stop
                hit_target = high >= sig.target_ref
            else:
                hit_stop = high >= dynamic_stop
                hit_target = low <= sig.target_ref
            if hit_stop:  # stop first on ambiguity (conservative)
                exit_idx, exit_price, reason = k, dynamic_stop, "STOP_LOSS"
                break
            if hit_target:
                exit_idx, exit_price, reason = k, sig.target_ref, "TAKE_PROFIT"
                break
            if trailing_start_r is not None and atr_col in df.columns:
                atr_val = float(df[atr_col].iloc[k]) if not pd.isna(df[atr_col].iloc[k]) else 0.0
                # Convert adjusted-scale ATR to raw scale when adj_close present.
                if atr_val > 0 and "adj_close" in df.columns:
                    _adj = df["adj_close"].iloc[k]
                    if _adj is not None and not pd.isna(_adj) and float(_adj) > 0 and close > 0:
                        atr_val = atr_val * (close / float(_adj))
                if atr_val > 0:
                    if sig.direction == 1 and (close - entry_price) >= trailing_start_r * risk:
                        dynamic_stop = max(dynamic_stop, close - trailing_atr_mult * atr_val)
                    if sig.direction == -1 and (entry_price - close) >= trailing_start_r * risk:
                        dynamic_stop = min(dynamic_stop, close + trailing_atr_mult * atr_val)
            if k == last_idx:
                exit_idx, exit_price, reason = k, close, "TIMEOUT"
        if exit_idx is None:
            continue
        gross = sig.direction * (exit_price - entry_price) / entry_price
        net = gross - 2 * cost_per_side
        trades.append(
            {
                "symbol": sig.symbol,
                "signal_time": str(sig.timestamp),
                "entry_time": str(df["timestamp"].iloc[entry_idx]),
                "entry_price": entry_price,
                "exit_time": str(df["timestamp"].iloc[exit_idx]),
                "exit_price": float(exit_price),
                "exit_reason": reason,
                "holding_bars": int(exit_idx - entry_idx + 1),
                "gross_return_pct": float(gross),
                "net_return_pct": float(net),
                "r_multiple": float(sig.direction * (exit_price - entry_price) / risk),
            }
        )
        next_available = exit_idx + 1
    return trades


def simulate_intraday_trades(
    bars: pd.DataFrame,
    signals: list[Signal],
    cost_per_side: float = 0.0005,
    forced_exit: str = "15:15",
) -> list[dict]:
    """Intraday simulation: entry next bar (same IST day), forced exit at
    the first bar starting at/after forced_exit (exit at that bar's close)."""
    df = bars.reset_index(drop=True).copy()
    ist_times = pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(IST)
    df["_ist_date"] = ist_times.dt.date
    df["_ist_time"] = ist_times.dt.time
    exit_time = _hhmm(forced_exit)
    n = len(df)
    trades: list[dict] = []
    next_available = 0
    for sig in sorted(signals, key=lambda s: (s.bar_index is None, s.bar_index or 0)):
        if sig.bar_index is None:
            continue
        entry_idx = sig.bar_index + 1
        if entry_idx < next_available or entry_idx >= n:
            continue
        if df["_ist_date"].iloc[entry_idx] != df["_ist_date"].iloc[sig.bar_index]:
            continue  # never carry intraday entries overnight by accident
        entry_price = float(df["open"].iloc[entry_idx])
        if sig.direction == 1 and not (sig.stop_ref < entry_price):
            continue
        exit_idx, exit_price, reason = None, None, None
        k = entry_idx
        while k < n and df["_ist_date"].iloc[k] == df["_ist_date"].iloc[entry_idx]:
            high, low, close = (
                float(df["high"].iloc[k]),
                float(df["low"].iloc[k]),
                float(df["close"].iloc[k]),
            )
            if sig.direction == 1:
                hit_stop, hit_target = low <= sig.stop_ref, high >= sig.target_ref
            else:
                hit_stop, hit_target = high >= sig.stop_ref, low <= sig.target_ref
            if hit_stop:
                exit_idx, exit_price, reason = k, sig.stop_ref, "STOP_LOSS"
                break
            if hit_target:
                exit_idx, exit_price, reason = k, sig.target_ref, "TAKE_PROFIT"
                break
            if df["_ist_time"].iloc[k] >= exit_time:
                exit_idx, exit_price, reason = k, close, "FORCED_EXIT"
                break
            is_last_of_day = k == n - 1 or df["_ist_date"].iloc[k + 1] != df["_ist_date"].iloc[k]
            if is_last_of_day:
                exit_idx, exit_price, reason = k, close, "FORCED_EXIT"
                break
            k += 1
        if exit_idx is None:
            continue
        gross = sig.direction * (exit_price - entry_price) / entry_price
        trades.append(
            {
                "symbol": sig.symbol,
                "signal_time": str(sig.timestamp),
                "entry_time": str(df["timestamp"].iloc[entry_idx]),
                "entry_price": entry_price,
                "exit_time": str(df["timestamp"].iloc[exit_idx]),
                "exit_price": float(exit_price),
                "exit_reason": reason,
                "holding_bars": int(exit_idx - entry_idx + 1),
                "gross_return_pct": float(gross),
                "net_return_pct": float(gross - 2 * cost_per_side),
            }
        )
        next_available = exit_idx + 1
    return trades


def simple_benchmarks(features: pd.DataFrame, cost_per_side: float = 0.001) -> dict:
    """Buy-and-hold + two naive next-bar timing baselines (close-decided)."""
    df = features.reset_index(drop=True)
    close = df["close"].astype(float)
    next_ret = close.shift(-1) / close - 1.0
    out: dict = {}
    if len(close) > 1 and close.iloc[0] > 0:
        out["buy_and_hold"] = float(close.iloc[-1] / close.iloc[0] - 1.0)

    def _timed(position: pd.Series, name: str):
        pos = position.fillna(0).astype(float)
        turnover = (pos - pos.shift(1).fillna(0)).abs()
        net = pos * next_ret - turnover * cost_per_side
        valid = net.dropna()
        out[name] = float((1.0 + valid).prod() - 1.0) if len(valid) else 0.0

    if "sma_50" in df.columns:
        _timed((close > df["sma_50"].astype(float)).astype(float), "sma50_timing_net")
    if "momentum_20" in df.columns:
        _timed((df["momentum_20"].astype(float) > 0).astype(float), "momentum20_timing_net")
    out["cash"] = 0.0
    return out
