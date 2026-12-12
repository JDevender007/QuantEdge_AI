"""Phase 6 deep-learning tests (small synthetic frames, CPU-safe)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import torch

from quantedge.models.deep_learning.config import DeepTrainingConfig
from quantedge.models.deep_learning.device import device_info
from quantedge.models.deep_learning.models import MODEL_NAMES_DEEP, build_model, count_parameters
from quantedge.models.deep_learning.sequences import build_sequences_from_panel
from quantedge.models.deep_learning.training import (
    export_torchscript,
    load_checkpoint_model,
    train_deep_model,
)


def _panel(n_symbols=2, n=120):
    frames = []
    for s in range(n_symbols):
        for i in range(n):
            split = "train" if i < 70 else ("val" if i < 90 else "test")
            frames.append(
                {
                    "timestamp": datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=i),
                    "symbol": f"S{s}",
                    "split": split,
                    "f1": float(i % 13),
                    "f2": float((i * 7) % 17),
                    "direction_5": [-1, 0, 1][i % 3],
                    "next_log_ret": 0.001,
                }
            )
    return pd.DataFrame(frames)


def test_device_info_shape():
    info = device_info()
    assert "torch_version" in info and "cuda_available" in info
    if info["cuda_available"]:
        assert info["device_name"]


def test_sequences_no_cross_symbol_and_causal_shape():
    panel = _panel()
    data = build_sequences_from_panel(panel, ["f1", "f2"], seq_len=10)
    for split in ("train", "val", "test"):
        x = data.X[split]
        assert x.ndim == 3 and x.shape[1] == 10 and x.shape[2] == 2
        assert len(x) == len(data.y[split]) == len(data.meta[split])
        assert set(data.meta[split]["symbol"]) <= {"S0", "S1"}
    # first train sample window ends at positional index 9 for its symbol:
    # its meta timestamp must equal that bar's timestamp (target bar = window end)
    first_ts = data.meta["train"]["timestamp"].iloc[0]
    assert first_ts == panel[panel["symbol"] == "S0"].iloc[9]["timestamp"]


def test_sequence_scaling_train_only():
    panel = _panel()
    data = build_sequences_from_panel(panel, ["f1", "f2"], seq_len=5)
    # transformed train values are scaled with train statistics:
    # overall train-window mean per feature should be ~0 (clipping aside)
    for j in range(2):
        vals = data.X["train"][:, :, j].ravel()
        assert abs(float(vals.mean())) < 0.35


def test_all_architectures_forward_shape():
    x = torch.randn(4, 12, 7)
    for name in MODEL_NAMES_DEEP:
        model = build_model(name, input_size=7, hidden_size=16)
        out = model(x)
        assert out.shape == (4, 3), name
        assert count_parameters(model) > 0


def test_train_lstm_smoke_and_checkpoint(tmp_path):
    panel = _panel(n_symbols=2, n=120)
    data = build_sequences_from_panel(panel, ["f1", "f2"], seq_len=8)
    cfg = DeepTrainingConfig(
        seq_len=8,
        hidden_size=16,
        batch_size=16,
        max_epochs=3,
        early_stopping_patience=2,
        device="cpu",
        use_amp=False,
        random_state=7,
    )
    result = train_deep_model("lstm", data, cfg, tmp_path, cost_per_side=0.001)
    assert result["epochs_run"] >= 1
    assert Path(result["checkpoint_best"]).is_file()
    assert result["splits"]["test"]["classification"]["n"] == len(data.y["test"])
    # checkpoint reload + export verify
    model, ckpt, _dev = load_checkpoint_model(result["checkpoint_best"], "cpu")
    assert ckpt["architecture"] == "lstm"
    exported = export_torchscript(model, data.X["val"], tmp_path / "export.pt")
    assert Path(exported).is_file()
    loaded = torch.jit.load(exported, map_location="cpu")
    with torch.no_grad():
        out = loaded(torch.from_numpy(data.X["val"][:2]))
    assert out.shape == (2, 3)
