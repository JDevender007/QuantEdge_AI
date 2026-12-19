"""Cycle 27 Phase 6 - statistical validation and cycle comparison inputs.

- PBO (CSCV) over the 22-config Phase 1 matrix using MONTHLY portfolio returns
  (the correct statistical unit - not trades).
- Cost sensitivity (0x / 1x / 2x) of the two leading configs from the saved
  net equity and cost paths.
- DSR is already computed per config in the phase results; no survivor exists
  to re-validate, which is itself the result.

Usage:  py -3.12 scripts/cycle27_validation.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.research.validation_stats import (  # noqa: E402
    probability_of_backtest_overfitting,
)

RESULTS = ROOT / "experiments" / "cycle_27" / "results"


def _monthly(equity: pd.DataFrame) -> pd.DataFrame:
    return equity.resample("ME").last()


def main() -> int:
    equity = pd.read_parquet(RESULTS / "portfolio_allocation_equity.parquet",
                             engine="pyarrow")
    out: dict = {}

    # ---- PBO over the full Phase 1 config matrix -------------------------
    returns = {}
    for config, group in equity.groupby("config"):
        series = group["equity"].sort_index()
        returns[config] = _monthly(series.to_frame("e"))["e"].pct_change()
    matrix = pd.DataFrame(returns).dropna(how="any")
    pbo = probability_of_backtest_overfitting(matrix, n_blocks=8)
    out["pbo_phase1_matrix"] = {
        **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in pbo.items()},
        "unit": "monthly portfolio returns",
    }

    # ---- Cost sensitivity from the realized paths ------------------------
    out["cost_sensitivity"] = {}
    for config in ("w_min_variance_shrunk", "w_ew", "f_combined"):
        group = equity[equity["config"] == config].sort_index()
        if group.empty:
            continue
        monthly = _monthly(group[["equity", "costs"]])
        prev = monthly["equity"].shift(1)
        net = monthly["equity"].pct_change()
        cost_frac = monthly["costs"] / prev
        gross = net + cost_frac
        entry = {}
        for label, mult in (("zero_cost", 0.0), ("as_run", 1.0), ("double_cost", 2.0)):
            scaled = gross - mult * cost_frac
            scaled = scaled.dropna()
            sharpe = (
                float(scaled.mean() / scaled.std() * np.sqrt(12)) if scaled.std() else None
            )
            years = len(scaled) / 12
            cagr = float((1 + scaled).prod() ** (1 / years) - 1) if years > 0 else None
            entry[label] = {
                "sharpe_annual": None if sharpe is None else round(sharpe, 3),
                "cagr_pct": None if cagr is None else round(cagr * 100, 2),
            }
        entry["avg_cost_bps_per_month"] = round(float(cost_frac.mean()) * 1e4, 2)
        out["cost_sensitivity"][config] = entry

    # ---- No survivor to validate ----------------------------------------
    phase_results = {
        "allocation": json.loads((RESULTS / "portfolio_allocation.json").read_text()),
        "volatility": json.loads((RESULTS / "volatility_forecasting.json").read_text()),
        "risk": json.loads((RESULTS / "portfolio_risk.json").read_text()),
        "regime": json.loads((RESULTS / "regime_allocation.json").read_text()),
    }
    survivors = [
        name
        for name, r in phase_results["allocation"]["configs"].items()
        if r.get("verdict") == "PROMISING"
    ]
    survivors += [
        name
        for name, r in phase_results["regime"]["configs"].items()
        if r.get("verdict") == "PROMISING"
    ]
    out["survivors"] = survivors
    out["note"] = (
        "No Cycle 27 candidate passed its pre-registered rule, so there is nothing "
        "to re-validate; PBO and cost sensitivity are reported for the matrix."
    )

    (RESULTS / "validation.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"written: {RESULTS / 'validation.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
