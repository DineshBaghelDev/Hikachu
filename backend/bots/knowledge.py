"""Chess knowledge beyond material and piece squares.

Each term is scored for one side; callers take (own - theirs) so the result
mirrors exactly between colours. Terms that matter differently in the
middlegame and the endgame return (middlegame, endgame) pairs for the caller
to blend by game phase.
"""

from __future__ import annotations

import chess

from .evaluation import PIECE_VALUES

# --- Masks --------------------------------------------------------------------

ADJACENT_FILES = [
    (chess.BB_FILES[file - 1] if file > 0 else 0) | (chess.BB_FILES[file + 1] if file < 7 else 0)
    for file in range(8)
]


def _ranks_ahead(rank: int, color: chess.Color) -> chess.Bitboard:
    """Every square on the ranks in front of ``rank``, seen from ``color``."""
    ranks = range(rank + 1, 8) if color == chess.WHITE else range(0, rank)
    mask = 0
    for r in ranks:
        mask |= chess.BB_RANKS[r]
    return mask


def _build(make) -> list[list[chess.Bitboard]]:
    return [[make(square, color) for square in chess.SQUARES] for color in (chess.BLACK, chess.WHITE)]


# Squares in front of a pawn on its own file.
FRONT = _build(lambda s, c: chess.BB_FILES[chess.square_file(s)] & _ranks_ahead(chess.square_rank(s), c))
# Enemy pawns here stop a pawn from being passed.
PASSED_SPAN = _build(
    lambda s, c: (chess.BB_FILES[chess.square_file(s)] | ADJACENT_FILES[chess.square_file(s)])
    & _ranks_ahead(chess.square_rank(s), c)
)
# Enemy pawns here could one day attack the square (outposts).
ATTACK_SPAN = _build(lambda s, c: ADJACENT_FILES[chess.square_file(s)] & _ranks_ahead(chess.square_rank(s), c))
# Own pawns here (beside or behind) could still come up and protect a pawn.
SUPPORT_SPAN = _build(
    lambda s, c: ADJACENT_FILES[chess.square_file(s)] & ~_ranks_ahead(chess.square_rank(s), c)
)

LIGHT_SQUARES = chess.BB_LIGHT_SQUARES
CENTRAL_FILES = chess.BB_FILE_C | chess.BB_FILE_D | chess.BB_FILE_E | chess.BB_FILE_F


def relative_rank(square: chess.Square, color: chess.Color) -> int:
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def _stop_square(square: chess.Square, color: chess.Color) -> chess.Square:
    return square + 8 if color == chess.WHITE else square - 8


def pawn_attacks(pawns: chess.Bitboard, color: chess.Color) -> chess.Bitboard:
    if color == chess.WHITE:
        return (((pawns & ~chess.BB_FILE_A) << 7) | ((pawns & ~chess.BB_FILE_H) << 9)) & chess.BB_ALL
    return ((pawns & ~chess.BB_FILE_A) >> 9) | ((pawns & ~chess.BB_FILE_H) >> 7)


# --- Pawns --------------------------------------------------------------------

ISOLATED_PAWN = 12
BACKWARD_PAWN = 10
# By rank from the pawn's own side, on top of the usual pawn advance bonus.
PASSED_MIDDLEGAME = (0, 5, 5, 10, 20, 35, 55, 0)
PASSED_ENDGAME = (0, 10, 15, 25, 45, 75, 115, 0)
PROTECTED_PASSER = 15
CONNECTED_PASSER = 15

_pawn_cache: dict[tuple[int, int], tuple] = {}


def pawn_terms(board: chess.Board) -> tuple:
    """For each colour (indexed by colour): (middlegame, endgame, passed pawn
    squares). Depends only on the pawns, so it's cached."""
    white, black = board.pieces_mask(chess.PAWN, chess.WHITE), board.pieces_mask(chess.PAWN, chess.BLACK)
    key = (white, black)
    cached = _pawn_cache.get(key)
    if cached is not None:
        return cached
    if len(_pawn_cache) > 100_000:
        _pawn_cache.clear()
    result = [None, None]
    for color, own, enemy in ((chess.WHITE, white, black), (chess.BLACK, black, white)):
        enemy_attacks = pawn_attacks(enemy, not color)
        own_attacks = pawn_attacks(own, color)
        middlegame = endgame = 0
        passed = []
        for square in chess.scan_forward(own):
            file = chess.square_file(square)
            if not own & ADJACENT_FILES[file]:
                middlegame -= ISOLATED_PAWN
                endgame -= ISOLATED_PAWN
            elif not own & SUPPORT_SPAN[color][square] and enemy_attacks & chess.BB_SQUARES[_stop_square(square, color)]:
                middlegame -= BACKWARD_PAWN
                endgame -= BACKWARD_PAWN
            if not enemy & PASSED_SPAN[color][square] and not own & FRONT[color][square]:
                rank = relative_rank(square, color)
                passed.append(square)
                middlegame += PASSED_MIDDLEGAME[rank]
                endgame += PASSED_ENDGAME[rank]
                if own_attacks & chess.BB_SQUARES[square]:
                    middlegame += PROTECTED_PASSER
                    endgame += PROTECTED_PASSER
        for square in passed:
            neighbours = [
                other for other in passed
                if abs(chess.square_file(other) - chess.square_file(square)) == 1
                and abs(chess.square_rank(other) - chess.square_rank(square)) <= 1
            ]
            if neighbours:
                middlegame += CONNECTED_PASSER
                endgame += CONNECTED_PASSER
        result[color] = (middlegame, endgame, tuple(passed))
    _pawn_cache[key] = tuple(result)
    return _pawn_cache[key]


