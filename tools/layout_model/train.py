"""Train the layout model with numpy only and write app/assets/models/layout.npz.

python train.py [--exams 1300] [--seconds 60]
"""

from __future__ import annotations

import argparse
import os
import time
from multiprocessing import Pool

os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")

import numpy as np  # noqa: E402
from app_paths import CACHE, MODEL  # noqa: E402
from dataset import sample  # noqa: E402

from app.converters.layout_atoms import HASH_SIZE, LABELS  # noqa: E402  isort: skip
from app.converters.layout_model import WINDOW, hash_columns, with_neighbours  # noqa: E402  isort: skip

H1, H2, K = 96, 48, len(LABELS)
PAD = 24  # pieces per training stretch


def build(count: int, held_out: bool) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    # The model in the app learns every layout; --held-out leaves some out to see how it does on new ones.
    jobs = [(seed, kind, not held_out and seed % 3 == 0) for seed in range(count) for kind in ("docx", "pdf")]
    with Pool(6) as pool:
        out = pool.map(sample, jobs, 8)
    kept = [o for o in out if o is not None]
    print(f"{len(kept)}/{len(jobs)} tệp dùng được, {sum(len(o[2]) for o in kept)} mẩu")
    return kept


class Adam:
    def __init__(self, weights: dict[str, np.ndarray]) -> None:
        self.m = {k: np.zeros_like(v) for k, v in weights.items()}
        self.v = {k: np.zeros_like(v) for k, v in weights.items()}
        self.t = 0

    def step(self, weights: dict[str, np.ndarray], grads: dict[str, np.ndarray], rate: float) -> None:
        self.t += 1
        for k, g in grads.items():
            self.m[k] += 0.1 * (g - self.m[k])
            self.v[k] += 0.001 * (g * g - self.v[k])
            weights[k] -= rate * (self.m[k] / (1 - 0.9**self.t)) / (np.sqrt(self.v[k] / (1 - 0.999**self.t)) + 1e-8)


def logsum(a: np.ndarray, axis: int) -> np.ndarray:
    top = a.max(axis=axis, keepdims=True)
    return np.log(np.exp(a - top).sum(axis=axis)) + top.squeeze(axis)


