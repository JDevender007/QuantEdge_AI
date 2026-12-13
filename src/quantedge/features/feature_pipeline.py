"""Feature pipeline + registry (Phase 3).

build_features() composes the category modules. Every output feature
column has exactly one FeatureSpec in FEATURE_REGISTRY (enforced by tests).
Availability: all features are computed from bars <= t and are therefore
available at bar t's close; they may only be used to predict STRICTLY
future outcomes (labels in Phase 4 must respect this).

Fundamental and sentiment features are deliberately NOT here: no
point-in-time fundamentals/news pipeline exists yet (later phases) and
fabricating them would violate the no-leakage rule.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.core.exceptions import DataQualityError
from quantedge.features.market_features import add_market_features
from quantedge.features.price_features import add_price_features
from quantedge.features.statistical_features import add_statistical_features
from quantedge.features.technical_features import add_technical_features
from quantedge.features.volatility_features import add_volatility_features
from quantedge.features.volume_features import add_volume_features

ID_COLUMNS = ["timestamp", "exchange", "symbol", "data_frequency"]
PASSTHROUGH_COLUMNS = ["open", "high", "low", "close", "adj_close", "volume"]


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    category: str
    formula: str
    inputs: dict
    lookback: str
    availability: str = "bar_close (bars <= t only)"
    missing_handling: str = "NaN during warmup / insufficient history"
    expected_range: str = ""
    strategy_compatibility: str = "swing,intraday"


def _spec(
    name: str, category: str, formula: str, lookback: str, expected_range: str = ""
) -> FeatureSpec:
    return FeatureSpec(
        name=name,
        category=category,
        formula=formula,
        inputs={"fields": ["open", "high", "low", "close", "volume"]},
        lookback=lookback,
        expected_range=expected_range,
    )


FEATURE_REGISTRY: list[FeatureSpec] = [
    # price
    *[
        _spec(
            f"log_ret_{n}",
            "price",
            f"log(close_t/close_t-{n})",
            f"{n} bars",
            "approx (-0.3,0.3) daily",
        )
        for n in (1, 3, 5, 10, 20)
    ],
    _spec("gap_1", "price", "open_t/close_t-1 - 1", "2 bars"),
    _spec("hl_range_pct", "price", "(high-low)/close", "1 bar"),
    _spec("body_ratio", "price", "(close-open)/(high-low)", "1 bar", "[-1,1]"),
    _spec("upper_wick_ratio", "price", "(high-max(open,close))/(high-low)", "1 bar", "[0,1]"),
    _spec("lower_wick_ratio", "price", "(min(open,close)-low)/(high-low)", "1 bar", "[0,1]"),
    _spec("momentum_10", "price", "close_t/close_t-10 - 1", "10 bars"),
    _spec("momentum_20", "price", "close_t/close_t-20 - 1", "20 bars"),
    _spec("price_accel_5", "price", "log_ret_5 - log_ret_5.shift(5)", "10 bars"),
    # split/dividend-adjusted returns (v3; causal - factor known at ex-date bars)
    *[
        _spec(
            f"adj_log_ret_{n}",
            "price",
            f"log(adj_close_t/adj_close_t-{n}) split-safe (v3)",
            f"{n} bars",
            "approx (-0.3,0.3) daily",
        )
        for n in (1, 3, 5, 10, 20)
    ],
    # technical
    *[_spec(f"sma_{w}", "technical", f"mean(close, {w})", f"{w} bars") for w in (20, 50, 200)],
    *[
        _spec(f"ema_{s}", "technical", f"EMA(close, span={s}, adjust=False)", f"{s} bars min")
        for s in (9, 20, 50, 200)
    ],
    _spec("rsi_14", "technical", "Wilder RSI(14)", "14 bars + Wilder memory", "[0,100]"),
    _spec("macd", "technical", "EMA12-EMA26", "26 bars nominal"),
    _spec("macd_signal", "technical", "EMA9 of MACD", "35 bars nominal"),
    _spec("macd_hist", "technical", "MACD - signal", "35 bars nominal"),
    _spec("bb_upper", "technical", "SMA20 + 2*SD20", "20 bars"),
    _spec("bb_lower", "technical", "SMA20 - 2*SD20", "20 bars"),
    _spec("bb_width", "technical", "(upper-lower)/SMA20", "20 bars", ">=0"),
    _spec("bb_pct_b", "technical", "(close-lower)/(upper-lower)", "20 bars"),
    _spec("atr_14", "technical", "Wilder ATR(14) on true range", "14 bars + Wilder memory"),
    _spec("atr_pct_14", "technical", "ATR14/close", "14 bars + Wilder memory", ">=0"),
    _spec("adx_14", "technical", "Wilder ADX(14)", "28 bars nominal", "[0,100]"),
    _spec(
        "stoch_k_14",
        "technical",
        "100*(close-min14 low)/(max14 high-min14 low)",
        "14 bars",
        "[0,100]",
    ),
    _spec("stoch_d_3", "technical", "mean(stoch_k_14, 3)", "16 bars", "[0,100]"),
    _spec("cci_20", "technical", "(TP-SMA20(TP))/(0.015*mean_dev20(TP))", "20 bars"),
    _spec(
        "vwap_session",
        "technical",
        "cumsum(typical_price*volume)/cumsum(volume) per IST day",
        "current day",
        "price scale; daily bars => typical price",
    ),
    # volume
    _spec("volume_change_1", "volume", "volume_t/volume_t-1 - 1", "2 bars"),
    _spec("relative_volume_20", "volume", "volume_t / mean(volume t-20..t-1)", "21 bars", ">=0"),
    _spec("volume_ma_20", "volume", "mean(volume, 20)", "20 bars", ">=0"),
    _spec("obv", "volume", "cumsum(sign(close change)*volume)", "expanding"),
    _spec("vpt", "volume", "cumsum(volume * pct_change(close))", "expanding"),
    _spec("turnover_proxy", "volume", "close*volume", "1 bar", ">=0; proxy, not exchange turnover"),
    _spec("volume_zscore_20", "volume", "(volume-mean20)/sd20", "20 bars"),
    # volatility
    _spec("realized_vol_20", "volatility", "sd(log_ret,20)*sqrt(bars/year)", "21 bars", ">=0"),
    _spec("realized_vol_60", "volatility", "sd(log_ret,60)*sqrt(bars/year)", "61 bars", ">=0"),
    _spec(
        "hl_vol_20", "volatility", "Parkinson HL estimator, 20 bars, annualized", "20 bars", ">=0"
    ),
    _spec(
        "range_expansion_20", "volatility", "(high-low)/mean(high-low t-20..t-1)", "21 bars", ">=0"
    ),
    # statistical
    _spec("rolling_skew_20", "statistical", "skew(log_ret, 20)", "21 bars"),
    _spec("rolling_kurt_20", "statistical", "excess kurtosis(log_ret, 20)", "21 bars"),
    _spec("close_zscore_20", "statistical", "(close-mean20)/sd20", "20 bars"),
    _spec(
        "autocorr_lag1_20",
        "statistical",
        "rolling corr(log_ret_t, log_ret_t-1), 20",
        "21 bars",
        "[-1,1]",
    ),
    _spec(
        "drawdown_from_252high",
        "statistical",
        "close/max(close,252) - 1",
        "252 bars (min 1)",
        "(-1,0]",
    ),
    # market (only when benchmark supplied)
    _spec("bench_log_ret_1", "market", "benchmark log_ret_1 aligned by timestamp", "2 bars"),
    _spec("bench_log_ret_5", "market", "benchmark log_ret_5", "6 bars"),
    _spec("bench_log_ret_20", "market", "benchmark log_ret_20", "21 bars"),
    _spec(
        "bench_realized_vol_20", "market", "benchmark sd(log_ret,20)*sqrt(252)", "21 bars", ">=0"
    ),
    _spec("excess_log_ret_1", "market", "stock log_ret_1 - bench log_ret_1", "2 bars"),
    _spec("relative_strength_20", "market", "stock log_ret_20 - bench log_ret_20", "21 bars"),
    _spec("rolling_beta_60", "market", "rolling cov(stock,bench)/var(bench), 60", "61 bars"),
    _spec(
        "rolling_corr_60",
        "market",
        "rolling corr(stock log_ret, bench log_ret), 60",
        "61 bars",
        "[-1,1]",
    ),
    # India VIX (only when a VIX frame is supplied; feature version v2)
    _spec("india_vix", "market", "^INDIAVIX close aligned by timestamp (v2)", "1 bar", ">=0"),
    _spec("india_vix_change_5d", "market", "india_vix_t/india_vix_t-5 - 1 (v2)", "6 bars"),
]

VIX_FEATURES = {"india_vix", "india_vix_change_5d"}

MARKET_FEATURES = {
    "bench_log_ret_1",
    "bench_log_ret_5",
    "bench_log_ret_20",
    "bench_realized_vol_20",
    "excess_log_ret_1",
    "relative_strength_20",
    "rolling_beta_60",
    "rolling_corr_60",
    "india_vix",
    "india_vix_change_5d",
}


def build_features(
    bars: pd.DataFrame,
    benchmark: pd.DataFrame | None = None,
    frequency: str = "1d",
    vix: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build the full Phase 3 feature frame for one symbol.

    Input must contain canonical OHLCV columns. Output = identifier +
    passthrough OHLCV columns + registered features (market features only
    when a benchmark frame is supplied). Rows are never dropped here;
    warmup NaNs are the downstream dropna decision (Phase 4 labels).
    Indicators are computed on adjusted OHLC (v4); passthrough OHLC are raw.
    """
    required = {"timestamp", "exchange", "symbol", "open", "high", "low", "close", "volume"}
    missing = required - set(bars.columns)
    if missing:
        raise DataQualityError(f"build_features missing columns: {sorted(missing)}")
    work = bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()

    # Corporate-action adjustment (v4): compute indicators on split/dividend
    # adjusted OHLC (scaled by adj_close/close per bar) so levels, ranges and
    # ATR are continuous across splits. Passthrough OHLC in the OUTPUT remain
    # RAW prices for execution; strategies must convert ATR-based stops back
    # to raw scale (factor = raw_close/adj_close at the signal bar).
    raw_ohlc = (
        work[["open", "high", "low", "close"]].copy()
        if {"open", "high", "low", "close"} <= set(work.columns)
        else None
    )
    if raw_ohlc is not None and "adj_close" in work.columns:
        _close = work["close"].astype(float)
        _adj = work["adj_close"].astype(float)
        _factor = (_adj / _close).where((_close > 0) & _adj.notna(), 1.0).fillna(1.0)
        for _col in ("open", "high", "low", "close"):
            work[_col] = work[_col].astype(float) * _factor

    work = add_price_features(work)
    work = add_technical_features(work)
    work = add_volume_features(work)
    work = add_volatility_features(work, frequency=frequency)
    work = add_statistical_features(work)
    if benchmark is not None and not benchmark.empty:
        work = add_market_features(work, benchmark, vix=vix)

    expected = {s.name for s in FEATURE_REGISTRY}
    present_market = MARKET_FEATURES & expected
    feature_cols = sorted(
        c
        for c in work.columns
        if c in expected
        and (benchmark is not None and not benchmark.empty or c not in present_market)
    )
    # Finiteness guard: any inf from a degenerate denominator becomes NaN
    # (missing) so downstream scalers/models never see infinities.
    for col in feature_cols:
        work[col] = work[col].replace([np.inf, -np.inf], np.nan)
    # Restore RAW passthrough prices for execution-facing columns.
    if raw_ohlc is not None:
        for _col in ("open", "high", "low", "close"):
            if _col in work.columns:
                work[_col] = raw_ohlc[_col].to_numpy()
    # Stable, documented column order: ids, passthrough, then registry order.
    ordered_features = [s.name for s in FEATURE_REGISTRY if s.name in feature_cols]
    columns = ID_COLUMNS + [c for c in PASSTHROUGH_COLUMNS if c in work.columns] + ordered_features
    return work[columns].reset_index(drop=True)


def save_feature_dataset(
    features: pd.DataFrame, symbol: str, frequency: str, data_dir, version: str = "v1"
) -> tuple[Path, Path]:
    """Save data/features/<SYMBOL>_<freq>_<version>.parquet + .meta.json sidecar."""
    safe = symbol.replace("^", "IDX_")
    out_dir = Path(data_dir) / "features"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{safe}_{frequency}_{version}.parquet"
    features.to_parquet(path, engine="pyarrow", index=False)
    meta = {
        "symbol": symbol,
        "data_frequency": frequency,
        "feature_version": version,
        "rows": int(len(features)),
        "columns": list(features.columns),
        "first_timestamp": str(features["timestamp"].min()) if len(features) else None,
        "last_timestamp": str(features["timestamp"].max()) if len(features) else None,
        "built_at": datetime.now(UTC).isoformat(),
        "availability": "bar_close (bars <= t only); predict strictly future outcomes",
    }
    meta_path = path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return path, meta_path
