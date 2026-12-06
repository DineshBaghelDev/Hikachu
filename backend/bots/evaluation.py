"""Positional scoring used to prefer moves among equally safe ones."""

from __future__ import annotations

import math

import chess

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}

ENDGAME_MATERIAL = 20  # Non-pawn material of both sides combined (queen = 9).
KING_MOVE_PENALTY = 40

LONG_DIAGONALS = chess.BB_EMPTY
for _square in chess.SQUARES:
    _file, _rank = chess.square_file(_square), chess.square_rank(_square)
    if _file == _rank or _file + _rank == 7:
        LONG_DIAGONALS |= chess.BB_SQUARES[_square]


def center_distance(square: chess.Square) -> int:
    """0 on d4/e4/d5/e5, 3 on the edge."""
    file, rank = chess.square_file(square), chess.square_rank(square)
    return max(abs(2 * file - 7), abs(2 * rank - 7)) // 2


def manhattan_center_distance(square: chess.Square) -> int:
    """0 on d4/e4/d5/e5, 6 in a corner."""
    file, rank = chess.square_file(square), chess.square_rank(square)
    return max(3 - file, file - 4) + max(3 - rank, rank - 4)


def is_endgame(board: chess.Board) -> bool:
    material = sum(
        PIECE_VALUES[piece_type] * chess.popcount(board.pieces_mask(piece_type, color))
        for piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        for color in chess.COLORS
    )
    return material <= ENDGAME_MATERIAL


def _pawn_structure(pawns: chess.SquareSet) -> int:
    files = {chess.square_file(square) for square in pawns}
    doubled = len(pawns) - len(files)
    islands = sum(1 for file in files if file - 1 not in files)
    return -15 * doubled - 15 * islands


# Indexed by rank counted from the pawn's own side: 5th rank +10, 6th +30, 7th +60.
PAWN_ADVANCE_BONUS = (0, 0, 0, 0, 10, 30, 60, 0)


def pawn_advance_bonus(square: chess.Square, color: chess.Color) -> int:
    rank = chess.square_rank(square)
    return PAWN_ADVANCE_BONUS[rank if color == chess.WHITE else 7 - rank]


def _piece_placement(board: chess.Board, color: chess.Color) -> int:
    score = 0
    for square in board.pieces(chess.PAWN, color):
        score += pawn_advance_bonus(square, color)
    for square in board.pieces(chess.KNIGHT, color):
        score += 10 * (3 - center_distance(square))
    for square in board.pieces(chess.BISHOP, color):
        if LONG_DIAGONALS & chess.BB_SQUARES[square]:
            score += 15

    for square in board.pieces(chess.ROOK, color):
        score += _rook_file_bonus(board, chess.square_file(square), color)

    return score + _pawn_structure(board.pieces(chess.PAWN, color))


def _rook_file_bonus(board: chess.Board, file: int, color: chess.Color) -> int:
    file_mask = chess.BB_FILES[file]
    if not board.pawns & file_mask:
        return 20  # Open file.
    if not board.pieces_mask(chess.PAWN, color) & file_mask:
        return 10  # Half-open file.
    return 0


def _king_escape_squares(board: chess.Board, king: chess.Square, hunter: chess.Color) -> int:
    return sum(
        1
        for square in chess.SquareSet(chess.BB_KING_ATTACKS[king])
        if board.color_at(square) != (not hunter) and not board.is_attacked_by(hunter, square)
    )


def _endgame_kings(board: chess.Board, color: chess.Color) -> int:
    own_king, their_king = board.king(color), board.king(not color)
    if own_king is None or their_king is None:
        return 0
    # Manhattan distances give a smooth gradient: edge beats centre, corner beats edge.
    return (
        -5 * center_distance(own_king)
        + 10 * manhattan_center_distance(their_king)
        - 4 * chess.square_manhattan_distance(own_king, their_king)
        - 3 * _king_escape_squares(board, their_king, color)
    )


def evaluate(board: chess.Board, color: chess.Color, endgame: bool) -> int:
    """Positional score of ``board`` from ``color``'s point of view."""
    score = _piece_placement(board, color) - _piece_placement(board, not color)
    if endgame:
        score += _endgame_kings(board, color)
    return score


