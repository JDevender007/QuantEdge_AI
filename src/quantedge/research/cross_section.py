"""Cross-sectional ranking utilities (2.0 Phase 6).

The question here is RELATIVE, not absolute: given a model score per
(symbol, date), does it order stocks by their forward return better than
chance? Metrics are per-date rank IC and quantile spreads against the
equal-weight universe - the benchmark problem (RC4) is attacked by
construction.

All functions are pure and causal: a score at date t is only compared with
that date's forward return, never used to build a feature.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MIN_NAMES_PER_DATE = 10


def _clean(
    frame: pd.DataFrame, score_col: str, return_col: str, extra_cols: tuple[str, ...] = ()
) -> pd.DataFrame:
    cols = list(dict.fromkeys(["timestamp", score_col, return_col, *extra_cols]))
    work = frame[cols].replace([np.inf, -np.inf], np.nan)
    return work.dropna(subset=["timestamp", score_col, return_col])


def rank_ic(
    frame: pd.DataFrame,
    score_col: str,
    return_col: str,
    min_names: int = MIN_NAMES_PER_DATE,
) -> pd.Series:
    """Per-date Spearman IC between scores and forward returns."""
    work = _clean(frame, score_col, return_col)
    out: dict = {}
    for date, group in work.groupby("timestamp", sort=True):
        if len(group) < min_names:
            continue
        if group[score_col].nunique() < 2 or group[return_col].nunique() < 2:
            continue
        out[date] = float(group[score_col].corr(group[return_col], method="spearman"))
    return pd.Series(out, name="rank_ic", dtype=float).dropna()


def quantile_spreads(
    frame: pd.DataFrame,
    score_col: str,
    return_col: str,
    quantile: float = 0.2,
    min_names: int = MIN_NAMES_PER_DATE,
) -> pd.DataFrame:
    """Per-date top/bottom quantile means, long-short spread and top excess."""
    work = _clean(frame, score_col, return_col)
    rows = []
    for date, group in work.groupby("timestamp", sort=True):
        if len(group) < min_names:
            continue
        k = max(1, int(np.floor(len(group) * quantile)))
        ranked = group.sort_values(score_col)
        bottom = float(ranked[return_col].iloc[:k].mean())
        top = float(ranked[return_col].iloc[-k:].mean())
        universe = float(ranked[return_col].mean())
        rows.append(
            {
                "timestamp": date,
                "top_mean": top,
                "bottom_mean": bottom,
                "long_short": top - bottom,
                "top_excess": top - universe,
                "n": int(len(ranked)),
            }
        )
    return pd.DataFrame(rows)


def mean_t(series: pd.Series) -> tuple[float, float]:
    """Mean and naive t-stat (i.i.d. assumption - overlapping labels inflate it)."""
    values = series.dropna().to_numpy(dtype=float)
    if len(values) < 2:
        return (float(values.mean()) if len(values) else float("nan"), float("nan"))
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    if std == 0:
        return mean, float("nan")
    return mean, mean / (std / np.sqrt(len(values)))


def non_overlapping(series: pd.Series, every: int = 5) -> pd.Series:
    """Take every n-th observation (for overlapping forward labels)."""
    return series.sort_index().iloc[::every]


def percentile_rank(
    frame: pd.DataFrame, score_col: str, date_col: str = "timestamp"
) -> pd.Series:
    """Within-date percentile rank in (0, 1] - scale-free ensemble input."""
    return frame.groupby(date_col)[score_col].rank(pct=True)


def cohort_returns(
    frame: pd.DataFrame,
    score_col: str,
    return_col: str,
    k: int = 10,
    cost: float = 0.00378,
    min_names: int = MIN_NAMES_PER_DATE,
    weight_col: str | None = None,
) -> pd.DataFrame:
    """Per-date economics of a top-K cohort held for the label horizon.

    Gross excess = mean forward return of the top-K names minus the
    equal-weight universe; net excess subtracts one round trip of cost per
    cohort (a cohort is fully turned over at the end of its holding period).
    With ``weight_col`` the cohort mean is weight-proportional (e.g. inverse
    volatility) instead of equal-weight.
    """
    work = _clean(frame, score_col, return_col, extra_cols=(weight_col,) if weight_col else ())
    if weight_col is not None:
        work = work.dropna(subset=[weight_col])
    rows = []
    for date, group in work.groupby("timestamp", sort=True):
        if len(group) < max(min_names, k):
            continue
        ranked = group.sort_values(score_col)
        top = ranked.iloc[-k:]
        if weight_col is not None:
            weights = 1.0 / top[weight_col].clip(lower=1e-6)
            top_mean = float((top[return_col] * weights).sum() / weights.sum())
        else:
            top_mean = float(top[return_col].mean())
        universe = float(ranked[return_col].mean())
        rows.append(
            {
                "timestamp": date,
                "top_mean": top_mean,
                "universe_mean": universe,
                "gross_excess": top_mean - universe,
                "net_excess": top_mean - universe - cost,
            }
        )
    return pd.DataFrame(rows)


def summarize(
    ic: pd.Series, spreads: pd.DataFrame, overlap_stride: int = 5
) -> dict:
    """Aggregate IC/spread evidence with an overlap-robust subsample check."""
    nan = float("nan")
    ic_mean, ic_t = mean_t(ic)
    ic_sub_mean, ic_sub_t = mean_t(non_overlapping(ic, overlap_stride))
    if spreads.empty:
        ls_mean = ls_t = ex_mean = ex_t = ex_sub_t = nan
    else:
        ls_mean, ls_t = mean_t(spreads["long_short"])
        ex_mean, ex_t = mean_t(spreads["top_excess"])
        _, ex_sub_t = mean_t(non_overlapping(spreads["top_excess"], overlap_stride))
    return {
        "n_dates": int(len(ic)),
        "ic_mean": round(ic_mean, 5),
        "ic_t": round(ic_t, 3),
        "ic_mean_nonoverlap": round(ic_sub_mean, 5),
        "ic_t_nonoverlap": round(ic_sub_t, 3),
        "long_short_mean": round(ls_mean, 6),
        "long_short_t": round(ls_t, 3),
        "top_excess_mean": round(ex_mean, 6),
        "top_excess_t": round(ex_t, 3),
        "top_excess_t_nonoverlap": round(ex_sub_t, 3),
        "n_dates_nonoverlap": int(len(non_overlapping(ic, overlap_stride))),
    }
