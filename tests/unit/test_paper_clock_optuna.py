"""Paper clock + snapshot/restore + Optuna smoke tests (Phase 13 cycle)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantedge.core.config import default_config_dir
from quantedge.models.dataset import ExperimentData
from quantedge.models.optuna_search import search_hyperparams
from quantedge.services.paper_clock import PaperClockRunner, _handle_sigterm
from quantedge.services.paper_trading_service import PaperTradingService, bar_is_complete

ROOT = Path(__file__).resolve().parents[2]
CFG = default_config_dir()


def _bars(n=160, start_day=0):
    rows = []
    for i in range(n):
        close = 100.0 * np.exp(0.004 * i + 0.03 * np.sin(i / 5.0))
        rows.append(
            {
                "timestamp": datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=start_day + i),
                "exchange": "NSE",
                "symbol": "TEST",
                "instrument_token": None,
                "open": close * 0.999,
                "high": close * 1.01,
                "low": close * 0.99,
                "close": float(close),
                "adj_close": float(close),
                "volume": 100_000 + i * 100,
                "turnover": None,
                "vwap": None,
                "data_source": "fixture",
                "data_frequency": "1d",
                "ingestion_timestamp": datetime(2026, 6, 1, tzinfo=UTC),
            }
        )
    return pd.DataFrame(rows)


def _service(tmp_path):
    return PaperTradingService(
        project_root=ROOT,
        data_dir=tmp_path,
        config_dir=CFG,
        symbols=["TEST"],
        strategy_id="swing",
        capital_inr=500_000.0,
        mode="delivery",
        signal_source="rule",
    )


def test_clock_cycles_and_snapshot_resume(tmp_path):
    service = _service(tmp_path)
    frames = {"TEST": _bars()}
    calls = {"n": 0}

    def fetcher(_symbols):
        calls["n"] += 1
        return frames

    snap = tmp_path / "clock_state.json"
    runner = PaperClockRunner(
        service,
        fetcher,
        interval_seconds=0,
        max_cycles=2,
        snapshot_path=snap,
        sleep_fn=lambda _s: None,
        output_dir=tmp_path / "reports",
    )
    summary = runner.run()
    assert summary["status"] == "completed"
    assert summary["cycles_completed"] == 2
    assert snap.is_file()
    original_equity = service.broker.get_balance(service.last_closes)["equity_inr"]

    # resume into a fresh service: broker state must round-trip
    service2 = _service(tmp_path)
    runner2 = PaperClockRunner(
        service2,
        fetcher,
        interval_seconds=0,
        max_cycles=1,
        snapshot_path=snap,
        sleep_fn=lambda _s: None,
        output_dir=tmp_path / "reports2",
    )
    assert runner2.restore_snapshot_if_exists() is True
    restored_equity = service2.broker.get_balance(service2.last_closes)["equity_inr"]
    assert restored_equity == pytest_approx(original_equity)


def pytest_approx(a):
    import pytest as _pytest

    return _pytest.approx(a)


def test_clock_primes_per_symbol_not_full_replay(tmp_path):
    # Regression (2026-12-13 live crash): a resumed clock with processed_ts
    # for only some symbols replayed full history for the rest and tripped
    # the drawdown kill switch. Priming must process ONE bar per new symbol.
    service = _service(tmp_path)
    frames = {"TEST": _bars()}
    runner = PaperClockRunner(
        service,
        lambda _s: frames,
        interval_seconds=0,
        max_cycles=1,
        sleep_fn=lambda _s: None,
        output_dir=tmp_path / "reports",
    )
    summary = runner.run()
    assert summary["status"] == "completed"
    # exactly one bar processed for the single symbol (the latest), not 160
    assert summary["cycle_reports"][0]["bars_processed"] == 1
    assert len(service.equity_rows) == 1


def test_clock_cycles_journal_and_incident_persistence(tmp_path):
    # Continuous runs may last weeks: per-cycle evidence must hit disk every
    # cycle (not only at session end), and incidents/journal/equity rows
    # must survive snapshot restore across container restarts.
    import json as _json

    service = _service(tmp_path)
    service.record_incident("review_marker", {"note": "cycle8"})
    frames = {"TEST": _bars()}
    snap = tmp_path / "clock_state.json"
    out_dir = tmp_path / "reports"
    runner = PaperClockRunner(
        service,
        lambda _s: frames,
        interval_seconds=0,
        max_cycles=2,
        snapshot_path=snap,
        sleep_fn=lambda _s: None,
        output_dir=out_dir,
    )
    summary = runner.run()
    cycles_files = sorted(out_dir.glob("paper_clock_*_cycles.jsonl"))
    assert len(cycles_files) == 1
    lines = cycles_files[0].read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert _json.loads(lines[0])["status"] == "ok"
    assert summary["outputs"].get("cycles_journal") == str(cycles_files[0])

    state = _json.loads(snap.read_text(encoding="utf-8"))
    assert any(i.get("type") == "review_marker" for i in state["service"]["incidents"])
    assert state["service"]["equity_rows"]

    service2 = _service(tmp_path)
    runner2 = PaperClockRunner(
        service2,
        lambda _s: frames,
        interval_seconds=0,
        max_cycles=1,
        snapshot_path=snap,
        sleep_fn=lambda _s: None,
        output_dir=tmp_path / "reports2",
    )
    assert runner2.restore_snapshot_if_exists() is True
    assert any(i.get("type") == "review_marker" for i in service2.incidents)
    assert any(i.get("type") == "state_restored" for i in service2.incidents)
    assert len(service2.equity_rows) >= 1


def test_sigterm_handler_raises_keyboard_interrupt():
    # docker stop sends SIGTERM; the handler must route into the graceful
    # finalize path (snapshot + reports), not abrupt termination.
    with pytest.raises(KeyboardInterrupt):
        _handle_sigterm(15, None)


def test_bar_is_complete_session_boundary():
    # Daily bars stamp session open (09:15 IST = 03:45 UTC); the session
    # ends 6h15m later (15:30 IST). Before that the bar is partial.
    open_ts = pd.Timestamp("2026-12-14 03:45", tz="UTC")
    assert bar_is_complete(open_ts, open_ts + pd.Timedelta(hours=6, minutes=14)) is False
    assert bar_is_complete(open_ts, open_ts + pd.Timedelta(hours=6, minutes=15)) is True
    assert bar_is_complete(open_ts - pd.Timedelta(days=3), open_ts) is True


def test_clock_skips_incomplete_current_bar_then_processes_after_close(tmp_path):
    # Regression (cycle 10): hourly polling must not process today's
    # in-progress daily bar mid-session (partial close) nor advance
    # processed_ts past it; after close the completed bar processes once.
    service = _service(tmp_path)
    frame = _bars(n=160)
    frame["timestamp"] = pd.date_range(end="2026-12-14 03:45", periods=160, freq="D", tz="UTC")
    holder = {"now": pd.Timestamp("2026-12-14 05:00", tz="UTC")}  # mid-session

    def advance(_secs):
        holder["now"] = pd.Timestamp("2026-12-14 11:00", tz="UTC")  # after close

    runner = PaperClockRunner(
        service,
        lambda _s: {"TEST": frame},
        interval_seconds=0,
        max_cycles=2,
        sleep_fn=advance,
        output_dir=tmp_path / "reports",
        now_fn=lambda: holder["now"],
    )
    summary = runner.run()
    assert summary["status"] == "completed"
    # Cycle 0 (mid-session prime): latest COMPLETE bar is Dec 13, not Dec 14.
    assert summary["cycle_reports"][0]["bars_processed"] == 1
    assert str(service.equity_rows[0]["timestamp"]).startswith("2026-12-13")
    # Cycle 1 (after close): the completed Dec 14 bar processes exactly once.
    assert summary["cycle_reports"][1]["bars_processed"] == 1
    assert str(service.equity_rows[1]["timestamp"]).startswith("2026-12-14")
    assert str(runner.processed_ts["TEST"]).startswith("2026-12-14")


def test_clock_feed_failure_aborts_after_limit(tmp_path):
    service = _service(tmp_path)

    def broken(_symbols):
        raise RuntimeError("feed down")

    runner = PaperClockRunner(
        service,
        broken,
        interval_seconds=0,
        max_cycles=10,
        max_consecutive_failures=2,
        sleep_fn=lambda _s: None,
        output_dir=tmp_path / "reports",
    )
    summary = runner.run()
    assert summary["status"] == "aborted_feed_failures"
    assert any(i["type"] in ("feed_interruption", "clock_cycle_error") for i in service.incidents)


def test_optuna_tiny_search():
    def frame(n, offset):
        rows = []
        for i in range(n):
            rows.append(
                {
                    "timestamp": datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=offset + i),
                    "symbol": "TEST",
                    "f1": float(i % 7),
                    "f2": float((i * 3) % 11),
                    "direction_5": [-1, 0, 1][i % 3],
                    "next_log_ret": 0.001,
                }
            )
        return pd.DataFrame(rows)

    data = ExperimentData(
        feature_columns=["f1", "f2"],
        splits={"train": frame(60, 0), "val": frame(30, 100), "test": frame(30, 200)},
        feature_availability_train={"f1": 1.0, "f2": 1.0},
        panel_rows=120,
        target="direction_5",
    )
    result = search_hyperparams("logistic_regression", data, n_trials=3, random_state=7)
    assert result["n_trials"] == 3
    assert result["best_val_log_loss"] <= result["default_val_log_loss"] + 1e-9
    # best_params is either a searched dict (with C) or {} meaning factory defaults won
    assert set(result["best_params"]) <= {"C"}
    assert len(result["trials"]) == 3
