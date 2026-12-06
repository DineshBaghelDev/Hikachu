"""Sir Castlot: Grandpa Gotham's search with an evaluation that develops,
castles, guards its king and fights for squares."""

from __future__ import annotations

import random
from dataclasses import dataclass

import chess

from .evaluation import (
    LONG_DIAGONALS,
    MATERIAL_WEIGHT,
    PIECE_VALUES,
    _endgame_kings,
    _pawn_structure,
    _rook_file_bonus,
    center_distance,
    material_balance,
    pawn_advance_bonus,
)
from .search import best_evaluated_moves

SEARCH_DEPTH = 2
OPENING_MOVES = 12  # Moving a developed piece again before this costs a tempo.

# Non-pawn material at the start (queen 9, rooks 5, minors 3, both sides).
FULL_MATERIAL = 2 * (9 + 2 * 5 + 4 * 3)

MOBILITY_WEIGHT = {chess.KNIGHT: 4, chess.BISHOP: 4, chess.ROOK: 2, chess.QUEEN: 1}
CENTER = chess.BB_D4 | chess.BB_E4 | chess.BB_D5 | chess.BB_E5

UNDEVELOPED_MINOR = 30
EARLY_QUEEN = 25
TEMPO_LOSS = 40
CASTLED = 40
KING_OFF_BACK_RANK = 60
KING_STUCK_IN_CENTER = 30  # On the back rank but no castling rights left.
SHIELD_PAWN_NEAR, SHIELD_PAWN_FAR = 12, 6
HALF_OPEN_FILE_NEAR_KING, OPEN_FILE_NEAR_KING = 20, 10
KING_ZONE_ATTACK = 12  # Per attacked square around the king.


@dataclass(frozen=True)
class KingSafetyWeights:
    castled: int = CASTLED
    off_back_rank: int = KING_OFF_BACK_RANK
    stuck_in_center: int = KING_STUCK_IN_CENTER
    shield_near: int = SHIELD_PAWN_NEAR
    shield_far: int = SHIELD_PAWN_FAR
    half_open_file: int = HALF_OPEN_FILE_NEAR_KING
    open_file: int = OPEN_FILE_NEAR_KING
    zone_attack: int = KING_ZONE_ATTACK


KING_SAFETY = KingSafetyWeights()


def _home_squares(piece_type: chess.PieceType, color: chess.Color) -> chess.Bitboard:
    return chess.Board().pieces_mask(piece_type, color)


HOME = {
    (piece_type, color): _home_squares(piece_type, color)
    for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
    for color in chess.COLORS
}


def game_phase(board: chess.Board) -> float:
    """1.0 with all pieces on the board, 0.0 with only kings and pawns."""
    material = sum(
        PIECE_VALUES[piece_type] * chess.popcount(board.pieces_mask(piece_type, color))
        for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        for color in chess.COLORS
    )
    return min(material, FULL_MATERIAL) / FULL_MATERIAL


def _pawn_attacks(pawns: chess.Bitboard, color: chess.Color) -> chess.Bitboard:
    if color == chess.WHITE:
        return (((pawns & ~chess.BB_FILE_A) << 7) | ((pawns & ~chess.BB_FILE_H) << 9)) & chess.BB_ALL
    return ((pawns & ~chess.BB_FILE_A) >> 9) | ((pawns & ~chess.BB_FILE_H) >> 7)


def _placement(board: chess.Board, color: chess.Color) -> tuple[int, chess.Bitboard]:
    """Piece squares, pawns, mobility and centre control; matters in every phase.

    Also returns every square this side attacks, reused for king safety.
    """
    own = board.occupied_co[color]
    pawns = board.pieces_mask(chess.PAWN, color)
    attacked = _pawn_attacks(pawns, color)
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

    # Square control: every square a piece attacks that isn't its own piece.
    for piece_type, weight in MOBILITY_WEIGHT.items():
        for square in chess.scan_forward(board.pieces_mask(piece_type, color)):
            attacks = board.attacks_mask(square)
            attacked |= attacks
            score += weight * chess.popcount(attacks & ~own)
    king = board.king(color)
    if king is not None:
        attacked |= chess.BB_KING_ATTACKS[king]

    score += 6 * chess.popcount(attacked & CENTER) + 10 * chess.popcount(pawns & CENTER)
    return score, attacked


def _development(board: chess.Board, color: chess.Color) -> int:
    undeveloped = sum(
        chess.popcount(board.pieces_mask(piece_type, color) & HOME[piece_type, color])
        for piece_type in (chess.KNIGHT, chess.BISHOP)
    )
    score = -UNDEVELOPED_MINOR * undeveloped
    queen_home = HOME[chess.QUEEN, color]
    if board.pieces_mask(chess.QUEEN, color) and not board.pieces_mask(chess.QUEEN, color) & queen_home and undeveloped >= 2:
        score -= EARLY_QUEEN
    return score


def _king_safety(
    board: chess.Board,
    color: chess.Color,
    enemy_attacks: chess.Bitboard,
    weights: KingSafetyWeights = KING_SAFETY,
) -> int:
    king = board.king(color)
    if king is None:
        return 0
    back_rank = 0 if color == chess.WHITE else 7
    forward = 1 if color == chess.WHITE else -1
    file, rank = chess.square_file(king), chess.square_rank(king)
    score = 0

    if rank != back_rank:
        score -= weights.off_back_rank
    elif file in (0, 1, 2, 6, 7):
        score += weights.castled
    elif not board.has_castling_rights(color):
        score -= weights.stuck_in_center

    own_pawns = board.pieces_mask(chess.PAWN, color)
    for shield_file in range(max(0, file - 1), min(7, file + 1) + 1):
        file_mask = chess.BB_FILES[shield_file]
        for distance, bonus in ((1, weights.shield_near), (2, weights.shield_far)):
            shield_rank = rank + forward * distance
            if 0 <= shield_rank <= 7 and own_pawns & chess.BB_SQUARES[chess.square(shield_file, shield_rank)]:
                score += bonus
        if not own_pawns & file_mask:
            score -= weights.half_open_file
            if not board.pawns & file_mask:
                score -= weights.open_file

    zone = chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]
    score -= weights.zone_attack * chess.popcount(zone & enemy_attacks)
    return score


def evaluate(board: chess.Board, color: chess.Color) -> float:
    """Material, placement and square control always; development and king
    safety fade out as pieces come off, endgame king activity fades in."""
    phase = game_phase(board)
    score = MATERIAL_WEIGHT * material_balance(board, color)
    own_placement, own_attacks = _placement(board, color)
    their_placement, their_attacks = _placement(board, not color)
    score += own_placement - their_placement
    if phase > 0:
        opening = (
            _development(board, color) - _development(board, not color)
            + _king_safety(board, color, their_attacks) - _king_safety(board, not color, own_attacks)
        )
        score += phase * opening
    if phase < 1:
        score += (1 - phase) * _endgame_kings(board, color)
    return score


def tempo_penalty(board: chess.Board, move: chess.Move) -> float:
    """In the opening, moving a piece that has already left home wastes time."""
    if board.fullmove_number > OPENING_MOVES or board.is_capture(move):
        return 0
    piece = board.piece_type_at(move.from_square)
    if piece not in (chess.KNIGHT, chess.BISHOP, chess.QUEEN):
        return 0
    if HOME[piece, board.turn] & chess.BB_SQUARES[move.from_square]:
        return 0
    return -TEMPO_LOSS


def choose_move(board: chess.Board) -> chess.Move:
    return random.choice(best_evaluated_moves(board, SEARCH_DEPTH, evaluate, tempo_penalty))
