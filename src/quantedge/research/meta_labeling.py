"""Meta-labeling utilities (Cycle 26 / P5).

Meta-labeling (Lopez de Prado): a primary model decides the SIDE of a trade;
a secondary model predicts whether that trade will be profitable after costs,
and a calibrated probability threshold decides whether to take (and size) it.

All helpers are pure and causal:
- cross-fitted primary outputs are produced with PURGED chronological folds
  (an embargo larger than the label horizon), never with in-sample scores;
- meta-labels use the realized forward return of the primary's side net of a
  round-trip cost;
- threshold selection scans a fixed grid on validation data only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.research.validation_stats import profit_factor


def purged_date_folds(
    timestamps, n_splits: int = 4, embargo_days: int = 35
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding chronological folds over unique dates with an embargo.

    Fold k tests on the k-th date slice; its train set is every row strictly
    before the first test date minus ``embargo_days`` (> label horizon).
    """
    ts = pd.to_datetime(pd.Series(timestamps), utc=True).reset_index(drop=True)
    dates = np.sort(ts.unique())
    codes = np.searchsorted(dates, ts.to_numpy())
    edges = np.linspace(0, len(dates), n_splits + 1).astype(int)
    folds = []
    for k in range(n_splits):
        if edges[k + 1] <= edges[k]:
            continue
        cutoff = pd.Timestamp(dates[edges[k]]) - pd.Timedelta(days=embargo_days)
        train_mask = (ts < cutoff).to_numpy()
        test_mask = (codes >= edges[k]) & (codes < edges[k + 1])
        if train_mask.sum() == 0 or test_mask.sum() == 0:
            continue
        folds.append((np.where(train_mask)[0], np.where(test_mask)[0]))
    return folds


def meta_labels(
    side: pd.Series, forward_return: pd.Series, cost: float
) -> pd.Series:
    """1 if the primary side's realized return beats the round-trip cost."""
    net = side.astype(float) * forward_return.astype(float) - float(cost)
    return (net > 0).astype(int).rename("meta_label")


def net_returns(side: pd.Series, forward_return: pd.Series, cost: float) -> pd.Series:
    return (side.astype(float) * forward_return.astype(float) - float(cost)).rename(
        "net_return"
    )


def threshold_scan(
    meta_proba, net: pd.Series, thresholds, min_trades: int = 100
) -> pd.DataFrame:
    """Retained/rejected trade statistics for every threshold (no selection)."""
    proba = pd.Series(meta_proba, index=net.index)
    rows = []
    for threshold in thresholds:
        keep = proba >= float(threshold)
        kept, rejected = net[keep], net[~keep]
        rows.append(
            {
                "threshold": float(threshold),
                "retained": int(keep.sum()),
                "rejected": int((~keep).sum()),
                "mean_net_bps_retained": (
                    float(kept.mean()) * 1e4 if len(kept) else float("nan")
                ),
                "pf_retained": profit_factor(kept),
                "mean_net_bps_rejected": (
                    float(rejected.mean()) * 1e4 if len(rejected) else float("nan")
                ),
                "total_net_pct": float(kept.sum()) * 100.0,
                "eligible": bool(keep.sum() >= min_trades),
            }
        )
    return pd.DataFrame(rows)


def select_threshold(scan: pd.DataFrame) -> float | None:
    """Highest mean net per trade among eligible thresholds; ties -> higher."""
    eligible = scan[scan["eligible"]].dropna(subset=["mean_net_bps_retained"])
    if eligible.empty:
        return None
    ranked = eligible.sort_values(
        ["mean_net_bps_retained", "threshold"], ascending=[False, False]
    )
    return float(ranked.iloc[0]["threshold"])


def max_drawdown_pct(net: pd.Series) -> float:
    """Max drawdown of the cumulative simple PnL (in % of starting capital 1)."""
    if net.empty:
        return 0.0
    curve = 1.0 + net.cumsum()
    peak = curve.cummax()
    return float(((curve - peak) / peak).min() * 100.0)


def per_date_sharpe(net: pd.Series, dates: pd.Series) -> float:
    """Annualized Sharpe of the daily-aggregated net PnL."""
    grouped = net.groupby(pd.to_datetime(dates, utc=True).dt.date).sum()
    if len(grouped) < 2 or grouped.std() == 0:
        return float("nan")
    return float(grouped.mean() / grouped.std() * np.sqrt(252))


def cluster_bootstrap_ci(
    values,
    clusters,
    statistic=np.mean,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict:
    """Bootstrap CI resampling whole clusters (e.g. dates), not single trades."""
    frame = pd.DataFrame({"value": np.asarray(values, float), "cluster": np.asarray(clusters)})
    groups = [g["value"].to_numpy() for _, g in frame.groupby("cluster", sort=False)]
    rng = np.random.default_rng(seed)
    stats = np.empty(n_boot)
    for b in range(n_boot):
        picks = rng.integers(0, len(groups), len(groups))
        sample = np.concatenate([groups[i] for i in picks])
        stats[b] = statistic(sample)
    finite = stats[np.isfinite(stats)]
    lo, hi = np.percentile(finite, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {
        "point": float(statistic(frame["value"].to_numpy())),
        "lo": float(lo),
        "hi": float(hi),
        "n_clusters": int(len(groups)),
        "n_values": int(len(frame)),
    }
