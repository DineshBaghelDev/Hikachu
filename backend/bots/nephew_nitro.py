"""Nephew Nitro: Uncle Opposition's judgement with a turbocharged search.

He knows exactly what Uncle knows and thinks for the same time, but gets
more out of it:

- he remembers the best move he found in every position, at any depth and
  across the moves of a game, and tries it first next time;
- quiet moves that refuted other lines are tried early (killer and history
  moves);
- lines where even passing a move would be good enough are cut short
  (null-move pruning);
- near the end of a line, positions far better or far worse than needed
  aren't explored move by move (futility pruning);
- while pieces remain, a capture sequence that is clearly won or lost on
  material alone isn't given his full judgement (lazy evaluation).

Better move order and less wasted work mean he sees further than Uncle in
the same time.

One thing he values more than Uncle: passed pawns. Uncle lets a passer on
the 7th count for barely a pawn extra, so he would let one run until it
was too late. Nitro adds to it by rank, more when its path is clear, more
again when the enemy king can't catch it and no queen or rook is left to
stop it, and less when an enemy piece sits right in front of it (see
passer_push).
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import knowledge
from . import sir_castlot as castlot
from . import uncle_opposition as uncle
from .evaluation import MATERIAL_WEIGHT, material_balance
from .search import timed_search

# Extra for a passed pawn, by its rank counted from its own side (0-7).
PASSER_EXTRA = (0, 0, 0, 10, 30, 60, 110, 0)
FREE_PATH = (0, 0, 0, 5, 15, 30, 60, 0)  # Nothing on the squares ahead of it.
UNCATCHABLE = 250  # The enemy king can't catch it and has no queen or rook to help.
MIDDLEGAME_SHARE = 0.3  # How much of all this counts with every piece still on.

# Best move found in each position, kept between moves.
_move_hints: dict = {}


def passer_push(board: chess.Board, color: chess.Color, passed: tuple) -> int:
    """Extra value for this side's passed pawns, at full weight in the endgame."""
    enemy = not color
    enemy_king = board.king(enemy)
    heavy = board.pieces_mask(chess.QUEEN, enemy) | board.pieces_mask(chess.ROOK, enemy)
    score = 0
    for square in passed:
        rank = knowledge.relative_rank(square, color)
        bonus = PASSER_EXTRA[rank]
        front = knowledge.FRONT[color][square]
        if not board.occupied & front:
            bonus += FREE_PATH[rank]
            if not heavy and enemy_king is not None:
                promotion = chess.square(chess.square_file(square), 7 if color == chess.WHITE else 0)
                pawn_moves = 7 - rank - (1 if rank == 1 else 0)
                king_moves = chess.square_distance(enemy_king, promotion) - (1 if board.turn == enemy else 0)
                if king_moves > pawn_moves:
                    bonus += UNCATCHABLE
        stop = square + (8 if color == chess.WHITE else -8)
        if board.occupied_co[enemy] & chess.BB_SQUARES[stop]:
            bonus //= 2  # Blockaded.
        score += bonus
    return score


def evaluate(board: chess.Board, color: chess.Color) -> int:
    """Uncle's judgement, plus more respect for passed pawns."""
    score = uncle.evaluate(board, color)
    if board.occupied == board.kings | board.pawns and chess.popcount(board.pawns) == 1:
        return score  # KPK: Uncle already knows it exactly by rule.
    pawns = knowledge.pawn_terms(board)
    weight = MIDDLEGAME_SHARE + (1 - MIDDLEGAME_SHARE) * (1 - castlot.game_phase(board))
    extra = passer_push(board, color, pawns[color][2]) - passer_push(board, not color, pawns[not color][2])
    return score + round(weight * extra)


def material(board: chess.Board, color: chess.Color) -> int:
    return round(MATERIAL_WEIGHT * material_balance(board, color))


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(
        timed_search(
            board, evaluate, uncle.time_for(board), auntie.tempo_penalty,
            extend_pawn_pushes=True, see_pruning=True, contempt=uncle.CONTEMPT,
            killers=True, null_move=True, move_hints=_move_hints, futility=True,
            lazy_eval=material,
        )
    )
