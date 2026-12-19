"""Intraday event hypotheses on 5-minute bars (Cycle 26 Phase 2).

Seven pre-registered hypotheses around the opening range, VWAP, volume,
volatility expansion, failed breakouts, time-of-day and market confirmation.

Execution is deliberately conservative:
- a signal on bar t executes at the OPEN of bar t+1 (never the same bar),
- within a bar the STOP is assumed hit before the TARGET,
- every position is forced flat at 15:15 IST,
- entry/exit pay the configured intraday statutory charges via
  cost_model.calculate_costs plus the slippage/spread adjustment.

5-minute bars cannot establish tick-level execution quality; results are
bar-level evidence only.
"""

from __future__ import annotations

from datetime import time as dtime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from quantedge.backtesting.cost_model import CostConfig, calculate_costs
from quantedge.backtesting.slippage_model import fill_price
from quantedge.features.technical_features import atr_wilder, ema

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = dtime(9, 15)
OR_MINUTES = 30
ENTRY_CUTOFF = dtime(14, 30)
FORCED_EXIT = dtime(15, 15)

HYPOTHESES = [
    "H1_orb_baseline",
    "H2_vwap_continuation",
    "H3_volume_confirmed_breakout",
    "H4_volatility_expansion",
    "H5_failed_breakout_reversal",
    "H6_time_of_day",
    "H7_market_confirmation",
]


def session_features(bars: pd.DataFrame) -> pd.DataFrame:
    """Causal 5m features for ONE symbol (sorted by timestamp)."""
    df = bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()
    close = df["close"].astype(float)
    local = pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(IST)
    df["ist_date"] = local.dt.date
    df["ist_time"] = local.dt.time
    df["ema_9"] = ema(close, 9)
    df["ema_20"] = ema(close, 20)
    df["atr_14"] = atr_wilder(df, 14)
    typical = (df["high"].astype(float) + df["low"].astype(float) + close) / 3
    volume = df["volume"].astype(float)
    pv = (typical * volume).groupby(df["ist_date"]).cumsum()
    vv = volume.groupby(df["ist_date"]).cumsum()
    df["vwap_session"] = (pv / vv).where(vv > 0)
    df["vwap_slope_3"] = df.groupby("ist_date")["vwap_session"].diff(3)
    minutes = local.dt.hour * 60 + local.dt.minute
    open_min = SESSION_OPEN.hour * 60 + SESSION_OPEN.minute
    in_or = (minutes - open_min).between(0, OR_MINUTES - 1)
    or_stats = (
        df[in_or].groupby("ist_date").agg(or_high=("high", "max"), or_low=("low", "min"))
    )
    df = df.merge(or_stats, left_on="ist_date", right_index=True, how="left")
    df["or_complete"] = ~in_or
    vol_mean = volume.rolling(20, min_periods=20).mean().shift(1)
    df["relative_volume_20"] = volume / vol_mean.replace(0, np.nan)
    bar_range = df["high"].astype(float) - df["low"].astype(float)
    df["range_5"] = bar_range.rolling(5, min_periods=5).sum()
    df["range_20_mean"] = bar_range.rolling(20, min_periods=20).mean()
    return df


