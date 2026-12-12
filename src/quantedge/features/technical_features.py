"""Technical indicators (custom, validated in tests; no TA-Lib dependency).

Conventions: EMA uses adjust=False; RSI/ATR/ADX use Wilder smoothing
(alpha=1/window). Windows require full window (min_periods=window) except
MACD lines which use standard EMA warmup. All causal at bar close.
"""

from __future__ import annotations

from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

IST = ZoneInfo("Asia/Kolkata")


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window, min_periods=window).mean()


def ema(series: pd.Series, span: int, min_periods: int | None = None) -> pd.Series:
    return series.ewm(span=span, adjust=False, min_periods=min_periods or span).mean()


def rsi(close: pd.Series, window: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    result = 100 - (100 / (1 + rs))
    result = result.mask((avg_loss == 0) & (avg_gain > 0), 100.0)
    result = result.mask((avg_gain == 0) & (avg_loss > 0), 0.0)
    return result


def atr_wilder(df: pd.DataFrame, window: int = 14) -> pd.Series:
    high, low, prev_close = (
        df["high"].astype(float),
        df["low"].astype(float),
        df["close"].astype(float).shift(1),
    )
    true_range = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return true_range.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()


def adx_wilder(df: pd.DataFrame, window: int = 14) -> pd.Series:
    high, low = df["high"].astype(float), df["low"].astype(float)
    up_move, down_move = high.diff(), -low.diff()
    plus_dm = ((up_move > down_move) & (up_move > 0)) * up_move
    minus_dm = ((down_move > up_move) & (down_move > 0)) * down_move
    prev_close = df["close"].astype(float).shift(1)
    true_range = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)

    def _smooth(s: pd.Series) -> pd.Series:
        return s.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()

    smooth_tr, smooth_plus, smooth_minus = _smooth(true_range), _smooth(plus_dm), _smooth(minus_dm)
    plus_di = 100 * smooth_plus / smooth_tr.replace(0, np.nan)
    minus_di = 100 * smooth_minus / smooth_tr.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()


def add_technical_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close, high, low = (out[c].astype(float) for c in ("close", "high", "low"))

    for w in (20, 50, 200):
        out[f"sma_{w}"] = sma(close, w)
    for span in (9, 20, 50, 200):
        out[f"ema_{span}"] = ema(close, span)

    out["rsi_14"] = rsi(close, 14)

    macd_line = ema(close, 12, min_periods=1) - ema(close, 26, min_periods=1)
    out["macd"] = macd_line
    out["macd_signal"] = macd_line.ewm(span=9, adjust=False, min_periods=1).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    mid = sma(close, 20)
    sd = close.rolling(20, min_periods=20).std()
    upper, lower = mid + 2 * sd, mid - 2 * sd
    out["bb_upper"] = upper
    out["bb_lower"] = lower
    out["bb_width"] = (upper - lower) / mid
    out["bb_pct_b"] = (close - lower) / (upper - lower).replace(0, np.nan)

    atr = atr_wilder(out, 14)
    out["atr_14"] = atr
    out["atr_pct_14"] = atr / close
    out["adx_14"] = adx_wilder(out, 14)

    stoch_low = low.rolling(14, min_periods=14).min()
    stoch_high = high.rolling(14, min_periods=14).max()
    stoch_k = 100 * (close - stoch_low) / (stoch_high - stoch_low).replace(0, np.nan)
    out["stoch_k_14"] = stoch_k
    out["stoch_d_3"] = stoch_k.rolling(3, min_periods=3).mean()

    typical = (high + low + close) / 3
    tp_sma = sma(typical, 20)
    mean_dev = typical.rolling(20, min_periods=20).apply(
        lambda x: float(np.mean(np.abs(x - x.mean()))), raw=True
    )
    out["cci_20"] = (typical - tp_sma) / (0.015 * mean_dev.replace(0, np.nan))

    out["vwap_session"] = _session_vwap(out)
    return out


def _session_vwap(df: pd.DataFrame) -> pd.Series:
    """VWAP cumulated within each exchange-local calendar day.

    On daily bars each day has one bar, so this reduces to the typical
    price; it is meaningful for intraday frequencies.
    """
    typical = (df["high"].astype(float) + df["low"].astype(float) + df["close"].astype(float)) / 3
    volume = df["volume"].astype(float)
    local_date = pd.to_datetime(df["timestamp"]).dt.tz_convert(IST).dt.date
    pv = (typical * volume).groupby(local_date).cumsum()
    vv = volume.groupby(local_date).cumsum()
    return (pv / vv).where(vv > 0)
