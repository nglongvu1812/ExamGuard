"""The small trained network that says what each piece of an exam is. Plain numpy, a few milliseconds per exam."""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

WINDOW = 3  # pieces seen on each side


def model_path() -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return root / "app" / "assets" / "models" / "layout.npz"


@lru_cache(maxsize=1)
def load_weights(path: Path | None = None) -> dict[str, np.ndarray]:
    with np.load(path or model_path(), allow_pickle=False) as data:
        return {name: data[name].astype(np.float32) for name in data.files}


def with_neighbours(rows: np.ndarray) -> np.ndarray:
    """Each piece next to the pieces around it; zeros past either end."""
    n, width = rows.shape
    padded = np.zeros((n + 2 * WINDOW, width), dtype=np.float32)
    padded[WINDOW : WINDOW + n] = rows
    return np.concatenate([padded[i : i + n] for i in range(2 * WINDOW + 1)], axis=1)


def hash_columns(hashes: np.ndarray) -> np.ndarray:
    """The words of the piece itself, of the one before and of the one after: three groups of columns."""
    n, width = hashes.shape
    padded = np.zeros((n + 2, width), dtype=np.int32)
    padded[1 : n + 1] = hashes
    return np.stack([padded[i : i + n] for i in range(3)], axis=1)


def scores(weights: dict[str, np.ndarray], rows: np.ndarray, hashes: np.ndarray) -> np.ndarray:
    words = hash_columns(hashes)
    hidden = with_neighbours(rows) @ weights["w1"] + weights["b1"]
    for place in range(3):
        hidden += weights["words"][place][words[:, place]].sum(axis=1)
    hidden = np.maximum(hidden, 0)
    hidden = np.maximum(hidden @ weights["w2"] + weights["b2"], 0)
    result: np.ndarray = hidden @ weights["w3"] + weights["b3"]
    return result


def _logsum(values: np.ndarray, axis: int) -> np.ndarray:
    top = values.max(axis=axis, keepdims=True)
    result: np.ndarray = np.log(np.exp(values - top).sum(axis=axis)) + top.squeeze(axis)
    return result


def label_pieces(rows: np.ndarray, hashes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The best label for each piece and how sure the model is of it, from 0 to 1."""
    weights = load_weights()
    emit = scores(weights, rows, hashes).astype(np.float64)
    step = weights["step"].astype(np.float64)
    n = len(emit)
    best = np.zeros_like(emit)
    back = np.zeros(emit.shape, dtype=np.int64)
    forward = np.zeros_like(emit)
    backward = np.zeros_like(emit)
    best[0] = forward[0] = emit[0] + weights["start"]
    for t in range(1, n):
        reach = best[t - 1][:, None] + step
        back[t] = reach.argmax(axis=0)
        best[t] = reach.max(axis=0) + emit[t]
        forward[t] = _logsum(forward[t - 1][:, None] + step, 0) + emit[t]
    for t in range(n - 2, -1, -1):
        backward[t] = _logsum(step + (emit[t + 1] + backward[t + 1])[None, :], 1)
    labels = np.zeros(n, dtype=np.int64)
    labels[-1] = best[-1].argmax()
    for t in range(n - 1, 0, -1):
        labels[t - 1] = back[t][labels[t]]
    chance = np.exp(forward + backward - _logsum(forward[-1], 0))
    return labels, chance[np.arange(n), labels]
