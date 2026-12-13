"""Paper forward-evidence review tests (cycle 9): fixture journals/snapshot."""

from __future__ import annotations

import json

from quantedge.services.paper_review import summarize_paper_evidence, write_review


def _write_fixtures(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    run1 = [
        {
            "timestamp": "2026-12-13T09:00:00+00:00",
            "cycle": 0,
            "status": "ok",
            "bars_processed": 50,
            "health": {"equity_inr": 100000.0, "cash_inr": 100000.0},
            "kill_switch_active": False,
        },
        {
            "timestamp": "2026-12-13T10:00:00+00:00",
            "cycle": 1,
            "status": "cycle_error",
            "health": {"equity_inr": 100000.0},
        },
    ]
    run2 = [
        {
            "timestamp": "2026-12-13T12:00:00+00:00",
            "cycle": 0,
            "status": "ok",
            "bars_processed": 50,
            "health": {"equity_inr": 100500.0, "cash_inr": 99500.0},
        }
    ]
    (reports / "paper_clock_20261213T085223_cycles.jsonl").write_text(
        "\n".join(json.dumps(r) for r in run1) + "\nnot-json\n", encoding="utf-8"
    )
    (reports / "paper_clock_20261213T120000_cycles.jsonl").write_text(
        "\n".join(json.dumps(r) for r in run2) + "\n", encoding="utf-8"
    )
    snapshot = {
        "saved_at": "2026-12-13T12:17:58+00:00",
        "service": {
            "broker": {
                "cash_inr": 99500.0,
                "positions": {},
                "closed_trades": [{"pnl_inr": 120.5}, {"pnl_inr": -20.5}],
                "orders": [
                    {
                        "symbol": "ITC",
                        "side": "buy",
                        "quantity": 20,
                        "status": "PENDING",
                        "created_at": "2026-12-11T12:17:58+00:00",
                    },
                    {
                        "symbol": "SBIN",
                        "side": "buy",
                        "quantity": 5,
                        "status": "FILLED",
                        "created_at": "2026-12-11T12:17:58+00:00",
                    },
                ],
            },
            "incidents": [
                {"type": "state_restored"},
                {"type": "clock_cycle_error"},
                {"type": "clock_cycle_error"},
            ],
        },
        "processed_ts": {},
    }
    (reports / "clock_state.json").write_text(json.dumps(snapshot), encoding="utf-8")
    return reports


def test_summarize_paper_evidence(tmp_path):
    reports = _write_fixtures(tmp_path)
    summary = summarize_paper_evidence(reports)
    assert summary["cycles_total"] == 3
    assert summary["cycles_ok"] == 2
    assert summary["cycles_error"] == 1
    assert summary["cycles_malformed_lines"] == 1
    assert summary["bars_processed_total"] == 100
    assert summary["equity_first_inr"] == 100000.0
    assert summary["equity_last_inr"] == 100500.0
    assert summary["equity_min_inr"] == 100000.0
    assert summary["snapshot_found"] is True
    assert summary["closed_trades"] == 2
    assert summary["realized_pnl_inr"] == 100.0
    assert summary["incidents_by_type"] == {"state_restored": 1, "clock_cycle_error": 2}
    assert len(summary["pending_orders"]) == 1
    pending = summary["pending_orders"][0]
    assert pending["symbol"] == "ITC"
    assert pending["age_days_at_snapshot"] == 2.0


def test_write_review_creates_markdown(tmp_path):
    reports = _write_fixtures(tmp_path)
    path, summary = write_review(reports)
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "Paper Forward-Evidence Review" in text
    assert "Cycles: 3 total" in text
    assert summary["cycles_total"] == 3


def test_summarize_missing_everything_is_empty_not_error(tmp_path):
    summary = summarize_paper_evidence(tmp_path / "does-not-exist")
    assert summary["cycles_total"] == 0
    assert summary["snapshot_found"] is False
    assert summary["pending_orders"] == []
    assert summary["equity_last_inr"] is None