def hypothesis_entries(
    features: pd.DataFrame, market_features: pd.DataFrame | None = None
) -> dict[str, pd.DataFrame]:
    """One candidate entry per symbol-day per hypothesis (first trigger).

    Returns {hypothesis: DataFrame(timestamp, symbol, side, reason)} where
    timestamp is the SIGNAL bar (execution happens on the next bar).
    """
    entries: dict[str, list[dict]] = {h: [] for h in HYPOTHESES}
    market = None
    if market_features is not None and not market_features.empty:
        market = market_features.set_index("timestamp")["market_bullish"]

    for symbol, group in features.groupby("symbol", sort=False):
        done: dict[str, object] = {}
        broke_above = False
        for _, row in group.iterrows():
            day = row["ist_date"]
            if not bool(row.get("or_complete", False)):
                continue
            if pd.isna(row.get("or_high")) or pd.isna(row.get("vwap_session")):
                continue
            t = row["ist_time"]
            close = float(row["close"])
            ts = row["timestamp"]
            started: set[str] = {d for d, v in done.items() if v == day}
            base = (
                close > float(row["or_high"])
                and close > float(row["vwap_session"])
                and float(row["ema_9"]) > float(row["ema_20"])
                and float(row["relative_volume_20"] or 0) >= 1.0
                and t < ENTRY_CUTOFF
            )
            if base and "H1_orb_baseline" not in started:
                done["H1_orb_baseline"] = day
                entries["H1_orb_baseline"].append(
                    {"timestamp": ts, "symbol": symbol, "side": 1, "reason": "orb"}
                )
            if (
                close > float(row["vwap_session"])
                and float(row["vwap_slope_3"] or 0) > 0
                and float(row["ema_9"]) > float(row["ema_20"])
                and t < ENTRY_CUTOFF
                and "H2_vwap_continuation" not in started
            ):
                done["H2_vwap_continuation"] = day
                entries["H2_vwap_continuation"].append(
                    {"timestamp": ts, "symbol": symbol, "side": 1, "reason": "vwap_trend"}
                )
            if (
                base
                and float(row["relative_volume_20"] or 0) >= 2.0
                and "H3_volume_confirmed_breakout" not in started
            ):
                done["H3_volume_confirmed_breakout"] = day
                entries["H3_volume_confirmed_breakout"].append(
                    {"timestamp": ts, "symbol": symbol, "side": 1, "reason": "vol_breakout"}
                )
            if (
                close > float(row["or_high"])
                and float(row["range_5"] or 0) > 1.5 * float(row["range_20_mean"] or np.inf)
                and t < ENTRY_CUTOFF
                and "H4_volatility_expansion" not in started
            ):
                done["H4_volatility_expansion"] = day
                entries["H4_volatility_expansion"].append(
                    {"timestamp": ts, "symbol": symbol, "side": 1, "reason": "range_expansion"}
                )
            if close > float(row["or_high"]):
                broke_above = True
            elif broke_above and close < float(row["or_high"]):
                broke_above = False
                if t < ENTRY_CUTOFF and "H5_failed_breakout_reversal" not in started:
                    done["H5_failed_breakout_reversal"] = day
                    entries["H5_failed_breakout_reversal"].append(
                        {"timestamp": ts, "symbol": symbol, "side": -1, "reason": "failed_breakout"}
                    )
            if (
                base
                and dtime(9, 45) <= t <= dtime(10, 45)
                and "H6_time_of_day" not in started
            ):
                done["H6_time_of_day"] = day
                entries["H6_time_of_day"].append(
                    {"timestamp": ts, "symbol": symbol, "side": 1, "reason": "first_hour"}
                )
            if (
                base
                and market is not None
                and bool(market.get(ts, False))
                and "H7_market_confirmation" not in started
            ):
                done["H7_market_confirmation"] = day
                entries["H7_market_confirmation"].append(
                    {"timestamp": ts, "symbol": symbol, "side": 1, "reason": "nifty_above_vwap"}
                )
    return {
        h: pd.DataFrame(rows, columns=["timestamp", "symbol", "side", "reason"])
        for h, rows in entries.items()
    }


