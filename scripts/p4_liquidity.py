"""P4 - liquidity-aware prediction & execution (QUANTEDGE AI 2.0, pre-registered).

1. Liquidity feature ablation (LR + LightGBM, baseline vs +liquidity).
2. Capacity analysis: how a Rs 500k ticket scales against real NSE bar volumes.
3. Sizing cap lives in risk/position_sizing.py (unit-tested separately).

Runs write to a temp project root; the committed evidence is the report +
JSON under experiments/2.0_phase1/reports/.

Usage:  py -3.12 scripts/p4_liquidity.py [--smoke]
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.runner import run_experiment  # noqa: E402
from quantedge.research.liquidity_features import (  # noqa: E402
    LIQUIDITY_FEATURE_COLUMNS,
    capacity_table,
    compute_liquidity_features,
)

CONFIG = ROOT / "experiments" / "2.0_phase1" / "configs" / "p4_liquidity.yaml"
INPUTS = ROOT / "experiments" / "2.0_phase1" / "inputs"
REPORTS = ROOT / "experiments" / "2.0_phase1" / "reports"
CACHE = INPUTS / "liquidity_features_v1.parquet"


def load_or_build_liquidity(symbols: list[str], features_version: str) -> pd.DataFrame:
    if CACHE.is_file():
        cached = pd.read_parquet(CACHE, engine="pyarrow")
        missing = sorted(set(symbols) - set(cached["symbol"].unique()))
        if not missing:
            print(f"liquidity features: using cache {CACHE}")
            return cached
        print(f"liquidity features: cache misses {len(missing)} symbols -> rebuilding")
    frame = compute_liquidity_features(
        ROOT / "data", symbols, features_version=features_version
    )
    INPUTS.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(CACHE, engine="pyarrow", index=False)
    print(f"liquidity features: built {len(frame)} rows -> {CACHE}")
    return frame


def _pf(sim: dict) -> float | None:
    value = sim.get("profit_factor_daily")
    return None if value is None else float(value)


def capacity_summary(rows: list[dict], notionals: tuple[int, ...]) -> dict:
    out: dict = {}
    for notional in notionals:
        key = f"days_to_fill_{notional}"
        values = sorted(float(r[key]) for r in rows if key in r)
        if not values:
            continue
        worst = sorted(rows, key=lambda r: r[key], reverse=True)[:5]
        out[str(notional)] = {
            "n_symbols": len(values),
            "median_days": round(statistics_median(values), 3),
            "p90_days": round(values[min(len(values) - 1, int(0.9 * len(values)))], 3),
            "share_over_1_bar": round(sum(v > 1 for v in values) / len(values), 3),
            "share_over_5_bars": round(sum(v > 5 for v in values) / len(values), 3),
            "worst_symbols": [
                {"symbol": w["symbol"], "days": round(float(w[key]), 2)} for w in worst
            ],
        }
    return out


def statistics_median(values: list[float]) -> float:
    mid = len(values) // 2
    if len(values) % 2:
        return values[mid]
    return 0.5 * (values[mid - 1] + values[mid])


def main(smoke: bool = False) -> int:
    spec = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg = load_models_config(ROOT / "config")
    symbols = list(cfg.symbols)
    if smoke:
        symbols = symbols[:5]
    target = spec["data"]["target"]
    liquidity = load_or_build_liquidity(symbols, spec["data"]["features_version"])
    assert set(LIQUIDITY_FEATURE_COLUMNS) <= set(liquidity.columns)
    assert not {"next_log_ret", "close", target} & set(liquidity.columns)

    notionals = tuple(int(n) for n in spec["capacity_analysis"]["notionals_inr"])
    cap_rows = capacity_table(
        ROOT / "data",
        symbols,
        notionals_inr=notionals,
        participation_pct=float(spec["capacity_analysis"]["participation_pct"]),
        lookback_bars=int(spec["capacity_analysis"]["lookback_bars"]),
    )
    capacity = capacity_summary(cap_rows, notionals)

    runs = spec["runs"][:2] if smoke else spec["runs"]
    rows: list[dict] = []
    for i, run in enumerate(runs):
        feature_set, model = run["feature_set"], run["model"]
        columns = (
            spec["feature_set"]["columns"] if feature_set == "liquidity" else []
        )
        project = Path(tempfile.gettempdir()) / "quantedge_p4" / f"{i:02d}_{feature_set}_{model}"
        print(f"[{i + 1}/{len(runs)}] {feature_set} / {model} ({len(columns)} liquidity cols)")
        summary = run_experiment(
            project_root=project,
            data_dir=ROOT / "data",
            symbols=symbols,
            model_names=[model],
            target=target,
            frequency=spec["data"]["frequency"],
            random_state=int(spec["data"]["random_state"]),
            cost_per_side=float(cfg.transaction_cost_per_side_pct),
            min_profit_factor=float(cfg.approval_gate.min_profit_factor),
            pit_index={},
            symbol_features=liquidity if columns else None,
            extra_feature_columns=columns,
            git_commit="p4-liquidity",
        )
        result = next(r for r in summary["results"] if r["model"] == model)
        val, test = result["splits"]["val"], result["splits"]["test"]
        rows.append(
            {
                "feature_set": feature_set,
                "model": model,
                "n_features": summary["experiment_meta"]["n_features"],
                "val_balanced_accuracy": round(
                    float(val["classification"]["balanced_accuracy"]), 6
                ),
                "val_profit_factor": _pf(val["simulation"]),
                "val_net_return_pct": round(float(val["simulation"]["total_net_return_pct"]), 6),
                "test_balanced_accuracy": round(
                    float(test["classification"]["balanced_accuracy"]), 6
                ),
                "test_profit_factor": _pf(test["simulation"]),
                "test_net_return_pct": round(float(test["simulation"]["total_net_return_pct"]), 6),
                "approved_for_paper": bool(result["gate"]["approved_for_paper"]),
                "gate_reasons": result["gate"]["reasons"],
                "run_id": summary["run_id"],
                "results_path": summary["results_path"],
            }
        )
        r = rows[-1]
        print(
            f"    val bacc {r['val_balanced_accuracy']:.4f} PF {r['val_profit_factor']} | "
            f"test PF {r['test_profit_factor']} | approved {r['approved_for_paper']}"
        )

    for row in rows:
        base = next(
            (b for b in rows if b["model"] == row["model"] and b["feature_set"] == "baseline"),
            None,
        )
        if base is None or row is base:
            row["verdict"] = "baseline"
            continue
        pf, base_pf = row["val_profit_factor"], base["val_profit_factor"]
        screen = pf is not None and (base_pf is None or pf > base_pf)
        screen = screen and row["val_balanced_accuracy"] > base["val_balanced_accuracy"]
        if not screen:
            row["verdict"] = "KILL"
        elif row["test_profit_factor"] is not None and (
            base["test_profit_factor"] is None
            or row["test_profit_factor"] >= base["test_profit_factor"]
        ):
            row["verdict"] = "INVITE_WF"
        else:
            row["verdict"] = "REFINE"

    REPORTS.mkdir(parents=True, exist_ok=True)
    suffix = "_smoke" if smoke else ""
    out = {
        "pre_registration": str(CONFIG.relative_to(ROOT)),
        "symbols": symbols,
        "capacity": capacity,
        "runs": rows,
    }
    (REPORTS / f"p4_liquidity{suffix}.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8"
    )
    (REPORTS / f"p4_liquidity{suffix}.md").write_text(render(out), encoding="utf-8")
    print(f"written: {REPORTS / f'p4_liquidity{suffix}.md'}")
    return 0


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.4f}"


def render(out: dict) -> str:
    lines = [
        "# P4 - Liquidity Features & Capacity",
        "",
        f"Pre-registration: `{out['pre_registration']}`. Symbols: {len(out['symbols'])}. "
        "Selection is validation-only; test can veto, never promote.",
        "",
        "## 1. Feature ablation",
        "",
        "| Model | Feature set | #Feat | Val bal-acc | Val PF | Val net | "
        "Test bal-acc | Test PF | Test net | Approved | Verdict |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in out["runs"]:
        lines.append(
            f"| {r['model']} | {r['feature_set']} | {r['n_features']} | "
            f"{r['val_balanced_accuracy']:.4f} | {_fmt(r['val_profit_factor'])} | "
            f"{r['val_net_return_pct'] * 100:.2f}% | {r['test_balanced_accuracy']:.4f} | "
            f"{_fmt(r['test_profit_factor'])} | {r['test_net_return_pct'] * 100:.2f}% | "
            f"{r['approved_for_paper']} | {r['verdict']} |"
        )
    lines += [
        "",
        "## 2. Capacity at the participation cap (descriptive)",
        "",
        "Days to fill one position at 5% of the trailing median bar volume.",
        "",
        "| Notional | Symbols | Median days | P90 days | Share > 1 bar | Share > 5 bars | "
        "Worst symbols |",
        "|---|---|---|---|---|---|---|",
    ]
    for notional, c in out["capacity"].items():
        worst = ", ".join(f"{w['symbol']} {w['days']:.1f}d" for w in c["worst_symbols"])
        lines.append(
            f"| Rs {int(notional):,} | {c['n_symbols']} | {c['median_days']} | "
            f"{c['p90_days']} | {c['share_over_1_bar']:.0%} | {c['share_over_5_bars']:.0%} | "
            f"{worst} |"
        )
    lines += [
        "",
        "## 3. Notes",
        "",
        "- Delivery-volume features are out of scope: the free bar feed has no "
        "delivery data.",
        "- `compute_position_size` gained an OPTIONAL liquidity cap "
        "(`max_bar_volume`, `max_participation_pct`); existing callers are unchanged.",
        "- Capacity is a single-bar view; real execution splits across bars, so "
        "days-to-fill is the relevant scale, not a hard rejection.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main(smoke="--smoke" in sys.argv))
