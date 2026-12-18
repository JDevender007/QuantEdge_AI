"""Statistical validation tools (2.0 Phase 9).

Implements the missing rigor before any promotion attempt:

- moving-block bootstrap confidence intervals (respects serial dependence
  from overlapping forward labels / autocorrelated returns),
- the Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014): probability the
  observed Sharpe is real after accounting for N trials and non-normality,
- the Probability of Backtest Overfitting via CSCV (Bailey et al. 2017):
  how often the in-sample winner lands below the median out of sample.

All functions are pure and seeded; nothing here is target-informed.
"""

from __future__ import annotations

import itertools
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

EULER_GAMMA = 0.5772156649015329


def _values(series) -> np.ndarray:
    values = np.asarray(pd.Series(series).dropna(), dtype=float)
    return values[np.isfinite(values)]


def sharpe_ratio(values, periods_per_year: int = 252) -> float:
    """Annualized mean/std Sharpe (per-period returns, zero risk-free)."""
    v = _values(values)
    if len(v) < 2:
        return float("nan")
    std = float(v.std(ddof=1))
    if std == 0:
        return float("nan")
    return float(v.mean()) / std * math.sqrt(periods_per_year)


def profit_factor(values) -> float:
    v = _values(values)
    gains = float(v[v > 0].sum())
    losses = float(v[v < 0].sum())
    if losses == 0:
        return float("inf") if gains > 0 else float("nan")
    return gains / abs(losses)


def block_bootstrap_ci(
    series,
    statistic=np.mean,
    n_boot: int = 2000,
    block: int = 10,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict:
    """Circular moving-block bootstrap CI for a statistic of a 1-d series.

    Blocks preserve local dependence (overlapping labels, autocorrelation);
    block=1 degenerates to the i.i.d. bootstrap.
    """
    v = _values(series)
    n = len(v)
    if n < 2 or block < 1:
        return {"point": float("nan"), "lo": float("nan"), "hi": float("nan"), "n": n}
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    stats = np.empty(n_boot)
    for b in range(n_boot):
        starts = rng.integers(0, n, n_blocks)
        sample = np.concatenate(
            [v[np.arange(s, s + block) % n] for s in starts]
        )[:n]
        stats[b] = statistic(sample)
    finite = stats[np.isfinite(stats)]
    lo, hi = np.percentile(finite, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {
        "point": float(statistic(v)),
        "lo": float(lo),
        "hi": float(hi),
        "n": n,
        "n_boot": int(len(finite)),
        "block": block,
    }


def _moments(values: np.ndarray) -> tuple[float, float]:
    """(skewness, Pearson kurtosis) with the population central moments."""
    centered = values - values.mean()
    m2 = float(np.mean(centered**2))
    if m2 == 0:
        return 0.0, 3.0
    skew = float(np.mean(centered**3)) / m2**1.5
    kurt = float(np.mean(centered**4)) / m2**2
    return skew, kurt


def deflated_sharpe_ratio(
    returns, n_trials: int, periods_per_year: int = 252
) -> dict:
    """Probability the observed Sharpe beats the best of N trials by luck.

    SR is per-period in the formula; the reported sharpe_annual is for humans.
    n_trials is the multiple-testing ledger count (see
    experiments/2.0_phase1/configs/p9_statistical_validation.yaml).
    """
    v = _values(returns)
    t_obs = len(v)
    if t_obs < 3 or n_trials < 1:
        return {"dsr": float("nan"), "sr": float("nan"), "expected_max_sr": float("nan")}
    std = float(v.std(ddof=1))
    if std == 0:
        return {"dsr": float("nan"), "sr": float("nan"), "expected_max_sr": float("nan")}
    sr = float(v.mean()) / std
    skew, kurt = _moments(v)
    var_sr = (1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr**2) / (t_obs - 1)
    if n_trials == 1:
        expected_max = 0.0
    else:
        z1 = NormalDist().inv_cdf(1.0 - 1.0 / n_trials)
        z2 = NormalDist().inv_cdf(1.0 - 1.0 / (n_trials * math.e))
        expected_max = math.sqrt(max(var_sr, 0.0)) * (
            (1.0 - EULER_GAMMA) * z1 + EULER_GAMMA * z2
        )
    denom = math.sqrt(max(1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr**2, 1e-12))
    dsr = NormalDist().cdf((sr - expected_max) * math.sqrt(t_obs - 1) / denom)
    return {
        "dsr": float(dsr),
        "sr_per_period": sr,
        "sharpe_annual": sr * math.sqrt(periods_per_year),
        "expected_max_sr": float(expected_max),
        "skew": skew,
        "kurtosis": kurt,
        "t_obs": t_obs,
        "n_trials": n_trials,
    }


def probability_of_backtest_overfitting(
    returns: pd.DataFrame, n_blocks: int = 10, seed: int = 0
) -> dict:
    """CSCV PBO for a T x N matrix of per-period returns (columns = configs).

    Requires at least 4 periods per block and 2 columns. Returns the PBO and
    the OOS rank logit distribution summary.
    """
    matrix = returns.dropna(how="any").to_numpy(dtype=float)
    t_obs, n_configs = matrix.shape
    block_size = t_obs // n_blocks
    if n_configs < 2 or block_size < 4:
        raise ValueError(
            f"need >=2 configs and >=4 periods per block, got {n_configs} x {t_obs}"
        )
    del seed  # enumeration is deterministic
    blocks = np.array_split(matrix[: n_blocks * block_size], n_blocks)
    logits = []
    for combo in itertools.combinations(range(n_blocks), n_blocks // 2):
        is_ret = np.vstack([blocks[i] for i in combo])
        oos_ret = np.vstack([blocks[i] for i in range(n_blocks) if i not in combo])
        is_sr = _column_sharpe(is_ret)
        oos_sr = _column_sharpe(oos_ret)
        best = int(np.argmax(is_sr))
        rank = (int(np.argsort(np.argsort(oos_sr))[best]) + 0.5) / n_configs
        logits.append(math.log(rank / (1.0 - rank)))
    logits_arr = np.asarray(logits)
    return {
        "pbo": float(np.mean(logits_arr <= 0)),
        "n_combinations": int(len(logits_arr)),
        "median_logit": float(np.median(logits_arr)),
        "n_configs": n_configs,
        "t_obs": t_obs,
        "n_blocks": n_blocks,
    }


def _column_sharpe(frame: np.ndarray) -> np.ndarray:
    mean = frame.mean(axis=0)
    std = frame.std(axis=0, ddof=1)
    std[std == 0] = np.nan
    return mean / std
