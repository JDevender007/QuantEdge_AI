"""Command-line interface (Phases 1-2).

Usage:
    python -m quantedge system health
    python -m quantedge system config
    python -m quantedge data download [--symbols RELIANCE,TCS]
    python -m quantedge data validate
    python -m quantedge --version

Later phases add: features build, labels generate, models train/evaluate/
compare, strategies backtest, paper start/stop, ...
Exit codes: 0 = success, 2 = config/usage/data-quality error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from quantedge.core.config import Settings, load_settings
from quantedge.core.exceptions import ConfigError
from quantedge.core.hardware import detect_environment
from quantedge.core.logging import get_logger, setup_logging

log = get_logger(__name__)


def _cmd_health(settings: Settings, config_dir: Path | None) -> int:
    probe = config_dir or (Path(__file__).resolve().parents[2] / "config")
    report: dict[str, object] = {
        "status": "ok",
        "phase": 13,
        "live_trading_enabled": False,
        "environment": settings.app.environment,
        "environment_check": detect_environment(probe_path=probe),
        "risk": settings.risk.model_dump(),
    }
    print(json.dumps(report, indent=2, default=str))
    return 0


def _cmd_config(settings: Settings) -> int:
    # Config contains no secrets in Phase 1; still, print only validated values.
    print(json.dumps(settings.model_dump(), indent=2, default=str))
    return 0


def _project_root() -> Path:
    # src-layout (parents[2]) on host; site-packages install in containers
    # resolves via cwd or /app when those contain config/app.yaml.
    candidates = [Path(__file__).resolve().parents[2], Path.cwd(), Path("/app")]
    for cand in candidates:
        if (cand / "config" / "app.yaml").is_file():
            return cand
    return candidates[0]


def _make_provider(provider_name: str, timeout: int = 20):
    """Factory kept patchable for tests (no network in unit tests)."""
    if provider_name == "yahoo":
        from quantedge.data.providers.yahoo import YahooChartProvider

        return YahooChartProvider(timeout=timeout)
    if provider_name == "csv":
        from quantedge.data.providers.csv_provider import CsvFileProvider

        return CsvFileProvider(_project_root() / "data" / "external")
    raise ConfigError(f"Unknown data provider {provider_name!r}; expected 'yahoo' or 'csv'")


def _resolve_config_dir(args) -> Path:
    if getattr(args, "config_dir", None) is not None:
        return args.config_dir
    from quantedge.core.config import default_config_dir

    return default_config_dir()


def _cmd_data_download(args) -> int:
    from quantedge.core.exceptions import ProviderError
    from quantedge.data.pipeline import run_download
    from quantedge.data.universe import load_data_source_config, load_universe

    setup_logging("INFO")
    config_dir = _resolve_config_dir(args)
    root = _project_root()
    data_dir = args.data_dir or (root / "data")
    reports_dir = args.reports_dir or (root / "reports" / "data_quality")
    try:
        ds_config = load_data_source_config(config_dir)
        universe = load_universe(config_dir)
        provider = _make_provider(
            args.provider or ds_config.provider, ds_config.request_timeout_seconds
        )
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
        )
        from datetime import date as _date

        start = _date.fromisoformat(args.start) if getattr(args, "start", None) else None
        end = _date.fromisoformat(args.end) if getattr(args, "end", None) else None
        results, report_path = run_download(
            provider,
            universe.instruments(),
            data_dir=data_dir,
            reports_dir=reports_dir,
            frequency=args.frequency or ds_config.frequency,
            period=args.period or ds_config.period,
            symbols=symbols,
            start=start,
            end=end,
        )
    except (ConfigError, ProviderError) as exc:
        print(f"DATA ERROR: {exc}", file=sys.stderr)
        return 2

    summary = {
        "provider": provider.name,
        "report_path": str(report_path),
        "results": [
            {
                "symbol": r.symbol,
                "status": r.status,
                "rows_raw": r.rows_raw,
                "rows_processed": r.rows_processed,
                "processed_path": r.processed_path,
                "error": r.error,
                "cleaned_validation_status": (
                    r.report.get("cleaned_validation", {}).get("status") if r.report else None
                ),
            }
            for r in results
        ],
    }
    print(json.dumps(summary, indent=2, default=str))
    return 0 if all(r.status == "ok" for r in results) else 2


def _cmd_data_validate(args) -> int:
    from quantedge.data.storage import ParquetStore
    from quantedge.data.validators import validate_bars

    setup_logging("INFO")
    root = _project_root()
    data_dir = args.data_dir or (root / "data")
    store = ParquetStore(data_dir)
    files = store.processed_files()
    if not files:
        print(
            f"DATA ERROR: no processed parquet files under {data_dir / 'processed' / 'bars'}",
            file=sys.stderr,
        )
        return 2

    reports = []
    all_ok = True
    for path in files:
        stem = path.stem  # <safe-symbol>_<freq>, safe-symbol uses IDX_ for ^
        safe_symbol, _, frequency = stem.rpartition("_")
        symbol = (
            "^" + safe_symbol.removeprefix("IDX_")
            if safe_symbol.startswith("IDX_")
            else safe_symbol
        )
        df = store.load_processed(symbol, frequency)
        report = validate_bars(df, symbol, frequency)
        reports.append({"file": str(path), **report.to_dict()})
        if report.status == "critical_fail":
            all_ok = False
    print(
        json.dumps(
            {"status": "ok" if all_ok else "critical_fail", "files": reports}, indent=2, default=str
        )
    )
    return 0 if all_ok else 2


def _safe_database_url(url: str) -> str:
    try:
        from sqlalchemy.engine import make_url

        return make_url(url).render_as_string(hide_password=True)
    except Exception:
        return "<unparseable database url>"


def _cmd_db_init(args) -> int:
    from quantedge.db.session import get_engine, init_db, resolve_database_url

    setup_logging("INFO")
    url = resolve_database_url(args.database_url, _resolve_config_dir(args))
    engine = get_engine(url)
    tables = init_db(engine)
    print(json.dumps({"database_url": _safe_database_url(url), "tables": tables}, indent=2))
    return 0


def _cmd_db_sync(args) -> int:
    from quantedge.data.storage import ParquetStore
    from quantedge.data.universe import load_universe
    from quantedge.db.repository import sync_processed_parquet
    from quantedge.db.session import get_engine, init_db, resolve_database_url, session_factory

    setup_logging("INFO")
    config_dir = _resolve_config_dir(args)
    root = _project_root()
    data_dir = args.data_dir or (root / "data")
    url = resolve_database_url(args.database_url, config_dir)
    engine = get_engine(url)
    init_db(engine)
    try:
        universe = load_universe(config_dir)
        universe_map = {
            i.symbol: {
                "instrument_type": i.instrument_type,
                "name": i.name,
                "yahoo_symbol": i.provider_symbol,
            }
            for i in universe.instruments()
        }
    except ConfigError:
        universe_map = {}
    session = session_factory(engine)()
    try:
        summary = sync_processed_parquet(
            session, ParquetStore(data_dir), universe_by_symbol=universe_map
        )
    except Exception as exc:
        session.rollback()
        print(f"DB ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        session.close()
    summary["database_url"] = _safe_database_url(url)
    print(json.dumps(summary, indent=2, default=str))
    return 0


def _cmd_features_build(args) -> int:
    import pandas as pd

    from quantedge.data.storage import ParquetStore
    from quantedge.features.feature_pipeline import build_features, save_feature_dataset

    setup_logging("INFO")
    root = _project_root()
    data_dir = args.data_dir or (root / "data")
    store = ParquetStore(data_dir)
    files = [p for p in store.processed_files() if p.stem.endswith(f"_{args.frequency}")]
    if not files:
        print(
            f"FEATURE ERROR: no processed parquet for frequency {args.frequency} under {data_dir}",
            file=sys.stderr,
        )
        return 2

    benchmark = None
    bench_path = store.processed_path("^NSEI", args.frequency)
    if bench_path.is_file():
        benchmark = pd.read_parquet(bench_path, engine="pyarrow")
    vix = None
    vix_path = store.processed_path("^INDIAVIX", args.frequency)
    if vix_path.is_file():
        vix = pd.read_parquet(vix_path, engine="pyarrow")

    results = []
    for path in files:
        safe_symbol, _, freq = path.stem.rpartition("_")
        symbol = (
            "^" + safe_symbol.removeprefix("IDX_")
            if safe_symbol.startswith("IDX_")
            else safe_symbol
        )
        if symbol == "^INDIAVIX":
            continue  # VIX is an input feature source, not a modeled symbol
        bars = pd.read_parquet(path, engine="pyarrow")
        bench_arg = None if symbol == "^NSEI" else benchmark
        features = build_features(bars, benchmark=bench_arg, frequency=freq, vix=vix)
        out_path, meta_path = save_feature_dataset(features, symbol, freq, data_dir, version="v4")
        results.append(
            {
                "symbol": symbol,
                "rows": int(len(features)),
                "feature_columns": int(len(features.columns)),
                "first_timestamp": str(features["timestamp"].min()) if len(features) else None,
                "last_timestamp": str(features["timestamp"].max()) if len(features) else None,
                "path": str(out_path),
            }
        )

    registered = 0
    if args.database_url:
        from quantedge.db.repository import register_feature_metadata
        from quantedge.db.session import get_engine, init_db, session_factory
        from quantedge.features.feature_pipeline import FEATURE_REGISTRY

        engine = get_engine(args.database_url)
        init_db(engine)
        session = session_factory(engine)()
        try:
            registered = register_feature_metadata(session, FEATURE_REGISTRY, version="v4")
            session.commit()
        finally:
            session.close()

    print(
        json.dumps(
            {"results": results, "registered_feature_metadata": registered}, indent=2, default=str
        )
    )
    return 0 if results else 2


def _cmd_labels_generate(args) -> int:
    import pandas as pd

    from quantedge.core.config import default_config_dir
    from quantedge.data.storage import ParquetStore
    from quantedge.labels.config import load_label_config
    from quantedge.labels.pipeline import generate_and_save

    setup_logging("INFO")
    config_dir = (
        _resolve_config_dir(args) if getattr(args, "config_dir", None) else default_config_dir()
    )
    root = _project_root()
    data_dir = args.data_dir or (root / "data")
    try:
        config = load_label_config(config_dir)
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}", file=sys.stderr)
        return 2
    store = ParquetStore(data_dir)
    files = [p for p in store.processed_files() if p.stem.endswith(f"_{args.frequency}")]
    if not files:
        print(
            f"LABEL ERROR: no processed parquet for frequency {args.frequency} under {data_dir}",
            file=sys.stderr,
        )
        return 2
    results = []
    failed = False
    for path in files:
        bars = pd.read_parquet(path, engine="pyarrow")
        try:
            summary = generate_and_save(bars, data_dir, config)
            results.append(summary)
        except Exception as exc:
            failed = True
            results.append({"file": str(path), "status": "failed", "error": str(exc)})
    print(json.dumps({"results": results}, indent=2, default=str))
    return 2 if failed else 0


def _cmd_models_train(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.models.config import load_models_config
        from quantedge.models.runner import run_experiment

        cfg = load_models_config(config_dir)
        model_names = None if (not args.model or args.model == "all") else [args.model]
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        summary = run_experiment(
            project_root=root,
            data_dir=data_dir,
            symbols=symbols,
            model_names=model_names,
            target=args.target or cfg.target,
            frequency=args.frequency,
            random_state=cfg.random_state,
            cost_per_side=cfg.transaction_cost_per_side_pct,
            min_profit_factor=cfg.approval_gate.min_profit_factor,
            database_url=args.database_url,
            git_commit=args.git_commit,
            features_version=args.features_version or "v4",
            labels_version=args.labels_version or "v1",
        )
    except Exception as exc:
        print(f"MODEL ERROR: {exc}", file=sys.stderr)
        return 2
    compact = {
        "run_id": summary["run_id"],
        "results_path": summary["results_path"],
        "comparison_path": summary["comparison_path"],
        "database": summary["database"],
        "models": [
            {
                "model": r["model"],
                "approved_for_paper": r["gate"]["approved_for_paper"],
                "val_balanced_accuracy": r["splits"]["val"]["classification"]["balanced_accuracy"],
                "test_balanced_accuracy": r["splits"]["test"]["classification"][
                    "balanced_accuracy"
                ],
                "test_macro_f1": r["splits"]["test"]["classification"]["macro_f1"],
                "test_sim_net_return_pct": r["splits"]["test"]["simulation"][
                    "total_net_return_pct"
                ],
                "test_profit_factor_daily": r["splits"]["test"]["simulation"][
                    "profit_factor_daily"
                ],
            }
            for r in summary["results"]
        ],
    }
    print(json.dumps(compact, indent=2, default=str))
    return 0


def _cmd_models_evaluate(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        import joblib

        from quantedge.models.config import load_models_config
        from quantedge.models.dataset import build_experiment_data
        from quantedge.models.registry import find_run_for_artifact
        from quantedge.models.runner import hash_input_files
        from quantedge.models.training import _evaluate_split

        cfg = load_models_config(config_dir)
        model = joblib.load(args.artifact)

        # 2.0 S1: reproduce the run's recorded context when the artifact
        # can be traced to a run. Explicit flags always override meta.
        found = find_run_for_artifact(root, args.artifact)
        meta = found["meta"] if found else {}
        # Runs recorded before 2.0 (no pit_mode) have a KNOWN-WRONG feature
        # version in meta: runner.py hardcoded "v1" while loading the loader
        # default (audit finding F1). Trust the file only for 2.0+ runs.
        pre_s1_meta = bool(meta) and "pit_mode" not in meta
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else list(meta.get("symbols_effective") or meta.get("symbols") or cfg.symbols)
        )
        if args.features_version:
            features_version = args.features_version
        elif pre_s1_meta:
            features_version = "v4"
        else:
            features_version = meta.get("features_version") or "v4"
        labels_version = args.labels_version or meta.get("label_version") or "v1"
        target = args.target or meta.get("target") or cfg.target
        frequency = args.frequency or meta.get("frequency") or "1d"
        cost_per_side = float(meta.get("cost_per_side_pct") or cfg.transaction_cost_per_side_pct)
        # Runs recorded before 2.0 have no pit_mode: they pooled exactly the
        # recorded symbols, so disable expansion to match. Explicit
        # --symbols likewise means "this exact set".
        if args.symbols or "pit_mode" not in meta:
            pit_index: object = {}
        else:
            pit_index = "auto" if meta.get("pit_mode") == "auto" else {}
        data = build_experiment_data(
            data_dir,
            symbols,
            target=target,
            frequency=frequency,
            features_version=features_version,
            labels_version=labels_version,
            pit_index=pit_index,
        )

        # Reproduce the model's exact feature set from the run meta. The
        # loader may have grown columns since training (e.g. fundamentals
        # merged at load time); the model can only consume what it was fit
        # on. Columns the model saw but that no longer exist = hard error.
        feature_set = "current"
        dropped_columns: list[str] = []
        missing_columns: list[str] = []
        if meta.get("feature_columns"):
            recorded_features = list(meta["feature_columns"])
            missing_columns = [c for c in recorded_features if c not in data.feature_columns]
            dropped_columns = [c for c in data.feature_columns if c not in recorded_features]
            if missing_columns:
                raise ValueError(
                    f"{len(missing_columns)} feature column(s) recorded at fit time are "
                    f"missing from the current dataset: {missing_columns[:8]} "
                    "(data was regenerated/removed - cannot reproduce this run)"
                )
            data.feature_columns = recorded_features
            feature_set = "recorded"

        recorded_splits = meta.get("split_rows") or {}
        split_rows_match = (
            all(int(recorded_splits.get(k, -1)) == len(v) for k, v in data.splits.items())
            if recorded_splits and not args.symbols
            else None
        )
        empty_splits = [k for k, v in data.splits.items() if len(v) == 0]
        if empty_splits:
            rows = {k: int(len(v)) for k, v in data.splits.items()}
            raise ValueError(
                f"empty split(s) {empty_splits} after loading {rows} - the inputs no "
                "longer align with this run (feature/label windows changed since "
                "training). The recorded run cannot be reproduced from current data."
            )

        # Verify inputs against the run's recorded content hashes.
        input_hash_check = "not_recorded"
        input_hash_mismatches: list[str] = []
        input_hash_added: list[str] = []
        if meta.get("input_files"):
            current = {e["path"]: e["sha256"] for e in hash_input_files(data.input_files, root)}
            recorded = {e["path"]: e["sha256"] for e in meta["input_files"]}
            input_hash_mismatches = [p for p, h in recorded.items() if current.get(p) != h]
            input_hash_added = [p for p in current if p not in recorded]
            input_hash_check = (
                "match" if not input_hash_mismatches and not input_hash_added else "mismatch"
            )

        out = {}
        for split_name in ("val", "test"):
            metrics, sim, _ = _evaluate_split(
                model,
                data.splits[split_name],
                data,
                target,
                cost_per_side,
            )
            out[split_name] = {"classification": metrics, "simulation": sim}
        reproduction = {
            "run_id": found["run_id"] if found else None,
            "meta_source": "results.json" if found else "config_fallback",
            "meta_schema": "pre-2.0" if pre_s1_meta else ("2.0" if meta else "none"),
            "artifact_match": found["match"] if found else None,
            "artifact_sha256": found["artifact_sha256"] if found else None,
            "features_version": features_version,
            "labels_version": labels_version,
            "target": target,
            "frequency": frequency,
            "cost_per_side_pct": cost_per_side,
            "symbols_used": symbols,
            "pit_mode": ("explicit" if pit_index == {} else "auto"),
            "feature_set": feature_set,
            "n_features": len(data.feature_columns),
            "dropped_columns": dropped_columns,
            "missing_columns": missing_columns,
            "split_rows": {k: int(len(v)) for k, v in data.splits.items()},
            "recorded_split_rows": recorded_splits or None,
            "split_rows_match": split_rows_match,
            "input_hash_check": input_hash_check,
            "input_hash_mismatches": input_hash_mismatches,
            "input_hash_added": input_hash_added,
        }
        payload = {
            "artifact": str(args.artifact),
            "reproduction": reproduction,
            "splits": out,
        }
        warnings: list[str] = []
        if found and found["match"] == "filename":
            warnings.append(
                "artifact content hash does NOT match the recorded run - "
                "artifact was modified after training; metrics below are for "
                "the modified file, not the frozen run"
            )
        if dropped_columns:
            warnings.append(
                f"{len(dropped_columns)} current feature column(s) did not exist at fit "
                f"time and were dropped: {dropped_columns[:8]}"
            )
        if split_rows_match is False:
            warnings.append(
                "split row counts differ from the recorded run - the loaded inputs "
                "changed since training; treat metrics as drift, not reproduction"
            )
        if warnings:
            payload["warnings"] = warnings
        print(json.dumps(payload, indent=2, default=str))
        return 0
    except Exception as exc:
        hint = ""
        if "Feature names unseen at fit time" in str(exc):
            hint = (
                " (feature-version mismatch: pass --features-version matching "
                "the run that trained this artifact, e.g. --features-version v1)"
            )
        print(f"MODEL ERROR: {exc}{hint}", file=sys.stderr)
        return 2


def _cmd_models_compare(args) -> int:
    root = _project_root()
    results_dir = root / "experiments" / "results"
    candidates = sorted(results_dir.glob("*/results.json")) if results_dir.is_dir() else []
    if not candidates:
        print("MODEL ERROR: no experiment results under experiments/results/", file=sys.stderr)
        return 2
    latest = None
    payload = None
    for cand in reversed(candidates):
        try:
            loaded = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if any(r.get("model") == "majority" for r in loaded.get("results", [])):
            latest, payload = cand, loaded
            break
    if latest is None or payload is None:
        print("MODEL ERROR: no Phase 5 style experiment results found", file=sys.stderr)
        return 2
    rows = []
    for r in payload["results"]:
        rows.append(
            {
                "model": r["model"],
                "approved_for_paper": r["gate"]["approved_for_paper"],
                "val_balanced_accuracy": r["splits"]["val"]["classification"]["balanced_accuracy"],
                "test_accuracy": r["splits"]["test"]["classification"]["accuracy"],
                "test_balanced_accuracy": r["splits"]["test"]["classification"][
                    "balanced_accuracy"
                ],
                "test_macro_f1": r["splits"]["test"]["classification"]["macro_f1"],
                "test_log_loss": r["splits"]["test"]["classification"].get("log_loss"),
                "test_sim_net_return_pct": r["splits"]["test"]["simulation"][
                    "total_net_return_pct"
                ],
                "test_profit_factor_daily": r["splits"]["test"]["simulation"][
                    "profit_factor_daily"
                ],
                "test_benchmark_return_pct": r["splits"]["test"]["simulation"][
                    "benchmark_total_return_pct"
                ],
            }
        )
    print(json.dumps({"latest_run": str(latest), "models": rows}, indent=2, default=str))
    return 0


def _cmd_models_deep_train(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.models.config import load_models_config
        from quantedge.models.deep_learning.config import DeepTrainingConfig, load_deep_config
        from quantedge.models.deep_learning.runner import run_deep_experiment

        base_cfg = load_models_config(config_dir)
        deep_cfg = load_deep_config(config_dir)
        # CLI overrides for the run
        overrides = {}
        if args.seq_len is not None:
            overrides["seq_len"] = args.seq_len
        if args.epochs is not None:
            overrides["max_epochs"] = args.epochs
        if args.device is not None:
            overrides["device"] = args.device
        if overrides:
            deep_cfg = DeepTrainingConfig(**{**deep_cfg.to_dict(), **overrides})
        model_names = None if (not args.model or args.model == "all") else [args.model]
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else base_cfg.symbols
        )
        summary = run_deep_experiment(
            project_root=root,
            data_dir=data_dir,
            symbols=symbols,
            model_names=model_names,
            config=deep_cfg,
            cost_per_side=base_cfg.transaction_cost_per_side_pct,
            target=args.target or base_cfg.target,
            frequency=args.frequency,
        )
    except Exception as exc:
        print(f"MODEL ERROR: {exc}", file=sys.stderr)
        return 2
    compact = {
        "run_id": summary["run_id"],
        "hardware": summary["hardware"],
        "results_path": summary["results_path"],
        "comparison_path": summary["comparison_path"],
        "exports": summary["exports"],
        "models": [
            {
                "tag": r.get("tag", r["architecture"]),
                "seq_len": r["seq_len"],
                "params": r["params"],
                "train_seconds": r["train_seconds"],
                "peak_vram_gb": r["peak_vram_gb"],
                "approved_for_paper": r["gate"]["approved_for_paper"],
                "test_balanced_accuracy": r["splits"]["test"]["classification"][
                    "balanced_accuracy"
                ],
                "test_macro_f1": r["splits"]["test"]["classification"]["macro_f1"],
                "test_sim_net_return_pct": r["splits"]["test"]["simulation"][
                    "total_net_return_pct"
                ],
            }
            for r in summary["results"]
        ],
    }
    print(json.dumps(compact, indent=2, default=str))
    return 0


def _cmd_news_collect(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.models.config import load_models_config
        from quantedge.news.pipeline import collect_news, load_news_config

        cfg = load_models_config(config_dir)
        news_cfg = load_news_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        report = collect_news(data_dir, news_cfg, symbols, scorer_preference=args.scorer)
    except Exception as exc:
        print(f"NEWS ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, default=str))
    return 0


def _cmd_news_build_features(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.models.config import load_models_config
        from quantedge.news.pipeline import build_sentiment_feature_files

        cfg = load_models_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        results = build_sentiment_feature_files(data_dir, symbols, frequency=args.frequency)
    except Exception as exc:
        print(f"NEWS ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"results": results}, indent=2, default=str))
    return 0


def _cmd_news_evaluate_incremental(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.models.config import load_models_config
        from quantedge.news.pipeline import evaluate_incremental_value

        cfg = load_models_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        result = evaluate_incremental_value(data_dir, symbols, target=args.target or cfg.target)
    except Exception as exc:
        print(f"NEWS ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, default=str))
    return 0


def _cmd_regimes_evaluate(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.regimes.pipeline import build_regimes

        summary = build_regimes(data_dir, config_dir, fetch_vix=not args.no_fetch_vix)
    except Exception as exc:
        print(f"REGIME ERROR: {exc}", file=sys.stderr)
        return 2
    report = summary["report"]
    print(
        json.dumps(
            {
                "path": summary["path"],
                "meta_path": summary["meta_path"],
                "rows": report["rows"],
                "vix_coverage_pct": report["vix_coverage_pct"],
                "stability": report["stability"],
            },
            indent=2,
            default=str,
        )
    )
    return 0


def _cmd_models_ensemble_train(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.ensemble.config import load_ensemble_config
        from quantedge.ensemble.runner import run_ensemble
        from quantedge.models.config import load_models_config

        cfg = load_models_config(config_dir)
        ens_cfg = load_ensemble_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        summary = run_ensemble(
            project_root=root,
            data_dir=data_dir,
            symbols=symbols,
            config=ens_cfg,
            cost_per_side=cfg.transaction_cost_per_side_pct,
            target=args.target or cfg.target,
            frequency=args.frequency,
        )
    except Exception as exc:
        print(f"MODEL ERROR: {exc}", file=sys.stderr)
        return 2
    compact = {
        "run_id": summary["run_id"],
        "eligible_models": summary["meta"]["eligible_models"],
        "gate": summary["meta"]["gate"],
        "artifact_path": summary["artifact_path"],
        "results_path": summary["results_path"],
        "report_path": summary["report_path"],
        "candidates": {
            name: {
                "val_balanced_accuracy": e["val"]["classification"]["balanced_accuracy"],
                "test_balanced_accuracy": e["test"]["classification"]["balanced_accuracy"]
                if e["test"]
                else None,
                "test_sim_net_return_pct": e["test"]["simulation"]["total_net_return_pct"]
                if e["test"]
                else None,
            }
            for name, e in summary["candidates"].items()
        },
    }
    print(json.dumps(compact, indent=2, default=str))
    return 0


def _cmd_strategies_backtest(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.models.config import load_models_config
        from quantedge.strategies.runner import run_strategy_backtest

        cfg = load_models_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        result = run_strategy_backtest(
            args.strategy,
            data_dir,
            config_dir,
            symbols,
            frequency=args.frequency,
            research_override=args.research_override,
        )
    except Exception as exc:
        print(f"STRATEGY ERROR: {exc}", file=sys.stderr)
        return 2
    compact = {k: v for k, v in result.items() if k != "all_trades"}
    print(json.dumps(compact, indent=2, default=str))
    return 0


def _cmd_strategies_status(args) -> int:
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    from quantedge.strategies.runner import all_strategy_statuses

    print(json.dumps(all_strategy_statuses(config_dir, data_dir), indent=2, default=str))
    return 0


def _cmd_backtest_run(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.backtesting.runner import capital_scenarios, run_event_backtest
        from quantedge.models.config import load_models_config

        cfg = load_models_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        if args.capital_scenarios:
            scenarios = capital_scenarios(
                args.strategy,
                data_dir,
                config_dir,
                symbols,
                research_override=args.research_override,
            )
            print(
                json.dumps(
                    {"strategy": args.strategy, "scenarios": scenarios}, indent=2, default=str
                )
            )
            return 0
        result = run_event_backtest(
            args.strategy,
            data_dir,
            config_dir,
            symbols,
            capital=args.capital,
            frequency=args.frequency,
            walk_forward_folds=args.walk_forward_folds,
            research_override=args.research_override,
            regime_block=(
                [s.strip() for s in args.regime_block.split(",") if s.strip()]
                if getattr(args, "regime_block", None)
                else None
            ),
        )
    except Exception as exc:
        print(f"BACKTEST ERROR: {exc}", file=sys.stderr)
        return 2
    compact = {k: v for k, v in result.items() if k not in ("folds",)}
    if result.get("folds"):
        compact["folds_summary"] = [
            {
                "fold": f["fold"],
                "return": f["metrics"].get("total_return_pct"),
                "trades": f["metrics"].get("trades"),
                "max_dd": f["metrics"].get("max_drawdown_pct"),
            }
            for f in result["folds"]
        ]
    print(json.dumps(compact, indent=2, default=str))
    return 0


def _cmd_risk_test(args) -> int:
    """Exercise the risk engine gates on synthetic contexts (no orders)."""
    from datetime import UTC, datetime, timedelta

    from quantedge.core.config import load_settings
    from quantedge.risk.engine import RiskContext, RiskEngine
    from quantedge.strategies.base import Signal

    config_dir = _resolve_config_dir(args)
    settings = load_settings(config_dir)

    def fresh_engine():
        return RiskEngine(risk_config=settings.risk)

    base_ts = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)  # Monday

    def sig(**kw):
        defaults = dict(
            strategy_id="swing",
            symbol="RELIANCE",
            timestamp=base_ts,
            direction=1,
            entry_ref=1300.0,
            stop_ref=1240.0,
            target_ref=1420.0,
            expected_holding_bars=20,
            estimated_risk_pct=0.046,
            expected_return_pct=0.092,
            confidence=0.7,
        )
        defaults.update(kw)
        return Signal(**defaults)

    def ctx(**kw):
        defaults = dict(
            timestamp=base_ts,
            equity_inr=500_000.0,
            cash_inr=500_000.0,
            day_start_equity_inr=500_000.0,
            week_start_equity_inr=500_000.0,
        )
        defaults.update(kw)
        return RiskContext(**defaults)

    cases = {
        "valid_signal": fresh_engine().evaluate(sig(), ctx()),
        "stale_data": fresh_engine().evaluate(sig(), ctx(data_fresh=False)),
        "duplicate_position": fresh_engine().evaluate(
            sig(), ctx(open_positions={"RELIANCE": {"quantity": 10, "entry_price": 1300.0}})
        ),
        "daily_loss_limit": fresh_engine().evaluate(sig(), ctx(daily_pnl_inr=-6000.0)),
        "scalping_hard_disabled": fresh_engine().evaluate(sig(strategy_id="scalping"), ctx()),
        "model_not_approved": fresh_engine().evaluate(sig(), ctx(model_approved=False)),
        "tiny_capital_sizing": fresh_engine().evaluate(
            sig(),
            ctx(
                equity_inr=20_000.0,
                cash_inr=20_000.0,
                day_start_equity_inr=20_000.0,
                week_start_equity_inr=20_000.0,
            ),
        ),
        "market_closed_sunday": fresh_engine().evaluate(
            sig(timestamp=base_ts + timedelta(days=5)), ctx(timestamp=base_ts + timedelta(days=5))
        ),
    }
    out = {
        name: {"approved": d.approved, "quantity": d.quantity, "reasons": list(d.reasons)}
        for name, d in cases.items()
    }
    print(json.dumps(out, indent=2, default=str))
    return 0


def _paper_service(args):
    from quantedge.services.paper_trading_service import PaperTradingService

    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    from quantedge.models.config import load_models_config

    cfg = load_models_config(config_dir)
    symbols = (
        [s.strip() for s in args.symbols.split(",") if s.strip()]
        if getattr(args, "symbols", None)
        else cfg.symbols
    )
    return (
        PaperTradingService(
            project_root=root,
            data_dir=data_dir,
            config_dir=config_dir,
            symbols=symbols,
            strategy_id=args.strategy,
            capital_inr=args.capital,
            mode="intraday" if args.strategy == "intraday" else "delivery",
            signal_source=args.signal_source,
            research_override=args.research_override,
        ),
        root,
        data_dir,
    )


def _cmd_paper_start(args) -> int:
    setup_logging("INFO")
    try:
        service, root, data_dir = _paper_service(args)
        from quantedge.data.storage import ParquetStore

        store = ParquetStore(data_dir)
        freq = "5m" if args.strategy == "intraday" else "1d"
        bars_by_symbol = {}
        for symbol in service.symbols:
            path = store.processed_path(symbol, freq)
            if path.is_file():
                import pandas as pd

                bars_by_symbol[symbol] = pd.read_parquet(path, engine="pyarrow")
        if not bars_by_symbol:
            print(f"PAPER ERROR: no processed {freq} bars found", file=sys.stderr)
            return 2
        service.run_replay(bars_by_symbol, max_bars_per_symbol=args.limit_bars)
        from datetime import UTC, datetime

        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        outputs = service.write_outputs(root / "reports" / "paper_trading", run_id)
    except Exception as exc:
        print(f"PAPER ERROR: {exc}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "run_id": run_id,
                "outputs": {k: v for k, v in outputs.items() if k != "report"},
                "summary": {
                    k: outputs["report"][k]
                    for k in (
                        "strategy_id",
                        "equity_inr",
                        "total_return_pct",
                        "closed_trades",
                        "realized_pnl_inr",
                        "reconciliation",
                    )
                },
            },
            indent=2,
            default=str,
        )
    )
    return 0


def _cmd_paper_live(args) -> int:
    setup_logging("INFO")
    try:
        service, root, _data_dir = _paper_service(args)
        from quantedge.data.providers.yahoo import YahooChartProvider
        from quantedge.models.dataset import (
            load_panel,  # noqa: F401 (ensures data deps import cleanly)
        )

        provider = YahooChartProvider(timeout=20)
        freq = "5m" if args.strategy == "intraday" else "1d"
        period = "1mo" if freq == "5m" else "1y"

        def fetcher(symbols):
            out = {}
            from quantedge.data.cleaning import bars_to_frame

            for symbol in symbols:
                bars = provider.get_historical_data(symbol, frequency=freq, period=period)
                out[symbol] = bars_to_frame(bars)
            return out

        cycles = service.run_live_cycles(fetcher, cycles=args.cycles)
        from datetime import UTC, datetime

        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        outputs = service.write_outputs(root / "reports" / "paper_trading", run_id)
    except Exception as exc:
        print(f"PAPER ERROR: {exc}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "run_id": run_id,
                "cycles": cycles,
                "outputs": {k: v for k, v in outputs.items() if k != "report"},
                "health": service.health(),
            },
            indent=2,
            default=str,
        )
    )
    return 0


def _cmd_paper_report(args) -> int:
    root = _project_root()
    reports_dir = root / "reports" / "paper_trading"
    candidates = sorted(reports_dir.glob("paper_*_report.json")) if reports_dir.is_dir() else []
    if not candidates:
        print("PAPER ERROR: no paper reports found", file=sys.stderr)
        return 2
    print(candidates[-1].read_text(encoding="utf-8"))
    return 0


def _cmd_paper_review(args) -> int:
    root = _project_root()
    reports_dir = args.reports_dir or (root / "reports" / "paper_trading")
    snapshot_path = args.snapshot_path or (reports_dir / "clock_state.json")
    try:
        from quantedge.services.paper_review import write_review

        md_path, summary = write_review(reports_dir, snapshot_path)
    except Exception as exc:
        print(f"PAPER ERROR: {exc}", file=sys.stderr)
        return 2
    summary["review_md"] = str(md_path)
    print(json.dumps(summary, indent=2, default=str))
    return 0


def _cmd_paper_drill(args) -> int:
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    from quantedge.models.config import load_models_config
    from quantedge.services.paper_trading_service import run_incident_drills

    cfg = load_models_config(config_dir)
    results = run_incident_drills(root, data_dir, config_dir, cfg.symbols)
    print(json.dumps(results, indent=2, default=str))
    return 0 if all(v.get("pass") for v in results.values()) else 2


def _cmd_broker_test_connection(args) -> int:
    try:
        from quantedge.execution.broker_factory import get_broker

        broker = get_broker(args.broker)
        ok = broker.authenticate()
    except Exception as exc:
        print(f"BROKER ERROR: {exc}", file=sys.stderr)
        return 2
    profile = getattr(broker, "profile", {}) or {}
    print(
        json.dumps(
            {
                "broker": args.broker,
                "authenticated": bool(ok),
                "user_id": profile.get("user_id"),
                "exchanges": profile.get("exchanges"),
                "products": profile.get("products"),
                "note": "read-only check only; no orders were placed",
            },
            indent=2,
            default=str,
        )
    )
    return 0


def _cmd_monitoring_health(args) -> int:
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    from quantedge.monitoring.alerts import evaluate_alerts
    from quantedge.monitoring.health import run_health_checks

    report = run_health_checks(
        config_dir=config_dir, data_dir=data_dir, database_url=args.database_url
    )
    report["alerts"] = evaluate_alerts(report)
    print(json.dumps(report, indent=2, default=str))
    return 2 if report["status"] == "fail" else 0


def _cmd_models_walkforward(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        import json as _json
        from datetime import UTC, datetime

        from quantedge.models.config import load_models_config
        from quantedge.models.walkforward import run_walk_forward, select_hyperparams

        cfg = load_models_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        model_names = tuple(s.strip() for s in args.models.split(",") if s.strip())
        chosen = select_hyperparams(
            data_dir,
            symbols,
            target=args.target or cfg.target,
            frequency=args.frequency,
            random_state=cfg.random_state,
        )
        summary = run_walk_forward(
            data_dir,
            symbols,
            model_names=model_names,
            target=args.target or cfg.target,
            frequency=args.frequency,
            n_folds=args.folds,
            random_state=cfg.random_state,
            cost_per_side=cfg.transaction_cost_per_side_pct,
            chosen_params=chosen,
        )
    except Exception as exc:
        print(f"MODEL ERROR: {exc}", file=sys.stderr)
        return 2
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    reports_dir = root / "reports" / "model_evaluation"
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / f"walkforward_{run_id}.json"
    out_path.write_text(
        _json.dumps({"chosen_hyperparams": chosen, **summary}, indent=2, default=str),
        encoding="utf-8",
    )
    compact = {
        "chosen_hyperparams": chosen,
        "report_path": str(out_path),
        "pooled": {
            name: {
                "balanced_accuracy": r["pooled_oof"]["classification"]["balanced_accuracy"],
                "macro_f1": r["pooled_oof"]["classification"]["macro_f1"],
                "sim_net_return_pct": r["pooled_oof"]["simulation"]["total_net_return_pct"],
                "sim_profit_factor": r["pooled_oof"]["simulation"]["profit_factor_daily"],
                "folds_bal_acc": [f["balanced_accuracy"] for f in r["folds"]],
            }
            for name, r in summary["results"].items()
        },
    }
    print(json.dumps(compact, indent=2, default=str))
    return 0


def _cmd_fundamentals_fetch(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.data.universe_history import load_membership_index
        from quantedge.fundamentals.pipeline import fetch_fundamentals

        pit_path = config_dir / "universe_history.csv"
        if pit_path.is_file():
            symbols = sorted(load_membership_index(pit_path).keys())
        else:
            from quantedge.models.config import load_models_config

            symbols = load_models_config(config_dir).symbols
        if args.symbols:
            symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
        report = fetch_fundamentals(symbols, data_dir, delay_seconds=args.delay)
    except Exception as exc:
        print(f"FUNDAMENTALS ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, default=str))
    return 0


def _cmd_fundamentals_refresh_dates(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.data.universe_history import load_membership_index
        from quantedge.fundamentals.pipeline import refresh_announcement_dates

        pit_path = config_dir / "universe_history.csv"
        if pit_path.is_file():
            symbols = sorted(load_membership_index(pit_path).keys())
        else:
            from quantedge.models.config import load_models_config

            symbols = load_models_config(config_dir).symbols
        if args.symbols:
            symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
        report = refresh_announcement_dates(symbols, data_dir, delay_seconds=args.delay)
    except Exception as exc:
        print(f"ANNOUNCEMENT DATES ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, default=str))
    return 0


def _cmd_fundamentals_build(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.data.universe_history import load_membership_index
        from quantedge.fundamentals.pipeline import build_fundamental_feature_files

        pit_path = config_dir / "universe_history.csv"
        if pit_path.is_file():
            symbols = sorted(load_membership_index(pit_path).keys())
        else:
            from quantedge.models.config import load_models_config

            symbols = load_models_config(config_dir).symbols
        if args.symbols:
            symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
        results = build_fundamental_feature_files(data_dir, symbols, frequency=args.frequency)
    except Exception as exc:
        print(f"FUNDAMENTALS ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"results": results}, indent=2, default=str))
    return 0


def _cmd_models_optuna(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from datetime import UTC, datetime

        from quantedge.models.config import load_models_config
        from quantedge.models.optuna_search import search_for_model

        cfg = load_models_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        result = search_for_model(
            args.model,
            data_dir,
            symbols,
            target=args.target or cfg.target,
            frequency=args.frequency,
            n_trials=args.trials,
            random_state=cfg.random_state,
        )
        reports_dir = root / "reports" / "model_evaluation"
        reports_dir.mkdir(parents=True, exist_ok=True)
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        out_path = reports_dir / f"optuna_{args.model}_{run_id}.json"
        payload = {
            "run_id": run_id,
            "selection": "train/val only (log-loss); test untouched",
            **result,
        }
        if args.apply_walkforward:
            from quantedge.models.walkforward import run_walk_forward

            wf = run_walk_forward(
                data_dir,
                symbols,
                model_names=(args.model,),
                target=args.target or cfg.target,
                frequency=args.frequency,
                n_folds=args.folds,
                random_state=cfg.random_state,
                cost_per_side=cfg.transaction_cost_per_side_pct,
                chosen_params={args.model: {"params": result["best_params"]}},
            )
            payload["walkforward"] = wf
        out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    except Exception as exc:
        print(f"MODEL ERROR: {exc}", file=sys.stderr)
        return 2
    compact = {
        "report_path": str(out_path),
        "model": result["model"],
        "default_val_log_loss": result["default_val_log_loss"],
        "best_val_log_loss": result["best_val_log_loss"],
        "best_params": result["best_params"],
    }
    if args.apply_walkforward:
        compact["walkforward_pooled"] = payload["walkforward"]["results"][args.model]["pooled_oof"][
            "classification"
        ]
        compact["walkforward_sim"] = payload["walkforward"]["results"][args.model]["pooled_oof"][
            "simulation"
        ]["total_net_return_pct"]
    print(json.dumps(compact, indent=2, default=str))
    return 0


def _cmd_paper_clock(args) -> int:
    setup_logging("INFO")
    root = _project_root()
    config_dir = _resolve_config_dir(args)
    data_dir = args.data_dir or (root / "data")
    try:
        from quantedge.models.config import load_models_config
        from quantedge.services.paper_clock import PaperClockRunner
        from quantedge.services.paper_trading_service import PaperTradingService

        cfg = load_models_config(config_dir)
        symbols = (
            [s.strip() for s in args.symbols.split(",") if s.strip()]
            if args.symbols
            else cfg.symbols
        )
        service = PaperTradingService(
            project_root=root,
            data_dir=data_dir,
            config_dir=config_dir,
            symbols=symbols,
            strategy_id=args.strategy,
            capital_inr=args.capital,
            mode="intraday" if args.strategy == "intraday" else "delivery",
            signal_source=args.signal_source,
            research_override=args.research_override,
        )
        from quantedge.data.providers.yahoo import YahooChartProvider

        provider = YahooChartProvider(timeout=20)
        freq = "5m" if args.strategy == "intraday" else "1d"
        period = "1mo" if freq == "5m" else "1y"

        def fetcher(syms):
            from quantedge.data.cleaning import bars_to_frame

            return {
                s: bars_to_frame(provider.get_historical_data(s, frequency=freq, period=period))
                for s in syms
            }

        snapshot_path = args.snapshot_path or (
            root / "reports" / "paper_trading" / "clock_state.json"
        )
        runner = PaperClockRunner(
            service,
            fetcher,
            interval_seconds=args.interval_seconds,
            max_cycles=(args.cycles if args.cycles and args.cycles > 0 else None),
            snapshot_path=snapshot_path,
            save_every_cycles=args.snapshot_every,
            output_dir=root / "reports" / "paper_trading",
            shadow_models_dir=(root / "models" if args.shadow_barrier_hv else None),
            shadow_path=(
                root / "reports" / "paper_trading" / "shadow_barrier_hv.jsonl"
                if args.shadow_barrier_hv
                else None
            ),
        )
        resumed = runner.restore_snapshot_if_exists() if args.resume else False
        summary = runner.run()
    except Exception as exc:
        print(f"PAPER ERROR: {exc}", file=sys.stderr)
        return 2
    summary["resumed_from_snapshot"] = bool(resumed)
    print(json.dumps(summary, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="quantedge", description="QuantEdge AI (Phase 1 foundation)"
    )
    parser.add_argument("--version", action="store_true", help="print version and exit")
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help=(
            "config directory containing app.yaml and risk.yaml "
            "(default: QUANTEDGE_CONFIG_DIR or <root>/config)"
        ),
    )
    sub = parser.add_subparsers(dest="command")

    sys_parser = sub.add_parser("system", help="system commands")
    sys_sub = sys_parser.add_subparsers(dest="system_command", required=True)
    sys_sub.add_parser("health", help="validate config and print environment report (JSON)")
    sys_sub.add_parser("config", help="print validated configuration (JSON)")

    data_parser = sub.add_parser("data", help="market data commands (Phase 2)")
    data_sub = data_parser.add_subparsers(dest="data_command", required=True)
    dl = data_sub.add_parser(
        "download", help="ingest universe symbols -> raw CSV + processed Parquet"
    )
    dl.add_argument("--provider", default=None, help="yahoo (default from config) or csv")
    dl.add_argument("--frequency", default=None, help="1m, 5m, 15m, 60m, 1d (default from config)")
    dl.add_argument("--period", default=None, help="yahoo range: 1mo, 6mo, 1y, 2y, 5y, max")
    dl.add_argument(
        "--start",
        default=None,
        help="ISO date lower bound (e.g. 2010-01-01); sends period1 to the provider, "
        "which keeps daily granularity where yahoo range=max would return monthly",
    )
    dl.add_argument("--end", default=None, help="ISO date upper bound (default: now)")
    dl.add_argument(
        "--symbols", default=None, help="comma-separated canonical symbols, e.g. RELIANCE,TCS"
    )
    dl.add_argument(
        "--data-dir", type=Path, default=None, help="data directory (default: <root>/data)"
    )
    dl.add_argument("--reports-dir", type=Path, default=None, help="quality-report directory")
    val = data_sub.add_parser("validate", help="validate processed Parquet files (JSON)")
    val.add_argument(
        "--data-dir", type=Path, default=None, help="data directory (default: <root>/data)"
    )

    db_parser = sub.add_parser("db", help="database commands (Phase 3)")
    db_sub = db_parser.add_subparsers(dest="db_command", required=True)
    db_init = db_sub.add_parser("init", help="create tables (idempotent)")
    db_init.add_argument("--database-url", default=None, help="override config/database.yaml / env")
    db_sync = db_sub.add_parser("sync", help="sync processed Parquet bars into the database")
    db_sync.add_argument("--database-url", default=None)
    db_sync.add_argument("--data-dir", type=Path, default=None)

    feat_parser = sub.add_parser("features", help="feature engineering (Phase 3)")
    feat_sub = feat_parser.add_subparsers(dest="features_command", required=True)
    fb = feat_sub.add_parser("build", help="build feature datasets from processed Parquet")
    fb.add_argument("--frequency", default="1d")
    fb.add_argument("--data-dir", type=Path, default=None)
    fb.add_argument(
        "--database-url", default=None, help="if set, register features_metadata in this DB"
    )

    labels_parser = sub.add_parser("labels", help="label generation (Phase 4)")
    labels_sub = labels_parser.add_subparsers(dest="labels_command", required=True)
    lg = labels_sub.add_parser("generate", help="generate + validate + save labels v1")
    lg.add_argument("--frequency", default="1d")
    lg.add_argument("--data-dir", type=Path, default=None)

    models_parser = sub.add_parser("models", help="baseline/ML models (Phase 5)")
    models_sub = models_parser.add_subparsers(dest="models_command", required=True)
    mt = models_sub.add_parser("train", help="train model(s); default all")
    mt.add_argument(
        "--model",
        default="all",
        help="all|majority|neutral|logistic_regression|random_forest|xgboost|lightgbm|catboost",
    )
    mt.add_argument("--target", default=None)
    mt.add_argument("--frequency", default="1d")
    mt.add_argument(
        "--symbols", default=None, help="comma-separated symbols (default config/models.yaml)"
    )
    mt.add_argument("--data-dir", type=Path, default=None)
    mt.add_argument("--database-url", default=None, help="register experiment+models in this DB")
    mt.add_argument("--git-commit", default=None)
    mt.add_argument(
        "--features-version",
        default=None,
        help="feature dataset version to load (default: loader default, currently v4)",
    )
    mt.add_argument(
        "--labels-version",
        default=None,
        help="label dataset version to load (default: loader default, currently v1)",
    )
    me = models_sub.add_parser("evaluate", help="evaluate a saved artifact on val/test")
    me.add_argument("--artifact", type=Path, required=True)
    me.add_argument("--target", default=None)
    me.add_argument("--frequency", default=None)
    me.add_argument("--data-dir", type=Path, default=None)
    me.add_argument(
        "--symbols",
        default=None,
        help="comma-separated symbols (default: recorded run meta when the artifact is found)",
    )
    me.add_argument(
        "--features-version",
        default=None,
        help="override feature version (default: recorded run meta, else loader default)",
    )
    me.add_argument(
        "--labels-version",
        default=None,
        help="override label version (default: recorded run meta, else loader default)",
    )
    models_sub.add_parser("compare", help="compare models from the latest experiment run (JSON)")
    mdt = models_sub.add_parser("deep-train", help="train deep sequence models (Phase 6)")
    mdt.add_argument("--model", default="all", help="all|lstm|gru|tcn|transformer")
    mdt.add_argument("--seq-len", type=int, default=None)
    mdt.add_argument("--epochs", type=int, default=None)
    mdt.add_argument("--device", default=None, help="auto|cpu|cuda")
    mdt.add_argument("--target", default=None)
    mdt.add_argument("--frequency", default="1d")
    mdt.add_argument("--symbols", default=None)
    mdt.add_argument("--data-dir", type=Path, default=None)
    mwf = models_sub.add_parser(
        "walkforward", help="expanding-window WF evaluation (improvement cycle)"
    )
    mwf.add_argument("--models", default="logistic_regression,lightgbm")
    mwf.add_argument("--folds", type=int, default=4)
    mwf.add_argument("--target", default=None)
    mwf.add_argument("--frequency", default="1d")
    mwf.add_argument("--symbols", default=None)
    mwf.add_argument("--data-dir", type=Path, default=None)
    opt = models_sub.add_parser("optuna", help="Optuna search on train/val only (cycle 3)")
    opt.add_argument(
        "--model",
        required=True,
        choices=["logistic_regression", "lightgbm", "xgboost", "random_forest", "catboost"],
    )
    opt.add_argument("--trials", type=int, default=20)
    opt.add_argument("--target", default=None)
    opt.add_argument("--frequency", default="1d")
    opt.add_argument("--symbols", default=None)
    opt.add_argument("--data-dir", type=Path, default=None)
    opt.add_argument("--apply-walkforward", action="store_true")
    opt.add_argument("--folds", type=int, default=4)
    ens = models_sub.add_parser("ensemble-train", help="validation-selected ensemble (Phase 8)")
    ens.add_argument("--target", default=None)
    ens.add_argument("--frequency", default="1d")
    ens.add_argument("--symbols", default=None)
    ens.add_argument("--data-dir", type=Path, default=None)

    news_parser = sub.add_parser("news", help="news/sentiment (Phase 7)")
    news_sub = news_parser.add_subparsers(dest="news_command", required=True)
    nc = news_sub.add_parser("collect", help="ingest NSE/RSS/Yahoo news, dedupe, score")
    nc.add_argument("--symbols", default=None)
    nc.add_argument("--scorer", default="finbert", choices=["finbert", "lexicon"])
    nc.add_argument("--data-dir", type=Path, default=None)
    news_sub.add_parser("build-features", help="build causal sentiment feature files")
    bf = news_sub.choices["build-features"]
    bf.add_argument("--symbols", default=None)
    bf.add_argument("--frequency", default="1d")
    bf.add_argument("--data-dir", type=Path, default=None)
    ei = news_sub.add_parser("evaluate-incremental", help="sentiment incremental-value protocol")
    ei.add_argument("--symbols", default=None)
    ei.add_argument("--target", default=None)
    ei.add_argument("--data-dir", type=Path, default=None)

    bt_parser = sub.add_parser("backtest", help="event-driven backtesting (Phase 10)")
    bt_sub = bt_parser.add_subparsers(dest="backtest_command", required=True)
    br = bt_sub.add_parser("run", help="run event-driven backtest through the risk engine")
    br.add_argument(
        "--strategy",
        required=True,
        choices=["swing", "intraday", "positional", "scalping", "pead"],
    )
    br.add_argument("--capital", type=float, default=100_000.0)
    br.add_argument(
        "--capital-scenarios", action="store_true", help="run 20k/100k/500k scan instead"
    )
    br.add_argument("--frequency", default=None)
    br.add_argument("--symbols", default=None)
    br.add_argument("--data-dir", type=Path, default=None)
    br.add_argument("--walk-forward-folds", type=int, default=1)
    br.add_argument("--research-override", action="store_true")
    br.add_argument(
        "--regime-block",
        default=None,
        help="comma-separated causal regime labels to block at entry (research filter)",
    )

    risk_parser = sub.add_parser("risk", help="risk engine (Phase 10)")
    risk_sub = risk_parser.add_subparsers(dest="risk_command", required=True)
    risk_sub.add_parser("test", help="exercise risk gates on synthetic contexts")

    fund_parser = sub.add_parser("fundamentals", help="point-in-time fundamentals (cycle 3)")
    fund_sub = fund_parser.add_subparsers(dest="fundamentals_command", required=True)
    ff = fund_sub.add_parser(
        "fetch", help="fetch Screener quarterly/annual results for membership symbols"
    )
    ff.add_argument("--symbols", default=None)
    ff.add_argument("--delay", type=float, default=0.4)
    ff.add_argument("--data-dir", type=Path, default=None)
    fb2 = fund_sub.add_parser("build-features", help="build PIT fundamental feature files")
    fb2.add_argument("--symbols", default=None)
    fb2.add_argument("--frequency", default="1d")
    fb2.add_argument("--data-dir", type=Path, default=None)
    fb3 = fund_sub.add_parser(
        "refresh-dates",
        help="merge-refresh NSE result-announcement dates only (never removes stored rows)",
    )
    fb3.add_argument("--symbols", default=None)
    fb3.add_argument("--delay", type=float, default=0.4)
    fb3.add_argument("--data-dir", type=Path, default=None)

    mon_parser = sub.add_parser("monitoring", help="system monitoring (Phase 13)")
    mon_sub = mon_parser.add_subparsers(dest="monitoring_command", required=True)
    mh = mon_sub.add_parser("health", help="run health checks (config/db/data/disk)")
    mh.add_argument("--data-dir", type=Path, default=None)
    mh.add_argument("--database-url", default=None)

    broker_parser = sub.add_parser(
        "broker", help="live broker adapters (Phase 12, non-live default)"
    )
    broker_sub = broker_parser.add_subparsers(dest="broker_command", required=True)
    bt_conn = broker_sub.add_parser(
        "test-connection", help="read-only profile check (needs env credentials)"
    )
    bt_conn.add_argument("--broker", default="kite", choices=["kite", "kite_connect", "paper"])

    paper_parser = sub.add_parser("paper", help="paper trading (Phase 11, simulated only)")
    paper_sub = paper_parser.add_subparsers(dest="paper_command", required=True)
    ps = paper_sub.add_parser("start", help="run a bounded replay paper session")
    ps.add_argument("--strategy", default="swing", choices=["swing", "intraday", "positional"])
    ps.add_argument("--capital", type=float, default=100_000.0)
    ps.add_argument("--symbols", default=None)
    ps.add_argument("--data-dir", type=Path, default=None)
    ps.add_argument("--signal-source", default="rule", choices=["rule", "ensemble"])
    ps.add_argument("--limit-bars", type=int, default=None)
    ps.add_argument("--research-override", action="store_true")
    pl = paper_sub.add_parser(
        "live", help="poll live-ish Yahoo bars for N cycles (paper fills only)"
    )
    pl.add_argument("--strategy", default="swing", choices=["swing", "intraday", "positional"])
    pl.add_argument("--capital", type=float, default=100_000.0)
    pl.add_argument("--symbols", default=None)
    pl.add_argument("--data-dir", type=Path, default=None)
    pl.add_argument("--signal-source", default="rule", choices=["rule", "ensemble"])
    pl.add_argument("--cycles", type=int, default=2)
    pl.add_argument("--research-override", action="store_true")
    paper_sub.add_parser("report", help="print latest paper session report JSON")
    prev = paper_sub.add_parser(
        "review", help="summarize forward paper-clock evidence (weekly review)"
    )
    prev.add_argument("--reports-dir", type=Path, default=None)
    prev.add_argument("--snapshot-path", type=Path, default=None)
    pc = paper_sub.add_parser(
        "clock", help="continuous paper clock (bounded by --cycles; 0 = infinite)"
    )
    pc.add_argument("--strategy", default="swing", choices=["swing", "intraday", "positional"])
    pc.add_argument("--capital", type=float, default=100_000.0)
    pc.add_argument("--symbols", default=None)
    pc.add_argument("--data-dir", type=Path, default=None)
    pc.add_argument("--signal-source", default="rule", choices=["rule", "ensemble"])
    pc.add_argument("--cycles", type=int, default=2, help="0 = run until stopped")
    pc.add_argument("--interval-seconds", type=float, default=300.0)
    pc.add_argument("--snapshot-path", type=Path, default=None)
    pc.add_argument("--snapshot-every", type=int, default=1)
    pc.add_argument("--resume", action="store_true", help="restore state from snapshot file")
    pc.add_argument("--research-override", action="store_true")
    pc.add_argument(
        "--shadow-barrier-hv",
        action="store_true",
        help="log HIGH_VOLATILITY barrier shadow signals (never orders)",
    )
    pd_drill = paper_sub.add_parser(
        "drill", help="run incident drills (duplicate/disconnect/feed/kill)"
    )
    pd_drill.add_argument("--data-dir", type=Path, default=None)

    strat_parser = sub.add_parser("strategies", help="trading strategies (Phase 9)")
    strat_sub = strat_parser.add_subparsers(dest="strategies_command", required=True)
    sb = strat_sub.add_parser("backtest", help="prototype backtest (research only, no orders)")
    sb.add_argument(
        "--strategy",
        required=True,
        choices=["swing", "intraday", "positional", "scalping", "pead"],
    )
    sb.add_argument("--frequency", default=None)
    sb.add_argument("--symbols", default=None)
    sb.add_argument("--data-dir", type=Path, default=None)
    sb.add_argument(
        "--research-override",
        action="store_true",
        help="evaluate even if disabled in config (offline only)",
    )
    ss = strat_sub.add_parser("status", help="show strategy enablement/status")
    ss.add_argument("--data-dir", type=Path, default=None)

    regimes_parser = sub.add_parser("regimes", help="market regimes (Phase 7)")
    regimes_sub = regimes_parser.add_subparsers(dest="regimes_command", required=True)
    re_ev = regimes_sub.add_parser(
        "evaluate", help="fit detectors (train only) and evaluate regimes"
    )
    re_ev.add_argument("--data-dir", type=Path, default=None)
    re_ev.add_argument(
        "--no-fetch-vix", action="store_true", help="use existing India VIX parquet only"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "version", False):
        from quantedge import __version__

        print(__version__)
        return 0

    if args.command == "data":
        if args.data_command == "download":
            return _cmd_data_download(args)
        if args.data_command == "validate":
            return _cmd_data_validate(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "db":
        if args.db_command == "init":
            return _cmd_db_init(args)
        if args.db_command == "sync":
            return _cmd_db_sync(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "features":
        if args.features_command == "build":
            return _cmd_features_build(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "labels":
        if args.labels_command == "generate":
            return _cmd_labels_generate(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "models":
        if args.models_command == "train":
            return _cmd_models_train(args)
        if args.models_command == "evaluate":
            return _cmd_models_evaluate(args)
        if args.models_command == "compare":
            return _cmd_models_compare(args)
        if args.models_command == "deep-train":
            return _cmd_models_deep_train(args)
        if args.models_command == "ensemble-train":
            return _cmd_models_ensemble_train(args)
        if args.models_command == "walkforward":
            return _cmd_models_walkforward(args)
        if args.models_command == "optuna":
            return _cmd_models_optuna(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "news":
        if args.news_command == "collect":
            return _cmd_news_collect(args)
        if args.news_command == "build-features":
            return _cmd_news_build_features(args)
        if args.news_command == "evaluate-incremental":
            return _cmd_news_evaluate_incremental(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "backtest":
        if args.backtest_command == "run":
            return _cmd_backtest_run(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "risk":
        if args.risk_command == "test":
            return _cmd_risk_test(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "fundamentals":
        if args.fundamentals_command == "fetch":
            return _cmd_fundamentals_fetch(args)
        if args.fundamentals_command == "build-features":
            return _cmd_fundamentals_build(args)
        if args.fundamentals_command == "refresh-dates":
            return _cmd_fundamentals_refresh_dates(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "monitoring":
        if args.monitoring_command == "health":
            return _cmd_monitoring_health(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "broker":
        if args.broker_command == "test-connection":
            return _cmd_broker_test_connection(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "paper":
        if args.paper_command == "start":
            return _cmd_paper_start(args)
        if args.paper_command == "live":
            return _cmd_paper_live(args)
        if args.paper_command == "report":
            return _cmd_paper_report(args)
        if args.paper_command == "review":
            return _cmd_paper_review(args)
        if args.paper_command == "drill":
            return _cmd_paper_drill(args)
        if args.paper_command == "clock":
            return _cmd_paper_clock(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "strategies":
        if args.strategies_command == "backtest":
            return _cmd_strategies_backtest(args)
        if args.strategies_command == "status":
            return _cmd_strategies_status(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command == "regimes":
        if args.regimes_command == "evaluate":
            return _cmd_regimes_evaluate(args)
        parser.print_help(sys.stderr)
        return 2

    if args.command != "system":
        parser.print_help(sys.stderr)
        return 2

    try:
        settings = load_settings(args.config_dir)
    except ConfigError as exc:
        print(f"CONFIG ERROR: {exc}", file=sys.stderr)
        return 2

    setup_logging(settings.app.log_level)
    log.info("quantedge starting (environment=%s)", settings.app.environment)

    if args.system_command == "health":
        return _cmd_health(settings, args.config_dir)
    if args.system_command == "config":
        return _cmd_config(settings)

    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
