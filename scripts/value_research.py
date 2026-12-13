"""Point-in-time value (earnings-yield) portfolio diagnostic (cycle 18).

At each month-end, rank PIT universe members by earnings yield =
latest announced annual EPS / month-end adjusted close (announcement
timing from exact NSE filing dates where parsed, else period_end +
60d — fundamentals/pipeline.py). Hold the top quintile equal-weight
for the following month. Benchmark: PIT equal-weight of all
EY-eligible members; identical turnover-cost model as the momentum
and low-volatility diagnostics. Research only — no orders generated.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.data.universe_history import is_member, load_membership_index


def _stats(monthly: pd.Series) -> dict:
    r = monthly.dropna()
    if len(r) < 3:
        return {"months": int(len(r))}
    growth = (1.0 + r).cumprod()
    years = len(r) / 12.0
    drawdown = growth / growth.cummax() - 1.0
    return {
        "months": int(len(r)),
        "total_return_pct": round(float(growth.iloc[-1] - 1.0), 4),
        "cagr_pct": round(float(growth.iloc[-1] ** (1.0 / years) - 1.0), 4),
        "ann_vol_pct": round(float(r.std() * np.sqrt(12.0)), 4),
        "sharpe_rf0": round(float(r.mean() / r.std() * np.sqrt(12.0)), 4) if r.std() > 0 else None,
        "max_drawdown_pct": round(float(drawdown.min()), 4),
        "win_months_pct": round(float((r > 0).mean()), 4),
    }


def _annual_announced(data_dir: Path) -> dict[str, list[tuple]]:
    """symbol -> sorted [(announced_ts, eps)] using exact NSE dates w/ +60d fallback."""
    annual = pd.read_parquet(
        data_dir / "external" / "fundamentals_annual.parquet", engine="pyarrow"
    )
    dates_path = data_dir / "external" / "fundamentals_announcement_dates.parquet"
    exact: dict[tuple, object] = {}
    if dates_path.is_file():
        d = pd.read_parquet(dates_path, engine="pyarrow")
        for row in d.itertuples():
            exact[(row.symbol, pd.Timestamp(row.period_end).date())] = pd.Timestamp(
                row.announced_at
            )
    out: dict[str, list[tuple]] = {}
    for row in annual.itertuples():
        if row.eps is None or pd.isna(row.eps):
            continue
        period_end = pd.Timestamp(row.period_end)
        if period_end.tzinfo is None:
            period_end = period_end.tz_localize("UTC")
        announced = exact.get((row.symbol, period_end.date()))
        if announced is not None:
            announced = pd.Timestamp(announced)
            if announced.tzinfo is None:
                announced = announced.tz_localize("UTC")
        if announced is None or announced < period_end:
            announced = period_end + pd.Timedelta(days=60)
        out.setdefault(row.symbol, []).append((announced, float(row.eps)))
    for lst in out.values():
        lst.sort()
    return out


def run(data_dir: Path, config_dir: Path, cost_bps_side: float) -> dict:
    index = load_membership_index(config_dir / "universe_history.csv")
    bars_dir = data_dir / "processed" / "bars"
    closes: dict[str, pd.Series] = {}
    for symbol in sorted(index):
        path = bars_dir / f"{symbol.replace('^', 'IDX_')}_1d.parquet"
        if not path.is_file():
            continue
        bars = pd.read_parquet(path, engine="pyarrow")
        price_col = "adj_close" if "adj_close" in bars.columns else "close"
        s = bars.sort_values("timestamp").set_index("timestamp")[price_col].astype(float)
        closes[symbol] = s.resample("ME").last()
    panel = pd.DataFrame(closes).sort_index()
    months = panel.index
    annual_eps = _annual_announced(data_dir)

    def latest_eps(symbol: str, as_of) -> float | None:
        eps = None
        for announced, value in annual_eps.get(symbol, []):
            if announced <= as_of:
                eps = value
            else:
                break
        return eps

    val_returns: list[tuple] = []
    bench_returns: list[tuple] = []
    prev_val: set[str] = set()
    prev_bench: set[str] = set()
    turn_val: list[float] = []
    turn_bench: list[float] = []

    def traded_fraction(new: set[str], old: set[str]) -> float:
        if not new or not old:
            return 1.0
        return len(new - old) / len(new) + len(old - new) / len(old)

    for i in range(len(months) - 1):
        formation_ts = months[i]
        formation_date = formation_ts.date()
        ret_next = panel.iloc[i + 1] / panel.iloc[i] - 1.0
        close_i = panel.iloc[i]
        ey: dict[str, float] = {}
        for symbol in panel.columns:
            if not is_member(index, symbol, formation_date):
                continue
            if pd.isna(ret_next.get(symbol)) or pd.isna(close_i.get(symbol)):
                continue
            eps = latest_eps(symbol, formation_ts)
            if eps is None or float(close_i[symbol]) <= 0:
                continue
            ey[symbol] = eps / float(close_i[symbol])
        eligible = list(ey)
        if len(eligible) < 10:
            continue
        ranked = sorted(eligible, key=lambda s: ey[s], reverse=True)
        k = max(1, int(round(0.2 * len(ranked))))
        top = set(ranked[:k])
        val_ret = float(ret_next[list(top)].mean())
        bench_ret = float(ret_next[eligible].mean())
        t_val = traded_fraction(top, prev_val) if prev_val else 1.0
        t_bench = traded_fraction(set(eligible), prev_bench) if prev_bench else 1.0
        cost = cost_bps_side / 10_000.0
        val_returns.append((months[i + 1], val_ret - t_val * cost))
        bench_returns.append((months[i + 1], bench_ret - t_bench * cost))
        turn_val.append(t_val)
        turn_bench.append(t_bench)
        prev_val, prev_bench = top, set(eligible)

    def to_series(rows):
        s = pd.Series({ts: r for ts, r in rows}, dtype=float)
        s.index = pd.to_datetime(s.index)
        return s.sort_index()

    val_s, bench_s = to_series(val_returns), to_series(bench_returns)

    def yearly(s: pd.Series) -> dict:
        return {
            str(int(y)): round(float((1.0 + g).prod() - 1.0), 4) for y, g in s.groupby(s.index.year)
        }

    def subperiod(s: pd.Series, start: str, end: str) -> dict:
        tz = getattr(s.index, "tz", None)
        lo = pd.Timestamp(start, tz=tz) if tz is not None else pd.Timestamp(start)
        hi = pd.Timestamp(end, tz=tz) if tz is not None else pd.Timestamp(end)
        sub = s.loc[lo:hi]
        return _stats(sub) if len(sub) >= 3 else {"months": int(len(sub))}

    excess = val_s - bench_s
    return {
        "cost_bps_per_side": cost_bps_side,
        "symbols_with_bars": len(closes),
        "value_top_quintile_ey": _stats(val_s),
        "benchmark_pit_equal_weight": _stats(bench_s),
        "excess_monthly_mean_pct": round(float(excess.mean()), 6) if len(excess) else None,
        "excess_tstat": round(float(excess.mean() / (excess.std() / np.sqrt(len(excess)))), 3)
        if len(excess) > 3 and excess.std() > 0
        else None,
        "avg_turnover_per_month_value": round(float(np.mean(turn_val)), 4) if turn_val else None,
        "avg_turnover_per_month_benchmark": round(float(np.mean(turn_bench)), 4)
        if turn_bench
        else None,
        "yearly_value_pct": yearly(val_s),
        "yearly_benchmark_pct": yearly(bench_s),
        "subperiods_value": {
            "2016-2019": subperiod(val_s, "2016-01-01", "2019-12-31"),
            "2020-2022": subperiod(val_s, "2020-01-01", "2022-12-31"),
            "2023-end": subperiod(val_s, "2023-01-01", val_s.index[-1].isoformat()),
        },
        "window": {
            "first_return_month": str(val_s.index[0].date()) if len(val_s) else None,
            "last_return_month": str(val_s.index[-1].date()) if len(val_s) else None,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--config-dir", type=Path, default=Path("config"))
    parser.add_argument("--cost-bps", type=float, default=25.0, help="per side")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    result = run(args.data_dir, args.config_dir, args.cost_bps)
    print(json.dumps(result, indent=2, default=str))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
