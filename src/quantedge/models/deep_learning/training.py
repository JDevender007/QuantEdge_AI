"""Deep model training loop: early stopping, checkpoints, resume, export.

Training uses train split only for gradients; validation drives early
stopping/checkpoint selection; test is evaluated once at the end.
Mixed precision is used only on CUDA when enabled (`use_amp`).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from quantedge.core.logging import get_logger
from quantedge.models.deep_learning.config import DeepTrainingConfig
from quantedge.models.deep_learning.device import detect_device
from quantedge.models.deep_learning.models import build_model, count_parameters
from quantedge.models.deep_learning.sequences import SequenceData
from quantedge.models.metrics import classification_metrics, simulate_signal

log = get_logger(__name__)


def _loader(x: np.ndarray, y: np.ndarray, batch_size: int, shuffle: bool, seed: int) -> DataLoader:
    ds = TensorDataset(
        torch.from_numpy(np.asarray(x, dtype=np.float32)),
        torch.from_numpy(np.asarray(y, dtype=np.int64)),
    )
    gen = torch.Generator().manual_seed(seed) if shuffle else None
    return DataLoader(ds, batch_size=batch_size, shuffle=shuffle, generator=gen, drop_last=False)


@torch.no_grad()
def predict(model, x: np.ndarray, device, batch_size: int = 256) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    preds, probas = [], []
    for start in range(0, len(x), batch_size):
        batch = torch.from_numpy(np.asarray(x[start : start + batch_size], dtype=np.float32)).to(
            device
        )
        logits = model(batch)
        probas.append(torch.softmax(logits, dim=1).cpu().numpy())
        preds.append(torch.argmax(logits, dim=1).cpu().numpy())
    if not preds:
        return np.empty(0, dtype=int), np.empty((0, 3))
    return np.concatenate(preds), np.concatenate(probas)


def _epoch_metrics(
    model, data: SequenceData, split: str, meta: pd.DataFrame, device, cost_per_side: float
) -> tuple[dict, dict]:
    pred_enc, proba = predict(model, data.X[split], device)
    y_true = data.y[split] - 1
    y_pred = pred_enc - 1
    # proba column order is encoded classes [0,1,2] == decoded [-1,0,1]
    metrics = classification_metrics(y_true, y_pred, proba, [-1, 0, 1])
    frame = meta.copy()
    frame["y_pred"] = y_pred
    sim, _ = simulate_signal(frame, cost_per_side=cost_per_side)
    return metrics, sim


def train_deep_model(
    name: str,
    data: SequenceData,
    config: DeepTrainingConfig,
    output_dir: Path | str,
    cost_per_side: float = 0.001,
    resume_checkpoint: Path | str | None = None,
) -> dict:
    torch.manual_seed(config.random_state)
    np.random.seed(config.random_state)
    device = detect_device(config.device)
    use_amp = bool(config.use_amp and device.type == "cuda")
    scaler = torch.amp.GradScaler("cuda") if use_amp else None

    model = build_model(
        name,
        input_size=data.X["train"].shape[2],
        hidden_size=config.hidden_size,
        dropout=config.dropout,
    ).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=3
    )

    y_train = data.y["train"]
    counts = np.bincount(y_train, minlength=3).astype(float)
    class_weights = torch.tensor(
        len(y_train) / (3 * np.maximum(counts, 1)), dtype=torch.float32, device=device
    )
    criterion = nn.CrossEntropyLoss(weight=class_weights)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    best_path = out_dir / "best.pt"
    last_path = out_dir / "last.pt"

    start_epoch = 0
    if resume_checkpoint and Path(resume_checkpoint).is_file():
        ckpt = torch.load(resume_checkpoint, map_location=device, weights_only=False)
        model.load_state_dict(ckpt["model_state"])
        if "optimizer_state" in ckpt:
            optimizer.load_state_dict(ckpt["optimizer_state"])
        start_epoch = int(ckpt.get("epoch", 0)) + 1
        log.info("resumed %s from %s at epoch %d", name, resume_checkpoint, start_epoch)

    train_loader = _loader(data.X["train"], y_train, config.batch_size, True, config.random_state)
    val_loader = _loader(
        data.X["val"], data.y["val"], config.batch_size, False, config.random_state
    )

    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)

    history: list[dict] = []
    best_val_loss, best_epoch, patience_left = float("inf"), -1, config.early_stopping_patience
    t0 = time.time()
    for epoch in range(start_epoch, config.max_epochs):
        model.train()
        train_loss, seen = 0.0, 0
        for xb, yb in train_loader:
            xb, yb = xb.to(device), yb.to(device)
            optimizer.zero_grad(set_to_none=True)
            if use_amp:
                with torch.amp.autocast("cuda"):
                    loss = criterion(model(xb), yb)
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
            else:
                loss = criterion(model(xb), yb)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
            train_loss += float(loss.item()) * len(yb)
            seen += len(yb)

        model.eval()
        val_loss, vseen = 0.0, 0
        with torch.no_grad():
            for xb, yb in val_loader:
                xb, yb = xb.to(device), yb.to(device)
                val_loss += float(criterion(model(xb), yb).item()) * len(yb)
                vseen += len(yb)
        val_loss = val_loss / max(vseen, 1)
        scheduler.step(val_loss)
        rec = {
            "epoch": epoch,
            "train_loss": train_loss / max(seen, 1),
            "val_loss": val_loss,
            "lr": float(optimizer.param_groups[0]["lr"]),
        }
        history.append(rec)

        payload = {
            "architecture": name,
            "model_state": model.state_dict(),
            "optimizer_state": optimizer.state_dict(),
            "epoch": epoch,
            "val_loss": val_loss,
            "config": config.to_dict(),
            "input_size": int(data.X["train"].shape[2]),
            "seq_len": data.seq_len,
        }
        torch.save(payload, last_path)
        if val_loss < best_val_loss:
            best_val_loss, best_epoch, patience_left = (
                val_loss,
                epoch,
                config.early_stopping_patience,
            )
            torch.save(payload, best_path)
        else:
            patience_left -= 1
            if patience_left <= 0:
                log.info("%s early stopping at epoch %d", name, epoch)
                break

    elapsed = time.time() - t0
    # Load best checkpoint for final evaluation (the exportable artifact).
    best = torch.load(best_path, map_location=device, weights_only=False)
    model.load_state_dict(best["model_state"])
    splits_out: dict = {}
    for split in ("train", "val", "test"):
        metrics, sim = _epoch_metrics(model, data, split, data.meta[split], device, cost_per_side)
        splits_out[split] = {"classification": metrics, "simulation": sim}

    peak_mem = None
    if device.type == "cuda":
        peak_mem = round(torch.cuda.max_memory_allocated(device) / 1e9, 4)

    result = {
        "model": name,
        "architecture": name,
        "seq_len": data.seq_len,
        "n_features": int(data.X["train"].shape[2]),
        "params": count_parameters(model),
        "device": str(device),
        "use_amp": use_amp,
        "best_epoch": int(best_epoch),
        "best_val_loss": float(best_val_loss),
        "epochs_run": int(len(history)),
        "train_seconds": round(elapsed, 3),
        "peak_vram_gb": peak_mem,
        "checkpoint_best": str(best_path),
        "checkpoint_last": str(last_path),
        "history": history,
        "splits": splits_out,
        "n_train": int(len(data.y["train"])),
        "n_val": int(len(data.y["val"])),
        "n_test": int(len(data.y["test"])),
    }
    (out_dir / "history.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    return result


def load_checkpoint_model(checkpoint: Path | str, device_preference: str = "auto"):
    device = detect_device(device_preference)
    ckpt = torch.load(checkpoint, map_location=device, weights_only=False)
    cfg = DeepTrainingConfig(
        **{
            k: v
            for k, v in ckpt.get("config", {}).items()
            if k in DeepTrainingConfig.__dataclass_fields__
        }
    )
    model = build_model(
        ckpt["architecture"],
        input_size=int(ckpt["input_size"]),
        hidden_size=cfg.hidden_size,
        dropout=cfg.dropout,
    ).to(device)
    model.load_state_dict(ckpt["model_state"])
    model.eval()
    return model, ckpt, device


def export_torchscript(model, example_x: np.ndarray, output_path: Path | str) -> str:
    model.eval()
    param_device = next(model.parameters()).device
    example = torch.from_numpy(np.asarray(example_x[:1], dtype=np.float32)).to(param_device)
    scripted = torch.jit.script(model)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    scripted.save(str(out))
    # verify the exported artifact loads and runs
    loaded = torch.jit.load(str(out), map_location="cpu")
    with torch.no_grad():
        _ = loaded(example.cpu())
    return str(out)
