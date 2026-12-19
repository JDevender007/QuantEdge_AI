"""Long-horizon factor portfolio construction (Cycle 26 Phase 3).

Factors are computed causally from a PIT-filtered daily panel:
  momentum_12_1   adj_close[t-21] / adj_close[t-252] - 1  (skip-month)
  low_vol_252     -std(log_ret_1, 252)                     (higher = calmer)
  quality_margin  fund_op_margin_a (latest ANNOUNCED value at t)
  earnings_growth fund_eps_growth_yoy_q (latest ANNOUNCED value at t)

Value and sector-relative strength are NOT implemented: the project has no
PIT valuation data, no sector mapping, and no delisted-security history -
the report documents this instead of pretending.

Ranking is cross-sectional per date (percentile ranks), combined with equal
weights (never optimized on returns). Portfolio variants: equal weight and
inverse-volatility weight, both capped to the top-K names.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FACTORS = ["momentum_12_1", "low_vol_252", "quality_margin", "earnings_growth"]


def add_factor_columns(panel: pd.DataFrame) -> pd.DataFrame:
    """Causal factor columns per symbol (panel sorted by symbol, timestamp)."""
    out = panel.copy()
    grouped = out.groupby("symbol", sort=False)
    out["momentum_12_1"] = grouped["adj_close"].transform(
        lambda s: s.shift(21) / s.shift(252) - 1.0
    )
    out["low_vol_252"] = -grouped["log_ret_1"].transform(
        lambda s: s.rolling(252, min_periods=126).std()
    )
    out["quality_margin"] = out.get("fund_op_margin_a")
    out["earnings_growth"] = out.get("fund_eps_growth_yoy_q")
    return out


def cross_sectional_rank(frame: pd.DataFrame, factors: list[str]) -> pd.Series:
    """Mean percentile rank across the AVAILABLE factors (NaN if none)."""
    ranks = []
    for factor in factors:
        if factor in frame.columns:
            ranks.append(frame.groupby("timestamp")[factor].rank(pct=True))
    if not ranks:
        return pd.Series(np.nan, index=frame.index)
    stacked = pd.concat(ranks, axis=1)
    return stacked.mean(axis=1, skipna=True)


def month_end_dates(timestamps: pd.Series) -> list[pd.Timestamp]:
    """Last observed trading date of every month."""
    ts = pd.to_datetime(pd.Series(timestamps), utc=True)
    keys = ts.dt.to_period("M")
    return list(ts.groupby(keys).max().sort_index())


def select_members(
    cross_section: pd.DataFrame,
    score_col: str,
    k: int,
    min_score: float | None = None,
) -> pd.DataFrame:
    """Top-K names by score (descending), optionally requiring a minimum score."""
    eligible = cross_section.dropna(subset=[score_col])
    if min_score is not None:
        eligible = eligible[eligible[score_col] >= min_score]
    return eligible.sort_values(score_col, ascending=False).head(k)


def cohort_return(
    prices: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    names: list[str],
    weights: np.ndarray | None = None,
) -> float | None:
    """Holding-period return of a cohort between two dates (adjusted prices)."""
    if start not in prices.index or end not in prices.index:
        return None
    names = [n for n in names if n in prices.columns]
    if not names:
        return None
    p0 = prices.loc[start, names]
    p1 = prices.loc[end, names]
    valid = p0.notna() & p1.notna() & (p0 > 0)
    if not valid.any():
        return None
    rets = (p1[valid] / p0[valid] - 1.0).to_numpy()
    if weights is None:
        return float(rets.mean())
    w = weights[valid.to_numpy()]
    if w.sum() <= 0:
        return float(rets.mean())
    return float((rets * w).sum() / w.sum())


def summarize_cohorts(
    frame: pd.DataFrame, return_col: str, benchmark_col: str, periods: int = 3
) -> dict:
    """Mean excess vs benchmark with t-stats, overall and per independent period."""
    work = frame.dropna(subset=[return_col, benchmark_col]).copy()
    if work.empty:
        return {}
    work["excess"] = work[return_col] - work[benchmark_col]

    def _block(sub: pd.DataFrame) -> dict:
        excess = sub["excess"].to_numpy(dtype=float)
        n = len(excess)
        mean = float(excess.mean()) if n else float("nan")
        t = float(mean / (excess.std(ddof=1) / np.sqrt(n))) if n > 1 and excess.std() else None
        return {
            "n_cohorts": int(n),
            "mean_excess": round(mean, 5),
            "t": None if t is None else round(t, 3),
            "win_rate_vs_bench": round(float((excess > 0).mean()), 3) if n else None,
            "portfolio_mean": round(float(sub[return_col].mean()), 5) if n else None,
            "benchmark_mean": round(float(sub[benchmark_col].mean()), 5) if n else None,
        }

    out = {"overall": _block(work)}
    chunks = np.array_split(work, periods)
    out["periods"] = [_block(chunk) for chunk in chunks if len(chunk)]
    return out


def simulate_overlapping_tranches(
    dates: list[pd.Timestamp],
    prices: pd.DataFrame,
    selections: dict,
    holding: int,
    capital: float = 1_000_000.0,
    cost_fn=None,
) -> pd.DataFrame:
    """Monthly rebalance into ``holding`` overlapping EW tranches.

    Each rebalance opens one tranche = equity/holding in the selected names;
    the oldest tranche is sold when the book is full. ``cost_fn(notional,
    side, price)`` returns the cost in INR. Fractional shares (a study).
    """
    cash = float(capital)
    tranches: list[dict[str, float]] = []
    rows = []
    for date in dates:
        if date not in prices.index:
            continue
        px = prices.loc[date]
        value = _book_value(px, tranches) + cash
        traded = 0.0
        costs = 0.0
        if len(tranches) >= holding:
            old = tranches.pop(0)
            for symbol, shares in old.items():
                price = float(px.get(symbol, np.nan))
                if not np.isfinite(price):
                    continue
                notional = shares * price
                cost = cost_fn(notional, "sell", price) if cost_fn else 0.0
                cash += notional - cost
                costs += cost
                traded += notional
        names = [
            n for n in selections.get(date, []) if np.isfinite(float(px.get(n, np.nan)))
        ]
        if names and holding >= 1:
            budget = value / holding
            per_name = budget / len(names)
            tranche: dict[str, float] = {}
            for symbol in names:
                price = float(px[symbol])
                cost = cost_fn(per_name, "buy", price) if cost_fn else 0.0
                spend = min(per_name, max(0.0, cash - cost))
                if spend <= 0:
                    continue
                cash -= spend + cost
                costs += cost
                traded += spend
                tranche[symbol] = tranche.get(symbol, 0.0) + spend / price
            tranches.append(tranche)
        rows.append(
            {
                "timestamp": date,
                "equity": _book_value(px, tranches) + cash,
                "traded": traded,
                "costs": costs,
            }
        )
    return pd.DataFrame(rows)


def _book_value(px: pd.Series, tranches: list[dict[str, float]]) -> float:
    total = 0.0
    for tranche in tranches:
        for symbol, shares in tranche.items():
            price = float(px.get(symbol, np.nan))
            if np.isfinite(price):
                total += shares * price
    return total
