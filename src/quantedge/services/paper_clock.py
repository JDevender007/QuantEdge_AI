"""Paper clock runner (Phase 13 deployment): bounded or continuous polling.

Each cycle: fetch bars (Yahoo in production CLI, injected fake in tests)
-> process only NEW bars per symbol through the paper service -> health
snapshot -> optional state snapshot save. A symbol with no processed
timestamp yet is PRIMED (ensemble history fed, only its latest bar
processed) - never replayed from bar zero. This matters after a resume
where only some symbols have processed timestamps.

Feed/processing failures are incidents; the clock aborts after
max_consecutive_failures in a row. Ctrl-C stops gracefully and still
writes reports + state.
"""

from __future__ import annotations

import contextlib
import json
import signal
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from quantedge.core.logging import get_logger
from quantedge.monitoring.alerts import evaluate_alerts
from quantedge.services.paper_trading_service import PaperTradingService, bar_is_complete

log = get_logger(__name__)


def _handle_sigterm(_signum, _frame) -> None:
    # Docker stop / supervisor termination: convert to KeyboardInterrupt so
    # the runner finalizes (snapshot + reports) instead of dying abruptly.
    raise KeyboardInterrupt


class PaperClockRunner:
    def __init__(
        self,
        service: PaperTradingService,
        fetcher,
        *,
        interval_seconds: float = 300.0,
        max_cycles: int | None = None,
        snapshot_path: Path | str | None = None,
        save_every_cycles: int = 1,
        max_consecutive_failures: int = 5,
        sleep_fn=time.sleep,
        output_dir: Path | str | None = None,
        now_fn=None,
        shadow_models_dir: Path | str | None = None,
        shadow_path: Path | str | None = None,
    ):
        self.service = service
        self.fetcher = fetcher
        self.interval_seconds = float(interval_seconds)
        self.max_cycles = max_cycles
        self.snapshot_path = Path(snapshot_path) if snapshot_path else None
        self.save_every = max(int(save_every_cycles), 1)
        self.max_consecutive_failures = int(max_consecutive_failures)
        self.sleep_fn = sleep_fn
        self.output_dir = (
            Path(output_dir) if output_dir else service.project_root / "reports" / "paper_trading"
        )
        self.processed_ts: dict[str, pd.Timestamp] = {}
        self._now_fn = now_fn or (lambda: datetime.now(UTC))
        # Shadow signals (Cycle 27): logged only, never orders. Loaded
        # lazily/defensively — a missing artifact disables shadow only.
        self._shadow_model = None
        self._shadow_error: str | None = None
        self._shadow_recorder = None
        self._regime_map: dict = {}
        self._fundamentals_cache: dict = {}
        if shadow_models_dir is not None and shadow_path is not None:
            try:
                from quantedge.research.shadow import (
                    ShadowRecorder,
                    load_latest_barrier_model,
                )

                self._shadow_model, _path = load_latest_barrier_model(shadow_models_dir)
                self._shadow_recorder = ShadowRecorder(shadow_path)
                regime_file = self.service.data_dir / "regimes" / "benchmark_regimes_v1.parquet"
                if regime_file.is_file():
                    regimes = pd.read_parquet(regime_file, engine="pyarrow")
                    self._regime_map = {
                        pd.Timestamp(ts): label
                        for ts, label in zip(
                            regimes["timestamp"], regimes["regime_rule"], strict=True
                        )
                    }
                if self._shadow_model is None:
                    self._shadow_error = "no barrier artifact found"
            except Exception as exc:  # shadow must never break the clock
                self._shadow_model = None
                self._shadow_error = f"{type(exc).__name__}: {exc}"

    # -- snapshot persistence --
    def _save_snapshot(self) -> None:
        if not self.snapshot_path:
            return
        state = {
            "saved_at": datetime.now(UTC).isoformat(),
            "service": self.service.snapshot_state(),
            "processed_ts": {s: str(t) for s, t in self.processed_ts.items()},
        }
        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        self.snapshot_path.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")

    def restore_snapshot_if_exists(self) -> bool:
        if not self.snapshot_path or not self.snapshot_path.is_file():
            return False
        state = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
        self.service.restore_state(state["service"])
        self.processed_ts = {
            s: pd.Timestamp(t) for s, t in (state.get("processed_ts") or {}).items()
        }
        return True

    def _append_cycle_line(self, run_id: str, entry: dict) -> None:
        """Durable per-cycle evidence during continuous runs (the session
        report is only written when the run ends, which may be weeks)."""
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            path = self.output_dir / f"paper_clock_{run_id}_cycles.jsonl"
            with path.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps({"timestamp": datetime.now(UTC).isoformat(), **entry}, default=str)
                    + "\n"
                )
        except OSError as exc:  # never crash the clock on journal IO
            log.warning("cycle journal append failed: %s", exc)

    def _fundamentals_for(self, symbol: str):
        if symbol in self._fundamentals_cache:
            return self._fundamentals_cache[symbol]
        path = (
            self.service.data_dir
            / "features"
            / f"{symbol.replace('^', 'IDX_')}_1d_fundamentals_v1.parquet"
        )
        frame = pd.read_parquet(path, engine="pyarrow") if path.is_file() else None
        self._fundamentals_cache[symbol] = frame
        return frame

    def _shadow_signals(self, features_cache: dict, now) -> int:
        """Evaluate shadow signals on each symbol's latest COMPLETE bar.

        Returns count recorded. Shadow records never create orders.
        """
        if self._shadow_model is None or self._shadow_recorder is None:
            return 0
        from quantedge.fundamentals.features import FUNDAMENTAL_FEATURE_COLUMNS
        from quantedge.research.shadow import evaluate_shadow

        count = 0
        feature_names_attr = getattr(self._shadow_model, "feature_names_in_", None)
        feature_names = (
            [str(c) for c in feature_names_attr] if feature_names_attr is not None else []
        )
        for symbol, feats in features_cache.items():
            if not len(feats):
                continue
            complete_idx = [
                i for i, ts in enumerate(feats["timestamp"]) if bar_is_complete(ts, now)
            ]
            if not complete_idx:
                continue
            idx = complete_idx[-1]
            ts = pd.Timestamp(feats["timestamp"].iloc[idx])
            regime = self._regime_map.get(ts)
            if regime != "HIGH_VOLATILITY":
                continue
            row = feats.iloc[[idx]].copy()
            fund = self._fundamentals_for(symbol)
            if fund is not None and len(fund):
                match = fund[pd.to_datetime(fund["timestamp"]) == ts]
                if len(match):
                    for col in FUNDAMENTAL_FEATURE_COLUMNS:
                        if col in match.columns:
                            row[col] = float(match[col].iloc[0])
            if feature_names:
                row = row.reindex(columns=feature_names, fill_value=np.nan)
            try:
                record = evaluate_shadow(self._shadow_model, row, regime, symbol)
            except Exception as exc:  # shadow must never break the clock
                log.warning("shadow evaluation failed for %s: %s", symbol, exc)
                continue
            if record is not None:
                record["bar_timestamp"] = str(ts)
                record["close"] = float(feats["close"].iloc[idx])
                self._shadow_recorder.append(record)
                count += 1
        return count

    # -- per-cycle processing --
    def _collect_events(self, fetched: dict) -> tuple[list[tuple], dict[str, pd.DataFrame]]:
        """Prime unseen symbols (latest bar only) + collect new bars for seen ones.

        Returns (events[(ts, symbol, idx)], features_cache). Ensemble
        providers are fed all prior bars (history only, signals discarded)
        for unseen symbols so their sequence state is warm.
        """
        events: list[tuple] = []
        features_cache: dict[str, pd.DataFrame] = {}
        now = self._now_fn()
        for symbol, bars in fetched.items():
            frame = bars.sort_values("timestamp", kind="stable").reset_index(drop=True)
            feats = self.service._build_features(frame)
            features_cache[symbol] = feats
            if not len(feats):
                continue
            # Only COMPLETE daily bars are processed (cycle 10): today's
            # in-progress bar is skipped until session close, and
            # processed_ts never advances past an incomplete bar.
            complete_idx = [
                i for i, ts in enumerate(feats["timestamp"]) if bar_is_complete(ts, now)
            ]
            if not complete_idx:
                continue
            if symbol not in self.processed_ts:
                if self.service.ensemble_provider is not None:
                    last_idx = complete_idx[-1]
                    for j in range(last_idx):
                        self.service.ensemble_provider.signals_at(feats, j)  # history only
                last_idx = complete_idx[-1]
                events.append((pd.Timestamp(feats["timestamp"].iloc[last_idx]), symbol, last_idx))
            else:
                last_ts = self.processed_ts[symbol]
                for idx in complete_idx:
                    ts = pd.Timestamp(feats["timestamp"].iloc[idx])
                    if ts > last_ts:
                        events.append((ts, symbol, idx))
            latest_complete = pd.Timestamp(feats["timestamp"].iloc[complete_idx[-1]])
            if symbol not in self.processed_ts or latest_complete > self.processed_ts[symbol]:
                self.processed_ts[symbol] = latest_complete
        return sorted(events), features_cache

    def run(self) -> dict:
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        cycle_reports: list[dict] = []
        consecutive_failures = 0
        status = "completed"
        cycle = 0
        previous_sigterm = None
        try:
            previous_sigterm = signal.signal(signal.SIGTERM, _handle_sigterm)
        except (ValueError, OSError, AttributeError):
            previous_sigterm = None
        try:
            while self.max_cycles is None or cycle < self.max_cycles:
                try:
                    fetched = self.fetcher(self.service.symbols)
                    self.service._last_fetch_ok = True
                    self.service._last_fetch_error = None
                    events, features_cache = self._collect_events(fetched)
                    for _ts, symbol, idx in events:
                        self.service._process_bar(symbol, features_cache[symbol], idx)
                    bars_processed = len(events)
                except Exception as exc:  # feed or processing failure: incident, no crash
                    consecutive_failures += 1
                    self.service._last_fetch_ok = False
                    self.service._last_fetch_error = f"{type(exc).__name__}: {exc}"
                    self.service.record_incident(
                        "clock_cycle_error",
                        {"cycle": cycle, "error": self.service._last_fetch_error},
                    )
                    error_entry = {
                        "cycle": cycle,
                        "status": "cycle_error",
                        "health": self.service.health(),
                    }
                    cycle_reports.append(error_entry)
                    self._append_cycle_line(run_id, error_entry)
                    if consecutive_failures >= self.max_consecutive_failures:
                        status = "aborted_feed_failures"
                        break
                    cycle += 1
                    if self.max_cycles is not None and cycle >= self.max_cycles:
                        break
                    self.sleep_fn(self.interval_seconds)
                    continue

                consecutive_failures = 0
                health = self.service.health()
                alerts = evaluate_alerts(
                    {"status": "fail" if health["kill_switch"]["active"] else "ok", "checks": []}
                )
                shadow_n = self._shadow_signals(features_cache, self._now_fn())
                ok_entry = {
                    "cycle": cycle,
                    "status": "ok",
                    "bars_processed": int(bars_processed),
                    "health": health,
                    "alerts": alerts,
                    "kill_switch_active": bool(health["kill_switch"]["active"]),
                    "shadow_signals": int(shadow_n),
                    "shadow_status": (
                        "active"
                        if self._shadow_model is not None
                        else (
                            f"inactive:{self._shadow_error}" if self._shadow_error else "disabled"
                        )
                    ),
                }
                cycle_reports.append(ok_entry)
                self._append_cycle_line(run_id, ok_entry)
                if (cycle + 1) % self.save_every == 0:
                    self._save_snapshot()
                cycle += 1
                if self.max_cycles is not None and cycle >= self.max_cycles:
                    break
                self.sleep_fn(self.interval_seconds)
        except KeyboardInterrupt:
            status = "stopped_by_user"
            self.service.record_incident("clock_stopped_by_user", {"cycles_completed": cycle})

        if previous_sigterm is not None:
            with contextlib.suppress(ValueError, OSError, AttributeError):
                signal.signal(signal.SIGTERM, previous_sigterm)
        self._save_snapshot()
        outputs = self.service.write_outputs(self.output_dir, f"clock_{run_id}")
        cycles_path = self.output_dir / f"paper_clock_{run_id}_cycles.jsonl"
        if cycles_path.is_file():
            outputs["cycles_journal"] = str(cycles_path)
        self.service.record_incident("clock_sessions_finished", {"status": status, "cycles": cycle})
        return {
            "run_id": run_id,
            "status": status,
            "cycles_completed": int(cycle),
            "cycle_reports": cycle_reports,
            "outputs": {k: v for k, v in outputs.items() if k != "report"},
            "summary": {
                k: outputs["report"][k]
                for k in (
                    "strategy_id",
                    "equity_inr",
                    "total_return_pct",
                    "closed_trades",
                    "realized_pnl_inr",
                )
            },
            "health": self.service.health(),
            "snapshot_path": str(self.snapshot_path) if self.snapshot_path else None,
        }
