"""Granny Know-It-All: Cousin Hunch's knowledge with Uncle Opposition's calculation.

She judges positions exactly like Hunch (everything Uncle knows, plus the
opposition, piece values that change with the position, pawn chains,
candidate and outside passed pawns, holes, space, piece quality, pins,
king danger and the mating box), but she never plays on instinct: every
move gets Uncle's full timed search.
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import cousin_hunch as hunch
from . import uncle_opposition as uncle
from .search import timed_search


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(
        timed_search(
            board, hunch.evaluate, uncle.time_for(board), auntie.tempo_penalty,
            extend_pawn_pushes=True, see_pruning=True, contempt=uncle.CONTEMPT,
        )
    )
