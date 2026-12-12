# Deep Learning (Phase 6)

## Environment (verified 2026-12-11)

- Torch **2.11.0+cu128** installed into the shared Python 3.12 user env
  (`D:\Environment\Python_Environment\userbase\Python312\site-packages`)
  via the PyTorch CUDA index. Activation note: sessions started before the
  env move may still carry `PYTHONUSERBASE=D:\Python_Environment\...`;
  set it to the `D:\Environment\...` path above.
- Local GPU: **RTX 3050 Laptop, 4.29 GB VRAM, compute 8.6**, CUDA 12.8,
  cuDNN 91900 — `torch.cuda.is_available() == True`, matmul verified.
- Install command used:
  `py -3.12 -m pip install --user torch --index-url https://download.pytorch.org/whl/cu128`
  (plain PyPI installs the CPU-only wheel on this platform.)

## Models implemented

`quantedge.models.deep_learning`: LSTM, GRU, causal dilated TCN,
Transformer encoder (precomputed sinusoidal positions, max_len 512).
Sequences: per-symbol sliding windows (20 primary; LSTM sweep 40/60),
train-only median imputation + scaling, class-weighted CE, AdamW,
ReduceLROnPlateau, grad-clip 1.0, AMP on CUDA, early stopping on val loss,
best/last checkpoints with optimizer state (resume supported), TorchScript
export verified by reload+forward. Config: `config/deep_learning.yaml`.

## Local experiment results (run deep_20261211T163145, GPU)

| Model | Seq | Params | Epochs (best) | Train s | Peak VRAM | Val bal-acc | Test bal-acc | Test macro-F1 | Test sim net | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| lstm | 20 | 12,003 | 7 (0) | 2.5 | 0.045 GB | 0.3454 | 0.3415 | 0.1665 | −17.40% | no |
| gru | 20 | 9,027 | 11 (4) | 2.3 | 0.043 GB | 0.2814 | 0.3306 | 0.3212 | +5.88% | no |
| tcn | 20 | 11,523 | 7 (0) | 3.7 | 0.024 GB | 0.3939 | 0.3727 | 0.2176 | −15.82% | no |
| transformer | 20 | 70,979 | 7 (0) | 1.8 | 0.031 GB | 0.3245 | 0.3206 | 0.1907 | −8.87% | no |
| lstm | 40 | 12,003 | 7 (0) | 1.2 | 0.064 GB | 0.2923 | 0.3415 | 0.1661 | −17.34% | no |
| lstm | 60 | 12,003 | 9 (2) | 1.3 | 0.083 GB | 0.2754 | 0.3333 | 0.1479 | −18.02% | no |

Benchmark (buy-hold panel, test): +20.87%. Best val epoch is 0–4 for every
architecture: on 540 training sequences the models do not improve val loss
beyond the first epochs — more training does not help this dataset size.

GRU note (no hype): the only positive test simulation (+5.88%, PF 1.49) with
the best test macro-F1 (0.321), but val balanced accuracy (0.281) is below
the majority baseline (0.333), so it correctly **fails the gate**, and it
still trails buy-and-hold by ~15 points. Not an edge.

Vs Phase 5 ML baselines (test): LogReg bal-acc 0.300 / sim −0.59%;
XGBoost 0.367 / −10.64%; CatBoost 0.360 / −11.39%. Deep models are in the
same chance-level band — sequence length 40/60 did not help LSTM.

## Cloud GPU — deferred, with procedure

Not run in Phase 6: no cloud account/credentials are available from this
environment, and local results give no justification for larger training
(early stopping at epoch ~0 on this data; more compute does not fix
sample size). When justified (more symbols/years/intraday data), the
procedure is: verify the cloud PyTorch build (`torch.cuda.is_available()`,
device name — ROCm presents via the CUDA API on AMD), size batches to the
actual VRAM, reuse `train_deep_model` unchanged (device auto-detects),
sync checkpoints + this results JSON back, and keep inference on CPU/local.
The AMD Developer Program ~50h credit was not used or claimed.

## TFT / N-BEATS — not implemented, deliberately

Justification test from the master plan: dataset size/feature quality/
baseline results. With 1,110 labelled rows total and recurrent/TCN/
Transformer models all at chance level, TFT's extra complexity (static
covariates, quantile heads, attention machinery) cannot be evaluated
meaningfully yet. Revisit only with a materially larger dataset.

## Resource requirements (measured, this machine)

- Dataset: 540 train / 120 val / 200 test sequences (seq 20, 59 features).
- Training: 1–4 s/model on RTX 3050; peak VRAM ≤ 0.09 GB at batch 32.
  CPU training of the same tiny models is also feasible (tests run CPU).
- Inference: exported TorchScript artifacts are CPU-loadable
  (`models/deep/<run>/<tag>.torchscript.pt`), independent of training GPU.
