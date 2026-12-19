"""Portfolio allocation methods (Cycle 27 Phase 1).

Covariance-based weighting (inverse volatility, risk parity, minimum
variance with an optional Ledoit-Wolf shrinkage estimate, hierarchical risk
parity) plus a delta-rebalanced portfolio simulator that pays the verified
Indian delivery costs per trade.

All functions are pure and deterministic; nothing here is target-informed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform
from sklearn.covariance import LedoitWolf


def shrink_cov(returns: pd.DataFrame) -> pd.DataFrame:
    """Ledoit-Wolf shrinkage covariance of the given return columns."""
    values = returns.dropna(how="any").to_numpy(dtype=float)
    if values.shape[0] < 5 or values.shape[1] == 0:
        raise ValueError("not enough observations for a shrinkage estimate")
    cov = LedoitWolf().fit(values).covariance_
    return pd.DataFrame(cov, index=returns.columns, columns=returns.columns)


def inverse_vol_weights(cov: pd.DataFrame) -> pd.Series:
    vol = np.sqrt(np.diag(cov.to_numpy()))
    inv = 1.0 / np.clip(vol, 1e-12, None)
    w = inv / inv.sum()
    return pd.Series(w, index=cov.index)


def risk_parity_weights(cov: pd.DataFrame, iters: int = 1000) -> pd.Series:
    """Equal-risk-contribution weights (convex log-barrier formulation)."""
    c = cov.to_numpy()
    n = len(c)
    if n == 1:
        return pd.Series([1.0], index=cov.index)
    del iters  # kept for API stability; the solver decides convergence

    def objective(w: np.ndarray) -> float:
        return float(0.5 * w @ c @ w - np.mean(np.log(np.clip(w, 1e-12, None))))

    res = minimize(
        objective,
        np.full(n, 1.0 / n),
        method="L-BFGS-B",
        bounds=[(1e-9, None)] * n,
        options={"maxiter": 2000},
    )
    w = np.clip(res.x, 0, None)
    w = w / w.sum()
    return pd.Series(w, index=cov.index)


def min_variance_weights(cov: pd.DataFrame, max_weight: float = 0.25) -> pd.Series:
    """Long-only minimum variance with a per-name cap (SLSQP)."""
    c = cov.to_numpy()
    n = len(c)
    if n == 1:
        return pd.Series([1.0], index=cov.index)
    upper = max(max_weight, 1.0 / n)
    x0 = np.full(n, 1.0 / n)
    cons = ({"type": "eq", "fun": lambda w: w.sum() - 1.0},)
    bounds = [(0.0, upper)] * n
    res = minimize(
        lambda w: float(w @ c @ w),
        x0,
        method="SLSQP",
        bounds=bounds,
        constraints=cons,
        options={"maxiter": 500, "ftol": 1e-12},
    )
    w = np.clip(res.x, 0, None)
    w = w / w.sum()
    return pd.Series(w, index=cov.index)


def hrp_weights(cov: pd.DataFrame) -> pd.Series:
    """Hierarchical Risk Parity (Lopez de Prado): single linkage + bisection."""
    c = cov.to_numpy()
    std = np.sqrt(np.diag(c))
    corr = c / np.outer(std, std)
    corr = np.nan_to_num(corr, nan=0.0)
    np.fill_diagonal(corr, 1.0)
    corr = np.clip(corr, -1.0, 1.0)
    dist = np.sqrt(0.5 * (1.0 - corr))
    order = leaves_list(linkage(squareform(dist, checks=False), method="single"))
    weights = _hrp_bisection(c, list(order))
    return pd.Series(weights, index=cov.index[order]).reindex(cov.index)


def _cluster_var(c: np.ndarray, indices: list[int]) -> float:
    sub = c[np.ix_(indices, indices)]
    inv_diag = 1.0 / np.clip(np.diag(sub), 1e-18, None)
    w = inv_diag / inv_diag.sum()
    return float(w @ sub @ w)


def _hrp_bisection(c: np.ndarray, ordered: list[int]) -> np.ndarray:
    weights = np.ones(len(c))

    def _recurse(items: list[int]) -> None:
        if len(items) <= 1:
            return
        half = len(items) // 2
        left, right = items[:half], items[half:]
        var_left = _cluster_var(c, left)
        var_right = _cluster_var(c, right)
        alpha = 1.0 - var_left / (var_left + var_right)
        for i in left:
            weights[i] *= alpha
        for i in right:
            weights[i] *= 1.0 - alpha
        _recurse(left)
        _recurse(right)

    _recurse(ordered)
    total = weights.sum()
    return weights / total if total > 0 else np.full(len(c), 1.0 / len(c))


def weights_from_cov(cov: pd.DataFrame, method: str) -> pd.Series:
    if method == "invvol":
        return inverse_vol_weights(cov)
    if method == "risk_parity":
        return risk_parity_weights(cov)
    if method in ("min_variance", "min_variance_shrunk"):
        return min_variance_weights(cov)
    if method == "hrp":
        return hrp_weights(cov)
    raise ValueError(f"unknown weighting method {method!r}")


def simulate_rebalanced_portfolio(
    dates: list[pd.Timestamp],
    prices: pd.DataFrame,
    weight_fn,
    capital: float = 1_000_000.0,
    cost_fn=None,
) -> pd.DataFrame:
    """Delta-rebalanced portfolio: weights from weight_fn(date, value).

    Only the CHANGE in target shares is traded, so frequent rebalancing pays
    only for the delta (plus the per-scrip DP charge on any sell).
    """
    cash = float(capital)
    holdings: dict[str, float] = {}
    rows = []
    for date in dates:
        if date not in prices.index:
            continue
        px = prices.loc[date]
        value = cash + sum(
            shares * float(px.get(symbol, np.nan))
            for symbol, shares in holdings.items()
            if np.isfinite(float(px.get(symbol, np.nan)))
        )
        weights = weight_fn(date, value) or {}
        traded = 0.0
        costs = 0.0
        for symbol, weight in weights.items():
            price = float(px.get(symbol, np.nan))
            if (
                not np.isfinite(price)
                or price <= 0
                or not np.isfinite(float(weight))
                or float(weight) <= 0
            ):
                continue
            target_shares = value * float(weight) / price
            delta = target_shares - holdings.get(symbol, 0.0)
            if abs(delta) < 1e-12:
                continue
            notional = abs(delta) * price
            side = "buy" if delta > 0 else "sell"
            cost = cost_fn(notional, side, price) if cost_fn else 0.0
            if side == "buy":
                if cash < notional + cost:
                    notional = max(0.0, cash - cost)
                    delta = notional / price
                if notional <= 0:
                    continue
                cash -= notional + cost
                holdings[symbol] = holdings.get(symbol, 0.0) + delta
            else:
                cash += notional - cost
                holdings[symbol] = holdings.get(symbol, 0.0) + delta
            traded += notional
            costs += cost
        # drop dust
        holdings = {s: q for s, q in holdings.items() if abs(q * float(px.get(s, 0.0))) > 1.0}
        equity = cash + sum(
            shares * float(px.get(symbol, 0.0)) for symbol, shares in holdings.items()
        )
        invested = sum(
            shares * float(px.get(symbol, 0.0)) for symbol, shares in holdings.items()
        )
        rows.append(
            {"timestamp": date, "equity": equity, "traded": traded, "costs": costs,
             "n_positions": len(holdings),
             "gross_exposure": invested / equity if equity > 0 else 0.0}
        )
    return pd.DataFrame(rows)