def move_order_bonus(board: chess.Board, move: chess.Move, endgame: bool) -> int:
    """Cheap estimate of how ``move`` changes the mover's positional score.

    Uses the same terms as ``evaluate`` but only for the moved piece, without
    pushing the move, so it is fast enough for ordering inside the search.
    """
    from_square, to_square = move.from_square, move.to_square
    piece = board.piece_type_at(from_square)
    color = board.turn

    if move.promotion:
        return 100 if move.promotion == chess.QUEEN else 0
    if piece == chess.KNIGHT:
        return 10 * (center_distance(from_square) - center_distance(to_square))
    if piece == chess.BISHOP:
        on_long = lambda square: bool(LONG_DIAGONALS & chess.BB_SQUARES[square])
        return 15 * (on_long(to_square) - on_long(from_square))
    if piece == chess.ROOK:
        return _rook_file_bonus(board, chess.square_file(to_square), color) - _rook_file_bonus(
            board, chess.square_file(from_square), color
        )
    if piece == chess.KING:
        if not endgame:
            return 0 if board.is_castling(move) else -KING_MOVE_PENALTY
        their_king = board.king(not color)
        bonus = 10 * (center_distance(from_square) - center_distance(to_square))
        if their_king is not None:
            bonus += 5 * (
                chess.square_distance(from_square, their_king)
                - chess.square_distance(to_square, their_king)
            )
        return bonus
    if piece == chess.PAWN:
        bonus = pawn_advance_bonus(to_square, color) - pawn_advance_bonus(from_square, color)
        if chess.square_file(from_square) != chess.square_file(to_square):
            pawns = board.pieces(chess.PAWN, color)
            after = chess.SquareSet(pawns)
            after.discard(from_square)
            after.add(to_square)
            bonus += _pawn_structure(after) - _pawn_structure(pawns)
        return bonus
    return 0


MATERIAL_WEIGHT = 100  # One pawn outweighs any positional preference.


def material_balance(board: chess.Board, color: chess.Color) -> int:
    return sum(
        value * (
            chess.popcount(board.pieces_mask(piece_type, color))
            - chess.popcount(board.pieces_mask(piece_type, not color))
        )
        for piece_type, value in PIECE_VALUES.items()
    )


def is_drawn(board: chess.Board) -> bool:
    """Draws the bot can see coming; any repeated position counts as one."""
    return (
        board.is_insufficient_material()
        or board.halfmove_clock >= 100
        or board.is_repetition(2)
        or (not board.is_check() and not any(board.legal_moves))
    )


def score_position(board: chess.Board, color: chess.Color, endgame: bool) -> float:
    """Material plus position for ``color``; mates are infinite, draws are 0."""
    if board.is_check() and not any(board.legal_moves):
        return -math.inf if board.turn == color else math.inf
    if is_drawn(board):
        return 0
    return MATERIAL_WEIGHT * material_balance(board, color) + evaluate(board, color, endgame)


def lookahead_preference(board: chess.Board, move: chess.Move) -> float:
    """Score after ``move`` and the opponent's best reply, so plans like
    pushing their king to the edge count only if the king can't run back."""
    color = board.turn
    endgame = is_endgame(board)
    penalty = 0
    if (
        not endgame
        and board.piece_type_at(move.from_square) == chess.KING
        and not board.is_castling(move)
    ):
        penalty = KING_MOVE_PENALTY

    board.push(move)
    try:
        if board.is_checkmate():
            return math.inf
        if is_drawn(board):
            return 0 - penalty
        worst = math.inf
        for reply in board.legal_moves:
            board.push(reply)
            worst = min(worst, score_position(board, color, endgame))
            board.pop()
        return worst - penalty
    finally:
        board.pop()


def move_preference(board: chess.Board, move: chess.Move) -> int:
    """Positional score after ``move`` for the side making it."""
    color = board.turn
    endgame = is_endgame(board)
    penalty = 0
    if (
        not endgame
        and board.piece_type_at(move.from_square) == chess.KING
        and not board.is_castling(move)
    ):
        penalty = KING_MOVE_PENALTY

    board.push(move)
    score = evaluate(board, color, endgame)
    board.pop()
    return score - penalty