def crf(emit: np.ndarray, step: np.ndarray, start: np.ndarray, gold: np.ndarray, known: np.ndarray):  # type: ignore[no-untyped-def]
    """Loss and gradients for a batch of stretches, shape (batch, time, labels)."""
    b, t, k = emit.shape
    alpha, beta = np.zeros_like(emit), np.zeros_like(emit)
    alpha[:, 0] = start + emit[:, 0]
    for i in range(1, t):
        alpha[:, i] = logsum(alpha[:, i - 1][:, :, None] + step, 1) + emit[:, i]
    for i in range(t - 2, -1, -1):
        beta[:, i] = logsum(step + (emit[:, i + 1] + beta[:, i + 1])[:, None, :], 2)
    total = logsum(alpha[:, -1], 1)
    d_emit = np.exp(alpha + beta - total[:, None, None])
    pair = np.exp(alpha[:, :-1, :, None] + step + (emit[:, 1:] + beta[:, 1:])[:, :, None, :] - total[:, None, None, None])
    d_step, d_start = pair.sum(axis=(0, 1)), d_emit[:, 0].sum(axis=0)
    rows = np.arange(b)[:, None]
    d_emit[rows, np.arange(t)[None], gold] -= 1
    np.add.at(d_step, (gold[:, :-1].ravel(), gold[:, 1:].ravel()), -1)
    np.add.at(d_start, gold[:, 0], -1)
    path = start[gold[:, 0]] + emit[rows, np.arange(t)[None], gold].sum(1) + step[gold[:, :-1], gold[:, 1:]].sum(1)
    return (total - path).sum(), d_emit, d_step, d_start


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exams", type=int, default=1300)
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--fresh", action="store_true", help="make the exams again")
    ap.add_argument("--held-out", action="store_true", help="learn only the layouts evaluate.py calls known")
    args = ap.parse_args()
    began = time.time()
    if args.fresh or not CACHE.exists():
        data = build(args.exams, args.held_out)
        # Unknown labels are rare; the stretch around them is dropped below.
        np.savez(CACHE, rows=np.concatenate([with_neighbours(d[0]) for d in data]).astype(np.float16),
                 words=np.concatenate([hash_columns(d[1]) for d in data]).astype(np.int16),
                 gold=np.concatenate([d[2] for d in data]), size=np.array([len(d[2]) for d in data]))  # fmt: skip
        print(f"dữ liệu: {time.time() - began:.0f} giây")
    with np.load(CACHE) as z:
        rows, words, gold, size = z["rows"], z["words"].astype(np.int64), z["gold"], z["size"]
    ends = np.cumsum(size)
    held = len(size) // 20
    cut = ends[-held - 1]
    rng = np.random.default_rng(7)
    weights = {
        "w1": rng.normal(0, 1 / np.sqrt(rows.shape[1]), (rows.shape[1], H1)), "b1": np.zeros(H1),
        "words": rng.normal(0, 0.05, (3, HASH_SIZE, H1)), "w2": rng.normal(0, np.sqrt(2 / H1), (H1, H2)), "b2": np.zeros(H2),
        "w3": rng.normal(0, 0.1, (H2, K)), "b3": np.zeros(K), "step": np.zeros((K, K)), "start": np.zeros(K),
    }  # fmt: skip
    weights = {k: v.astype(np.float32) for k, v in weights.items()}
    opt = Adam(weights)
    good = np.ones(len(gold) - PAD, dtype=bool)  # places a stretch may start
    for bad in np.flatnonzero(gold < 0):
        good[max(0, bad - PAD) : bad + 1] = False
    for e in ends[:-1]:
        good[max(0, e - PAD + 1) : e] = False
    places = np.flatnonzero(good[: cut - PAD])
    batch, clock, i, recent = 48, time.time(), 0, 0.0
    while (spent := time.time() - clock) < args.seconds:
        rate = 0.002 * min(1.0, i / 100) * (0.5 + 0.5 * np.cos(np.pi * min(1.0, spent / args.seconds))) + 1e-5
        at = rng.choice(places, batch)
        idx = (at[:, None] + np.arange(PAD)).ravel()
        x, w, y = rows[idx].astype(np.float32), words[idx], gold[idx].reshape(batch, PAD)
        # Forget some cues, so that no single one is needed on a layout never seen before.
        x *= rng.random((1, x.shape[1])) > 0.08
        w = np.where(rng.random(w.shape) < 0.15, 0, w)
        z1 = x @ weights["w1"] + weights["b1"]
        for p in range(3):
            z1 += weights["words"][p][w[:, p]].sum(axis=1)
        keep = (rng.random(z1.shape) > 0.15) / 0.85
        h1 = np.maximum(z1, 0) * keep.astype(np.float32)
        z2 = h1 @ weights["w2"] + weights["b2"]
        h2 = np.maximum(z2, 0)
        emit = (h2 @ weights["w3"] + weights["b3"]).reshape(batch, PAD, K)
        loss, d_emit, d_step, d_start = crf(emit.astype(np.float64), weights["step"].astype(np.float64), weights["start"].astype(np.float64), y, y)
        n = batch * PAD
        g3 = (d_emit.reshape(-1, K) / n).astype(np.float32)
        g2 = (g3 @ weights["w3"].T) * (z2 > 0)
        g1 = (g2 @ weights["w2"].T) * (z1 > 0) * keep.astype(np.float32)
        d_words = np.zeros_like(weights["words"])
        for p in range(3):
            np.add.at(d_words[p], w[:, p].ravel(), np.repeat(g1, w.shape[2], axis=0))
        grads = {"w3": h2.T @ g3, "b3": g3.sum(0), "w2": h1.T @ g2, "b2": g2.sum(0), "w1": x.T @ g1, "b1": g1.sum(0),
                 "words": d_words, "step": (d_step / n).astype(np.float32), "start": (d_start / n).astype(np.float32)}  # fmt: skip
        for k in ("w1", "w2", "w3", "words"):
            grads[k] = grads[k] + 1e-5 * weights[k]
        opt.step(weights, grads, rate)
        recent = 0.98 * recent + 0.02 * loss / n if i else loss / n
        i += 1
        if i % 500 == 0:
            print(f"  bước {i}: {recent:.4f}")
    weights["words"][:, 0] = 0
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(MODEL, **{k: v.astype(np.float16) for k, v in weights.items()})
    from app.converters.layout_model import label_pieces, load_weights

    load_weights.cache_clear()
    middle = rows.shape[1] // (2 * WINDOW + 1)
    right = total = whole = 0
    for e, s in zip(ends[-held:], size[-held:], strict=True):
        own = rows[e - s : e, WINDOW * middle : (WINDOW + 1) * middle].astype(np.float32)
        got, _ = label_pieces(own, words[e - s : e, 1].astype(np.int32))
        want = gold[e - s : e]
        right += int((got == want).sum())
        total += int(s)
        whole += bool((got == want).all())
    print(f"{i} bước; đề để riêng: {100 * right / total:.2f}% mẩu đúng, {whole}/{held} tệp đúng hết; {MODEL.stat().st_size // 1024} KB; {time.time() - began:.0f} giây")


if __name__ == "__main__":
    main()
