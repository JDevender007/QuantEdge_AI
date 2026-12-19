"""Cycle 27 Phase 2 - volatility forecasting (pre-registered).

Compares historical/EWMA baselines, GARCH/EGARCH/GJR-GARCH (fit on train,
fixed-parameter causal recursion), Random Forest, LightGBM, quantile LGBM and
split-conformal intervals on 5-day realized variance, then tests whether the
better forecasts improve a portfolio vol estimate and inverse-vol allocation.

Usage:  py -3.12 scripts/cycle27_volatility.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from arch import arch_model
from lightgbm import LGBMRegressor
from sklearn.ensemble import RandomForestRegressor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from quantedge.backtesting.cost_model import load_cost_config  # noqa: E402
from quantedge.models.config import load_models_config  # noqa: E402
from quantedge.models.dataset import load_panel  # noqa: E402
from quantedge.research.factor_portfolio import (  # noqa: E402
    FACTORS,
    add_factor_columns,
    cross_sectional_rank,
    month_end_dates,
)
from quantedge.research.portfolio_allocation import (  # noqa: E402
    simulate_rebalanced_portfolio,
)
from quantedge.research.validation_stats import (  # noqa: E402
    block_bootstrap_ci,
    deflated_sharpe_ratio,
)
from quantedge.research.volatility import (  # noqa: E402
    conformal_quantile,
    ewma_variance,
    garch_variance_path,
    hist_variance,
    qlike,
    realized_downside_variance,
    realized_variance,
)

RESULTS = ROOT / "experiments" / "cycle_27" / "results"
GARCH_KINDS = {"garch11": "garch", "egarch11": "egarch", "gjr_garch11": "gjr"}


def main() -> int:
    cfg = load_models_config(ROOT / "config")
    cost_config = load_cost_config(ROOT / "config")
    panel, _ = load_panel(
        ROOT / "data",
        list(cfg.symbols),
        frequency="1d",
        features_version="v4",
        labels_version="v1",
        pit_index={},
    )
    symbols = sorted(panel["symbol"].unique())
    panel = panel.sort_values(["symbol", "timestamp"], kind="stable")

    rows = []
    garch_var: dict[str, pd.Series] = {}
    fits: dict[str, dict] = {}
    started = time.time()
    for i, symbol in enumerate(symbols):
        frame = panel[panel["symbol"] == symbol].reset_index(drop=True)
        prices = frame["adj_close"].astype(float)
        returns = prices.pct_change()
        split = frame["split"]
        train_mask = (split == "train") & returns.notna()
        if train_mask.sum() < 300:
            continue
        r_train = returns[train_mask].to_numpy()
        mu = float(np.mean(r_train))
        centered = (returns - mu).to_numpy()
        pct = centered * 100.0
        train_pct = pct[train_mask.to_numpy()]
        first_eval = int(np.argmax(split.isin(["val", "test"]).to_numpy()))
        target5 = realized_variance(returns, 5)
        target1 = realized_variance(returns, 1)
        target20 = realized_variance(returns, 20)
        downside = realized_downside_variance(returns, 5)
        base = frame[["timestamp", "symbol"]].copy()
        base["split"] = split.to_numpy()
        base["rv5"] = target5.to_numpy()
        base["rv1"] = target1.to_numpy()
        base["rv20"] = target20.to_numpy()
        base["downside5"] = downside.to_numpy()
        base["hist20"] = hist_variance(returns, 20, 5).to_numpy()
        base["hist60"] = hist_variance(returns, 60, 5).to_numpy()
        base["ewma94"] = ewma_variance(returns, 0.94, 5).to_numpy()
        base["ret"] = returns.to_numpy()
        base["abs_ret"] = returns.abs().to_numpy()
        base["rv5_trail"] = (returns**2).rolling(5).sum().to_numpy()
        base["rv20_trail"] = (returns**2).rolling(20).sum().to_numpy()
        base["rv60_trail"] = (returns**2).rolling(60).sum().to_numpy()
        base["hl_range"] = ((frame["high"] - frame["low"]) / frame["close"]).to_numpy()
        base["vol_z"] = frame["volume_zscore_20"].to_numpy()
        base["vol_z"] = base["vol_z"].fillna(0.0)
        for name, kind in GARCH_KINDS.items():
            try:
                if kind == "egarch":
                    model = arch_model(train_pct, mean="Constant", vol="EGARCH", p=1, o=1, q=1)
                elif kind == "gjr":
                    model = arch_model(train_pct, mean="Constant", vol="GARCH", p=1, o=1, q=1)
                else:
                    model = arch_model(train_pct, mean="Constant", vol="GARCH", p=1, q=1)
                res = model.fit(disp="off", show_warning=False, options={"maxiter": 200})
                params = {k: float(v) for k, v in res.params.items()}
                fits[f"{symbol}_{name}"] = {
                    "converged": bool(res.convergence_flag == 0),
                    "aic": round(float(res.aic), 3),
                }
                path = garch_variance_path(pct, params, kind, start_index=first_eval, horizon=5)
                base[name] = path / 1e4
                if name == "garch11":
                    garch_var[symbol] = pd.Series(path / 1e4, index=frame["timestamp"])
            except Exception as exc:  # recorded per symbol, never invented
                fits[f"{symbol}_{name}"] = {"error": f"{type(exc).__name__}: {exc}"}
                base[name] = np.nan
        rows.append(base)
        if (i + 1) % 10 == 0:
            print(f"  fitted {i + 1}/{len(symbols)} symbols ({time.time() - started:.0f}s)")

    pooled = pd.concat(rows, ignore_index=True)
    print(f"GARCH fitting done in {time.time() - started:.0f}s")

    # ---- ML regressors (pooled, train only, forward window must end in train) ----
    feature_cols = [
        "ret", "abs_ret", "rv5_trail", "rv20_trail", "rv60_trail", "hl_range", "vol_z",
    ]
    pooled = pooled.sort_values(["symbol", "timestamp"], kind="stable").reset_index(drop=True)
    forward_ok = (
        pooled.groupby("symbol")["split"]
        .transform(lambda s: s.shift(-5))
        .eq("train")
    )
    train_rows = (pooled["split"] == "train") & pooled["rv5"].notna() & forward_ok
    y_train = np.log(pooled.loc[train_rows, "rv5"].clip(lower=1e-10))
    x_train = pooled.loc[train_rows, feature_cols].fillna(0.0)
    eval_mask = pooled["split"].isin(["val", "test"]) & pooled["rv5"].notna()
    x_eval = pooled.loc[eval_mask, feature_cols].fillna(0.0)
    predictions = pooled.loc[eval_mask, ["timestamp", "symbol", "split", "rv5", "rv1", "rv20",
                                         "downside5", "hist20", "hist60", "ewma94",
                                         "garch11", "egarch11", "gjr_garch11"]].copy()
    rf = RandomForestRegressor(
        n_estimators=200, min_samples_leaf=20, random_state=42, n_jobs=-1
    )
    rf.fit(x_train, y_train)
    predictions["random_forest"] = np.exp(rf.predict(x_eval))
    lgbm = LGBMRegressor(
        n_estimators=200, learning_rate=0.05, num_leaves=31, random_state=42, verbose=-1
    )
    lgbm.fit(x_train, y_train)
    predictions["lightgbm"] = np.exp(lgbm.predict(x_eval))

    quant = LGBMRegressor(
        objective="quantile", alpha=0.1, n_estimators=200, learning_rate=0.05,
        num_leaves=31, random_state=42, verbose=-1,
    )
    quant.fit(x_train, y_train)
    q_pred = np.exp(quant.predict(x_eval))
    predictions["lgbm_q10"] = q_pred

    # split conformal on the LAST 20% of the train rows (chronological)
    order = pooled.loc[train_rows].sort_values(["timestamp", "symbol"]).index
    calib = order[int(0.8 * len(order)):]
    residuals = np.log(pooled.loc[train_rows, "rv5"].clip(lower=1e-10)) - lgbm.predict(
        pooled.loc[train_rows, feature_cols].fillna(0.0)
    )
    calib_residuals = pd.Series(residuals, index=pooled.loc[train_rows].index).loc[calib]
    q_abs = conformal_quantile(calib_residuals.to_numpy(), alpha=0.1)
    point_log = np.log(predictions["lightgbm"].clip(lower=1e-12))
    predictions["conformal_lo"] = np.exp(point_log - q_abs)
    predictions["conformal_hi"] = np.exp(point_log + q_abs)

    # ---- metrics per split ----
    out: dict = {
        "generated_from": "50 configured symbols, v4 daily, purged chronological splits",
        "fit_summary": _fit_summary(fits),
        "conformal_q_log": round(float(q_abs), 5),
        "splits": {},
    }
    for split in ("val", "test"):
        sub = predictions[predictions["split"] == split]
        entry: dict = {"n_obs": int(len(sub)), "models": {}}
        for model in ["hist20", "hist60", "ewma94", *GARCH_KINDS, "random_forest",
                      "lightgbm", "lgbm_q10"]:
            entry["models"][model] = _scores(sub["rv5"], sub[model])
        entry["quantile"] = _quantile_scores(sub["rv5"], sub["lgbm_q10"], alpha=0.1)
        inside = (sub["rv5"] >= sub["conformal_lo"]) & (sub["rv5"] <= sub["conformal_hi"])
        entry["conformal_coverage"] = round(float(inside.mean()), 4)
        best_base = min(
            ("hist20", "hist60", "ewma94"), key=lambda m: entry["models"][m]["qlike"]
        )
        best_model = min(
            ("random_forest", "lightgbm", *GARCH_KINDS),
            key=lambda m: entry["models"][m]["qlike"],
        )
        entry["best_baseline"] = best_base
        entry["best_model"] = best_model
        diff = (
            _per_date_qlike(sub, best_model) - _per_date_qlike(sub, best_base)
        ).dropna()
        ci = block_bootstrap_ci(diff, block=5)
        entry["qlike_diff_vs_baseline"] = {
            "model": best_model,
            "baseline": best_base,
            "mean_diff": round(float(ci["point"]), 6),
            "ci": [round(ci["lo"], 6), round(ci["hi"], 6)],
            "improves_2pct_excluding_0": bool(
                ci["hi"] < 0
                and abs(ci["point"]) > 0.02 * abs(entry["models"][best_base]["qlike"])
            ),
        }
        out["splits"][split] = entry
        print(
            f"{split}: baseline {best_base} QLIKE {entry['models'][best_base]['qlike']:.6f} "
            f"| best {best_model} {entry['models'][best_model]['qlike']:.6f} "
            f"diff {ci['point']:+.6f} CI [{ci['lo']:.6f}, {ci['hi']:.6f}]"
        )

    # ---- horizon check on the primary family (GARCH) ----
    out["horizons"] = {}
    for target, label in (("rv1", 1), ("rv20", 20)):
        sub = predictions[predictions[target].notna() & predictions["garch11"].notna()]
        if len(sub) < 100:
            continue
        garch_h = _scores(sub[target], sub["garch11"] * label / 5)
        base_h = _scores(sub[target], sub["hist20"] * label / 5)
        out["horizons"][f"rv{label}"] = {
            "garch11": garch_h, "hist20": base_h, "n_obs": int(len(sub))
        }

    # ---- portfolio vol test at month-ends ----
    out["portfolio_vol"] = _portfolio_vol(panel, garch_var)

    # ---- allocation test: GARCH-vol invvol vs trailing invvol ----
    out["allocation"] = _allocation(panel, garch_var, cost_config)

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "volatility_forecasting.json").write_text(
        json.dumps(out, indent=2, default=str), encoding="utf-8"
    )
    (ROOT / "VOLATILITY_FORECASTING_RESEARCH.md").write_text(render(out), encoding="utf-8")
    print(f"written: {RESULTS / 'volatility_forecasting.json'}")
    return 0


def _scores(actual: pd.Series, forecast: pd.Series) -> dict:
    a = actual.to_numpy(dtype=float)
    f = forecast.to_numpy(dtype=float)
    mask = np.isfinite(a) & np.isfinite(f) & (f > 0)
    if mask.sum() < 10:
        return {"n": int(mask.sum()), "qlike": None, "mse": None, "mae_vol": None,
                "rmse_vol": None}
    a, f = a[mask], f[mask]
    return {
        "n": int(mask.sum()),
        "qlike": round(qlike(a, f), 6),
        "mse": round(float(np.mean((a - f) ** 2)), 12),
        "mae_vol": round(float(np.mean(np.abs(np.sqrt(a) - np.sqrt(f)))), 6),
        "rmse_vol": round(float(np.sqrt(np.mean((np.sqrt(a) - np.sqrt(f)) ** 2))), 6),
    }


def _per_date_qlike(frame: pd.DataFrame, model: str) -> pd.Series:
    work = frame[["timestamp", "rv5", model]].dropna()
    work = work[work[model] > 0]
    losses = np.log(work[model]) + work["rv5"].clip(lower=1e-12) / work[model]
    return losses.groupby(work["timestamp"]).mean()


def _quantile_scores(actual: pd.Series, predicted: pd.Series, alpha: float) -> dict:
    a = actual.to_numpy(dtype=float)
    q = predicted.to_numpy(dtype=float)
    mask = np.isfinite(a) & np.isfinite(q)
    if mask.sum() == 0:
        return {}
    a, q = a[mask], q[mask]
    loss = (alpha - (a <= q).astype(float)) * (a - q)
    return {
        "n": int(mask.sum()),
        "quantile_loss": round(float(loss.mean()), 8),
        "coverage": round(float((a <= q).mean()), 4),
    }


def _fit_summary(fits: dict) -> dict:
    values = list(fits.values())
    errors = [v for v in values if "error" in v]
    converged = sum(1 for v in values if v.get("converged"))
    return {"fits": len(values), "converged": converged, "errors": len(errors),
            "first_errors": [e["error"] for e in errors[:3]]}


def _portfolio_vol(panel: pd.DataFrame, garch_var: dict[str, pd.Series]) -> dict:
    prices = panel.pivot_table(index="timestamp", columns="symbol", values="adj_close")
    returns = prices.pct_change()
    panel = add_factor_columns(panel.sort_values(["symbol", "timestamp"], kind="stable"))
    dates = [d for d in month_end_dates(panel["timestamp"]) if d in prices.index]
    gvar = pd.DataFrame(garch_var)
    errors, base_errors = [], []
    for date in dates[:-1]:
        cross = panel[panel["timestamp"] == date]
        if cross.empty or date not in returns.index:
            continue
        cross = cross.assign(score=cross_sectional_rank(cross, FACTORS))
        names = cross.dropna(subset=["score"]).nlargest(10, "score")["symbol"].tolist()
        if len(names) < 5 or date not in gvar.index:
            continue
        variances = gvar.loc[date, [n for n in names if n in gvar.columns]].astype(float)
        variances = variances.dropna()
        if len(variances) < 5:
            continue
        window = returns.loc[:date].tail(60)[variances.index].dropna(how="any")
        if len(window) < 30:
            continue
        corr = window.corr().to_numpy()
        vol = np.sqrt(variances.to_numpy())
        cov = corr * np.outer(vol, vol)
        w = np.full(len(vol), 1.0 / len(vol))
        forecast = float(np.sqrt(w @ cov @ w))
        future = prices.loc[:].loc[returns.index[returns.index.get_loc(date) + 1:]].head(5)
        if len(future) < 5:
            continue
        ew_ret = returns.loc[future.index, variances.index].mean(axis=1)
        realized = float(np.sqrt((ew_ret**2).sum()))
        trailing = float(window.mean(axis=1).std() * np.sqrt(5))
        errors.append(abs(forecast - realized))
        base_errors.append(abs(trailing - realized))
    return {
        "n_dates": len(errors),
        "mae_garch_forecast": round(float(np.mean(errors)), 8) if errors else None,
        "mae_trailing_baseline": round(float(np.mean(base_errors)), 8) if base_errors else None,
    }


def _allocation(panel: pd.DataFrame, garch_var: dict[str, pd.Series], cost_config) -> dict:
    prices = panel.pivot_table(index="timestamp", columns="symbol", values="adj_close")
    panel = add_factor_columns(panel.sort_values(["symbol", "timestamp"], kind="stable"))
    dates = [d for d in month_end_dates(panel["timestamp"]) if d in prices.index]
    gvar = pd.DataFrame(garch_var)

    def cost_fn(notional: float, side: str, price: float) -> float:
        from quantedge.backtesting.cost_model import calculate_costs

        qty = max(1, int(round(notional / price)))
        explicit = calculate_costs(side, qty, price, "delivery", cost_config).total_inr
        slip = notional * (
            cost_config.slippage_bps_per_side + cost_config.half_spread_bps
        ) / 1e4
        return explicit + slip

    out: dict = {}
    for mode in ("garch_vol", "trailing_vol"):
        def weight_fn(date, value, mode=mode):
            cross = panel[panel["timestamp"] == date]
            if cross.empty:
                return {}
            cross = cross.assign(score=cross_sectional_rank(cross, FACTORS))
            names = cross.dropna(subset=["score"]).nlargest(10, "score")["symbol"].tolist()
            if mode == "garch_vol" and date in gvar.index:
                vols = np.sqrt(gvar.loc[date, names].astype(float).clip(lower=1e-12))
                vols = vols.replace([np.inf, -np.inf], np.nan).dropna()
            else:
                history = prices.loc[:date].tail(20)[names].pct_change().dropna()
                vols = history.std().reindex(names).dropna()
            if vols.empty:
                return {}
            inv = 1.0 / vols.clip(lower=1e-6)
            weights = inv / inv.sum()
            return weights.to_dict()

        equity = simulate_rebalanced_portfolio(
            dates, prices, weight_fn, capital=100_000.0, cost_fn=cost_fn
        ).set_index("timestamp")
        rets = equity["equity"].pct_change().dropna()
        sharpe = float(rets.mean() / rets.std() * np.sqrt(12)) if rets.std() else None
        dsr = deflated_sharpe_ratio(rets, n_trials=2, periods_per_year=12)
        years = (rets.index[-1] - rets.index[0]).days / 365.25
        cagr = (equity["equity"].iloc[-1] / equity["equity"].iloc[0]) ** (1 / years) - 1
        curve = equity["equity"] / equity["equity"].iloc[0]
        max_dd = float(((curve - curve.cummax()) / curve.cummax()).min())
        out[mode] = {
            "cagr_pct": round(float(cagr) * 100, 2),
            "sharpe_annual": None if sharpe is None else round(sharpe, 3),
            "max_drawdown_pct": round(max_dd * 100, 2),
            "dsr": round(float(dsr["dsr"]), 4),
        }
    g, t = out["garch_vol"], out["trailing_vol"]
    out["verdict"] = (
        "PROMISING"
        if (g["sharpe_annual"] or -1) > (t["sharpe_annual"] or 0) and g["dsr"] >= 0.95
        else "KILL"
    )
    return out


def render(out: dict) -> str:
    lines = [
        "# Volatility Forecasting Research (Cycle 27, Phase 2)",
        "",
        "Pre-registration: `experiments/cycle_27/configs/p2_volatility.yaml`. "
        "50 symbols, v4 daily, purged splits. Target RV_5 (variance units); "
        "selection on validation, test reported only.",
        "",
        "| Split | Model | n | QLIKE | MSE | MAE (vol) | RMSE (vol) |",
        "|---|---|---|---|---|---|---|",
    ]
    for split, entry in out["splits"].items():
        for model, s in entry["models"].items():
            lines.append(
                f"| {split} | {model} | {s['n']} | {s['qlike']} | {s['mse']} | "
                f"{s['mae_vol']} | {s['rmse_vol']} |"
            )
    lines += ["", "| Split | Quantile loss (q10) | 10% coverage | Conformal 90% coverage |",
              "|---|---|---|---|"]
    for split, entry in out["splits"].items():
        lines.append(
            f"| {split} | {entry['quantile'].get('quantile_loss')} | "
            f"{entry['quantile'].get('coverage')} | {entry['conformal_coverage']} |"
        )
    lines += ["", "## QLIKE vs best baseline (paired, block bootstrap by date)", ""]
    for split, entry in out["splits"].items():
        d = entry["qlike_diff_vs_baseline"]
        lines.append(
            f"- **{split}**: {d['model']} vs {d['baseline']}: mean diff {d['mean_diff']:+.6f} "
            f"CI [{d['ci'][0]}, {d['ci'][1]}] -> improves >2% excluding 0: "
            f"**{d['improves_2pct_excluding_0']}**"
        )
    lines += ["", "## Horizons (GARCH11 vs hist20, scaled)", ""]
    for label, h in out.get("horizons", {}).items():
        lines.append(
            f"- {label}: GARCH QLIKE {h['garch11']['qlike']} vs hist20 {h['hist20']['qlike']} "
            f"(n={h['n_obs']})"
        )
    pv = out.get("portfolio_vol", {})
    lines += [
        "",
        "## Portfolio volatility (5-day EW top-10, month-ends)",
        "",
        f"- n dates: {pv.get('n_dates')}",
        f"- MAE GARCH-based forecast: {pv.get('mae_garch_forecast')}",
        f"- MAE trailing baseline: {pv.get('mae_trailing_baseline')}",
        "",
        "## Allocation test (inverse-vol weights)",
        "",
        "| Mode | CAGR | Sharpe | Max DD | DSR (n=2) |",
        "|---|---|---|---|---|",
    ]
    for mode in ("garch_vol", "trailing_vol"):
        a = out.get("allocation", {}).get(mode, {})
        lines.append(
            f"| {mode} | {a.get('cagr_pct')}% | {a.get('sharpe_annual')} | "
            f"{a.get('max_drawdown_pct')}% | {a.get('dsr')} |"
        )
    lines += [
        "",
        f"**Allocation verdict: {out.get('allocation', {}).get('verdict')}** "
        "(PROMISING only if Sharpe improves AND DSR >= 0.95 at n=2).",
        "",
        "## Fit summary",
        "",
        f"GARCH-family fits: {out['fit_summary']['fits']}, converged "
        f"{out['fit_summary']['converged']}, errors {out['fit_summary']['errors']} "
        f"{out['fit_summary']['first_errors']}",
        "",
        "Limitations: fixed GARCH parameters (no rolling refit), normal innovations, "
        "single train window, no 15m/tick data, portfolio correlation from a trailing "
        "60-day window. Better volatility estimates are NOT assumed to improve profit.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
