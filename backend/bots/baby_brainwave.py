"""Baby Brainwave: Nephew Nitro's search with a neural network's judgement.

Instead of hand-written chess rules, he judges positions with a small
neural network (bots/neural.py) trained to imitate Stockfish's evaluations
of millions of positions from real games (nn/make_data.py, nn/train.py).
The network is about 25 times quicker than Uncle's judgement, so in the
same time he searches deeper.

He keeps one piece of exact knowledge: king and pawn against king, from the
solved table. Without a trained network he plays like Nitro.
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import cousin_hunch as hunch
from . import nephew_nitro as nitro
from . import neural
from . import uncle_opposition as uncle
from .search import timed_search

# Best move found in each position, kept between moves.
_move_hints: dict = {}


def evaluate(board: chess.Board, color: chess.Color) -> int:
    if hunch.kpk(board) is not None:
        return hunch.evaluate(board, color)  # Exact KPK table.
    return neural.evaluate(board, color)


def choose_move(board: chess.Board) -> chess.Move:
    if not neural.available():
        return nitro.choose_move(board)
    neural.load()  # Picks up a newer network if training has saved one.
    return random.choice(
        timed_search(
            board, evaluate, uncle.time_for(board), auntie.tempo_penalty,
            extend_pawn_pushes=True, see_pruning=True, contempt=uncle.CONTEMPT,
            killers=True, null_move=True, move_hints=_move_hints, futility=True,
        )
    )
