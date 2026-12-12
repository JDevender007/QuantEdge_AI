"""Performance metrics for event-driven backtests (Phase 10)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _safe_div(a, b):
    return (
        float(a / b)
        if b not in (0, 0.0, None) and not (isinstance(b, float) and np.isnan(b))
        else None
    )


def compute_metrics(
    equity_curve: pd.DataFrame,
    trades: list[dict],
    initial_equity_inr: float,
    benchmark_curve: pd.DataFrame | None = None,
    periods_per_year: int = 252,
) -> dict:
    eq = (
        equity_curve.sort_values("timestamp").reset_index(drop=True)
        if not equity_curve.empty
        else equity_curve
    )
    out: dict = {"trades": int(len(trades))}
    if eq.empty or "equity_inr" not in eq.columns:
        out.update({"total_return_pct": 0.0, "status": "no_equity_curve"})
        return out
    equity = eq["equity_inr"].astype(float)
    rets = equity.pct_change().dropna()
    total_return = float(equity.iloc[-1] / initial_equity_inr - 1.0) if initial_equity_inr else 0.0
    span_days = (
        max((eq["timestamp"].iloc[-1] - eq["timestamp"].iloc[0]).days, 1) if len(eq) > 1 else 1
    )
    years = span_days / 365.25
    cagr = (
        float((1.0 + total_return) ** (1.0 / years) - 1.0)
        if years > 0 and total_return > -1
        else None
    )
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    max_dd = float(drawdown.min()) if len(equity) else 0.0
    daily_mean = float(rets.mean()) if len(rets) else 0.0
    daily_std = float(rets.std(ddof=1)) if len(rets) > 1 else 0.0
    sharpe = (
        _safe_div(daily_mean * periods_per_year, daily_std * np.sqrt(periods_per_year))
        if daily_std > 0
        else None
    )
    downside = rets[rets < 0]
    downside_std = float(downside.std(ddof=1)) if len(downside) > 1 else 0.0
    sortino = (
        _safe_div(daily_mean * periods_per_year, downside_std * np.sqrt(periods_per_year))
        if downside_std > 0
        else None
    )
    calmar = _safe_div(cagr, abs(max_dd)) if max_dd < 0 and cagr is not None else None

    pnls = (
        np.array([t.get("pnl_inr", 0.0) for t in trades], dtype=float) if trades else np.array([])
    )
    wins = pnls[pnls > 0] if len(pnls) else pnls
    losses = pnls[pnls < 0] if len(pnls) else pnls
    pf = _safe_div(wins.sum(), abs(losses.sum())) if len(losses) and losses.sum() < 0 else None

    out.update(
        {
            "status": "ok",
            "total_return_pct": total_return,
            "cagr": cagr,
            "sharpe": sharpe,
            "sortino": sortino,
            "max_drawdown_pct": max_dd,
            "calmar": calmar,
            "win_rate": float((pnls > 0).mean()) if len(pnls) else None,
            "profit_factor": pf,
            "avg_win_inr": float(wins.mean()) if len(wins) else None,
            "avg_loss_inr": float(losses.mean()) if len(losses) else None,
            "expectancy_inr": float(pnls.mean()) if len(pnls) else None,
            "avg_holding_bars": float(np.mean([t.get("holding_bars", 0) for t in trades]))
            if trades
            else None,
            "total_costs_inr": float(
                sum(t.get("entry_costs_inr", 0.0) + t.get("exit_costs_inr", 0.0) for t in trades)
            ),
            "total_pnl_inr": float(pnls.sum()) if len(pnls) else 0.0,
            "turnover_notional_ratio": float(
                sum(abs(t.get("quantity", 0)) * t.get("entry_price", 0.0) for t in trades)
                / initial_equity_inr
            )
            if initial_equity_inr
            else None,
            "avg_exposure_pct": float(eq["gross_exposure_pct"].mean())
            if "gross_exposure_pct" in eq.columns
            else None,
            "days": int(len(eq)),
            "start": str(eq["timestamp"].iloc[0]),
            "end": str(eq["timestamp"].iloc[-1]),
            "exit_reasons": pd.Series([t.get("exit_reason") for t in trades])
            .value_counts()
            .to_dict()
            if trades
            else {},
        }
    )

    # monthly / yearly (from equity curve period ends + strategy monthly)
    eq2 = eq.copy()
    eq2["date"] = (
        pd.to_datetime(eq2["timestamp"]).dt.tz_convert("UTC").dt.date
        if hasattr(pd.to_datetime(eq2["timestamp"]).dt, "tz_convert")
        else pd.to_datetime(eq2["timestamp"]).dt.date
    )
    eq2["month"] = pd.to_datetime(eq2["timestamp"]).dt.strftime("%Y-%m")
    eq2["year"] = pd.to_datetime(eq2["timestamp"]).dt.strftime("%Y")
    for key, col in (("monthly_return_pct", "month"), ("yearly_return_pct", "year")):
        groups = eq2.groupby(col)
        result = {}
        prev_end = initial_equity_inr
        for name, grp in groups:
            end_val = float(grp["equity_inr"].iloc[-1])
            result[str(name)] = float(end_val / prev_end - 1.0) if prev_end else None
            prev_end = end_val
        out[key] = result

    if benchmark_curve is not None and not benchmark_curve.empty:
        bench = benchmark_curve.rename(columns={"equity_inr": "bench_equity"})[
            ["timestamp", "bench_equity"]
        ]
        merged = eq.merge(bench, on="timestamp", how="inner")
        if len(merged) > 2:
            b_ret = merged["bench_equity"].pct_change().dropna()
            s_ret = merged["equity_inr"].astype(float).pct_change().dropna()
            excess = (
                (s_ret - b_ret.values[: len(s_ret)])
                if len(b_ret) == len(s_ret)
                else pd.Series(dtype=float)
            )
            bench_total = float(
                merged["bench_equity"].iloc[-1] / merged["bench_equity"].iloc[0] - 1.0
            )
            out["benchmark_total_return_pct"] = bench_total
            out["excess_return_pct"] = float(total_return - bench_total)
            out["information_ratio_approx"] = (
                float(
                    excess.mean()
                    * periods_per_year
                    / (excess.std(ddof=1) * np.sqrt(periods_per_year))
                )
                if len(excess) > 1 and excess.std(ddof=1) > 0
                else None
            )
    return out