PASSER_KING_ENEMY = 5  # Per square the enemy king is from the pawn's path, per rank of progress.
PASSER_KING_OWN = 2
ROOK_BEHIND_PASSER = 20


def passer_support(board: chess.Board, color: chess.Color, passed: tuple) -> tuple[int, int]:
    """Kings near the passed pawns' paths (endgame) and rooks behind them."""
    own_king, enemy_king = board.king(color), board.king(not color)
    own_rooks = board.pieces_mask(chess.ROOK, color)
    middlegame = endgame = 0
    for square in passed:
        rank = relative_rank(square, color)
        if own_king is not None and enemy_king is not None and rank < 7:
            stop = _stop_square(square, color)
            weight = max(0, rank - 2)
            endgame += weight * (
                PASSER_KING_ENEMY * chess.square_distance(enemy_king, stop)
                - PASSER_KING_OWN * chess.square_distance(own_king, stop)
            )
        if own_rooks & FRONT[not color][square]:
            middlegame += ROOK_BEHIND_PASSER // 2
            endgame += ROOK_BEHIND_PASSER
    return middlegame, endgame


# --- Pieces -------------------------------------------------------------------

BISHOP_PAIR = 45
BAD_BISHOP_PAWN = 3  # Per own pawn on the bishop's colour...
BAD_BISHOP_BLOCKED = 4  # ...more if it's a blocked central pawn.
KNIGHT_OUTPOST, KNIGHT_OUTPOST_SUPPORTED = 20, 12
BISHOP_OUTPOST, BISHOP_OUTPOST_SUPPORTED = 10, 6
ROOK_ON_SEVENTH = 30
ROOKS_DOUBLED, ROOKS_CONNECTED = 15, 8


def piece_terms(board: chess.Board, color: chess.Color) -> int:
    own_pawns = board.pieces_mask(chess.PAWN, color)
    enemy_pawns = board.pieces_mask(chess.PAWN, not color)
    own_pawn_attacks = pawn_attacks(own_pawns, color)
    score = 0

    bishops = board.pieces_mask(chess.BISHOP, color)
    if bishops & LIGHT_SQUARES and bishops & ~LIGHT_SQUARES:
        score += BISHOP_PAIR
    blocked = own_pawns & (board.occupied >> 8 if color == chess.WHITE else (board.occupied << 8) & chess.BB_ALL)
    for square in chess.scan_forward(bishops):
        colour_mask = LIGHT_SQUARES if LIGHT_SQUARES & chess.BB_SQUARES[square] else ~LIGHT_SQUARES & chess.BB_ALL
        score -= BAD_BISHOP_PAWN * chess.popcount(own_pawns & colour_mask)
        score -= BAD_BISHOP_BLOCKED * chess.popcount(blocked & colour_mask & CENTRAL_FILES)

    for piece_type, bonus, supported_bonus in (
        (chess.KNIGHT, KNIGHT_OUTPOST, KNIGHT_OUTPOST_SUPPORTED),
        (chess.BISHOP, BISHOP_OUTPOST, BISHOP_OUTPOST_SUPPORTED),
    ):
        for square in chess.scan_forward(board.pieces_mask(piece_type, color)):
            if 3 <= relative_rank(square, color) <= 5 and not enemy_pawns & ATTACK_SPAN[color][square]:
                score += bonus
                if own_pawn_attacks & chess.BB_SQUARES[square]:
                    score += supported_bonus

    rooks = board.pieces_mask(chess.ROOK, color)
    seventh = chess.BB_RANK_7 if color == chess.WHITE else chess.BB_RANK_2
    eighth = chess.BB_RANK_8 if color == chess.WHITE else chess.BB_RANK_1
    if rooks & seventh and (enemy_pawns & seventh or board.kings & board.occupied_co[not color] & eighth):
        score += ROOK_ON_SEVENTH * chess.popcount(rooks & seventh)
    if chess.popcount(rooks) >= 2:
        # The best pair of rooks that defend each other (any pair, so a third
        # rook after a promotion scores the same from either side of the board).
        squares = list(chess.scan_forward(rooks))
        pairs = [
            ROOKS_DOUBLED if chess.square_file(first) == chess.square_file(second) else ROOKS_CONNECTED
            for i, first in enumerate(squares) for second in squares[i + 1:]
            if board.attacks_mask(first) & chess.BB_SQUARES[second]
        ]
        if pairs:
            score += max(pairs)
    return score


