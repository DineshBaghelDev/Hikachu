from __future__ import annotations

import chess

from .search import choose_material_safety_move


def choose_move(board: chess.Board) -> chess.Move:
    return choose_material_safety_move(board, depth=2)
