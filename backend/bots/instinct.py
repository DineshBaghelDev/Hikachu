"""Positional judgement for Cousin Hunch, on top of bots/knowledge.py.

The idea: equal material is not an equal position, and a trade is only good
if it leaves you better. These terms describe what makes a position better
so that a one-move look can tell good trades and good squares from bad.

Every function scores one side; callers take (own - theirs).
"""

from __future__ import annotations

import chess

from .knowledge import ADJACENT_FILES, ATTACK_SPAN, FRONT, PASSED_SPAN, SUPPORT_SPAN, pawn_attacks, relative_rank

CENTRAL_FILES = chess.BB_FILE_C | chess.BB_FILE_D | chess.BB_FILE_E | chess.BB_FILE_F
RIM = chess.BB_FILE_A | chess.BB_FILE_H


def _own_half(color: chess.Color) -> chess.Bitboard:
    return (chess.BB_RANK_2 | chess.BB_RANK_3 | chess.BB_RANK_4) if color == chess.WHITE else (
        chess.BB_RANK_7 | chess.BB_RANK_6 | chess.BB_RANK_5
    )


def _behind(pawns: chess.Bitboard, color: chess.Color) -> chess.Bitboard:
    """Squares behind (and on) each pawn on its file."""
    mask = pawns
    for _ in range(3):
        mask |= (mask >> 8) if color == chess.WHITE else (mask << 8) & chess.BB_ALL
    return mask


# --- Material imbalance: piece values change with the position ------------------

KNIGHT_PER_PAWN = 6  # Knights like closed positions (many pawns)...
ROOK_PER_PAWN = 12  # ...rooks like open ones.
MINORS_FOR_ROOK = 30  # Two minor pieces usually beat a rook (and pawn) in the middlegame.


def imbalance(board: chess.Board, color: chess.Color) -> tuple[int, int]:
    pawns = chess.popcount(board.pieces_mask(chess.PAWN, color))
    knights = chess.popcount(board.pieces_mask(chess.KNIGHT, color))
    rooks = chess.popcount(board.pieces_mask(chess.ROOK, color))
    score = KNIGHT_PER_PAWN * knights * (pawns - 5) - ROOK_PER_PAWN * rooks * (pawns - 5)
    minors = knights + chess.popcount(board.pieces_mask(chess.BISHOP, color))
    their_minors = chess.popcount((board.knights | board.bishops) & board.occupied_co[not color])
    their_rooks = chess.popcount(board.pieces_mask(chess.ROOK, not color))
    middlegame = score
    if minors - their_minors >= 2 and their_rooks - rooks >= 1:
        middlegame += MINORS_FOR_ROOK
    return middlegame, score


# --- Pawn structure ---------------------------------------------------------------

PAWN_CHAIN = 6  # A pawn protected by another pawn.
PAWN_PHALANX = 5  # Pawns side by side.
CANDIDATE_PASSER = (10, 20)  # A pawn that can become passed with its neighbours' help.
WEAK_PAWN_ON_OPEN_FILE = 8  # Isolated or backward pawn the enemy rooks can attack head-on.
HOLE = 4  # A square in your camp no pawn of yours can ever defend.
SPACE = 2  # Per safe square behind your pawns in the centre, scaled by your pieces.
OUTSIDE_PASSER = 15  # Endgame: a passed pawn far from the enemy king pulls it away.


_shape_cache: dict[tuple[int, int, bool], tuple[int, int]] = {}


