"""Pure signal-filter helpers for Cycle 25 experiments.

All functions are causal by construction: they consume only
information available at the signal bar (probas from a train-fitted
model, trailing features, same-bar cross-sectional breadth/liquidity
computed from completed bars up to and including the signal bar).
"""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd


def expected_value(p_tp: float, p_sl: float, tp_pct: float = 0.05, sl_pct: float = 0.03) -> float:
    """Gross expectancy of a barrier trade given class probabilities.

    Timeout probability contributes 0 (conservative): EV =
    p_tp * tp - p_sl * sl, in the same fractional units as tp/sl.
    """
    return float(p_tp) * tp_pct - float(p_sl) * sl_pct


def passes_ev_filter(
    p_tp: float,
    p_sl: float,
    tp_pct: float = 0.05,
    sl_pct: float = 0.03,
    roundtrip_cost_pct: float = 0.005,
    min_ev: float = 0.0,
) -> bool:
    """Cost-aware EV gate: expected gross edge must exceed round-trip cost."""
    ev = expected_value(p_tp, p_sl, tp_pct, sl_pct) - roundtrip_cost_pct
    return ev > min_ev


def passes_margin_filter(probas: Sequence[float], min_margin: float = 0.25) -> bool:
    """Uncertainty rejection via top1-top2 probability margin."""
    ordered = sorted((float(p) for p in probas), reverse=True)
    if len(ordered) < 2:
        return True
    return (ordered[0] - ordered[1]) >= min_margin


def trailing_median_turnover(close: pd.Series, volume: pd.Series, window: int = 20) -> pd.Series:
    """Trailing median daily turnover (close x volume), causal (<= bar t)."""
    turnover = close.astype(float) * volume.astype(float)
    return turnover.rolling(window=window, min_periods=window).median()


def market_breadth(panel: pd.DataFrame, membership_index: dict) -> pd.Series:
    """Per-timestamp share of PIT members with adj_close above sma_50.

    `panel` must contain timestamp, symbol, adj_close, sma_50. Only
    point-in-time members on each date enter the denominator.
    """
    from quantedge.data.universe_history import is_member

    df = panel[["timestamp", "symbol", "adj_close", "sma_50"]].copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["member"] = [
        is_member(membership_index, s, ts.date())
        for ts, s in zip(df["timestamp"], df["symbol"], strict=True)
    ]
    df = df[df["member"] & df["sma_50"].notna() & df["adj_close"].notna()]
    if df.empty:
        return pd.Series(dtype=float, name="breadth")
    above = (df["adj_close"] > df["sma_50"]).astype(float)
    return above.groupby(df["timestamp"]).mean().rename("breadth")


def cross_section_median(series_by_ts: dict) -> dict:
    """Median of per-symbol trailing values for each timestamp."""
    frame = pd.DataFrame(series_by_ts)
    return frame.median(axis=1, skipna=True).to_dict()
