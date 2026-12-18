"""P9 - statistical validation of the campaign's confirmed signal.

Applies block-bootstrap CIs, the Deflated Sharpe Ratio (30-trial ledger) and
PBO/CSCV to the persisted P6 series, plus a bootstrap of the latest positional
backtest trade PnLs. Measurement only: never promotes anything.

Usage:  py -3.12 scripts/p9_statistical_validation.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.research.validation_stats import (  # noqa: E402
    block_bootstrap_ci,
    deflated_sharpe_ratio,
    probability_of_backtest_overfitting,
    profit_factor,
    sharpe_ratio,
)

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "p9_statistical_validation.yaml"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"
P6_SERIES = REPORTS / "p6_cross_section_series.json"
QUANTILE_COLS = [
    "long_short_q05",
    "long_short_q10",
    "long_short_q20",
    "long_short_q30",
]


def main() -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    boot_cfg = spec["design"]["block_bootstrap"]
    n_trials = int(spec["design"]["deflated_sharpe"]["n_trials"])
    block = int(boot_cfg["block"])
    n_boot = int(boot_cfg["n_boot"])
    seed = int(boot_cfg["seed"])

    if not P6_SERIES.is_file():
        raise SystemExit(
            f"missing {P6_SERIES}; run `py -3.12 scripts/p6_cross_section.py --series`"
        )
    p6 = json.loads(P6_SERIES.read_text(encoding="utf-8"))

    out: dict = {
        "pre_registration": str(CONFIG.relative_to(ROOT)),
        "p6_source": str(P6_SERIES.relative_to(ROOT)),
        "n_trials": n_trials,
        "models": {},
        "pbo": {},
        "positional": {},
    }
    matrices: dict[str, list[pd.Series]] = {"val": [], "test": []}
    for model_name, entry in p6["models"].items():
        out["models"][model_name] = {}
        for split in ("val", "test"):
            series = pd.DataFrame(entry["series"][split])
            results = {
                "ic": block_bootstrap_ci(
                    series["rank_ic"], block=block, n_boot=n_boot, seed=seed
                ),
                "top_excess": block_bootstrap_ci(
                    series["top_excess"], block=block, n_boot=n_boot, seed=seed
                ),
                "long_short_q20": block_bootstrap_ci(
                    series["long_short_q20"], block=block, n_boot=n_boot, seed=seed
                ),
                "sharpe_ls_q20": block_bootstrap_ci(
                    series["long_short_q20"],
                    statistic=sharpe_ratio,
                    block=block,
                    n_boot=n_boot,
                    seed=seed,
                ),
                "dsr_ls_q20": deflated_sharpe_ratio(
                    series["long_short_q20"], n_trials=n_trials
                ),
                "dsr_top_excess": deflated_sharpe_ratio(
                    series["top_excess"], n_trials=n_trials
                ),
            }
            out["models"][model_name][split] = results
            for column in QUANTILE_COLS:
                matrices[split].append(series[column].rename(f"{model_name}_{column}"))

    for split, columns in matrices.items():
        matrix = pd.concat(columns, axis=1).dropna()
        out["pbo"][split] = probability_of_backtest_overfitting(matrix, n_blocks=10)

    latest = sorted((ROOT / "reports" / "backtests").glob("positional_event_*.json"))
    if latest:
        payload = json.loads(latest[-1].read_text(encoding="utf-8"))
        pnls = [
            float(t.get("pnl_inr") or 0.0)
            for t in payload.get("trades") or []
            if t.get("pnl_inr") is not None
        ]
        if pnls:
            out["positional"] = {
                "report": str(latest[-1].relative_to(ROOT)),
                "n_trades": len(pnls),
                "mean_pnl": block_bootstrap_ci(pnls, block=block, n_boot=n_boot, seed=seed),
                "profit_factor": block_bootstrap_ci(
                    pnls,
                    statistic=profit_factor,
                    block=block,
                    n_boot=n_boot,
                    seed=seed,
                ),
            }

    out["required_t_bonferroni"] = required_t(n_trials)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "p9_statistical_validation.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    (REPORTS / "p9_statistical_validation.md").write_text(render(out), encoding="utf-8")
    print(f"written: {REPORTS / 'p9_statistical_validation.md'}")
    return 0


def required_t(n_trials: int, alpha: float = 0.05) -> float:
    """Two-sided Bonferroni critical z for n_trials tests."""
    from statistics import NormalDist

    return round(NormalDist().inv_cdf(1.0 - alpha / (2.0 * n_trials)), 3)


def render(out: dict) -> str:
    lines = [
        "# P9 - Statistical Validation",
        "",
        f"Pre-registration: `{out['pre_registration']}`. "
        f"Multiple-testing ledger: n_trials = {out['n_trials']} "
        f"(Bonferroni |t| needed: {out['required_t_bonferroni']}).",
        "",
        "## 1. Block-bootstrap 95% CIs and Deflated Sharpe (P6 series)",
        "",
        "| Model | Split | IC mean [CI] | Top excess [CI] | LS q20 [CI] | Sharpe LS [CI] | "
        "DSR LS | DSR top-excess |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for model_name, splits in out["models"].items():
        for split, r in splits.items():
            lines.append(
                f"| {model_name} | {split} | "
                f"{_ci(r['ic'])} | {_ci(r['top_excess'])} | {_ci(r['long_short_q20'])} | "
                f"{_ci(r['sharpe_ls_q20'])} | {r['dsr_ls_q20']['dsr']:.3f} | "
                f"{r['dsr_top_excess']['dsr']:.3f} |"
            )
    lines += [
        "",
        "## 2. Probability of Backtest Overfitting (8 quantile x model variants)",
        "",
        "| Split | PBO | Combinations | Median logit | Configs | Periods |",
        "|---|---|---|---|---|---|",
    ]
    for split, p in out["pbo"].items():
        lines.append(
            f"| {split} | {p['pbo']:.3f} | {p['n_combinations']} | {p['median_logit']:.3f} | "
            f"{p['n_configs']} | {p['t_obs']} |"
        )
    pos = out.get("positional") or {}
    if pos:
        lines += [
            "",
            "## 3. Positional backtest trades (latest report)",
            "",
            f"`{pos['report']}` - {pos['n_trades']} trades.",
            "",
            f"- Mean PnL: {_ci(pos['mean_pnl'])} INR",
            f"- Profit factor: {_ci(pos['profit_factor'])}",
        ]
    lines += [
        "",
        "## 4. Verdicts (pre-registered rules)",
        "",
        *_verdicts(out),
        "",
    ]
    return "\n".join(lines)


def _verdicts(out: dict) -> list[str]:
    lines = []
    for model_name, splits in out["models"].items():
        for split, r in splits.items():
            survives = (
                r["long_short_q20"]["lo"] > 0
                and r["dsr_ls_q20"]["dsr"] >= 0.95
                and r["top_excess"]["lo"] > 0
                and r["dsr_top_excess"]["dsr"] >= 0.95
            )
            label = "SURVIVES" if survives else "FRAGILE"
            lines.append(f"- {model_name} / {split}: **{label}**")
    return lines


def _ci(entry: dict) -> str:
    if not entry or math.isnan(entry.get("point", math.nan)):
        return "n/a"
    return f"{entry['point']:.4f} [{entry['lo']:.4f}, {entry['hi']:.4f}]"


if __name__ == "__main__":
    raise SystemExit(main())
