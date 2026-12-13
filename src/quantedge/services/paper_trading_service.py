"""Paper trading service (Phase 11): replay + live-cycle drivers.

Signal sources:
- rule: the Phase 9 strategy classes generate signals bar-by-bar.
- ensemble: Phase 8 EnsembleSignalProvider (approved-model path).

The service is deliberately bounded: `run_replay` processes a finite
historical frame; `run_live_cycles` polls an injected fetcher a fixed
number of cycles. A production daemon/scheduler is deployment work
(Phase 13), not hidden inside this class.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from quantedge.backtesting.cost_model import CostConfig, load_cost_config
from quantedge.core.config import load_settings
from quantedge.core.logging import get_logger
from quantedge.execution.order_manager import OrderManager
from quantedge.execution.paper_broker import PaperBroker
from quantedge.execution.reconciliation import reconcile
from quantedge.risk.engine import RiskContext, RiskEngine
from quantedge.strategies.config import load_strategy_config
from quantedge.strategies.runner import _instantiate

IST = ZoneInfo("Asia/Kolkata")
log = get_logger(__name__)

# Canonical daily bars are timestamped at session open (09:15 IST = 03:45 UTC)
# and the session runs 6h15m (to 15:30 IST). A bar whose session has not
# ended yet is INCOMPLETE: its close is a partial-day value. Live drivers
# must never process it (backtests only see completed bars) — doing so
# would generate signals on partial data and, by advancing processed_ts,
# never re-evaluate the completed bar. (Cycle 10.)
SESSION_LENGTH = timedelta(hours=6, minutes=15)


def bar_is_complete(ts, now) -> bool:
    """True when the daily bar stamped `ts` (session open) has ended by `now`."""
    ts = pd.Timestamp(ts)
    now = pd.Timestamp(now)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    if now.tzinfo is None:
        now = now.tz_localize("UTC")
    return bool(now >= ts + SESSION_LENGTH)


class PaperTradingService:
    def __init__(
        self,
        *,
        project_root: Path,
        data_dir: Path | str,
        config_dir: Path | str,
        symbols: list[str],
        strategy_id: str = "swing",
        capital_inr: float = 100_000.0,
        mode: str = "delivery",
        signal_source: str = "rule",
        research_override: bool = False,
    ):
        self.project_root = Path(project_root)
        self.data_dir = Path(data_dir)
        self.config_dir = Path(config_dir)
        self.symbols = list(symbols)
        self.strategy_id = strategy_id
        self.mode = mode
        self.signal_source = signal_source
        self.research_override = research_override

        self.strategy_config = load_strategy_config(config_dir, strategy_id)
        self.strategy = _instantiate(strategy_id, self.strategy_config, self.data_dir)
        self.cost_config: CostConfig = load_cost_config(config_dir)
        settings = load_settings(config_dir)
        self.risk_engine = RiskEngine(risk_config=settings.risk)
        self.broker = PaperBroker(capital_inr, self.cost_config, mode=mode)
        self.manager = OrderManager(
            self.broker,
            self.risk_engine,
            trailing_start_r=self.strategy_config.get("trailing_start_r"),
            trailing_atr_mult=float(self.strategy_config.get("trailing_atr_mult", 2.0)),
        )
        self.ensemble_provider = None
        if signal_source == "ensemble":
            from quantedge.services.model_inference import EnsembleSignalProvider

            self.ensemble_provider = EnsembleSignalProvider(
                self.project_root,
                self.data_dir,
                self.symbols,
                stop_atr_mult=float(self.strategy_config.get("atr_stop_mult", 2.0)),
                reward_risk=float(self.strategy_config.get("reward_risk", 2.0)),
                max_holding_bars=int(self.strategy_config.get("max_holding_bars", 20)),
            )
        elif signal_source != "rule":
            raise ValueError(f"Unknown signal_source {signal_source!r}; expected rule|ensemble")

        self.journal: list[dict] = []
        self.incidents: list[dict] = []
        self.equity_rows: list[dict] = []
        self.last_closes: dict[str, float] = {}
        self._current_date = None
        self._current_week = None
        self._day_start_equity = float(capital_inr)
        self._week_start_equity = float(capital_inr)
        self._kill_handled = False
        self._last_fetch_ok = True
        self._last_fetch_error: str | None = None
        self._capital = float(capital_inr)

    # ---------- helpers ----------
    def _record(self, kind: str, ts, symbol: str, detail: dict) -> None:
        self.journal.append({"timestamp": str(ts), "type": kind, "symbol": symbol, **detail})

    def record_incident(self, kind: str, detail: dict, ts=None) -> None:
        incident = {"timestamp": str(ts or datetime.now(UTC)), "type": kind, **detail}
        self.incidents.append(incident)
        self.journal.append(
            {"timestamp": incident["timestamp"], "type": "INCIDENT", "kind": kind, **detail}
        )
        log.warning("paper incident %s: %s", kind, detail)

    def health(self) -> dict:
        balance = self.broker.get_balance(self.last_closes)
        return {
            "broker_connected": bool(self.broker.connected),
            "kill_switch": self.risk_engine.kill_switch.status(),
            "data_feed_ok": bool(self._last_fetch_ok),
            "data_feed_error": self._last_fetch_error,
            "open_positions": len(self.broker.positions),
            "pending_orders": len(self.broker.get_orders("PENDING"))
            + len(self.broker.get_orders("PARTIALLY_FILLED")),
            "equity_inr": balance["equity_inr"],
            "cash_inr": balance["cash_inr"],
        }

    def trip_kill_switch(self, reason: str) -> int:
        self.risk_engine.trip_kill_switch(reason)
        cancelled = self.manager.cancel_all_pending(reason="kill_switch")
        self._kill_handled = True
        self.record_incident(
            "kill_switch_tripped", {"reason": reason, "pending_cancelled": cancelled}
        )
        return cancelled

    def _signals_at(self, symbol: str, features: pd.DataFrame, idx: int) -> list:
        if self.signal_source == "ensemble":
            return self.ensemble_provider.signals_at(features, idx)
        sliced = features.iloc[: idx + 1]
        signals, _rej = self.strategy.generate_signal(sliced)
        return [s for s in signals if s.bar_index == idx]

    def _process_bar(self, symbol: str, features: pd.DataFrame, idx: int) -> None:
        row = features.iloc[idx]
        ts = pd.Timestamp(row["timestamp"])
        local_date = ts.tz_convert(IST).date()
        week_key = local_date.isocalendar()[:2]
        if local_date != self._current_date:
            self._current_date = local_date
            self._day_start_equity = self.broker.get_balance(self.last_closes)["equity_inr"]
        if week_key != self._current_week:
            self._current_week = week_key
            self._week_start_equity = self.broker.get_balance(self.last_closes)["equity_inr"]

        bar = {
            "timestamp": ts,
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": row.get("volume"),
        }
        for event in self.broker.on_bar(symbol, bar):
            self._record(event["type"], ts, symbol, event)
        for event in self.manager.on_bar(symbol, bar, feature_row=row):
            self._record(event["type"], ts, symbol, event)

        if self.mode == "intraday":
            ist_time = ts.tz_convert(IST).time()
            from datetime import time as dtime

            forced = dtime.fromisoformat(str(self.strategy_config.get("forced_exit", "15:15")))
            if ist_time >= forced and symbol in self.broker.positions:
                event = self.manager.force_exit(symbol, float(row["close"]), ts)
                if event:
                    self._record("FORCED_EXIT", ts, symbol, event)

        self.last_closes[symbol] = float(row["close"])
        self.broker.set_last_price(symbol, float(row["close"]))

        for signal in self._signals_at(symbol, features, idx):
            balance = self.broker.get_balance(self.last_closes)
            prev_close = float(features["close"].iloc[idx - 1]) if idx > 0 else None
            context = RiskContext(
                timestamp=ts.to_pydatetime(),
                equity_inr=balance["equity_inr"],
                cash_inr=self.broker.cash_inr,
                open_positions={
                    s: {"quantity": abs(p.quantity), "entry_price": p.avg_price}
                    for s, p in self.broker.positions.items()
                },
                pending_symbols=frozenset(
                    o.symbol
                    for o in self.broker.get_orders()
                    if o.status in ("PENDING", "PARTIALLY_FILLED")
                ),
                daily_pnl_inr=balance["equity_inr"] - self._day_start_equity,
                day_start_equity_inr=self._day_start_equity,
                weekly_pnl_inr=balance["equity_inr"] - self._week_start_equity,
                week_start_equity_inr=self._week_start_equity,
                gross_exposure_inr=self.broker.gross_exposure_inr(self.last_closes)
                if hasattr(self.broker, "gross_exposure_inr")
                else sum(
                    abs(p.quantity) * self.last_closes.get(s, p.avg_price)
                    for s, p in self.broker.positions.items()
                ),
                last_bar_timestamp=ts.to_pydatetime(),
                prev_close=prev_close,
                mode=self.mode,
                model_approved=True,
                research_override=self.research_override,
                data_fresh=self._last_fetch_ok,
                broker_connected=self.broker.connected,
            )
            result = self.manager.submit_signal(signal, context)
            self._record(
                "SIGNAL_SUBMITTED" if result.get("submitted") else "SIGNAL_REJECTED",
                ts,
                symbol,
                {
                    "client_order_id": result.get("client_order_id"),
                    "reasons": list(result["decision"].reasons) if result.get("decision") else [],
                },
            )
            if "broker_error" in result:
                self.record_incident(
                    "broker_disconnected_on_submit",
                    {"symbol": symbol, "error": result["broker_error"]},
                    ts=ts,
                )
            if self.risk_engine.kill_switch.active and not self._kill_handled:
                self.trip_kill_switch(self.risk_engine.kill_switch.trigger_reason or "kill_switch")

        balance = self.broker.get_balance(self.last_closes)
        self.equity_rows.append(
            {
                "timestamp": str(ts),
                "symbol": symbol,
                "equity_inr": balance["equity_inr"],
                "cash_inr": balance["cash_inr"],
                "open_positions": len(self.broker.positions),
            }
        )

    def _build_features(self, bars: pd.DataFrame) -> pd.DataFrame:
        if self.signal_source == "ensemble" and self.ensemble_provider is not None:
            return self.ensemble_provider.build_features(bars)
        return self.strategy.generate_features(bars)

    # ---------- drivers ----------
    def run_replay(
        self, bars_by_symbol: dict[str, pd.DataFrame], max_bars_per_symbol: int | None = None
    ) -> dict:
        features_by_symbol: dict[str, pd.DataFrame] = {}
        for symbol, bars in bars_by_symbol.items():
            frame = bars.sort_values("timestamp", kind="stable").reset_index(drop=True)
            if max_bars_per_symbol is not None and len(frame) > max_bars_per_symbol:
                frame = frame.tail(max_bars_per_symbol).reset_index(drop=True)
            features_by_symbol[symbol] = self._build_features(frame)
        timeline: list[tuple] = []
        for symbol, feats in features_by_symbol.items():
            for idx, ts in enumerate(feats["timestamp"]):
                timeline.append((pd.Timestamp(ts), symbol, idx))
        for _ts, symbol, idx in sorted(timeline):
            self._process_bar(symbol, features_by_symbol[symbol], idx)
        return self.generate_report()

    def run_live_cycles(self, fetcher, cycles: int = 1, now_fn=None) -> list[dict]:
        """fetcher(symbols) -> {symbol: raw bars DataFrame}. Stateful across cycles.

        Only COMPLETE daily bars are processed (see bar_is_complete): the
        in-progress bar of the current session is skipped until close.
        """
        now_fn = now_fn or (lambda: datetime.now(UTC))
        cycle_reports = []
        processed_ts: dict[str, object] = {}
        primed = False
        for cycle in range(cycles):
            try:
                fetched = fetcher(self.symbols)
                self._last_fetch_ok = True
                self._last_fetch_error = None
            except Exception as exc:  # feed interruption: record, skip cycle, never crash
                self._last_fetch_ok = False
                self._last_fetch_error = f"{type(exc).__name__}: {exc}"
                self.record_incident(
                    "feed_interruption", {"cycle": cycle, "error": self._last_fetch_error}
                )
                cycle_reports.append(
                    {"cycle": cycle, "status": "feed_interruption", "health": self.health()}
                )
                continue

            new_events: list[tuple] = []
            features_cache: dict[str, pd.DataFrame] = {}
            now = now_fn()
            for symbol, bars in fetched.items():
                frame = bars.sort_values("timestamp", kind="stable").reset_index(drop=True)
                feats = self._build_features(frame)
                features_cache[symbol] = feats
                complete_idx = [
                    i for i, ts in enumerate(feats["timestamp"]) if bar_is_complete(ts, now)
                ]
                if not primed:
                    # prime ensemble history / skip history: process only the
                    # latest COMPLETE bar (never today's partial bar)
                    if not complete_idx:
                        continue
                    start_idx = complete_idx[-1]
                    if self.ensemble_provider is not None:
                        for j in range(len(feats)):
                            if j < start_idx:
                                self.ensemble_provider.signals_at(
                                    feats, j
                                )  # history only, discarded
                    new_events.append(
                        (pd.Timestamp(feats["timestamp"].iloc[start_idx]), symbol, start_idx)
                    )
                else:
                    last_ts = processed_ts.get(symbol)
                    for idx in complete_idx:
                        ts = pd.Timestamp(feats["timestamp"].iloc[idx])
                        if last_ts is None or ts > last_ts:
                            new_events.append((ts, symbol, idx))
                if complete_idx:
                    processed_ts[symbol] = pd.Timestamp(feats["timestamp"].iloc[complete_idx[-1]])
            primed = True
            for _ts, symbol, idx in sorted(new_events):
                self._process_bar(symbol, features_cache[symbol], idx)
            cycle_reports.append(
                {
                    "cycle": cycle,
                    "status": "ok",
                    "bars_processed": len(new_events),
                    "health": self.health(),
                }
            )
        return cycle_reports

    # ---------- reporting ----------
    def snapshot_state(self) -> dict:
        return {
            "broker": self.broker.snapshot(),
            "manager": self.manager.snapshot(),
            "last_closes": dict(self.last_closes),
            "day_start_equity": float(self._day_start_equity),
            "week_start_equity": float(self._week_start_equity),
            # Audit trail must survive container restarts (8-12wk protocol):
            # incidents, journal events and equity rows are part of state.
            "incidents": list(self.incidents),
            "journal": list(self.journal),
            "equity_rows": [dict(r) for r in self.equity_rows],
        }

    def restore_state(self, state: dict) -> None:
        self.broker.load_snapshot(state["broker"])
        self.manager.load_snapshot(state.get("manager", {}))
        self.last_closes = {str(k): float(v) for k, v in (state.get("last_closes") or {}).items()}
        self._day_start_equity = float(state.get("day_start_equity", self._capital))
        self._week_start_equity = float(state.get("week_start_equity", self._capital))
        self.incidents = list(state.get("incidents") or [])
        self.journal = list(state.get("journal") or [])
        self.equity_rows = list(state.get("equity_rows") or [])
        self.record_incident("state_restored", {"orders": len(self.broker.get_orders())})

    def generate_report(self) -> dict:
        trades = self.broker.closed_trades
        by_date: dict[str, dict] = {}
        for t in trades:
            day = str(t["exit_time"])[:10]
            bucket = by_date.setdefault(day, {"trades": 0, "pnl_inr": 0.0})
            bucket["trades"] += 1
            bucket["pnl_inr"] += float(t["pnl_inr"])
        eod_equity: dict[str, float] = {}
        for row in self.equity_rows:
            eod_equity[str(row["timestamp"])[:10]] = float(row["equity_inr"])
        rejection_reasons = Counter()
        for r in self.manager.rejections:
            for reason in (
                r.get("reasons", []) if "reasons" in r else [r.get("reason", "broker_error")]
            ):
                rejection_reasons[str(reason)] += 1
        balance = self.broker.get_balance(self.last_closes)
        return {
            "strategy_id": self.strategy_id,
            "signal_source": self.signal_source,
            "mode": self.mode,
            "capital_inr": self._capital,
            "equity_inr": balance["equity_inr"],
            "cash_inr": balance["cash_inr"],
            "total_return_pct": float(balance["equity_inr"] / self._capital - 1.0)
            if self._capital
            else 0.0,
            "closed_trades": int(len(trades)),
            "realized_pnl_inr": float(sum(t["pnl_inr"] for t in trades)),
            "open_positions": self.broker.get_positions(),
            "orders_by_status": Counter(o.status for o in self.broker.get_orders()),
            "risk_rejection_reasons": dict(rejection_reasons),
            "duplicate_orders_prevented": int(self.broker.duplicate_prevented_count),
            "by_date": by_date,
            "eod_equity": eod_equity,
            "incidents": self.incidents,
            "health": self.health(),
            "reconciliation": reconcile(self.broker),
        }

    def write_outputs(self, output_dir: Path | str, run_id: str) -> dict:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        report = self.generate_report()
        report_path = out / f"paper_{run_id}_report.json"
        report_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        journal_path = out / f"paper_{run_id}_journal.jsonl"
        with journal_path.open("w", encoding="utf-8") as fh:
            for event in self.journal:
                fh.write(json.dumps(event, default=str) + "\n")
        lines = [
            f"# Paper Trading Report {run_id}",
            "",
            f"- Strategy: {self.strategy_id} ({self.signal_source}) | Mode: {self.mode}",
            f"- Capital: ₹{self._capital:,.0f} -> Equity ₹{report['equity_inr']:,.0f} "
            f"({report['total_return_pct']:.2%})",
            f"- Closed trades: {report['closed_trades']} | "
            f"Realized PnL ₹{report['realized_pnl_inr']:,.2f}",
            f"- Open positions: {report['open_positions']}",
            f"- Orders by status: {dict(report['orders_by_status'])}",
            f"- Risk rejections: {report['risk_rejection_reasons']}",
            f"- Duplicates prevented: {report['duplicate_orders_prevented']}",
            f"- Reconciliation: {report['reconciliation']['status']}",
            f"- Incidents: {len(self.incidents)}",
            "",
            "Paper simulation only — no real orders were placed.",
            "",
        ]
        md_path = out / f"paper_{run_id}_report.md"
        md_path.write_text("\n".join(lines), encoding="utf-8")
        return {
            "report_json": str(report_path),
            "report_md": str(md_path),
            "journal": str(journal_path),
            "report": report,
        }


def _drill_signal(ts) -> object:
    from quantedge.strategies.base import Signal

    return Signal(
        strategy_id="swing",
        symbol="TEST",
        timestamp=ts,
        direction=1,
        entry_ref=100.0,
        stop_ref=96.0,
        target_ref=108.0,
        expected_holding_bars=10,
        estimated_risk_pct=0.04,
        expected_return_pct=0.08,
        confidence=0.7,
    )


def _drill_context(ts, broker, pending=frozenset()):
    balance = broker.get_balance({})
    return RiskContext(
        timestamp=ts,
        equity_inr=balance["equity_inr"],
        cash_inr=broker.cash_inr,
        open_positions={
            s: {"quantity": abs(p.quantity), "entry_price": p.avg_price}
            for s, p in broker.positions.items()
        },
        pending_symbols=pending,
        day_start_equity_inr=broker.initial_cash_inr,
        week_start_equity_inr=broker.initial_cash_inr,
    )


def run_incident_drills(project_root=None, data_dir=None, config_dir=None, symbols=None) -> dict:
    """Deterministic in-memory drills: duplicate prevention, broker
    disconnect, feed interruption (via service live cycles), kill switch."""
    from quantedge.backtesting.cost_model import CostConfig
    from quantedge.execution.order_manager import OrderManager
    from quantedge.execution.paper_broker import PaperBroker
    from quantedge.risk.engine import RiskEngine

    results: dict[str, dict] = {}
    ts = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)

    # 1) duplicate order prevention (manager idempotency + risk pending gate)
    broker = PaperBroker(500_000.0, CostConfig(), mode="delivery")
    manager = OrderManager(broker, RiskEngine())
    sig = _drill_signal(ts)
    first = manager.submit_signal(sig, _drill_context(ts, broker))
    pending = frozenset(o.symbol for o in broker.get_orders() if o.status == "PENDING")
    second = manager.submit_signal(sig, _drill_context(ts, broker, pending=pending))
    results["duplicate_prevention"] = {
        "pass": bool(first.get("submitted"))
        and not second.get("submitted")
        and len(broker.get_orders()) == 1,
        "first_submitted": bool(first.get("submitted")),
        "second_reasons": list(second["decision"].reasons) if second.get("decision") else [],
        "orders": len(broker.get_orders()),
    }

    # 2) broker disconnection
    broker2 = PaperBroker(500_000.0, CostConfig(), mode="delivery")
    manager2 = OrderManager(broker2, RiskEngine())
    broker2.set_connected(False)
    res = manager2.submit_signal(_drill_signal(ts), _drill_context(ts, broker2))
    results["broker_disconnect"] = {
        "pass": (not res.get("submitted"))
        and len(broker2.get_orders()) == 0
        and "broker_error" in res,
        "error": res.get("broker_error"),
    }

    # 3) kill switch cancels pending and blocks new signals until authorized reset
    broker3 = PaperBroker(500_000.0, CostConfig(), mode="delivery")
    risk3 = RiskEngine()
    manager3 = OrderManager(broker3, risk3)
    manager3.submit_signal(_drill_signal(ts), _drill_context(ts, broker3))
    risk3.trip_kill_switch("drill_manual_trip")
    cancelled = manager3.cancel_all_pending(reason="kill_switch")
    blocked = manager3.submit_signal(
        _drill_signal(ts + timedelta(days=1)), _drill_context(ts + timedelta(days=1), broker3)
    )
    reset_ok = risk3.reset_kill_switch("drill-authorization")
    results["kill_switch"] = {
        "pass": cancelled >= 1
        and not blocked.get("submitted")
        and reset_ok
        and not risk3.kill_switch.active,
        "pending_cancelled": cancelled,
        "blocked_reasons": list(blocked["decision"].reasons) if blocked.get("decision") else [],
    }

    # 4) feed interruption during live cycles (service must survive + flag health)
    if project_root is not None and data_dir is not None and config_dir is not None:
        service = PaperTradingService(
            project_root=Path(project_root),
            data_dir=Path(data_dir),
            config_dir=Path(config_dir),
            symbols=symbols or ["RELIANCE"],
            strategy_id="swing",
            capital_inr=100_000.0,
            mode="delivery",
            signal_source="rule",
        )

        def _broken_fetcher(_symbols):
            raise RuntimeError("simulated feed outage")

        cycles = service.run_live_cycles(_broken_fetcher, cycles=1)
        health = service.health()
        results["feed_interruption"] = {
            "pass": bool(
                cycles
                and cycles[0]["status"] == "feed_interruption"
                and health["data_feed_ok"] is False
                and any(i["type"] == "feed_interruption" for i in service.incidents)
            ),
            "cycles": cycles,
        }
    else:
        results["feed_interruption"] = {"pass": False, "note": "requires project/data/config paths"}
    return results
