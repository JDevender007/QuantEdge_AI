"""Label generation (Phase 4).

Labels at bar t describe outcomes AFTER t. Entry reference is close_t
(close-to-close convention, documented; executable-price refinement with
next-bar opens belongs to the backtester in Phase 10).

Triple-barrier ambiguity rule: if one bar touches both barriers, the stop
is assumed hit first (conservative). Rows without a complete future
window are NaN/INSUFFICIENT_FUTURE — never silently labelled TIMEOUT.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.core.exceptions import DataQualityError
from quantedge.labels.config import LabelConfig

ID_COLUMNS = ["timestamp", "exchange", "symbol", "data_frequency"]


def prepare_bars(bars: pd.DataFrame) -> pd.DataFrame:
    required = {"timestamp", "exchange", "symbol", "data_frequency", "open", "high", "low", "close"}
    missing = required - set(bars.columns)
    if missing:
        raise DataQualityError(f"label generation missing columns: {sorted(missing)}")
    work = bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()
    if work["timestamp"].duplicated().any():
        raise DataQualityError("duplicate bar timestamps cannot be labelled unambiguously")
    if work["symbol"].nunique() != 1:
        raise DataQualityError("label generation expects exactly one symbol per frame")
    return work


def direction_thresholds(close: pd.Series, config: LabelConfig) -> pd.Series:
    """Per-bar neutral-band threshold: max(cost proxy, vol_mult * sigma_lookback).

    sigma uses log returns up to and including t (known at close t).
    NaN until the lookback window is full.
    """
    log_ret = np.log(close / close.shift(1))
    sigma = log_ret.rolling(config.vol_lookback, min_periods=config.vol_lookback).std()
    return np.maximum(config.base_threshold_pct, config.vol_multiplier * sigma)


def triple_barrier_labels(
    high: np.ndarray, low: np.ndarray, close: np.ndarray, config: LabelConfig
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Return (label, exit_bars, exit_return, reason).

    label: 1 take-profit first, -1 stop-loss first, 0 timeout with full
    window observed, NaN when the future window is incomplete.
    """
    tp = config.triple_barrier.take_profit_pct
    sl = config.triple_barrier.stop_loss_pct
    max_bars = config.triple_barrier.max_holding_bars
    n = len(close)
    labels = np.full(n, np.nan)
    exit_bars = np.full(n, np.nan)
    exit_returns = np.full(n, np.nan)
    reasons: list[str] = [""] * n

    for t in range(n):
        entry = float(close[t])
        if t + 1 >= n:
            reasons[t] = "INSUFFICIENT_FUTURE"
            continue
        end = min(t + max_bars, n - 1)
        decided = False
        for k in range(t + 1, end + 1):
            hit_tp = float(high[k]) >= entry * (1.0 + tp)
            hit_sl = float(low[k]) <= entry * (1.0 - sl)
            if hit_sl and hit_tp:
                labels[t], exit_bars[t], exit_returns[t] = -1.0, k - t, -sl
                reasons[t] = "STOP_LOSS_AMBIGUOUS"
                decided = True
                break
            if hit_tp:
                labels[t], exit_bars[t], exit_returns[t] = 1.0, k - t, tp
                reasons[t] = "TAKE_PROFIT"
                decided = True
                break
            if hit_sl:
                labels[t], exit_bars[t], exit_returns[t] = -1.0, k - t, -sl
                reasons[t] = "STOP_LOSS"
                decided = True
                break
        if decided:
            continue
        if t + max_bars > n - 1:
            reasons[t] = "INSUFFICIENT_FUTURE"
            continue
        labels[t] = 0.0
        exit_bars[t] = float(max_bars)
        exit_returns[t] = float(close[end]) / entry - 1.0
        reasons[t] = "TIMEOUT"
    return labels, exit_bars, exit_returns, reasons


def generate_labels(bars: pd.DataFrame, config: LabelConfig) -> pd.DataFrame:
    """Generate all v1 labels for one symbol's bars (sorted copy inside)."""
    work = prepare_bars(bars)
    close = work["close"].astype(float)
    n = len(work)
    idx = np.arange(n)

    out = work[ID_COLUMNS].copy()
    out["entry_close"] = close

    thresholds = direction_thresholds(close, config)
    out["direction_threshold"] = thresholds

    end_columns: list[str] = []
    for h in config.horizons:
        future_close = close.shift(-h)
        ret = future_close / close - 1.0
        out[f"future_return_{h}"] = ret
        direction = pd.Series(np.nan, index=work.index, dtype="Float64")
        valid = ret.notna() & thresholds.notna()
        direction.loc[valid & (ret > thresholds)] = 1
        direction.loc[valid & (ret < -thresholds)] = -1
        direction.loc[valid & (ret.abs() <= thresholds)] = 0
        out[f"direction_{h}"] = direction.astype("Int8")
        end_col = f"end_idx_return_{h}"
        out[end_col] = np.where(idx + h < n, idx + h, np.nan)
        end_columns.append(end_col)

    # Future realized volatility: std of log returns arriving at t+1..t+H.
    log_ret = np.log(close / close.shift(1))
    vol_h = config.vol_horizon
    future_vol = log_ret.rolling(vol_h, min_periods=vol_h).std().shift(-vol_h)
    out[f"future_realized_vol_{vol_h}"] = future_vol
    out[f"end_idx_vol_{vol_h}"] = np.where(idx + vol_h < n, idx + vol_h, np.nan)
    end_columns.append(f"end_idx_vol_{vol_h}")

    tb_label, tb_bars, tb_ret, tb_reason = triple_barrier_labels(
        work["high"].to_numpy(dtype=float),
        work["low"].to_numpy(dtype=float),
        close.to_numpy(dtype=float),
        config,
    )
    out["barrier_label"] = pd.Series(tb_label, index=work.index).astype("Int8")
    out["barrier_exit_bars"] = tb_bars
    out["barrier_exit_return"] = tb_ret
    out["barrier_reason"] = tb_reason
    out["end_idx_barrier"] = np.where(np.isnan(tb_bars), np.nan, idx + np.nan_to_num(tb_bars))
    end_columns.append("end_idx_barrier")

    out["max_label_end_idx"] = out[end_columns].max(axis=1, skipna=True)
    return out.reset_index(drop=True)
