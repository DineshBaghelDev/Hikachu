from __future__ import annotations

import random

import chess

from .evaluation import lookahead_preference
from .search import safest_moves
from .smart_greedy_dumbo import opponent_reply_losses


def _preferred_move(board: chess.Board, candidates: list[chess.Move]) -> chess.Move:
    """Among equally safe moves, the best score after the opponent's best reply."""
    scores = {move: lookahead_preference(board, move) for move in candidates}
    best = max(scores.values())
    return random.choice([move for move, score in scores.items() if score == best])


def choose_move(board: chess.Board) -> chess.Move:
    """Smart greedy dumbo's one-reply safety search, then positional preference."""
    losses = opponent_reply_losses(board)
    minimum = min(losses.values())
    candidates = [chess.Move.from_uci(uci) for uci, loss in losses.items() if loss == minimum]
    return _preferred_move(board, candidates)


def choose_grandpa_move(board: chess.Board) -> chess.Move:
    """Jumbo's depth-2 net-material search, then positional preference."""
    return _preferred_move(board, safest_moves(board, depth=2))