def _pawn_shape(own: chess.Bitboard, enemy: chess.Bitboard, color: chess.Color, passed: tuple) -> tuple[int, int]:
    """The parts that depend only on where the pawns stand, cached."""
    key = (own, enemy, color)
    cached = _shape_cache.get(key)
    if cached is not None:
        return cached
    if len(_shape_cache) > 100_000:
        _shape_cache.clear()
    own_attacks = pawn_attacks(own, color)
    enemy_attacks = pawn_attacks(enemy, not color)
    middlegame = endgame = 0

    protected = chess.popcount(own & own_attacks)
    phalanx = chess.popcount(own & ((own & ~chess.BB_FILE_H) << 1))
    middlegame += PAWN_CHAIN * protected + PAWN_PHALANX * phalanx
    endgame += PAWN_CHAIN * protected + PAWN_PHALANX * phalanx

    for square in chess.scan_forward(own):
        file_mask = chess.BB_FILES[chess.square_file(square)]
        if square in passed:
            continue
        # Candidate: nothing in front on its file, and at least as many helpers as stoppers.
        if not enemy & FRONT[color][square]:
            stoppers = chess.popcount(enemy & PASSED_SPAN[color][square])
            helpers = chess.popcount(own & ADJACENT_FILES[chess.square_file(square)] & ~_ahead_of(square, color))
            if helpers >= stoppers:
                middlegame += CANDIDATE_PASSER[0]
                endgame += CANDIDATE_PASSER[1]
        isolated = not own & ADJACENT_FILES[chess.square_file(square)]
        backward = (
            not isolated
            and not own & SUPPORT_SPAN[color][square]
            and enemy_attacks & chess.BB_SQUARES[square + (8 if color == chess.WHITE else -8)]
        )
        if (isolated or backward) and not enemy & file_mask:
            middlegame -= WEAK_PAWN_ON_OPEN_FILE

    # Holes: squares on your 3rd and 4th rank in the centre no pawn of yours can ever cover.
    camp = (chess.BB_RANK_3 | chess.BB_RANK_4) if color == chess.WHITE else (chess.BB_RANK_6 | chess.BB_RANK_5)
    for square in chess.scan_forward(camp & CENTRAL_FILES):
        if not own & SUPPORT_SPAN[color][square] & ~chess.BB_RANKS[chess.square_rank(square)] and not own & _diag_behind(square, color):
            middlegame -= HOLE
    _shape_cache[key] = (middlegame, endgame)
    return middlegame, endgame


def pawn_structure(board: chess.Board, color: chess.Color, passed: tuple) -> tuple[int, int]:
    own = board.pieces_mask(chess.PAWN, color)
    enemy = board.pieces_mask(chess.PAWN, not color)
    middlegame, endgame = _pawn_shape(own, enemy, color, passed)

    # Space: safe central squares behind your pawns, worth more with more pieces to use them.
    safe = _own_half(color) & CENTRAL_FILES & _behind(own, color) & ~own & ~pawn_attacks(enemy, not color)
    pieces = chess.popcount(board.occupied_co[color] & ~board.pawns & ~board.kings)
    middlegame += SPACE * chess.popcount(safe) * min(pieces, 6) // 3

    enemy_king = board.king(not color)
    if enemy_king is not None:
        for square in passed:
            if abs(chess.square_file(square) - chess.square_file(enemy_king)) >= 3:
                endgame += OUTSIDE_PASSER
    return middlegame, endgame


def _ahead_of(square: chess.Square, color: chess.Color) -> chess.Bitboard:
    rank = chess.square_rank(square)
    mask = 0
    for r in (range(rank + 1, 8) if color == chess.WHITE else range(0, rank)):
        mask |= chess.BB_RANKS[r]
    return mask


def _diag_behind(square: chess.Square, color: chess.Color) -> chess.Bitboard:
    """Squares from which an own pawn attacks ``square``."""
    return chess.BB_PAWN_ATTACKS[not color][square]


# --- Good and bad pieces ------------------------------------------------------------

KNIGHT_ON_RIM = 10
LOW_MOBILITY = {chess.KNIGHT: (2, 15), chess.BISHOP: (2, 15), chess.ROOK: (3, 15)}
TRAPPED_ROOK = 30
PINNED = {chess.KNIGHT: 15, chess.BISHOP: 15, chess.ROOK: 25, chess.QUEEN: 40}
TEMPO = 10


