"""Portfolio risk metrics and stress primitives (Cycle 27 Phase 3).

Pure, descriptive functions only - none of this changes the existing risk
engine or trading behavior:
- historical / parametric VaR and CVaR (expected shortfall),
- tail metrics of a return series,
- volatility-target exposure with a one-way cost on exposure changes,
- equicorrelation stress (correlation spike upper bound),
- consecutive-loss limit arithmetic against the configured risk limits,
- gap-crash impact on a book's gross exposure.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew


def var_cvar(returns, alpha: float = 0.95) -> dict:
    """Historical VaR and CVaR (expected shortfall) at `alpha`.

    Reported as POSITIVE loss magnitudes (fraction of capital).
    """
    values = np.asarray(returns, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 5:
        return {"var": float("nan"), "cvar": float("nan"), "n": int(len(values))}
    tail_cut = np.quantile(values, 1.0 - alpha)
    tail = values[values <= tail_cut]
    return {
        "var": float(max(0.0, -tail_cut)),
        "cvar": float(max(0.0, -tail.mean())),
        "n": int(len(values)),
    }


def parametric_var_cvar(returns, alpha: float = 0.95) -> dict:
    """Normal-approximation VaR/CVaR for comparison with the historical ones."""
    values = np.asarray(returns, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 5 or values.std() == 0:
        return {"var": float("nan"), "cvar": float("nan")}
    mu, sigma = float(values.mean()), float(values.std(ddof=1))
    z = norm.ppf(alpha)
    return {
        "var": float(max(0.0, -(mu - z * sigma))),
        "cvar": float(max(0.0, -(mu - sigma * norm.pdf(z) / (1 - alpha)))),
    }


def tail_metrics(returns) -> dict:
    """Descriptive tail/profile metrics of a periodic return series."""
    values = np.asarray(returns, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 5:
        return {}
    curve = np.cumprod(1.0 + values)
    peak = np.maximum.accumulate(curve)
    h95 = var_cvar(values, 0.95)
    h99 = var_cvar(values, 0.99)
    p95 = parametric_var_cvar(values, 0.95)
    return {
        "n": int(len(values)),
        "mean": round(float(values.mean()), 6),
        "vol_annualized": round(float(values.std(ddof=1) * np.sqrt(12)), 4),
        "worst_period": round(float(values.min()), 4),
        "skew": round(float(skew(values)), 3),
        "excess_kurtosis": round(float(kurtosis(values)), 3),
        "var95": round(h95["var"], 4),
        "cvar95": round(h95["cvar"], 4),
        "var99": round(h99["var"], 4),
        "cvar99": round(h99["cvar"], 4),
        "parametric_var95": round(p95["var"], 4),
        "parametric_cvar95": round(p95["cvar"], 4),
        "max_drawdown": round(float(((curve - peak) / peak).min()), 4),
    }


def vol_target_returns(
    returns: pd.Series,
    target_annual: float,
    window: int = 12,
    cap: float = 1.0,
    one_way_cost: float = 0.00189,
    periods_per_year: int = 12,
) -> pd.DataFrame:
    """Scale exposure to a volatility target, paying cost on |exposure change|.

    Exposure at t uses only returns strictly BEFORE t (shifted trailing vol),
    so the series is causal.
    """
    rets = pd.Series(returns, dtype=float).dropna()
    realized = rets.rolling(window, min_periods=max(3, window // 2)).std() * np.sqrt(
        periods_per_year
    )
    exposure = (target_annual / realized).clip(upper=cap).shift(1)
    exposure = exposure.fillna(0.0)
    turnover = exposure.diff().abs().fillna(exposure.abs())
    net = exposure * rets - turnover * one_way_cost
    return pd.DataFrame({"exposure": exposure, "net": net, "raw": rets})


def equicorrelation_stress(returns: pd.DataFrame, weights) -> dict:
    """Portfolio vol with the empirical correlations vs equicorrelation 1.

    With all correlations equal to one the portfolio volatility is the
    weighted average of individual volatilities - the worst case.
    """
    frame = returns.dropna(how="any")
    if len(frame) < 20:
        return {}
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    cov = frame.cov().to_numpy()
    normal = float(np.sqrt(w @ cov @ w))
    perfect = float(w @ np.sqrt(np.diag(cov)))
    return {
        "portfolio_vol_normal": round(normal, 6),
        "portfolio_vol_corr_one": round(perfect, 6),
        "ratio": round(perfect / normal, 3) if normal > 0 else None,
        "mean_pairwise_corr": round(
            float(
                (cov[np.triu_indices_from(cov, 1)]
                 / np.outer(np.sqrt(np.diag(cov)), np.sqrt(np.diag(cov)))[
                     np.triu_indices_from(cov, 1)
                 ]).mean()
            ),
            3,
        ),
    }


def consecutive_loss_limits(
    equity: float,
    risk_per_trade: float,
    max_risk_per_trade: float,
    max_daily_loss: float,
    max_weekly_loss: float,
    max_drawdown: float,
) -> dict:
    """How many max-risk losses trip each configured limit (counts, not opinions)."""
    typical = equity * risk_per_trade
    worst = equity * max_risk_per_trade

    def count(limit_amount: float, per_loss: float) -> int:
        return int(np.ceil(limit_amount / per_loss)) if per_loss > 0 else 0

    return {
        "typical_loss_inr": round(typical, 2),
        "worst_loss_inr": round(worst, 2),
        "daily_limit_inr": round(equity * max_daily_loss, 2),
        "weekly_limit_inr": round(equity * max_weekly_loss, 2),
        "drawdown_limit_inr": round(equity * max_drawdown, 2),
        "losses_to_daily_typical": count(equity * max_daily_loss, typical),
        "losses_to_daily_worst": count(equity * max_daily_loss, worst),
        "losses_to_weekly_worst": count(equity * max_weekly_loss, worst),
        "losses_to_drawdown_worst": count(equity * max_drawdown, worst),
    }


def gap_stress(
    gross_exposure: float, shocks: tuple[float, ...] = (-0.05, -0.10, -0.20, -0.30)
) -> dict:
    """Equity impact of a single-day gap at the current gross exposure."""
    return {
        f"gap_{int(abs(s) * 100)}pct": {
            "equity_impact_pct": round(gross_exposure * s * 100, 3),
            "equity_impact_inr_20k": round(gross_exposure * s * 20_000, 2),
        }
        for s in shocks
    }
