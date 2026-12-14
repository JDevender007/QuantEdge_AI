"""PEAD gap-up continuation (cycle 28 research probe; pivot from swing_rule_v1).

Hypothesis (earnings_drift / information mechanism): when results the market
likes hit the tape, the stock gaps up at the first session where the news can
be reflected. If the gap is REAL - it holds through the close, comes on volume,
and happens inside an established uptrend - price continues to drift over the
next few sessions.

Event source: official NSE financial-result announcement timestamps
(data/external/fundamentals_announcement_dates.parquet, built by
quantedge.fundamentals.nse_filings). Point-in-time by construction: only
`announced_at` is used, never the result content, so no fundamentals leakage.

Timing: an announcement is "reflected" in the first bar whose session opens at
or after `announced_at` (announced during/after session D -> bar D+1; announced
pre-open on day D -> bar D). Entry decision at that effective bar's close;
execution is next bar open (the Phase 10 engine owns fills). Exits: % stop,
R:R target, time stop.

Spec notes (pivot ticket `..._earnings_drift_pead_*.yaml`):
- `close_above_gap_day_high` is ambiguous as written (a close can never exceed
  its own bar's high). Interpreted as: effective bar CLOSE > PRIOR bar's HIGH,
  i.e. the gap held through the session.
- research only: `enabled: false` and the risk engine returns
  `strategy_disabled` for it unless an offline `--research-override` is passed.
"""

from __future__ import annotations

import pandas as pd

from quantedge.strategies.base import BaseStrategy, RejectedSignal, Signal


class PeadStrategy(BaseStrategy):
    strategy_id = "pead"
    model_version = "pead_gap_v1"

    def __init__(self, config: dict | None = None, announcements: pd.DataFrame | None = None):
        super().__init__(config)
        # DataFrame[symbol, period_end, announced_at] or None (no events => no signals)
        self.announcements = announcements

    # ---------------------------------------------------------------- features
    def generate_features(self, bars: pd.DataFrame) -> pd.DataFrame:
        df = bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()
        df["sma_50"] = df["close"].rolling(50, min_periods=50).mean()
        df["sma_200"] = df["close"].rolling(200, min_periods=200).mean()
        # prior-50-bar average volume (shifted: excludes the event bar itself)
        df["vol_ma_50"] = df["volume"].rolling(50, min_periods=50).mean().shift(1)
        df["pead_event"] = False
        df["pead_gap"] = float("nan")
        df["pead_prior_high"] = float("nan")

        if self.announcements is None or df.empty or "symbol" not in df.columns:
            return df
        symbol = str(df["symbol"].iloc[0])
        ann = self.announcements
        sym = ann.loc[ann["symbol"] == symbol, ["announced_at"]].dropna()
        if sym.empty:
            return df
        sym = sym.sort_values("announced_at")
        # forward merge: each announcement -> first bar opening at/after it
        matched = pd.merge_asof(
            sym,
            df[["timestamp"]],
            left_on="announced_at",
            right_on="timestamp",
            direction="forward",
        )
        idx_by_ts = {ts: i for i, ts in enumerate(df["timestamp"])}
        for ts in matched["timestamp"]:
            if pd.isna(ts):
                continue
            i = idx_by_ts.get(ts)
            if i is None or i == 0:
                continue  # no prior bar => cannot measure a gap
            prev_close = float(df["close"].iloc[i - 1])
            if prev_close <= 0:
                continue
            # one signal per bar even if two announcements land in the same
            # session (gap/prior_high depend only on the bar, so re-assigning
            # is harmless)
            gap = float(df["open"].iloc[i]) / prev_close - 1.0
            df.at[i, "pead_event"] = True
            df.at[i, "pead_gap"] = gap
            df.at[i, "pead_prior_high"] = float(df["high"].iloc[i - 1])
        return df

    # ----------------------------------------------------------------- signals
    def generate_signal(self, features: pd.DataFrame) -> tuple[list[Signal], list[RejectedSignal]]:
        cfg = self.config
        gap_min = float(cfg.get("gap_up_min_pct", 0.02))
        vol_mult = float(cfg.get("volume_mult", 2.0))
        stop_pct = float(cfg.get("stop_loss_pct", 0.06))
        rr = float(cfg.get("reward_risk", 2.5))
        max_hold = int(cfg.get("max_holding_bars", 7))
        confidence = float(cfg.get("confidence", 0.6))

        signals: list[Signal] = []
        rejected: list[RejectedSignal] = []
        df = features.reset_index(drop=True)
        needed = [
            "open",
            "close",
            "high",
            "sma_50",
            "sma_200",
            "vol_ma_50",
            "pead_gap",
            "pead_prior_high",
        ]

        for idx, row in df.iterrows():
            if not bool(row.get("pead_event", False)):
                continue
            symbol = str(row["symbol"])
            ts = row["timestamp"]
            if any(pd.isna(row.get(c)) for c in needed):
                continue  # warmup (sma_200 / vol_ma_50): silent, no rejection spam

            gap = float(row["pead_gap"])
            close = float(row["close"])
            sma50, sma200 = float(row["sma_50"]), float(row["sma_200"])
            vol, vol_ma = float(row["volume"]), float(row["vol_ma_50"])

            if gap < gap_min:
                rejected.append(RejectedSignal(self.strategy_id, symbol, ts, "gap_too_small"))
                continue
            if not close > float(row["pead_prior_high"]):
                rejected.append(RejectedSignal(self.strategy_id, symbol, ts, "gap_not_held"))
                continue
            if not vol > vol_mult * vol_ma:
                rejected.append(
                    RejectedSignal(self.strategy_id, symbol, ts, "volume_below_threshold")
                )
                continue
            if not (close > sma200 and close > sma50 and sma50 > sma200):
                rejected.append(RejectedSignal(self.strategy_id, symbol, ts, "trend_filter_failed"))
                continue

            entry = close  # decision price; engine fills next bar open
            stop = entry * (1.0 - stop_pct)
            target = entry * (1.0 + rr * stop_pct)
            signals.append(
                self._signal_with_estimates(
                    symbol=symbol,
                    timestamp=ts,
                    direction=1,
                    entry=entry,
                    stop=stop,
                    target=target,
                    expected_holding_bars=max_hold,
                    confidence=confidence,
                    bar_index=int(idx),
                )
            )
        return signals, rejected
