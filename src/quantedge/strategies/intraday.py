"""Intraday strategy v1 (5-minute): opening-range breakout with VWAP/EMA trend.

One candidate entry per symbol per day (first qualifying breakout).
No entries at/after the configured cutoff; simulator forces exit at the
configured time. Incomplete (forming) candles are never used: signals
are generated only on completed bars from the dataset.
"""

from __future__ import annotations

from datetime import time as dtime
from zoneinfo import ZoneInfo

import pandas as pd

from quantedge.strategies.base import BaseStrategy, RejectedSignal, Signal

IST = ZoneInfo("Asia/Kolkata")


def _parse_hhmm(value: str) -> dtime:
    h, m = str(value).split(":")
    return dtime(int(h), int(m))


class IntradayStrategy(BaseStrategy):
    strategy_id = "intraday"
    model_version = "intraday_orb_v1"

    def generate_features(self, bars: pd.DataFrame) -> pd.DataFrame:
        from quantedge.features.technical_features import atr_wilder, ema, rsi

        df = bars.sort_values("timestamp", kind="stable").reset_index(drop=True).copy()
        close = df["close"].astype(float)
        df["ema_9"] = ema(close, 9)
        df["ema_20"] = ema(close, 20)
        df["rsi_14"] = rsi(close, 14)
        df["atr_14"] = atr_wilder(df, 14)
        # session VWAP (per IST day cumulative typical-price VWAP)
        typical = (df["high"].astype(float) + df["low"].astype(float) + close) / 3
        volume = df["volume"].astype(float)
        local = pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(IST)
        df["ist_date"] = local.dt.date
        df["ist_time"] = local.dt.time
        pv = (typical * volume).groupby(df["ist_date"]).cumsum()
        vv = volume.groupby(df["ist_date"]).cumsum()
        df["vwap_session"] = (pv / vv).where(vv > 0)
        # opening range: first `opening_range_minutes` from 09:15 IST session start
        or_minutes = int(self.config.get("opening_range_minutes", 30))

        def _in_or(t):
            secs = (t.hour * 3600 + t.minute * 60 + t.second) - (9 * 3600 + 15 * 60)
            return 0 <= secs < or_minutes * 60

        in_or = df["ist_time"].apply(_in_or)
        or_stats = df[in_or].groupby("ist_date").agg(or_high=("high", "max"), or_low=("low", "min"))
        df = df.merge(or_stats, left_on="ist_date", right_index=True, how="left")
        df["or_complete"] = ~in_or
        vol_mean = df["volume"].astype(float).rolling(20, min_periods=20).mean().shift(1)
        df["relative_volume_20"] = df["volume"].astype(float) / vol_mean.replace(0, pd.NA)
        return df

    def generate_signal(self, features: pd.DataFrame) -> tuple[list[Signal], list[RejectedSignal]]:
        cfg = self.config
        cutoff = _parse_hhmm(str(cfg.get("entry_cutoff", "14:30")))
        rel_min = float(cfg.get("relative_volume_min", 1.0))
        stop_mult = float(cfg.get("stop_atr_mult", 1.5))
        rr = float(cfg.get("reward_risk", 2.0))

        signals: list[Signal] = []
        rejected: list[RejectedSignal] = []
        df = features.reset_index(drop=True)
        signaled_days: set[tuple[str, object]] = set()
        for idx, row in df.iterrows():
            needed = [
                "close",
                "or_high",
                "or_low",
                "vwap_session",
                "ema_9",
                "ema_20",
                "atr_14",
                "relative_volume_20",
            ]
            if any(pd.isna(row.get(c)) for c in needed) or not bool(row.get("or_complete", False)):
                continue
            symbol = str(row["symbol"])
            day_key = (symbol, row["ist_date"])
            if day_key in signaled_days:
                continue
            t = row["ist_time"]
            reasons = []
            if not float(row["close"]) > float(row["or_high"]):
                reasons.append("no_or_breakout")
            if not float(row["close"]) > float(row["vwap_session"]):
                reasons.append("below_vwap")
            if not float(row["ema_9"]) > float(row["ema_20"]):
                reasons.append("ema9_not_above_ema20")
            if not float(row["relative_volume_20"]) >= rel_min:
                reasons.append("relative_volume_below_min")
            if t >= cutoff:
                reasons.append("past_entry_cutoff")
            if reasons:
                rejected.append(
                    RejectedSignal(
                        self.strategy_id, symbol, row["timestamp"], ";".join(reasons), int(idx)
                    )
                )
                continue
            entry = float(row["close"])
            stop = min(entry - stop_mult * float(row["atr_14"]), float(row["or_low"]))
            if stop >= entry:
                rejected.append(
                    RejectedSignal(
                        self.strategy_id,
                        symbol,
                        row["timestamp"],
                        "invalid_stop_after_or_low",
                        int(idx),
                    )
                )
                continue
            target = entry + rr * (entry - stop)
            signals.append(
                self._signal_with_estimates(
                    symbol=symbol,
                    timestamp=row["timestamp"],
                    direction=1,
                    entry=entry,
                    stop=stop,
                    target=target,
                    expected_holding_bars=75,
                    confidence=0.6,
                    bar_index=int(idx),
                )
            )
            signaled_days.add(day_key)
        return signals, rejected
