# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""T3Time model strategy using precomputed embeddings."""

from __future__ import annotations

import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pandas as pd

from ai_quant.core.models import Bar, Direction
from ai_quant.strategy.base import Strategy


try:
    import torch

    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False


@dataclass
class _SymbolState:
    """Per-symbol state for T3Time strategy."""

    bar_count: int = 0
    position_open: bool = False
    position_direction: str | None = None  # "LONG" or "SHORT"
    predictions: list[dict[str, float]] = field(default_factory=list)
    entry_bar_index: int = 0


class T3TimeStrategy(Strategy):
    """Trading strategy powered by the T3Time TriModal forecaster.

    Handles one or more symbols by maintaining independent per-symbol state.
    The same global embedding window is used for all symbols (embeddings are
    time-aligned); each symbol maps to a different node index in the model.

    Configuration Parameters:
        csv_path: Multivariate CSV path (same as data source)
        embeddings_dir: Directory with split embeddings (*.h5)
        t3time_model_dir: Path to T3Time repository root
        model_path: Optional checkpoint (.pth)
        symbols: List of trading symbols (e.g. ["000001.SZ", "000002.SZ"])
        seq_len, pred_len, num_nodes, d_llm, channel: Model hyperparameters
        confidence_threshold: Minimum confidence to emit signals
        prediction_threshold: Minimum predicted return to act
        device: cuda or cpu
    """

    def __init__(self, name: str, config: dict | None = None) -> None:
        """Initialize T3Time strategy."""
        super().__init__(name, config)
        if not HAS_TORCH:
            raise ImportError("PyTorch is required for T3TimeStrategy")

        cfg = self.config or {}
        self.csv_path = Path(cfg.get("csv_path", ""))
        self.embeddings_dir = Path(cfg.get("embeddings_dir", "./data/embeddings/test"))
        self.t3time_model_dir = Path(cfg.get("t3time_model_dir", ""))
        self.model_path = cfg.get("model_path")
        self.seq_len = int(cfg.get("seq_len", 96))
        self.pred_len = int(cfg.get("pred_len", 96))
        self.num_nodes = int(cfg.get("num_nodes", 358))
        self.d_llm = int(cfg.get("d_llm", 1024))
        self.channel = int(cfg.get("channel", 64))
        self.e_layer = int(cfg.get("e_layer", 2))
        self.d_layer = int(cfg.get("d_layer", 2))
        self.d_ff = int(cfg.get("d_ff", 512))
        self.head = int(cfg.get("head", 8))
        self.dropout_n = float(cfg.get("dropout_n", 0.2))
        self.confidence_threshold = float(cfg.get("confidence_threshold", 0.5))
        self.prediction_threshold = float(cfg.get("prediction_threshold", 0.002))
        self.max_holding_days = int(cfg.get("max_holding_days", 20))
        self.split = cfg.get("split", "test")
        self.device = cfg.get(
            "device",
            "cuda" if torch.cuda.is_available() else "cpu",
        )

        self._model: Any = None
        self._data_x: np.ndarray | None = None
        self._data_stamp: np.ndarray | None = None
        self._border1 = 0
        self._window_count = 0
        self._symbol_to_node: dict[str, int] = {}
        self._states: dict[str, _SymbolState] = defaultdict(_SymbolState)
        self._last_seen_ts: datetime | None = None

    def on_init(self) -> None:
        """Load CSV matrices, scaler, and T3Time model."""
        if not self.csv_path.exists():
            raise FileNotFoundError(f"CSV not found: {self.csv_path}")

        df = pd.read_csv(self.csv_path)
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
        cols = [c for c in df.columns if c != "date"]
        values = df[cols].astype(float).values

        self._symbol_to_node = {}
        for idx, col in enumerate(cols):
            symbol = col.removeprefix("amount_")
            self._symbol_to_node[symbol] = idx

        num_total = len(df)
        num_train = int(num_total * 0.7)
        num_test = int(num_total * 0.2)
        border1s = [0, num_train - self.seq_len, num_total - num_test - self.seq_len]
        border2s = [num_train, num_train + (num_total - num_train - num_test), num_total]
        split_idx = {"train": 0, "val": 1, "test": 2}[self.split]
        self._border1 = border1s[split_idx]
        border2 = border2s[split_idx]

        train_values = values[border1s[0] : border2s[0]]
        mean = train_values.mean(axis=0)
        std = train_values.std(axis=0)
        std[std == 0] = 1.0
        scaled = (values - mean) / std
        self._data_x = scaled[self._border1 : border2]

        stamps = pd.DataFrame({"date": df["date"]})
        stamp = np.column_stack(
            [
                stamps["date"].dt.year.values,
                stamps["date"].dt.month.values,
                stamps["date"].dt.day.values,
                stamps["date"].dt.weekday.values,
                np.zeros(len(stamps)),
                np.zeros(len(stamps)),
            ]
        ).astype(float)
        self._data_stamp = stamp[self._border1 : border2]

        if self.t3time_model_dir.exists():
            model_dir = str(self.t3time_model_dir.resolve())
            if model_dir not in sys.path:
                sys.path.insert(0, model_dir)

        from models.T3Time import TriModal

        self._model = TriModal(
            device=self.device,
            channel=self.channel,
            num_nodes=self.num_nodes,
            seq_len=self.seq_len,
            pred_len=self.pred_len,
            dropout_n=self.dropout_n,
            d_llm=self.d_llm,
            e_layer=self.e_layer,
            d_layer=self.d_layer,
            d_ff=self.d_ff,
            head=self.head,
        ).to(self.device)

        if self.model_path:
            checkpoint_path = Path(self.model_path)
            if checkpoint_path.exists():
                checkpoint = torch.load(
                    checkpoint_path,
                    map_location=self.device,
                    weights_only=False,
                )
                state = (
                    checkpoint["model_state_dict"]
                    if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint
                    else checkpoint
                )
                self._model.load_state_dict(state)
            else:
                self.logger.warning("T3Time checkpoint not found", path=str(checkpoint_path))
        else:
            self.logger.warning("Running T3Time without checkpoint (initialized weights)")

        self._model.eval()

    def on_bar(self, bar: Bar) -> None:
        """Run T3Time inference and emit trading signals for the bar's symbol."""
        self._current_bar = bar

        if self._data_x is None or self._data_stamp is None:
            return

        state = self._states[bar.symbol]
        state.bar_count += 1

        ts = bar.timestamp
        is_new_ts = ts != self._last_seen_ts
        if is_new_ts:
            self._last_seen_ts = ts
            self._window_count += 1

        # Time stop check
        if state.position_open:
            bars_held = self._window_count - state.entry_bar_index
            if bars_held >= self.max_holding_days:
                close_dir = Direction.CLOSE
                self.emit_signal(
                    direction=close_dir,
                    strength=0.5,
                    metadata={
                        "condition": "time_stop",
                        "bars_held": bars_held,
                        "max_holding_days": self.max_holding_days,
                    },
                )
                state.position_open = False
                state.position_direction = None

        if state.bar_count < self.seq_len:
            return

        window_idx = self._window_count - 1

        if window_idx >= len(self._data_x) - self.seq_len - self.pred_len + 1:
            return

        node_idx = self._symbol_to_node.get(bar.symbol)
        if node_idx is None:
            self.logger.warning("Symbol not found in CSV columns", symbol=bar.symbol)
            return

        seq_x = self._data_x[window_idx : window_idx + self.seq_len]
        seq_mark = self._data_stamp[window_idx : window_idx + self.seq_len]
        embedding = self._load_embedding(window_idx)
        if embedding is None:
            return

        predicted_return, confidence = self._run_inference(seq_x, seq_mark, embedding, node_idx)
        state.predictions.append({"return": predicted_return, "confidence": confidence})

        if confidence < self.confidence_threshold:
            return

        direction: Direction | None = None
        strength = confidence

        if predicted_return > self.prediction_threshold:
            direction = Direction.LONG
        elif predicted_return < -self.prediction_threshold:
            direction = Direction.CLOSE if state.position_open else Direction.SHORT

        if direction is None:
            return

        if direction == Direction.LONG:
            state.position_open = True
            state.position_direction = "LONG"
            state.entry_bar_index = self._window_count
        elif direction in (Direction.CLOSE, Direction.SHORT):
            state.position_open = False
            state.position_direction = None

        self.emit_signal(
            direction,
            strength,
            metadata={
                "model": "T3Time",
                "predicted_return": predicted_return,
                "confidence": confidence,
                "window_idx": window_idx,
            },
        )

    def _load_embedding(self, window_idx: int) -> np.ndarray | None:
        """Load embedding matrix for a window index."""
        embed_file = self.embeddings_dir / f"{window_idx}.h5"
        if not embed_file.exists():
            return None

        with h5py.File(embed_file, "r") as hf:
            key = "embeddings" if "embeddings" in hf else "embedding"
            data = hf[key][:]
            if data.ndim == 3:
                return data.squeeze(0).T.astype(np.float32)
            if data.ndim == 2:
                return data.astype(np.float32)
        return None

    def _run_inference(
        self,
        seq_x: np.ndarray,
        seq_mark: np.ndarray,
        embedding: np.ndarray,
        node_idx: int,
    ) -> tuple[float, float]:
        """Execute T3Time forward pass for a specific node."""
        assert self._model is not None

        input_data = torch.from_numpy(seq_x).float().unsqueeze(0).to(self.device)
        input_mark = torch.from_numpy(seq_mark).float().unsqueeze(0).to(self.device)
        embed = torch.from_numpy(embedding).float().unsqueeze(0).to(self.device)

        with torch.no_grad():
            prediction = self._model(input_data, input_mark, embed)

        pred = prediction.cpu().numpy()
        node_pred = pred[0, :, node_idx]
        current = seq_x[-1, node_idx]
        predicted_return = float((node_pred[0] - current) / (abs(current) + 1e-8))
        confidence = float(min(0.95, max(0.3, 1.0 / (1.0 + np.std(node_pred)))))
        return predicted_return, confidence


__all__ = ["T3TimeStrategy"]
