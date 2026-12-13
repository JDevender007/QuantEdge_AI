"""Positional strategy v1 (daily): long-horizon trend/momentum, long-only.

Disabled by default (config + risk config). Research evaluation requires
an explicit override in the runner. No fundamental/quality claims: the
fundamentals pipeline does not exist yet, so v1 uses price trend +
60-bar momentum + benchmark relative strength only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from quantedge.strategies.base import BaseStrategy, RejectedSignal, Signal


class PositionalStrategy(BaseStrategy):
    strategy_id = "positional"
    model_version = "positional_rule_v1"

    def __init__(self, config: dict | None = None, benchmark: pd.DataFrame | None = None):
        super().__init__(config)
        self._benchmark = benchmark

    def generate_features(self, bars: pd.DataFrame) -> pd.DataFrame:
        from quantedge.features.feature_pipeline import build_features

        df = bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()
        if not {"ema_100", "momentum_60"} <= set(df.columns):
            df = build_features(df, benchmark=self._benchmark, frequency="1d")
        close = df["close"].astype(float)
        # Split-safe trend/momentum from adjusted close when available;
        # execution prices themselves stay raw (entry_ref) in signals.
        adj_series = (
            df["adj_close"].astype(float).fillna(close) if "adj_close" in df.columns else close
        )
        df["adj_close_cmp"] = adj_series
        df["momentum_60"] = adj_series / adj_series.shift(60) - 1.0
        df["ema_100"] = adj_series.ewm(span=100, adjust=False, min_periods=100).mean()
        # Preserve point-in-time fundamental columns if the caller merged them in.
        fund_cols = [c for c in self.__class__.__dict__.get("_fund_cols", [])]
        if not fund_cols:
            from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS

            fund_cols = [c for c in FUNDAMENTAL_FEATURE_COLUMNS if c in bars.columns]
        if fund_cols:
            df = df.merge(
                bars.sort_values("timestamp", kind="stable")[
                    ["timestamp"] + fund_cols
                ].drop_duplicates(subset="timestamp"),
                on="timestamp",
                how="left",
            )
        if self._benchmark is not None and not self._benchmark.empty:
            bench = self._benchmark.sort_values("timestamp").drop_duplicates("timestamp")
            bench_close = (
                bench.set_index("timestamp")["close"].reindex(df["timestamp"]).to_numpy(dtype=float)
            )
            bench_mom60 = pd.Series(bench_close).pct_change(60).to_numpy()
            df["relative_strength_60"] = df["momentum_60"].to_numpy(dtype=float) - bench_mom60
        else:
            df["relative_strength_60"] = np.nan
        return df

    def generate_signal(self, features: pd.DataFrame) -> tuple[list[Signal], list[RejectedSignal]]:
        cfg = self.config
        atr_mult = float(cfg.get("atr_stop_mult", 3.0))
        rr = float(cfg.get("reward_risk", 3.0))
        max_hold = int(cfg.get("max_holding_bars", 60))
        mom_min = float(cfg.get("momentum_60_min", 0.05))
        atr_pct_max = float(cfg.get("atr_pct_max", 0.04))

        signals: list[Signal] = []
        rejected: list[RejectedSignal] = []
        df = features.reset_index(drop=True)
        for idx, row in df.iterrows():
            needed = ["close", "ema_100", "momentum_60", "atr_14", "atr_pct_14"]
            if any(pd.isna(row.get(c)) for c in needed):
                continue
            close = float(row["close"])
            close_cmp = row.get("adj_close_cmp")
            close_cmp = (
                float(close_cmp) if close_cmp is not None and not pd.isna(close_cmp) else close
            )
            reasons = []
            if not close_cmp > float(row["ema_100"]):
                reasons.append("close_not_above_ema100")
            if not float(row["momentum_60"]) > mom_min:
                reasons.append("momentum_60_below_min")
            rs = row.get("relative_strength_60")
            if rs is not None and not pd.isna(rs) and float(rs) <= 0:
                reasons.append("relative_strength_60_nonpositive")
            if not float(row["atr_pct_14"]) < atr_pct_max:
                reasons.append("atr_pct_too_high")
            # Fundamental quality filter (only when PIT fund columns are present):
            # avoid buying into loss-making / collapsing quarters.
            net_margin_q = row.get("fund_net_margin_q")
            if net_margin_q is not None and not pd.isna(net_margin_q) and float(net_margin_q) <= 0:
                reasons.append("fund_net_margin_nonpositive")
            sales_g_q = row.get("fund_sales_growth_yoy_q")
            if sales_g_q is not None and not pd.isna(sales_g_q) and float(sales_g_q) < -0.20:
                reasons.append("fund_sales_collapse")
            if reasons:
                rejected.append(
                    RejectedSignal(
                        self.strategy_id,
                        str(row["symbol"]),
                        row["timestamp"],
                        ";".join(reasons),
                        int(idx),
                    )
                )
                continue
            entry = close
            # ATR from adjusted series -> convert to raw scale for the stop.
            atr_raw = (
                float(row["atr_14"]) * (close / close_cmp)
                if close_cmp > 0
                else float(row["atr_14"])
            )
            stop = entry - atr_mult * atr_raw
            target = entry + rr * (entry - stop)
            signals.append(
                self._signal_with_estimates(
                    symbol=str(row["symbol"]),
                    timestamp=row["timestamp"],
                    direction=1,
                    entry=entry,
                    stop=stop,
                    target=target,
                    expected_holding_bars=max_hold,
                    confidence=0.65,
                    bar_index=int(idx),
                )
            )
        return signals, rejected
