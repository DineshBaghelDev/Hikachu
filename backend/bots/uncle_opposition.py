"""Uncle Opposition: Auntie Horizon plus pawn endgame know-how.

He knows the key squares of king and pawn against king (so he walks his
king up before pushing the pawn), the rule of the square for passed pawns
in king and pawn endings, and that a king in front of a rook pawn draws.
He also thinks longer as pieces come off and looks one move further when a
pawn reaches the 6th or 7th rank.
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import sir_castlot as castlot
from .endgame import DRAW, WIN, fastest_runner, key_square_distance, kpk
from .evaluation import MATERIAL_WEIGHT
from .search import timed_search

TIME_PER_MOVE = 2.0  # Seconds with all pieces on the board...
ENDGAME_TIME_PER_MOVE = 4.0  # ...rising to this with only kings and pawns left.
KPK_WIN = 600  # A won KPK ending, kept below a queen so promoting still scores more.
KPK_PROGRESS = 10  # Per rank the pawn has advanced in a won ending.
KPK_KEY_SQUARE_RACE = 15  # Per move one king is closer to the key squares than the other.
UNSTOPPABLE_PAWN = 400  # A passed pawn the enemy king can't catch, in a king and pawn ending.


def _pawn_ending_runners(board: chess.Board, color: chess.Color) -> int:
    """Rule of the square: whoever queens first gets the bonus. With a pawn
    each, the side to move wins a race of equal length."""
    own, theirs = fastest_runner(board, color), fastest_runner(board, not color)
    if own is None and theirs is None:
        return 0
    if theirs is None:
        return UNSTOPPABLE_PAWN
    if own is None:
        return -UNSTOPPABLE_PAWN
    if own < theirs or (own == theirs and board.turn == color):
        return UNSTOPPABLE_PAWN
    return -UNSTOPPABLE_PAWN


def evaluate(board: chess.Board, color: chess.Color) -> int:
    if board.occupied == board.kings | board.pawns:
        known = kpk(board)
        if known is not None:
            attacker, verdict, attacking_king, defending_king, pawn = known
            if verdict == DRAW:
                return 0
            if verdict == WIN:
                score = KPK_WIN + KPK_PROGRESS * chess.square_rank(pawn)
            else:
                # Not settled yet: a pawn up, and the race is for the key squares.
                score = MATERIAL_WEIGHT + KPK_KEY_SQUARE_RACE * (
                    key_square_distance(defending_king, pawn) - key_square_distance(attacking_king, pawn)
                )
            return score if color == attacker else -score
        else:
            return auntie.evaluate(board, color) + _pawn_ending_runners(board, color)
    return auntie.evaluate(board, color)


def time_for(board: chess.Board) -> float:
    phase = castlot.game_phase(board)
    return TIME_PER_MOVE + (ENDGAME_TIME_PER_MOVE - TIME_PER_MOVE) * (1 - phase)


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(
        timed_search(board, evaluate, time_for(board), auntie.tempo_penalty, extend_pawn_pushes=True)
    )
