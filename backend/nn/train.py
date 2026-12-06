"""Train the position-judging network on Stockfish's scores (numpy only).

Loss: the squared difference between sigmoid(network output) and
sigmoid(Stockfish centipawns / 400), i.e. between the winning chances each
of them sees. That keeps huge scores (a queen up or more) from dominating.

The best network on held-out positions (every 20th) is saved to
bots/data/neural.npz whenever it improves, so a bot using it gets better
while training runs.

    python -m nn.train --hours 6
"""

from __future__ import annotations

import argparse
import sys
import time
import zlib
from pathlib import Path

import chess
import numpy as np

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from bots import neural  # noqa: E402

DATA = BACKEND / "nn_data"
POSITIONS = DATA / "positions.tsv"
CACHE = DATA / "features.npz"
HIDDEN = (256, 32)
BATCH = 4096
LEARNING_RATE = 1e-3


def load_data() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Feature indices (N x 32, padded), targets (centipawns), and a held-out mask."""
    lines = POSITIONS.stat().st_size
    if CACHE.exists():
        with np.load(CACHE) as cached:
            if int(cached["source_size"]) == lines:
                return cached["indices"], cached["targets"], cached["held_out"]
    indices, targets, held_out = [], [], []
    with POSITIONS.open(encoding="utf-8") as source:
        for count, line in enumerate(source):
            fen, cp = line.rstrip("\n").split("\t")
            active = neural.features(chess.Board(fen))
            indices.append(active + [neural.PAD] * (neural.MAX_PIECES - len(active)))
            targets.append(int(cp))
            held_out.append(zlib.crc32(fen.encode()) % 20 == 0)
            if count % 200_000 == 0:
                print(f"  featurised {count}", flush=True)
    result = (np.array(indices, dtype=np.uint16), np.array(targets, dtype=np.float32), np.array(held_out))
    np.savez(CACHE, indices=result[0], targets=result[1], held_out=result[2], source_size=lines)
    return result


def _dense(indices: np.ndarray) -> np.ndarray:
    x = np.zeros((len(indices), neural.FEATURES + 1), dtype=np.float32)
    np.put_along_axis(x, indices.astype(np.int64), 1.0, axis=1)
    return x[:, : neural.FEATURES]


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


class Network:
    def __init__(self, rng: np.random.Generator, start: dict | None = None) -> None:
        h1, h2 = HIDDEN
        self.p = start or {
            "w1": rng.normal(0, 0.15, (neural.FEATURES, h1)).astype(np.float32),
            "b1": np.full(h1, 0.1, np.float32),
            "w2": rng.normal(0, (1 / h1) ** 0.5, (h1, h2)).astype(np.float32),
            "b2": np.zeros(h2, np.float32),
            "w3": rng.normal(0, (1 / h2) ** 0.5, h2).astype(np.float32),
            "b3": np.zeros(1, np.float32),
        }
        self.m = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.steps = 0

    def forward(self, x: np.ndarray):
        p = self.p
        z1 = x @ p["w1"] + p["b1"]
        a1 = np.clip(z1, 0, 1)
        z2 = a1 @ p["w2"] + p["b2"]
        a2 = np.clip(z2, 0, 1)
        out = a2 @ p["w3"] + p["b3"]
        return out, (x, z1, a1, z2, a2)

    def loss(self, indices: np.ndarray, target: np.ndarray) -> float:
        total = 0.0
        for i in range(0, len(indices), BATCH):
            out, _ = self.forward(_dense(indices[i : i + BATCH]))
            total += float(np.sum((_sigmoid(out) - target[i : i + BATCH]) ** 2))
        return total / len(indices)

    def step(self, x: np.ndarray, target: np.ndarray, learning_rate: float) -> float:
        p = self.p
        out, (x, z1, a1, z2, a2) = self.forward(x)
        prob = _sigmoid(out)
        d_out = 2 * (prob - target) * prob * (1 - prob) / len(x)
        grads = {"w3": a2.T @ d_out, "b3": np.array([d_out.sum()], np.float32)}
        d_z2 = np.outer(d_out, p["w3"]) * ((z2 > 0) & (z2 < 1))
        grads["w2"] = a1.T @ d_z2
        grads["b2"] = d_z2.sum(axis=0)
        d_z1 = (d_z2 @ p["w2"].T) * ((z1 > 0) & (z1 < 1))
        grads["w1"] = x.T @ d_z1
        grads["b1"] = d_z1.sum(axis=0)
        self.steps += 1
        b1, b2 = 0.9, 0.999
        for name, grad in grads.items():
            self.m[name] = b1 * self.m[name] + (1 - b1) * grad
            self.v[name] = b2 * self.v[name] + (1 - b2) * grad * grad
            m_hat = self.m[name] / (1 - b1 ** self.steps)
            v_hat = self.v[name] / (1 - b2 ** self.steps)
            p[name] -= (learning_rate * m_hat / (np.sqrt(v_hat) + 1e-8)).astype(np.float32)
        return float(np.mean((prob - target) ** 2))

    def save(self, path: Path) -> None:
        path.parent.mkdir(exist_ok=True)
        temporary = path.with_name(path.stem + ".tmp.npz")
        np.savez(temporary, **self.p)
        temporary.replace(path)  # Atomic: a bot reading it never sees half a file.


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=6.0)
    parser.add_argument("--max-epochs", type=int, default=1000)
    parser.add_argument("--resume", action="store_true", help="Start from the saved network.")
    args = parser.parse_args()

    print("loading positions...", flush=True)
    indices, cp, held_out = load_data()
    target = _sigmoid(cp / neural.OUTPUT_SCALE).astype(np.float32)
    train_idx, test_idx = np.flatnonzero(~held_out), np.flatnonzero(held_out)
    x_test, t_test = indices[test_idx], target[test_idx]
    print(f"{len(train_idx)} training positions, {len(test_idx)} held out", flush=True)

    rng = np.random.default_rng(1)
    start = None
    if args.resume and neural.WEIGHTS_PATH.exists():
        with np.load(neural.WEIGHTS_PATH) as saved:
            start = {name: saved[name].astype(np.float32) for name in saved.files}
    net = Network(rng, start)
    best = net.loss(x_test, t_test)
    print(f"start: held-out loss {best:.5f}", flush=True)
    deadline = time.time() + args.hours * 3600
    learning_rate, stale = LEARNING_RATE, 0
    for epoch in range(1, args.max_epochs + 1):
        began = time.time()
        rng.shuffle(train_idx)
        losses = []
        for i in range(0, len(train_idx), BATCH):
            batch = train_idx[i : i + BATCH]
            losses.append(net.step(_dense(indices[batch]), target[batch], learning_rate))
        test = net.loss(x_test, t_test)
        mark = ""
        if test < best:
            best, stale, mark = test, 0, "  saved"
            net.save(neural.WEIGHTS_PATH)
        else:
            stale += 1
            if stale % 3 == 0:
                learning_rate *= 0.5  # Stuck: take smaller steps.
        print(f"epoch {epoch}: train {np.mean(losses):.5f} held-out {test:.5f} lr {learning_rate:.1e} "
              f"({time.time() - began:.0f}s){mark}", flush=True)
        if time.time() > deadline or learning_rate < 1e-6:
            break
    print(f"done: best held-out loss {best:.5f}", flush=True)


if __name__ == "__main__":
    main()