def piece_quality(board: chess.Board, color: chess.Color) -> int:
    """Knights on the rim, pieces with nowhere to go, rooks trapped by their own
    king, pieces pinned to the king."""
    own = board.occupied_co[color]
    enemy_pawn_attacks = pawn_attacks(board.pieces_mask(chess.PAWN, not color), not color)
    score = -KNIGHT_ON_RIM * chess.popcount(board.pieces_mask(chess.KNIGHT, color) & RIM)
    for piece_type, (minimum, penalty) in LOW_MOBILITY.items():
        for square in chess.scan_forward(board.pieces_mask(piece_type, color)):
            moves = chess.popcount(board.attacks_mask(square) & ~own & ~enemy_pawn_attacks)
            if moves <= minimum:
                score -= penalty
    king = board.king(color)
    if king is not None:
        back = 0 if color == chess.WHITE else 7
        if chess.square_rank(king) == back and not board.has_castling_rights(color):
            king_file = chess.square_file(king)
            for rook in chess.scan_forward(board.pieces_mask(chess.ROOK, color) & chess.BB_RANKS[back]):
                rook_file = chess.square_file(rook)
                if (king_file in (1, 2, 3) and rook_file < king_file) or (king_file in (5, 6) and rook_file > king_file):
                    score -= TRAPPED_ROOK
        for piece_type, penalty in PINNED.items():
            for square in chess.scan_forward(board.pieces_mask(piece_type, color)):
                if board.is_pinned(color, square):
                    score -= penalty
    if board.turn == color:
        score += TEMPO
    return score


# --- King safety beyond the shelter ---------------------------------------------------

ATTACKER_WEIGHT = (0, 0, 15, 40, 75, 120, 170, 220)  # By number of pieces eyeing the king.
PAWN_STORM = 8
BACK_RANK = 20


def king_danger(board: chess.Board, color: chess.Color) -> int:
    """Penalty (negative) from enemy pieces gathering around the king, enemy
    pawns storming it, and a back rank with no escape square."""
    king = board.king(color)
    if king is None:
        return 0
    zone = chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]
    attackers = 0
    for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        for square in chess.scan_forward(board.pieces_mask(piece_type, not color)):
            if board.attacks_mask(square) & zone:
                attackers += 1
    score = -ATTACKER_WEIGHT[min(attackers, 7)]

    king_file, king_rank = chess.square_file(king), chess.square_rank(king)
    files = chess.BB_FILES[king_file] | ADJACENT_FILES[king_file]
    for pawn in chess.scan_forward(board.pieces_mask(chess.PAWN, not color) & files):
        if 0 < abs(chess.square_rank(pawn) - king_rank) <= 3:
            score -= PAWN_STORM

    back = 0 if color == chess.WHITE else 7
    if king_rank == back and board.pieces_mask(chess.ROOK, not color) | board.pieces_mask(chess.QUEEN, not color):
        forward = 1 if color == chess.WHITE else -1
        escape = False
        for square in chess.scan_forward(chess.BB_KING_ATTACKS[king] & chess.BB_RANKS[back + forward]):
            if not board.occupied_co[color] & chess.BB_SQUARES[square] and not board.is_attacked_by(not color, square):
                escape = True
                break
        if not escape:
            score -= BACK_RANK
    return score


# --- Mating a lone king ------------------------------------------------------------

BOX = 3  # Per square of the box a rook or queen keeps the lone king in.


def _box_area(piece: chess.Square, king: chess.Square) -> int:
    """Squares left to the king on its side of the piece's file and rank."""
    piece_file, piece_rank = chess.square_file(piece), chess.square_rank(piece)
    king_file, king_rank = chess.square_file(king), chess.square_rank(king)
    width = (piece_file if king_file < piece_file else 7 - piece_file) if king_file != piece_file else 8
    height = (piece_rank if king_rank < piece_rank else 7 - piece_rank) if king_rank != piece_rank else 8
    return width * height


def mating_box(board: chess.Board, color: chess.Color) -> int:
    """Against a bare king, the side with a rook or queen squeezes it into
    an ever smaller box: score the smallest box any of them makes."""
    for strong in (color, not color):
        weak = not strong
        king = board.king(weak)
        lines = board.pieces_mask(chess.ROOK, strong) | board.pieces_mask(chess.QUEEN, strong)
        if king is None or board.occupied_co[weak] != chess.BB_SQUARES[king] or not lines:
            continue
        area = min(_box_area(square, king) for square in chess.scan_forward(lines))
        score = BOX * (64 - area)
        return score if strong == color else -score
    return 0
