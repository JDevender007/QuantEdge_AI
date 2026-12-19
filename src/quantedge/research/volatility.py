"""Volatility forecasting primitives (Cycle 27 Phase 2).

Causal targets and forecasts in VARIANCE units:
- realized_variance(returns, h): forward sum of squared returns (target only -
  never a feature).
- hist_variance / ewma_variance: rolling baselines.
- garch_variance_path: one-step variance recursion for GARCH/GJR/EGARCH with
  FIXED parameters, applied causally; h-step variance = sum of h steps.
- qlike: the standard variance-forecast loss.
- conformal_quantile: split-conformal residual quantile for interval coverage.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SQRT_2_OVER_PI = float(np.sqrt(2.0 / np.pi))


def realized_variance(returns: pd.Series, horizon: int = 5) -> pd.Series:
    """Forward sum of squared returns over the NEXT `horizon` sessions."""
    r2 = returns.astype(float) ** 2
    return r2[::-1].rolling(horizon, min_periods=horizon).sum()[::-1].shift(-1)


def realized_downside_variance(returns: pd.Series, horizon: int = 5) -> pd.Series:
    """Forward sum of squared NEGATIVE returns over the next `horizon` sessions."""
    r2 = returns.astype(float).clip(upper=0.0) ** 2
    return r2[::-1].rolling(horizon, min_periods=horizon).sum()[::-1].shift(-1)


def hist_variance(returns: pd.Series, window: int = 20, horizon: int = 5) -> pd.Series:
    """Rolling variance (data <= t) scaled to the horizon."""
    var = returns.astype(float).rolling(window, min_periods=max(5, window // 2)).var()
    return var * horizon


def ewma_variance(
    returns: pd.Series, lam: float = 0.94, horizon: int = 5
) -> pd.Series:
    """RiskMetrics EWMA one-step variance (data <= t) scaled to the horizon."""
    var = returns.astype(float).ewm(alpha=1.0 - lam, adjust=False).var()
    return var * horizon


def garch_variance_path(
    returns: np.ndarray,
    params: dict,
    kind: str = "garch",
    start_index: int = 0,
    horizon: int = 5,
) -> np.ndarray:
    """Causal h-step variance forecast from FIXED parameters.

    At each t the recursion is first updated with the return observed at t
    (so the forecast uses information through t's close), then the h-step
    expected variance path is summed. Rows before `start_index` only warm the
    recursion up and are NaN.
    """
    r = np.asarray(returns, dtype=float)
    omega = float(params["omega"])
    alpha = float(params["alpha[1]"])
    beta = float(params["beta[1]"])
    gamma = float(params.get("gamma[1]", 0.0))
    warm = r[: max(start_index, 2)]
    warm = warm[np.isfinite(warm)]
    sigma2 = max(float(np.var(warm)) if len(warm) > 1 else 1e-4, 1e-12)
    log_sigma2 = float(np.log(sigma2))
    path = np.full(len(r), np.nan)
    for t in range(len(r)):
        rt = r[t]
        if np.isfinite(rt):
            if kind == "egarch":
                z = rt / np.sqrt(max(float(np.exp(log_sigma2)), 1e-18))
                log_sigma2 = (
                    omega
                    + alpha * (abs(z) - SQRT_2_OVER_PI)
                    + gamma * z
                    + beta * log_sigma2
                )
            else:
                shock = alpha * rt * rt
                if kind == "gjr" and rt < 0:
                    shock += gamma * rt * rt
                sigma2 = max(omega + shock + beta * sigma2, 1e-12)
        if t >= start_index:
            if kind == "egarch":
                path[t] = _sum_egarch_steps(log_sigma2, omega, beta, horizon)
            else:
                path[t] = _sum_garch_steps(
                    sigma2, omega, alpha, beta, gamma, kind, horizon
                )
    return path


def _sum_garch_steps(
    sigma2: float, omega: float, alpha: float, beta: float, gamma: float, kind: str,
    horizon: int,
) -> float:
    total = 0.0
    current = sigma2
    persistence = alpha + 0.5 * (gamma if kind == "gjr" else 0.0) + beta
    for _ in range(horizon):
        total += current
        current = omega + persistence * current
    return total


def _sum_egarch_steps(
    log_sigma2: float, omega: float, beta: float, horizon: int
) -> float:
    total = 0.0
    current = log_sigma2
    for _ in range(horizon):
        total += float(np.exp(current))
        current = omega + beta * current  # E[|z|] terms cancel on the expected path
    return total


def qlike(actual: np.ndarray, forecast: np.ndarray) -> float:
    """Mean QLIKE loss for variance forecasts (positive values only)."""
    a = np.asarray(actual, dtype=float)
    f = np.asarray(forecast, dtype=float)
    mask = np.isfinite(a) & np.isfinite(f) & (f > 0)
    if mask.sum() == 0:
        return float("nan")
    a, f = a[mask], f[mask]
    a = np.clip(a, 1e-12, None)
    return float(np.mean(np.log(f) + a / f))


def conformal_quantile(residuals: np.ndarray, alpha: float = 0.1) -> float:
    """(1-alpha) empirical quantile of |residuals| for split conformal."""
    values = np.abs(np.asarray(residuals, dtype=float))
    values = values[np.isfinite(values)]
    if len(values) == 0:
        return float("nan")
    n = len(values)
    rank = int(np.ceil((n + 1) * (1 - alpha)))
    return float(np.sort(values)[min(rank, n) - 1])
