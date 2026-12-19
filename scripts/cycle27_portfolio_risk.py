"""Cycle 27 Phase 3 - portfolio risk intelligence (pre-registered).

Tail metrics of the Phase 1 equity curves, volatility targeting on the best
risk-weighted config, and bounded stress scenarios for the paper book against
the EXISTING risk limits (config/risk.yaml, unchanged).

Usage:  py -3.12 scripts/cycle27_portfolio_risk.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.core.config import load_settings  # noqa: E402
from quantedge.research.portfolio_risk import (  # noqa: E402
    consecutive_loss_limits,
    equicorrelation_stress,
    gap_stress,
    tail_metrics,
    vol_target_returns,
)
from quantedge.research.validation_stats import deflated_sharpe_ratio  # noqa: E402

RESULTS = ROOT / "experiments" / "cycle_27" / "results"
CONFIG = ROOT / "experiments" / "cycle_27" / "configs" / "p3_portfolio_risk.yaml"


def _sharpe(returns: pd.Series, periods: int = 12) -> float | None:
    values = returns.dropna()
    if len(values) < 3 or values.std() == 0:
        return None
    return float(values.mean() / values.std() * np.sqrt(periods))


def _max_dd(returns: pd.Series) -> float:
    curve = (1 + returns.fillna(0)).cumprod()
    peak = curve.cummax()
    return float(((curve - peak) / peak).min())


def main() -> int:
    yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    app = load_settings(ROOT / "config")
    limits = app.risk.risk
    out: dict = {}

    equity_path = RESULTS / "portfolio_allocation_equity.parquet"
    equity = pd.read_parquet(equity_path, engine="pyarrow")
    nifty = pd.read_parquet(
        ROOT / "data" / "processed" / "bars" / "IDX_NSEI_1d.parquet",
        columns=["timestamp", "adj_close"],
        engine="pyarrow",
    ).set_index("timestamp")["adj_close"].sort_index()
    nifty_monthly = nifty.resample("ME").last().pct_change().dropna()

    tails: dict = {}
    monthly: dict[str, pd.Series] = {}
    for config_name, group in equity.groupby("config"):
        series = group["equity"].sort_index()
        returns = series.resample("ME").last().pct_change().dropna()
        monthly[config_name] = returns
    for name in ("w_ew", "w_min_variance_shrunk"):
        if name in monthly:
            tails[name] = tail_metrics(monthly[name])
    tails["NIFTY"] = tail_metrics(nifty_monthly)
    out["tail_metrics_monthly"] = tails

    # A2 volatility targeting on the best risk-weighted config
    vt: dict = {}
    base = monthly.get("w_min_variance_shrunk")
    if base is not None:
        base_sharpe = _sharpe(base)
        base_dd = _max_dd(base)
        vt["baseline"] = {
            "sharpe": None if base_sharpe is None else round(base_sharpe, 3),
            "max_drawdown": round(base_dd, 4),
        }
        for target in (0.10, 0.12, 0.15):
            scaled = vol_target_returns(base, target_annual=target, window=12)
            sharpe = _sharpe(scaled["net"])
            dd = _max_dd(scaled["net"])
            dsr = deflated_sharpe_ratio(scaled["net"].dropna(), n_trials=3, periods_per_year=12)
            improves = bool(
                sharpe is not None
                and base_sharpe is not None
                and sharpe > base_sharpe
                and dd >= base_dd
                and dsr["dsr"] >= 0.95
            )
            vt[f"target_{int(target * 100)}pct"] = {
                "sharpe": None if sharpe is None else round(sharpe, 3),
                "max_drawdown": round(dd, 4),
                "mean_exposure": round(float(scaled["exposure"].mean()), 3),
                "dsr_n3": round(float(dsr["dsr"]), 4),
                "verdict": "IMPROVES" if improves else "KILL",
            }
    out["vol_targeting"] = vt

    # B stress scenarios on the paper book
    state = json.loads(
        (ROOT / "reports" / "paper_trading" / "clock_state.json").read_text(encoding="utf-8")
    )
    broker = state["service"]["broker"]
    last_prices = broker["last_prices"]
    positions = broker["positions"]
    position_value = sum(
        float(p["quantity"]) * float(last_prices.get(s, p["avg_price"]))
        for s, p in positions.items()
    )
    equity_now = float(
        [r for r in state["service"]["equity_rows"] if r["timestamp"] == state["service"][
            "equity_rows"][-1]["timestamp"]][-1]["equity_inr"]
    )
    gross = position_value / equity_now
    stress: dict = {
        "paper_book": {
            "positions": len(positions),
            "gross_exposure": round(gross, 4),
            "equity_inr": round(equity_now, 2),
        },
        "B1_consecutive_losses": consecutive_loss_limits(
            equity=app.risk.initial_equity_inr,
            risk_per_trade=limits.risk_per_trade,
            max_risk_per_trade=limits.max_risk_per_trade,
            max_daily_loss=limits.max_daily_loss,
            max_weekly_loss=limits.max_weekly_loss,
            max_drawdown=limits.max_drawdown,
        ),
        "B2_gap_crash": gap_stress(gross),
    }
    prices = pd.DataFrame(
        {
            symbol: pd.read_parquet(
                ROOT / "data" / "processed" / "bars" / f"{symbol}_1d.parquet",
                columns=["timestamp", "adj_close"],
                engine="pyarrow",
            ).set_index("timestamp")["adj_close"]
            for symbol in positions
        }
    ).sort_index()
    returns = prices.pct_change().tail(60).dropna(how="any")
    weights = [
        float(positions[s]["quantity"]) * float(last_prices.get(s, positions[s]["avg_price"]))
        for s in returns.columns
    ]
    stress["B3_correlation_spike"] = equicorrelation_stress(returns, weights)
    stress["B4_volatility_spike"] = {
        "note": "ATR-based sizing is inverse to ATR: a 3x ATR spike shrinks quantity ~3x",
        "exposure_after": round(gross / 3, 4),
    }
    stress["B5_liquidity_deterioration"] = {
        "note": "Cycle 27 P4: Rs 500k needed 0.003 median bars at 5% participation; "
        "with volume /10 it is ~0.03 bars - still not binding for NIFTY-50 names",
    }
    stress["B6_sector_concentration"] = {
        "status": "NOT TESTABLE - no sector mapping in the project",
        "name_concentration": round(
            max(
                float(p["quantity"]) * float(last_prices.get(s, p["avg_price"]))
                for s, p in positions.items()
            )
            / position_value,
            4,
        ),
    }
    out["stress_scenarios"] = stress

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "portfolio_risk.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    (ROOT / "PORTFOLIO_RISK_RESEARCH.md").write_text(render(out), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "tail_metrics_monthly"}, indent=2,
                     default=str))
    print(f"written: {RESULTS / 'portfolio_risk.json'}")
    return 0


def render(out: dict) -> str:
    lines = [
        "# Portfolio Risk Research (Cycle 27, Phase 3)",
        "",
        "Pre-registration: `experiments/cycle_27/configs/p3_portfolio_risk.yaml`. "
        "Existing risk controls unchanged; live trading disabled. Descriptive metrics - "
        "stress scenarios cannot pass or fail a strategy.",
        "",
        "## Tail metrics (monthly returns)",
        "",
        "| Series | n | Vol (ann.) | Worst | Skew | Ex. kurt | VaR95 | CVaR95 | VaR99 | "
        "CVaR99 | Normal VaR95 | Max DD |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, m in out["tail_metrics_monthly"].items():
        if not m:
            continue
        lines.append(
            f"| {name} | {m['n']} | {m['vol_annualized']} | {m['worst_period']} | "
            f"{m['skew']} | {m['excess_kurtosis']} | {m['var95']} | {m['cvar95']} | "
            f"{m['var99']} | {m['cvar99']} | {m['parametric_var95']} | {m['max_drawdown']} |"
        )
    lines += [
        "",
        "## Volatility targeting (w_min_variance_shrunk, monthly, 12m window)",
        "",
        "| Config | Sharpe | Max DD | Mean exposure | DSR (n=3) | Verdict |",
        "|---|---|---|---|---|---|",
    ]
    for name, v in out["vol_targeting"].items():
        lines.append(
            f"| {name} | {v['sharpe']} | {v['max_drawdown']} | {v.get('mean_exposure', '-')} | "
            f"{v.get('dsr_n3', '-')} | {v.get('verdict', '-')} |"
        )
    s = out["stress_scenarios"]
    book = s["paper_book"]
    b1 = s["B1_consecutive_losses"]
    lines += [
        "",
        "## Stress scenarios (paper book, existing limits)",
        "",
        f"Paper book: {book['positions']} positions, gross exposure {book['gross_exposure']:.2%}, "
        f"equity INR {book['equity_inr']:,.2f}.",
        "",
        "### B1 consecutive losses at max risk (Rs 100/trade on Rs 20k)",
        "",
        f"- Daily limit (Rs {b1['daily_limit_inr']:.0f}) trips after "
        f"**{b1['losses_to_daily_worst']}** worst-case losses.",
        f"- Weekly limit (Rs {b1['weekly_limit_inr']:.0f}) after "
        f"**{b1['losses_to_weekly_worst']}**.",
        f"- Max-drawdown shutdown (Rs {b1['drawdown_limit_inr']:.0f}) after "
        f"**{b1['losses_to_drawdown_worst']}**.",
        "",
        "### B2 gap crash at current exposure",
        "",
        "| Scenario | Equity impact % | Equity impact INR (Rs 20k) |",
        "|---|---|---|",
    ]
    for name, g in s["B2_gap_crash"].items():
        lines.append(
            f"| {name} | {g['equity_impact_pct']}% | {g['equity_impact_inr_20k']} |"
        )
    b3 = s.get("B3_correlation_spike", {})
    b6 = s["B6_sector_concentration"]
    lines += [
        "",
        "### B3-B6",
        "",
        f"- Correlation spike: portfolio vol {b3.get('portfolio_vol_normal')} -> "
        f"{b3.get('portfolio_vol_corr_one')} (x{b3.get('ratio')}), mean pairwise corr "
        f"{b3.get('mean_pairwise_corr')}.",
        f"- Volatility spike: exposure {book['gross_exposure']:.0%} -> "
        f"~{s['B4_volatility_spike']['exposure_after']:.0%} under ATR x3.",
        f"- Liquidity: {s['B5_liquidity_deterioration']['note']}.",
        f"- Sector concentration: {b6['status']}; largest single name is "
        f"{b6['name_concentration']:.1%} of the invested book.",
        "",
        "## Reading",
        "",
        "- Vol targeting is judged on Sharpe, drawdown and DSR (n=3): see the verdicts.",
        "- The stress results show how fast the EXISTING limits would stop trading in a",
        "  crash: the 5% drawdown shutdown at Rs 1,000 is hit by a ~30% gap at 33% exposure.",
        "- Nothing here changes the risk configuration or trading behavior.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
