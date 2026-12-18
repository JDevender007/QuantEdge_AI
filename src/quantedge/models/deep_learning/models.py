"""Sequence classifiers: LSTM, GRU, causal TCN, Transformer encoder.

All take [batch, seq_len, n_features] and return logits [batch, 3].
No model here can submit orders; outputs are class scores for the
risk/strategy layers of later phases.
"""

from __future__ import annotations

import math

import torch
import torch.nn.functional as F
from torch import nn


class _RecurrentClassifier(nn.Module):
    def __init__(
        self, input_size, hidden_size=32, num_layers=1, num_classes=3, dropout=0.2, kind="lstm"
    ):
        super().__init__()
        rnn_cls = nn.LSTM if kind == "lstm" else nn.GRU
        self.rnn = rnn_cls(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.dropout = nn.Dropout(dropout)
        self.head = nn.Linear(hidden_size, num_classes)

    def forward(self, x):
        out, _ = self.rnn(x)
        return self.head(self.dropout(out[:, -1, :]))


class LSTMClassifier(_RecurrentClassifier):
    def __init__(self, input_size, hidden_size=32, num_layers=1, num_classes=3, dropout=0.2):
        super().__init__(input_size, hidden_size, num_layers, num_classes, dropout, kind="lstm")


class GRUClassifier(_RecurrentClassifier):
    def __init__(self, input_size, hidden_size=32, num_layers=1, num_classes=3, dropout=0.2):
        super().__init__(input_size, hidden_size, num_layers, num_classes, dropout, kind="gru")


class _CausalConvBlock(nn.Module):
    def __init__(self, channels, kernel_size, dilation, dropout):
        super().__init__()
        self.padding = (kernel_size - 1) * dilation
        self.conv = nn.Conv1d(channels, channels, kernel_size, dilation=dilation)
        self.norm = nn.GroupNorm(4, channels)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x):
        y = F.pad(x, (self.padding, 0))  # left pad only => causal
        y = self.conv(y)
        y = F.gelu(self.norm(y))
        return self.dropout(y) + x


class TCNClassifier(nn.Module):
    def __init__(
        self,
        input_size,
        channels=32,
        dilations=(1, 2, 4),
        kernel_size=3,
        num_classes=3,
        dropout=0.2,
    ):
        super().__init__()
        self.input_proj = nn.Conv1d(input_size, channels, 1)
        self.blocks = nn.ModuleList(
            _CausalConvBlock(channels, kernel_size, d, dropout) for d in dilations
        )
        self.head = nn.Linear(channels, num_classes)

    def forward(self, x):
        y = self.input_proj(x.transpose(1, 2))
        for block in self.blocks:
            y = block(y)
        return self.head(y[:, :, -1])


def _sinusoidal_table(max_len: int, d_model: int) -> torch.Tensor:
    """Precomputed positional table (eager code; TorchScript-friendly)."""
    pe = torch.zeros(max_len, d_model)
    position = torch.arange(end=max_len, dtype=torch.float32).unsqueeze(1)
    div = torch.exp(
        torch.arange(start=0, end=d_model, step=2, dtype=torch.float32)
        * (-math.log(10000.0) / d_model)
    )
    pe[:, 0::2] = torch.sin(position * div)
    pe[:, 1::2] = torch.cos(position * div[: pe[:, 1::2].shape[1]])
    return pe


class TransformerClassifier(nn.Module):
    def __init__(
        self,
        input_size,
        d_model=64,
        nhead=4,
        num_layers=2,
        dim_feedforward=128,
        num_classes=3,
        dropout=0.2,
        max_len=512,
    ):
        super().__init__()
        self.d_model = d_model
        self.max_len = max_len
        self.register_buffer("positional", _sinusoidal_table(max_len, d_model))
        self.input_proj = nn.Linear(input_size, d_model)
        layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            batch_first=True,
            activation="gelu",
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=num_layers)
        self.dropout = nn.Dropout(dropout)
        self.head = nn.Linear(d_model, num_classes)

    def forward(self, x):
        seq_len = x.shape[1]
        if seq_len > self.max_len:
            raise ValueError(f"sequence length {seq_len} exceeds positional max_len {self.max_len}")
        h = self.input_proj(x) + self.positional[:seq_len].unsqueeze(0).to(x.dtype)
        h = self.encoder(h)
        return self.head(self.dropout(h[:, -1, :]))


MODEL_NAMES_DEEP = ["lstm", "gru", "tcn", "transformer"]


def build_model(
    name: str,
    input_size: int,
    hidden_size: int = 32,
    num_classes: int = 3,
    dropout: float = 0.2,
    num_layers: int = 1,
):
    if name == "lstm":
        return LSTMClassifier(input_size, hidden_size, num_layers, num_classes, dropout)
    if name == "gru":
        return GRUClassifier(input_size, hidden_size, num_layers, num_classes, dropout)
    if name == "tcn":
        return TCNClassifier(
            input_size, channels=hidden_size, num_classes=num_classes, dropout=dropout
        )
    if name == "transformer":
        return TransformerClassifier(input_size, num_classes=num_classes, dropout=dropout)
    raise ValueError(f"Unknown deep model {name!r}; expected one of {MODEL_NAMES_DEEP}")


def count_parameters(model: nn.Module) -> int:
    return int(sum(p.numel() for p in model.parameters() if p.requires_grad))
