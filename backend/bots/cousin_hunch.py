"""Cousin Hunch: Uncle Opposition's knowledge and more, played on instinct.

His judgement adds to Uncle's: every king and pawn against king position
(solved exactly, the way a master simply knows them),
piece values that change with the position (knights in closed positions,
rooks in open ones, two minors against a rook), pawn chains, candidate
passed pawns, weak pawns on open files, holes, space (worth more with more
pieces), outside passed pawns, knights on the rim, pieces with nowhere to
go, rooks trapped by their king, pins, the right to move, and king danger
from gathering attackers, pawn storms and a weak back rank. With that, a
trade only looks good to him if the position after it is better.

In a quiet position he barely calculates: he tries each move, lets any
immediate captures and checks play out (so he doesn't drop a piece to a
one-move trick), and picks what his judgement likes best. Only when the
position is messy does he sit down and calculate like Uncle does:

- he is in check,
- he can win material outright (a capture that wins in the exchange, or a promotion),
- one of his pieces is attacked by something cheaper or left hanging,
- his king is under heavy fire,
- it's a pawn ending with more than one pawn (those need counting; king
  and single pawn against king he knows exactly, from a solved table),
- a passed pawn (his or the opponent's) has reached its 5th rank or beyond,
- the other side has only its king left: he knows to shrink its box, but
  counts out the finish so he mates instead of stalemating or shuffling.
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import instinct
from . import uncle_opposition as uncle
from . import knowledge
from .endgame import kpk
from .kpk_table import white_wins
from .search import last_search_info, see, timed_search

INSTINCT_DEPTH = 1  # His move, then captures and checks settle.
INSTINCT_TIME = 1.0  # A safety cap; depth 1 normally takes a fraction of this.
THINK_TIME = 2.0  # Like Uncle in a messy position...
ENDGAME_THINK_TIME = 4.0  # ...and longer with few pieces left.
KING_DANGER = 4  # Attacked squares around his king that make him sit up.
PASSER_RACE_PHASE = 0.7  # Past the opening, a passed pawn on its 5th rank or beyond needs counting.

# Why the last move was played on instinct or after thinking, for inspection.
last_decision: dict[str, str] = {}


def _judgement(board: chess.Board, color: chess.Color) -> int:
    score, seen = uncle.raw_score(board, color)
    phase = seen["phase"]
    for term in (instinct.imbalance,):
        own, theirs = term(board, color), term(board, not color)
        score += phase * (own[0] - theirs[0]) + (1 - phase) * (own[1] - theirs[1])
    own = instinct.pawn_structure(board, color, seen["own_passed"])
    theirs = instinct.pawn_structure(board, not color, seen["their_passed"])
    score += phase * (own[0] - theirs[0]) + (1 - phase) * (own[1] - theirs[1])
    score += instinct.piece_quality(board, color) - instinct.piece_quality(board, not color)
    score += phase * (instinct.king_danger(board, color) - instinct.king_danger(board, not color))
    score += instinct.mating_box(board, color)
    return uncle.scaled(board, color, score)


KPK_KING_ESCORT = 3  # In a won KPK ending, per square the king is from the pawn's path.


def evaluate(board: chess.Board, color: chess.Color) -> int:
    known = kpk(board)
    if known is None:
        return _judgement(board, color)
    # King and pawn against king: he knows every position exactly.
    attacker, _, attacking_king, defending_king, pawn = known
    if not white_wins(attacking_king, defending_king, pawn, board.turn == attacker):
        return 0
    stop = pawn + 8
    score = uncle.KPK_WIN + uncle.KPK_PROGRESS * chess.square_rank(pawn) - KPK_KING_ESCORT * chess.square_distance(attacking_king, stop)
    return score if color == attacker else -score


def _cheapest_attacker(board: chess.Board, color: chess.Color, square: chess.Square) -> int:
    attackers = board.attackers_mask(color, square)
    for piece_type in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING):
        if attackers & board.pieces_mask(piece_type, color):
            return piece_type
    return 0


def messy(board: chess.Board) -> str | None:
    """The reason the position needs calculating, or None if it's quiet."""
    us, them = board.turn, not board.turn
    if board.is_check():
        return "in check"
    if board.occupied == board.kings | board.pawns and chess.popcount(board.pawns) == 1:
        return None  # King and pawn against king: he simply knows the answer.
    if board.occupied_co[them] == board.kings & board.occupied_co[them]:
        return "mating a lone king"
    if board.occupied == board.kings | board.pawns:
        return "pawn ending to count out"
    if uncle.castlot.game_phase(board) < PASSER_RACE_PHASE:
        pawns = knowledge.pawn_terms(board)
        for color in chess.COLORS:
            if any(knowledge.relative_rank(square, color) >= 4 for square in pawns[color][2]):
                return "passed pawn running"
    for move in board.generate_legal_captures():
        if move.promotion or see(board, move) > 0:
            return "material to win"
    for move in board.generate_legal_moves(to_mask=chess.BB_RANK_8 | chess.BB_RANK_1):
        if move.promotion:
            return "a pawn can promote"
    for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        for square in chess.scan_forward(board.pieces_mask(piece_type, us)):
            attacker = _cheapest_attacker(board, them, square)
            if not attacker:
                continue
            if attacker < piece_type and not (attacker == chess.KNIGHT and piece_type == chess.BISHOP):
                return "a piece is attacked"
            if not board.is_attacked_by(us, square):
                return "a piece is hanging"
    king = board.king(us)
    if king is not None:
        zone = chess.BB_KING_ATTACKS[king]
        danger = sum(1 for square in chess.scan_forward(zone) if board.is_attacked_by(them, square))
        if danger >= KING_DANGER:
            return "king under fire"
    return None


def choose_move(board: chess.Board) -> chess.Move:
    reason = messy(board)
    if reason is None:
        moves = timed_search(
            board, evaluate, INSTINCT_TIME, auntie.tempo_penalty,
            max_depth=INSTINCT_DEPTH, see_pruning=True, contempt=uncle.CONTEMPT,
        )
        last_decision.update(mode="instinct", reason="quiet")
    else:
        phase = uncle.castlot.game_phase(board)
        moves = timed_search(
            board, evaluate, THINK_TIME + (ENDGAME_THINK_TIME - THINK_TIME) * (1 - phase),
            auntie.tempo_penalty, extend_pawn_pushes=True, see_pruning=True, contempt=uncle.CONTEMPT,
        )
        last_decision.update(mode="think", reason=reason)
    last_decision["depth"] = str(last_search_info.get("depth", 0))
    return random.choice(moves)
