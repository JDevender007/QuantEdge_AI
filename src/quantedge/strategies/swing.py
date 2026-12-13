"""Swing strategy v1 (daily): trend + momentum pullback continuation, long-only.

Hypothesis: in an established uptrend (close > EMA50), a shallow pullback
toward EMA20 with 20-bar momentum intact and non-extreme RSI/ATR offers a
mean-reversion entry back into the trend. This is a transparent rule
baseline, deliberately NOT the (failed) Phase 5/6 ML signals.
Entry decision at bar t close; execution assumption is next bar open
(Phase 10 engine will own realistic fills).
"""

from __future__ import annotations

import pandas as pd

from quantedge.strategies.base import BaseStrategy, RejectedSignal, Signal


class SwingStrategy(BaseStrategy):
    strategy_id = "swing"
    model_version = "swing_rule_v1"

    def generate_features(self, bars: pd.DataFrame) -> pd.DataFrame:
        if {"ema_50", "ema_20", "momentum_20", "rsi_14", "atr_14", "atr_pct_14"} <= set(
            bars.columns
        ):
            return bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()
        from quantedge.features.feature_pipeline import build_features

        built = build_features(bars, benchmark=None, frequency="1d")
        return built

    def generate_signal(self, features: pd.DataFrame) -> tuple[list[Signal], list[RejectedSignal]]:
        cfg = self.config
        atr_mult = float(cfg.get("atr_stop_mult", 2.0))
        rr = float(cfg.get("reward_risk", 2.0))
        max_hold = int(cfg.get("max_holding_bars", 20))
        mom_min = float(cfg.get("momentum_20_min", 0.02))
        rsi_min = float(cfg.get("rsi_min", 45.0))
        rsi_max = float(cfg.get("rsi_max", 75.0))
        atr_pct_max = float(cfg.get("atr_pct_max", 0.05))

        signals: list[Signal] = []
        rejected: list[RejectedSignal] = []
        df = features.reset_index(drop=True)
        for idx, row in df.iterrows():
            symbol = str(row["symbol"])
            ts = row["timestamp"]
            needed = [
                "close",
                "low",
                "ema_50",
                "ema_20",
                "momentum_20",
                "rsi_14",
                "atr_14",
                "atr_pct_14",
            ]
            if any(pd.isna(row.get(c)) for c in needed):
                continue  # warmup: no signal, no rejection record spam
            close, ema50, ema20 = float(row["close"]), float(row["ema_50"]), float(row["ema_20"])
            # Split-safe momentum when adjusted returns are available (v3+).
            mom20 = row.get("adj_log_ret_20")
            mom20 = (
                float(mom20)
                if mom20 is not None and not pd.isna(mom20)
                else float(row["momentum_20"])
            )
            # v4: indicators are on adjusted series; compare adjusted levels,
            # convert ATR back to raw scale for the executable stop.
            adj_close = row.get("adj_close")
            has_adj = adj_close is not None and not pd.isna(adj_close) and float(adj_close) > 0
            close_cmp = float(adj_close) if has_adj else close
            low_cmp = (
                float(row["low"]) * (close_cmp / close)
                if has_adj and close > 0
                else float(row["low"])
            )
            atr_raw = (
                float(row["atr_14"]) * (close / close_cmp)
                if has_adj and close_cmp > 0
                else float(row["atr_14"])
            )
            reasons = []
            if not close_cmp > ema50:
                reasons.append("close_not_above_ema50")
            if not mom20 > mom_min:
                reasons.append("momentum_20_below_min")
            if not (low_cmp <= ema20 * 1.01 and close_cmp > ema20):
                reasons.append("no_pullback_to_ema20")
            if not (rsi_min <= float(row["rsi_14"]) <= rsi_max):
                reasons.append("rsi_out_of_band")
            if not float(row["atr_pct_14"]) < atr_pct_max:
                reasons.append("atr_pct_too_high")
            if float(row["atr_14"]) <= 0:
                reasons.append("invalid_atr")
            if reasons:
                rejected.append(
                    RejectedSignal(self.strategy_id, symbol, ts, ";".join(reasons), int(idx))
                )
                continue
            entry = close
            stop = entry - atr_mult * atr_raw
            target = entry + rr * (entry - stop)
            # confidence: heuristic rule-component score (never a guarantee)
            conf = 0.6
            if mom20 > 2 * mom_min:
                conf += 0.1
            if rsi_min + 5 <= float(row["rsi_14"]) <= rsi_max - 5:
                conf += 0.1
            signals.append(
                self._signal_with_estimates(
                    symbol=symbol,
                    timestamp=ts,
                    direction=1,
                    entry=entry,
                    stop=stop,
                    target=target,
                    expected_holding_bars=max_hold,
                    confidence=min(conf, 0.9),
                    bar_index=int(idx),
                )
            )
        return signals, rejected
