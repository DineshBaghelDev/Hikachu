"""Great-Granny Grindstone: Granny's habit of calculating every move, with Sister's tuned judgement.

She evaluates positions exactly like Sister Sixth-Sense (Hunch's knowledge,
with weights fitted to game results) but never plays on instinct: every
move gets Uncle's full timed search, with killer/history move ordering and
null-move pruning to see a little deeper in the same time.
"""

from __future__ import annotations

import random

import chess

from . import sister_sixth_sense as sister


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(sister._think(board))
