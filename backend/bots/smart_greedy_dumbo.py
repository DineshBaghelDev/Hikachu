from __future__ import annotations

import random

import chess

from .search import capture_value, order_moves

INFINITE_LOSS = float("inf")


def opponent_reply_losses(board: chess.Board) -> dict[str, float]:
    """Score each move by the opponent's worst one-move material gain."""
    losses: dict[str, float] = {}
    best_loss = INFINITE_LOSS

    for candidate in order_moves(board, list(board.legal_moves), checks_first=True):
        board.push(candidate)
        if board.is_checkmate():
            losses[candidate.uci()] = float("-inf")
            best_loss = min(best_loss, losses[candidate.uci()])
            board.pop()
            continue

        worst_loss = 0
        for reply in order_moves(board, list(board.legal_moves)):
            reply_loss = capture_value(board, reply)
            board.push(reply)
            if board.is_checkmate():
                reply_loss = INFINITE_LOSS
            board.pop()

            if reply_loss == INFINITE_LOSS:
                worst_loss = INFINITE_LOSS
                break
            worst_loss = max(worst_loss, reply_loss)
            if worst_loss > best_loss:
                break

        losses[candidate.uci()] = worst_loss
        best_loss = min(best_loss, worst_loss)
        board.pop()

    return losses


def choose_move(board: chess.Board) -> chess.Move:
    legal_moves = order_moves(board, list(board.legal_moves))
    losses = opponent_reply_losses(board)
    minimum_loss = min(losses[move.uci()] for move in legal_moves)
    safest_moves = [move for move in legal_moves if losses[move.uci()] == minimum_loss]
    tactical_moves = [
        move for move in safest_moves
        if board.is_capture(move) or board.gives_check(move)
    ]
    return random.choice(tactical_moves or safest_moves)
