"""Auntie Horizon: Sir Castlot's chess knowledge with a deeper, adaptive search.

She thinks for a fixed time per move, going one move deeper at a time, and
never stops looking in the middle of an exchange or a series of checks.
"""

from __future__ import annotations

import random

import chess

from . import sir_castlot as castlot
from .evaluation import MATERIAL_WEIGHT, manhattan_center_distance, material_balance, _endgame_kings
from .search import timed_search

TIME_PER_MOVE = 2.0  # Seconds.
KING_CENTRALIZATION = 10  # Endgame, per step of Manhattan distance from the centre.

# About half of Sir Castlot's weights: chasing the king off its back rank is
# worth roughly half a pawn by itself, not a knight. Real danger still shows
# through attacked squares around the king and the deeper search.
KING_SAFETY = castlot.KingSafetyWeights(
    castled=25, off_back_rank=30, stuck_in_center=15, shield_near=8, shield_far=4,
    half_open_file=10, open_file=5, zone_attack=8,
)


def evaluate(board: chess.Board, color: chess.Color) -> int:
    """Sir Castlot's terms, but king safety fades with the square of the
    material left: with only rooks (phase about 0.3) the king barely needs
    shelter and should walk to the centre instead."""
    phase = castlot.game_phase(board)
    score = MATERIAL_WEIGHT * material_balance(board, color)
    own_placement, own_attacks = castlot._placement(board, color)
    their_placement, their_attacks = castlot._placement(board, not color)
    score += own_placement - their_placement
    if phase > 0:
        score += phase * (castlot._development(board, color) - castlot._development(board, not color))
        score += phase * phase * (
            castlot._king_safety(board, color, their_attacks, KING_SAFETY)
            - castlot._king_safety(board, not color, own_attacks, KING_SAFETY)
        )
    if phase < 1:
        endgame = _endgame_kings(board, color)
        own_king, their_king = board.king(color), board.king(not color)
        if own_king is not None and their_king is not None:
            endgame += KING_CENTRALIZATION * (
                manhattan_center_distance(their_king) - manhattan_center_distance(own_king)
            )
        score += (1 - phase) * endgame
    return round(score)


def tempo_penalty(board: chess.Board, move: chess.Move) -> int:
    """Sir Castlot's opening tempo rule, except a piece under attack may move freely."""
    if board.is_attacked_by(not board.turn, move.from_square):
        return 0
    return round(castlot.tempo_penalty(board, move))


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(timed_search(board, evaluate, TIME_PER_MOVE, tempo_penalty))
