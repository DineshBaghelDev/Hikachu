from __future__ import annotations

import random

import chess


def choose_move(board: chess.Board) -> chess.Move:
    legal_moves = list(board.legal_moves)
    tactical_moves: list[chess.Move] = []
    for move in legal_moves:
        if board.is_capture(move):
            tactical_moves.append(move)
            continue
        board.push(move)
        gives_check = board.is_check()
        board.pop()
        if gives_check:
            tactical_moves.append(move)
    return random.choice(tactical_moves or legal_moves)
