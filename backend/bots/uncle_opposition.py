"""Uncle Opposition: Auntie Horizon's search and terms, plus a lot more chess.

Endgames: KPK key squares, the rule of the square, rook pawn and stalemate
draws, passed pawns escorted by the king, rooks cutting off the king and the
Lucena idea, bishop-and-knight mate, and scaling down drawish material
(opposite bishops, Philidor, wrong rook pawn, a lone minor piece up).

Structure and pieces: isolated, backward and passed pawns, bishop pair, bad
bishops, outposts, rooks on the 7th, behind passed pawns and doubled.

Tactics and plans: pieces attacked by cheaper ones or left hanging, losing
captures skipped by static exchange evaluation, trade pieces (not pawns)
when ahead, and avoid draws when ahead (contempt).

He thinks longer as pieces come off and looks one move further when a pawn
reaches the 6th or 7th rank.
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import knowledge
from . import sir_castlot as castlot
from .endgame import DRAW, WIN, fastest_runner, key_square_distance, kpk
from .evaluation import (
    LONG_DIAGONALS,
    MATERIAL_WEIGHT,
    _endgame_kings,
    _pawn_structure,
    _rook_file_bonus,
    center_distance,
    manhattan_center_distance,
    material_balance,
    pawn_advance_bonus,
)
from .search import timed_search

TIME_PER_MOVE = 2.0  # Seconds with all pieces on the board...
ENDGAME_TIME_PER_MOVE = 4.0  # ...rising to this with only kings and pawns left.
CONTEMPT = 60  # A draw is worth this much less to him when he's ahead (more when behind).
KPK_WIN = 600  # A won KPK ending, kept below a queen so promoting still scores more.
KPK_PROGRESS = 10  # Per rank the pawn has advanced in a won ending.
KPK_KEY_SQUARE_RACE = 15  # Per move one king is closer to the key squares than the other.
UNSTOPPABLE_PAWN = 400  # A passed pawn the enemy king can't catch, in a king and pawn ending.

ATTACKERS = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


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


def _placement(board: chess.Board, color: chess.Color) -> tuple[int, chess.Bitboard, dict]:
    """Sir Castlot's placement, mobility and centre score, also returning the
    squares each piece type attacks (for threats and king safety)."""
    own = board.occupied_co[color]
    pawns = board.pieces_mask(chess.PAWN, color)
    by_type = {chess.PAWN: knowledge.pawn_attacks(pawns, color)}
    score = 0
    for square in board.pieces(chess.KNIGHT, color):
        score += 10 * (3 - center_distance(square))
    for square in board.pieces(chess.BISHOP, color):
        if LONG_DIAGONALS & chess.BB_SQUARES[square]:
            score += 15
    for square in board.pieces(chess.ROOK, color):
        score += _rook_file_bonus(board, chess.square_file(square), color)
    for square in chess.scan_forward(pawns):
        score += pawn_advance_bonus(square, color)
    score += _pawn_structure(chess.SquareSet(pawns))

    attacked = by_type[chess.PAWN]
    for piece_type in ATTACKERS:
        mask = 0
        weight = castlot.MOBILITY_WEIGHT[piece_type]
        for square in chess.scan_forward(board.pieces_mask(piece_type, color)):
            attacks = board.attacks_mask(square)
            mask |= attacks
            score += weight * chess.popcount(attacks & ~own)
        by_type[piece_type] = mask
        attacked |= mask
    king = board.king(color)
    by_type[chess.KING] = chess.BB_KING_ATTACKS[king] if king is not None else 0
    attacked |= by_type[chess.KING]

    score += 6 * chess.popcount(attacked & castlot.CENTER) + 10 * chess.popcount(pawns & castlot.CENTER)
    return score, attacked, by_type


def raw_score(board: chess.Board, color: chess.Color) -> tuple[float, dict]:
    """Everything except the drawish-ending scaling, plus what was worked out
    on the way (phase, attack maps, passed pawns) for bots that add terms."""
    phase = castlot.game_phase(board)
    advantage = material_balance(board, color)
    score = MATERIAL_WEIGHT * advantage
    own_placement, own_attacks, own_by_type = _placement(board, color)
    their_placement, their_attacks, their_by_type = _placement(board, not color)
    score += own_placement - their_placement

    # Auntie Horizon's phases: development and king safety early, king activity late.
    if phase > 0:
        score += phase * (castlot._development(board, color) - castlot._development(board, not color))
        score += phase * phase * (
            castlot._king_safety(board, color, their_attacks, auntie.KING_SAFETY)
            - castlot._king_safety(board, not color, own_attacks, auntie.KING_SAFETY)
        )
    if phase < 1:
        endgame = _endgame_kings(board, color)
        own_king, their_king = board.king(color), board.king(not color)
        if own_king is not None and their_king is not None:
            endgame += auntie.KING_CENTRALIZATION * (
                manhattan_center_distance(their_king) - manhattan_center_distance(own_king)
            )
        score += (1 - phase) * endgame

    # Pawn structure and passed pawns, blended by phase.
    pawns = knowledge.pawn_terms(board)
    own_mg, own_eg, own_passed = pawns[color]
    their_mg, their_eg, their_passed = pawns[not color]
    own_support = knowledge.passer_support(board, color, own_passed)
    their_support = knowledge.passer_support(board, not color, their_passed)
    middlegame = own_mg - their_mg + own_support[0] - their_support[0]
    endgame = own_eg - their_eg + own_support[1] - their_support[1]
    score += phase * middlegame + (1 - phase) * endgame

    score += knowledge.piece_terms(board, color) - knowledge.piece_terms(board, not color)
    score += knowledge.threats(board, color, their_by_type, own_attacks) - knowledge.threats(
        board, not color, own_by_type, their_attacks
    )
    score += knowledge.trade_terms(board, color, advantage)
    score += knowledge.rook_ending_terms(board, color, own_passed) - knowledge.rook_ending_terms(
        board, not color, their_passed
    )
    score += knowledge.bishop_knight_mate(board, color)
    if board.occupied == board.kings | board.pawns:
        score += _pawn_ending_runners(board, color)
    return score, {
        "phase": phase, "own_attacks": own_attacks, "their_attacks": their_attacks,
        "own_by_type": own_by_type, "their_by_type": their_by_type,
        "own_passed": own_passed, "their_passed": their_passed,
    }


def scaled(board: chess.Board, color: chess.Color, score: float) -> int:
    if score:
        score *= knowledge.draw_scale(board, color if score > 0 else not color)
    return round(score)


def _full_evaluate(board: chess.Board, color: chess.Color) -> int:
    return scaled(board, color, raw_score(board, color)[0])


def evaluate(board: chess.Board, color: chess.Color) -> int:
    known = kpk(board)
    if known is None:
        return _full_evaluate(board, color)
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


def time_for(board: chess.Board) -> float:
    phase = castlot.game_phase(board)
    return TIME_PER_MOVE + (ENDGAME_TIME_PER_MOVE - TIME_PER_MOVE) * (1 - phase)


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(
        timed_search(
            board, evaluate, time_for(board), auntie.tempo_penalty,
            extend_pawn_pushes=True, see_pruning=True, contempt=CONTEMPT,
        )
    )
