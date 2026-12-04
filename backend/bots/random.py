from __future__ import annotations

import random

import chess


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(list(board.legal_moves))