# --- Threats ------------------------------------------------------------------

# Penalties for a piece under attack, by attacker; a hanging piece is attacked and undefended.
ATTACKED_BY_PAWN = {chess.KNIGHT: 45, chess.BISHOP: 45, chess.ROOK: 60, chess.QUEEN: 70}
ATTACKED_BY_MINOR = {chess.ROOK: 40, chess.QUEEN: 55}
QUEEN_ATTACKED_BY_ROOK = 45
HANGING_PIECE = 30
HANGING_PAWN = 8


def threats(
    board: chess.Board,
    color: chess.Color,
    enemy_attacks: dict[chess.PieceType, chess.Bitboard],
    own_attacks: chess.Bitboard,
) -> int:
    """Penalty (as a negative score) for ``color``'s pieces that are attacked
    by something cheaper or attacked and undefended. Half as much when
    ``color`` is to move, since it can deal with one threat right away."""
    enemy_all = 0
    for mask in enemy_attacks.values():
        enemy_all |= mask
    minors = enemy_attacks[chess.KNIGHT] | enemy_attacks[chess.BISHOP]
    penalty = 0
    for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        for square in chess.scan_forward(board.pieces_mask(piece_type, color) & enemy_all):
            bit = chess.BB_SQUARES[square]
            if enemy_attacks[chess.PAWN] & bit:
                penalty += ATTACKED_BY_PAWN[piece_type]
            elif piece_type in ATTACKED_BY_MINOR and minors & bit:
                penalty += ATTACKED_BY_MINOR[piece_type]
            elif piece_type == chess.QUEEN and enemy_attacks[chess.ROOK] & bit:
                penalty += QUEEN_ATTACKED_BY_ROOK
            elif not own_attacks & bit:
                penalty += HANGING_PIECE
    penalty += HANGING_PAWN * chess.popcount(
        board.pieces_mask(chess.PAWN, color) & enemy_all & ~own_attacks
    )
    return -(penalty // 2 if board.turn == color else penalty)


# --- Trades -------------------------------------------------------------------

FULL_PIECE_MATERIAL = 2 * (9 + 2 * 5 + 4 * 3)
TRADE_PIECES = 1  # Per point of piece material gone, for the side ahead.
KEEP_PAWNS = 4  # Per own pawn left, for the side ahead.


def non_pawn_material(board: chess.Board, color: chess.Color) -> int:
    return sum(
        PIECE_VALUES[piece_type] * chess.popcount(board.pieces_mask(piece_type, color))
        for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
    )


def trade_terms(board: chess.Board, color: chess.Color, advantage: int) -> int:
    """Ahead: swap pieces, keep pawns. Behind: the reverse (mirrored)."""
    if advantage == 0:
        return 0
    ahead = color if advantage > 0 else not color
    pieces_gone = FULL_PIECE_MATERIAL - non_pawn_material(board, chess.WHITE) - non_pawn_material(board, chess.BLACK)
    bonus = TRADE_PIECES * max(0, pieces_gone) + KEEP_PAWNS * chess.popcount(board.pieces_mask(chess.PAWN, ahead))
    return bonus if advantage > 0 else -bonus


# --- Endgames -----------------------------------------------------------------

def _only(board: chess.Board, color: chess.Color, *piece_types: chess.PieceType) -> bool:
    """``color`` has nothing but its king, pawns and the given piece types."""
    allowed = board.kings | board.pawns
    for piece_type in piece_types:
        allowed |= board.pieces_mask(piece_type, color)
    return not board.occupied_co[color] & ~allowed


def draw_scale(board: chess.Board, stronger: chess.Color) -> float:
    """How much of the score the side ahead keeps in endings that are hard
    to win: 1 normally, less in known drawish material."""
    weaker = not stronger
    strong_pawns = board.pieces_mask(chess.PAWN, stronger)
    weak_pawns = board.pieces_mask(chess.PAWN, weaker)
    strong_pieces = non_pawn_material(board, stronger)
    weak_pieces = non_pawn_material(board, weaker)

    if not strong_pawns:
        # Two knights can't force mate; a single minor piece more can't win.
        if _only(board, stronger, chess.KNIGHT) and chess.popcount(board.knights & board.occupied_co[stronger]) <= 2 and not weak_pieces:
            return 0.05
        if strong_pieces - weak_pieces <= 3:
            return 0.1

    bishops = board.bishops
    if (
        _only(board, stronger, chess.BISHOP) and _only(board, weaker, chess.BISHOP)
        and chess.popcount(bishops & board.occupied_co[stronger]) == 1
        and chess.popcount(bishops & board.occupied_co[weaker]) == 1
        and bool(bishops & board.occupied_co[stronger] & LIGHT_SQUARES) != bool(bishops & board.occupied_co[weaker] & LIGHT_SQUARES)
    ):
        return 0.5  # Opposite-coloured bishops.

    # Bishop and rook pawns whose queening square is the wrong colour.
    if strong_pawns and _only(board, stronger, chess.BISHOP) and not weak_pieces and board.bishops & board.occupied_co[stronger]:
        for file_mask, file in ((chess.BB_FILE_A, 0), (chess.BB_FILE_H, 7)):
            if strong_pawns & ~file_mask:
                continue
            corner = chess.square(file, 7 if stronger == chess.WHITE else 0)
            corner_light = bool(LIGHT_SQUARES & chess.BB_SQUARES[corner])
            own_bishops = board.bishops & board.occupied_co[stronger]
            wrong = not (own_bishops & (LIGHT_SQUARES if corner_light else ~LIGHT_SQUARES & chess.BB_ALL))
            weak_king = board.king(weaker)
            if wrong and weak_king is not None and chess.square_distance(weak_king, corner) <= 1:
                return 0.05

    if (
        _only(board, stronger, chess.ROOK) and _only(board, weaker, chess.ROOK)
        and chess.popcount(board.rooks & board.occupied_co[stronger]) == 1
        and chess.popcount(board.rooks & board.occupied_co[weaker]) == 1
    ):
        extra = chess.popcount(strong_pawns) - chess.popcount(weak_pawns)
        if extra == 1 and chess.popcount(strong_pawns) == 1:
            pawn = chess.lsb(strong_pawns)
            weak_king = board.king(weaker)
            if weak_king is not None and abs(chess.square_file(weak_king) - chess.square_file(pawn)) <= 1 and (
                relative_rank(weak_king, stronger) > relative_rank(pawn, stronger)
            ):
                return 0.25  # Philidor: the defending king stands in front of the pawn.
        if extra <= 1:
            return 0.75  # Rook endings with one extra pawn are often drawn.
    return 1.0


ROOK_CUT_OFF = 30  # The defending king is cut off from the passed pawn by the rook...
ROOK_CUT_OFF_PER_FILE = 10  # ...more the further away it is kept.
LUCENA = 100


def rook_ending_terms(board: chess.Board, color: chess.Color, passed: tuple) -> int:
    """With only rooks and pawns: cut the enemy king off from your most
    advanced passed pawn with your rook; Lucena-style positions are won."""
    if board.occupied & ~(board.kings | board.pawns | board.rooks) or not passed:
        return 0
    rooks = board.pieces_mask(chess.ROOK, color)
    enemy_king, own_king = board.king(not color), board.king(color)
    if not rooks or enemy_king is None or own_king is None:
        return 0
    pawn = max(passed, key=lambda square: relative_rank(square, color))
    pawn_file, king_file = chess.square_file(pawn), chess.square_file(enemy_king)
    score = 0
    for rook in chess.scan_forward(rooks):
        rook_file = chess.square_file(rook)
        if min(pawn_file, king_file) < rook_file < max(pawn_file, king_file):
            cut = abs(king_file - rook_file)  # Files the king must cross to get back.
            score = max(score, ROOK_CUT_OFF + ROOK_CUT_OFF_PER_FILE * (cut - 1))
    if score and relative_rank(pawn, color) == 6 and chess.square_distance(own_king, _stop_square(pawn, color)) <= 1:
        score += LUCENA
    return score


BN_MATE_CORNER = 30  # Per square the lone king is from a corner of the bishop's colour.


def bishop_knight_mate(board: chess.Board, color: chess.Color) -> int:
    """King, bishop and knight against a bare king: mate only works in a
    corner the bishop can cover, so drive the king there."""
    for strong in (color, not color):
        weak = not strong
        if (
            board.occupied_co[weak] == board.kings & board.occupied_co[weak]
            and _only(board, strong, chess.BISHOP, chess.KNIGHT)
            and not board.pawns & board.occupied_co[strong]
            and chess.popcount(board.bishops & board.occupied_co[strong]) == 1
            and chess.popcount(board.knights & board.occupied_co[strong]) == 1
        ):
            light = bool(board.bishops & board.occupied_co[strong] & LIGHT_SQUARES)
            corners = (chess.H1, chess.A8) if light else (chess.A1, chess.H8)
            king = board.king(weak)
            distance = min(chess.square_distance(king, corner) for corner in corners)
            score = BN_MATE_CORNER * (7 - distance)
            return score if strong == color else -score
    return 0
