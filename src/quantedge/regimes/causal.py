"""Point-in-time (causal) regime rule labels for research filters.

The production ``regime_rule`` column in ``benchmark_regimes_v1.parquet`` is
fit ONCE on the train split of the whole panel: its vol-quantile thresholds
are computed from data that, for early sessions, lies in the future. That is
acceptable for attribution (see docs/regime_diagnostic_20261217.md), but a
backtest entry filter must never use it.

Here the SAME rule (``VolatilityRuleDetector``) is applied with thresholds
fit only on sessions strictly BEFORE the day being labeled (expanding window,
``min_history`` prior sessions). Days without enough history get no label;
callers must treat an unlabeled day as "do not block" (a filter only blocks
on positive evidence).
"""

from __future__ import annotations

import pandas as pd

from quantedge.regimes.detectors import REGIME_LABELS

DEFAULT_MIN_HISTORY = 252  # one trading year of prior sessions


def causal_rule_labels(
    inputs: pd.DataFrame,
    *,
    high_quantile: float = 0.75,
    low_quantile: float = 0.25,
    trend_bull: float = 0.02,
    min_history: int = DEFAULT_MIN_HISTORY,
) -> pd.Series:
    """Label sessions with the volatility rule using strictly-past thresholds.

    ``inputs`` needs ``timestamp``, ``realized_vol_20`` and
    ``trend_dist_sma50`` columns (any row order; sorted internally).

    Returns a Series aligned to ``inputs.index``: one of the five
    ``REGIME_LABELS``, or ``None`` where fewer than ``min_history`` prior
    sessions with a finite vol exist, or where the session's own vol is NaN
    (data gap -> no label -> never block; the production rule labels NaN vol
    SIDEWAYS, which for a filter would block on missing data instead of on
    market state).
    """
    if min_history < 1:
        raise ValueError("min_history must be >= 1")
    work = inputs.sort_values("timestamp", kind="stable")
    vol = work["realized_vol_20"].astype(float)
    trend = work["trend_dist_sma50"].astype(float)
    past = vol.shift(1)
    vol_high = past.expanding(min_periods=min_history).quantile(high_quantile)
    vol_low = past.expanding(min_periods=min_history).quantile(low_quantile)

    labels: list[str | None] = []
    for v, t, hi, lo in zip(vol, trend, vol_high, vol_low, strict=True):
        if pd.isna(hi) or pd.isna(lo) or pd.isna(v):
            labels.append(None)
        elif v >= hi:
            labels.append("HIGH_VOLATILITY")
        elif v <= lo:
            labels.append("LOW_VOLATILITY")
        elif pd.notna(t) and t > trend_bull:
            labels.append("BULL_TREND")
        elif pd.notna(t) and t < -trend_bull:
            labels.append("BEAR_TREND")
        else:
            labels.append("SIDEWAYS")
    out = pd.Series(labels, index=work.index, dtype=object)
    return out.reindex(inputs.index)


def validate_block(block: list[str]) -> None:
    """Fail loud on unknown regime labels (typo protection for filters)."""
    unknown = set(block) - set(REGIME_LABELS)
    if unknown:
        raise ValueError(
            f"unknown regime label(s) {sorted(unknown)}; valid: {sorted(REGIME_LABELS)}"
        )