def simulate_entries(
    entries: pd.DataFrame,
    bars_by_symbol: dict[str, pd.DataFrame],
    features_by_symbol: dict[str, pd.DataFrame],
    cost_config: CostConfig,
    stop_atr_mult: float = 1.5,
    reward_risk: float = 2.0,
) -> pd.DataFrame:
    """Next-bar-open entries, conservative exits, statutory + slippage costs."""
    trades = []
    for entry in entries.itertuples(index=False):
        bars = bars_by_symbol.get(entry.symbol)
        feats = features_by_symbol.get(entry.symbol)
        if bars is None or feats is None:
            continue
        idx_arr = feats.index[feats["timestamp"] == entry.timestamp]
        if len(idx_arr) == 0:
            continue
        sig = int(idx_arr[0])
        entry_idx = sig + 1
        if entry_idx >= len(feats):
            continue
        entry_row = feats.iloc[entry_idx]
        if entry_row["ist_date"] != feats.iloc[sig]["ist_date"]:
            continue  # never carry over to the next session
        atr = float(feats.iloc[sig]["atr_14"])
        if not np.isfinite(atr) or atr <= 0:
            continue
        side = int(entry.side)
        raw_entry = float(entry_row["open"])
        entry_price = fill_price(raw_entry, "buy" if side > 0 else "sell", cost_config)
        stop = entry_price - side * stop_atr_mult * atr
        target = entry_price + side * reward_risk * stop_atr_mult * atr
        exit_price = None
        exit_reason = None
        exit_ts = None
        for j in range(entry_idx, len(feats)):
            bar = feats.iloc[j]
            if bar["ist_date"] != entry_row["ist_date"]:
                break
            hit_stop = bar["low"] <= stop if side > 0 else bar["high"] >= stop
            hit_target = bar["high"] >= target if side > 0 else bar["low"] <= target
            if hit_stop:  # conservative: stop wins inside the same bar
                exit_price, exit_reason = stop, "STOP"
                exit_ts = bar["timestamp"]
                break
            if hit_target:
                exit_price, exit_reason = target, "TARGET"
                exit_ts = bar["timestamp"]
                break
            if bar["ist_time"] >= FORCED_EXIT:
                exit_price, exit_reason = float(bar["close"]), "FORCED"
                exit_ts = bar["timestamp"]
                break
        if exit_price is None:
            continue
        exit_fill = fill_price(exit_price, "sell" if side > 0 else "buy", cost_config)
        qty = max(1, int(round(1000.0 / entry_price)))
        entry_costs = calculate_costs(
            "buy" if side > 0 else "sell", qty, entry_price, "intraday", cost_config
        ).total_inr
        exit_costs = calculate_costs(
            "sell" if side > 0 else "buy", qty, exit_fill, "intraday", cost_config
        ).total_inr
        notional = qty * entry_price
        gross = side * (exit_fill - entry_price) * qty
        net = gross - entry_costs - exit_costs
        trades.append(
            {
                "symbol": entry.symbol,
                "signal_ts": entry.timestamp,
                "entry_ts": entry_row["timestamp"],
                "exit_ts": exit_ts,
                "side": side,
                "entry_price": entry_price,
                "exit_price": exit_fill,
                "qty": qty,
                "gross_inr": gross,
                "costs_inr": entry_costs + exit_costs,
                "net_inr": net,
                "net_bps": net / notional * 1e4,
                "exit_reason": exit_reason,
                "ist_date": entry_row["ist_date"],
            }
        )
    return pd.DataFrame(trades)


def entry_forward_returns(
    entries: pd.DataFrame,
    features_by_symbol: dict[str, pd.DataFrame],
    cost_config: CostConfig,
    horizons: tuple[int, ...] = (1, 3, 6, 12, 24),
) -> pd.DataFrame:
    """Net bps from next-bar open to h bars later, in the signal direction.

    Isolates the ENTRY edge from the stop/target/forced-exit rules. Costs are
    the statutory intraday charges for one round trip; the assumed slippage
    is NOT included (report it separately).
    """
    rows = []
    for entry in entries.itertuples(index=False):
        feats = features_by_symbol.get(entry.symbol)
        if feats is None:
            continue
        idx_arr = feats.index[feats["timestamp"] == entry.timestamp]
        if len(idx_arr) == 0:
            continue
        sig = int(idx_arr[0])
        entry_idx = sig + 1
        if entry_idx >= len(feats):
            continue
        entry_row = feats.iloc[entry_idx]
        if entry_row["ist_date"] != feats.iloc[sig]["ist_date"]:
            continue
        entry_price = float(entry_row["open"])
        qty = max(1, int(round(1000.0 / entry_price)))
        entry_costs = calculate_costs(
            "buy" if entry.side > 0 else "sell", qty, entry_price, "intraday", cost_config
        ).total_inr
        row = {"symbol": entry.symbol, "ist_date": entry_row["ist_date"], "side": int(entry.side)}
        for h in horizons:
            j = entry_idx + h
            if j >= len(feats) or feats.iloc[j]["ist_date"] != entry_row["ist_date"]:
                row[f"net_bps_{h}"] = np.nan
                continue
            exit_price = float(feats.iloc[j]["open"])
            exit_costs = calculate_costs(
                "sell" if entry.side > 0 else "buy", qty, exit_price, "intraday", cost_config
            ).total_inr
            gross = int(entry.side) * (exit_price - entry_price) * qty
            row[f"net_bps_{h}"] = (gross - entry_costs - exit_costs) / (qty * entry_price) * 1e4
        rows.append(row)
    return pd.DataFrame(rows)
