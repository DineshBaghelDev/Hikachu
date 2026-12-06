from __future__ import annotations

import random

import chess

from .search import best_evaluated_moves


def choose_move(board: chess.Board) -> chess.Move:
    """Best full evaluation after the opponent's reply."""
    return random.choice(best_evaluated_moves(board, depth=1))


def choose_grandpa_move(board: chess.Board) -> chess.Move:
    """Best full evaluation after two moves each."""
    return random.choice(best_evaluated_moves(board, depth=2))
