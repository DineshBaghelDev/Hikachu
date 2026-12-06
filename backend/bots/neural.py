"""A small neural network that judges positions, trained to imitate Stockfish.

Input: 768 on/off features, one per (piece, square), seen from the side to
move: "my pieces" and "their pieces", with the board flipped when Black is
to move. So a position and its colour-flipped mirror look identical to the
network, and its scores mirror exactly between the colours.

    768 inputs -> 256 (clipped ReLU) -> 32 (clipped ReLU) -> 1

The output is in units of 400 centipawns: sigmoid(output) is the network's
guess of Stockfish's winning chances, which is what it was trained on
(see nn/train.py). Weights live in data/neural.npz.
"""

from __future__ import annotations

from pathlib import Path

import chess
import numpy as np

WEIGHTS_PATH = Path(__file__).with_name("data") / "neural.npz"
FEATURES = 768
PAD = FEATURES  # Index used to pad a position's feature list to MAX_PIECES.
MAX_PIECES = 32
OUTPUT_SCALE = 400  # Centipawns per output unit.

_net: dict[str, np.ndarray] | None = None
_loaded_mtime = 0.0


def features(board: chess.Board) -> list[int]:
    """Active feature indices: (own/their piece type) * 64 + square, from the
    side to move's point of view."""
    us = board.turn
    flip = 0 if us == chess.WHITE else 56  # Mirror ranks for Black.
    result = []
    for piece_type in chess.PIECE_TYPES:
        mask = board.pieces_mask(piece_type, us)
        base = (piece_type - 1) * 64
        while mask:
            square = (mask & -mask).bit_length() - 1
            result.append(base + (square ^ flip))
            mask &= mask - 1
        mask = board.pieces_mask(piece_type, not us)
        base = (piece_type + 5) * 64
        while mask:
            square = (mask & -mask).bit_length() - 1
            result.append(base + (square ^ flip))
            mask &= mask - 1
    return result


def load(path: Path = WEIGHTS_PATH) -> dict[str, np.ndarray]:
    """The trained weights; call again to pick up a newer file (training saves as it improves)."""
    global _net, _loaded_mtime
    mtime = path.stat().st_mtime
    if _net is None or mtime != _loaded_mtime:
        with np.load(path) as data:
            _net = {name: data[name].astype(np.float64) for name in data.files}
        _loaded_mtime = mtime
    return _net


def available() -> bool:
    return WEIGHTS_PATH.exists()


def score(board: chess.Board) -> int:
    """Centipawns for the side to move."""
    net = load() if _net is None else _net
    hidden = np.clip(net["b1"] + net["w1"][features(board)].sum(axis=0), 0.0, 1.0)
    hidden = np.clip(hidden @ net["w2"] + net["b2"], 0.0, 1.0)
    return int(round((float(hidden @ net["w3"]) + float(net["b3"][0])) * OUTPUT_SCALE))


def evaluate(board: chess.Board, color: chess.Color) -> int:
    value = score(board)
    return value if color == board.turn else -value
