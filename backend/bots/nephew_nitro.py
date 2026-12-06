"""Nephew Nitro: Uncle Opposition's judgement with a turbocharged search.

He knows exactly what Uncle knows and thinks for the same time, but gets
more out of it:

- he remembers the best move he found in every position, at any depth and
  across the moves of a game, and tries it first next time;
- quiet moves that refuted other lines are tried early (killer and history
  moves);
- lines where even passing a move would be good enough are cut short
  (null-move pruning);
- near the end of a line, positions far better or far worse than needed
  aren't explored move by move (futility pruning);
- while pieces remain, a capture sequence that is clearly won or lost on
  material alone isn't given his full judgement (lazy evaluation).

Better move order and less wasted work mean he sees further than Uncle in
the same time.
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import uncle_opposition as uncle
from .evaluation import MATERIAL_WEIGHT, material_balance
from .search import timed_search

# Best move found in each position, kept between moves.
_move_hints: dict = {}


def material(board: chess.Board, color: chess.Color) -> int:
    return round(MATERIAL_WEIGHT * material_balance(board, color))


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(
        timed_search(
            board, uncle.evaluate, uncle.time_for(board), auntie.tempo_penalty,
            extend_pawn_pushes=True, see_pruning=True, contempt=uncle.CONTEMPT,
            killers=True, null_move=True, move_hints=_move_hints, futility=True,
            lazy_eval=material,
        )
    )
