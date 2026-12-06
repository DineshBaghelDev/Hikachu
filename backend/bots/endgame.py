"""Pawn endgame knowledge: key squares, the rule of the square, rook pawn draws.

Everything here is worked out for White pushing up the board; positions
with Black's pawn are mirrored first, so both colours get the same answer.
"""

from __future__ import annotations

import chess

WIN, DRAW, UNKNOWN = "win", "draw", "unknown"


def _file(square: int) -> int:
    return chess.square_file(square)


def _rank(square: int) -> int:
    return chess.square_rank(square)


def key_squares(pawn: int) -> list[int]:
    """Squares where White's king wins the KPK ending outright, wherever
    Black's king is and whoever moves, as long as the pawn can't be taken.

    A pawn on its 2nd to 4th rank: the three squares two ranks in front.
    On the 5th or 6th: the three squares one and two ranks in front.
    A rook pawn: the two squares next to its queening square and below it.
    """
    file, rank = _file(pawn), _rank(pawn)
    if file in (0, 7):
        beside = 1 if file == 0 else 6
        return [chess.square(beside, 6), chess.square(beside, 7)]
    ranks = (rank + 2,) if rank <= 3 else (rank + 1, rank + 2)
    return [
        chess.square(f, r)
        for f in (file - 1, file, file + 1)
        for r in ranks
        if r <= 7
    ]


def moves_to_queen(pawn: int) -> int:
    """White pawn's moves to promote, counting the two-square first step."""
    return 7 - _rank(pawn) - (1 if _rank(pawn) == 1 else 0)


def outruns_king(pawn: int, own_king: int, enemy_king: int, pawn_side_to_move: bool) -> bool:
    """Rule of the square: the enemy king can't catch the pawn or take the
    new queen, even with no help from the pawn's own king (as long as that
    king isn't standing in the pawn's way)."""
    if _file(own_king) == _file(pawn) and _rank(own_king) > _rank(pawn):
        return False
    queening = chess.square(_file(pawn), 7)
    moves = moves_to_queen(pawn)
    # The defender needs one move per square to reach the queening square
    # (taking the queen there), and gets one extra move if it moves first.
    return chess.square_distance(enemy_king, queening) > moves + (0 if pawn_side_to_move else 1)


def kpk_verdict(white_king: int, black_king: int, pawn: int, white_to_move: bool) -> str:
    """WIN, DRAW or UNKNOWN for king and White pawn against king. Only
    certain results are claimed; anything else is left to the search."""
    pawn_hangs = (
        not white_to_move
        and chess.square_distance(black_king, pawn) == 1
        and chess.square_distance(white_king, pawn) > 1
    )
    if pawn_hangs:
        return UNKNOWN
    if not white_to_move and _stalemated(white_king, black_king, pawn):
        return DRAW
    if outruns_king(pawn, white_king, black_king, white_to_move):
        return WIN
    rook_pawn = _file(pawn) in (0, 7)
    if rook_pawn and _file(black_king) == _file(pawn) and _rank(black_king) > _rank(pawn):
        return DRAW  # The defending king in front of a rook pawn can't be driven out.
    if white_king in key_squares(pawn):
        if not rook_pawn:
            return WIN
        # A rook pawn's key squares are far from the pawn: it only counts
        # when Black's king can't get to the pawn before White's king does.
        black_reach = chess.square_distance(black_king, pawn) - (0 if white_to_move else 1)
        if black_reach > chess.square_distance(white_king, pawn):
            return WIN
    return UNKNOWN


def _stalemated(white_king: int, black_king: int, pawn: int) -> bool:
    """Black to move with no legal move and not in check."""
    pawn_attacks = chess.BB_PAWN_ATTACKS[chess.WHITE][pawn]
    if pawn_attacks & chess.BB_SQUARES[black_king]:
        return False
    for square in chess.scan_forward(chess.BB_KING_ATTACKS[black_king]):
        safe = chess.square_distance(square, white_king) > 1 and not pawn_attacks & chess.BB_SQUARES[square]
        if safe:
            return False  # Includes taking an undefended pawn.
    return True


def opposition_win(white_king: int, black_king: int, pawn: int, white_to_move: bool) -> bool:
    """White's king stands in front of its (non-rook) pawn, on its file or
    next to it, and has the opposition: the Black king faces it on the same
    file further up, an odd number of squares away, and must give way.
    Checked against the exact KPK table: always a win."""
    return (
        _file(pawn) not in (0, 7)
        and _rank(white_king) > _rank(pawn)
        and abs(_file(white_king) - _file(pawn)) <= 1
        and _file(black_king) == _file(white_king)
        and _rank(black_king) > _rank(white_king)
        and (_rank(black_king) - _rank(white_king)) % 2 == 0
        and not white_to_move
    )


def _white_view(board: chess.Board, attacker: chess.Color) -> tuple[int, int, int, bool]:
    """(attacking king, defending king, pawn, attacker to move), mirrored so the attacker is White."""
    pawn = chess.lsb(board.pawns)
    attacking_king, defending_king = board.king(attacker), board.king(not attacker)
    if attacker == chess.BLACK:
        pawn, attacking_king, defending_king = (
            chess.square_mirror(pawn), chess.square_mirror(attacking_king), chess.square_mirror(defending_king),
        )
    return attacking_king, defending_king, pawn, board.turn == attacker


def kpk(board: chess.Board, opposition: bool = False) -> tuple[chess.Color, str, int, int, int] | None:
    """For a bare king and one pawn against a king: (side with the pawn,
    verdict, attacking king, defending king, pawn), the squares mirrored so
    the pawn moves up the board. None for other positions. With
    ``opposition`` the opposition rule settles more positions as wins."""
    if board.occupied != board.kings | board.pawns or chess.popcount(board.pawns) != 1:
        return None
    attacker = chess.WHITE if board.pawns & board.occupied_co[chess.WHITE] else chess.BLACK
    attacking_king, defending_king, pawn, to_move = _white_view(board, attacker)
    verdict = kpk_verdict(attacking_king, defending_king, pawn, to_move)
    if opposition and verdict == UNKNOWN and opposition_win(attacking_king, defending_king, pawn, to_move):
        verdict = WIN
    return attacker, verdict, attacking_king, defending_king, pawn


def key_square_distance(king: int, pawn: int) -> int:
    """King moves to the pawn's nearest key square."""
    return min(chess.square_distance(king, square) for square in key_squares(pawn))


def _passed(board: chess.Board, pawn: int, color: chess.Color) -> bool:
    file, rank = _file(pawn), _rank(pawn)
    for enemy in chess.scan_forward(board.pawns & board.occupied_co[not color]):
        ahead = _rank(enemy) > rank if color == chess.WHITE else _rank(enemy) < rank
        if ahead and abs(_file(enemy) - file) <= 1:
            return False
    for own in chess.scan_forward(board.pawns & board.occupied_co[color]):
        if _file(own) == file and (_rank(own) > rank if color == chess.WHITE else _rank(own) < rank):
            return False  # The front pawn of a doubled pair is the one that runs.
    return True


def fastest_runner(board: chess.Board, color: chess.Color) -> int | None:
    """Moves the side's quickest unstoppable passed pawn needs to queen
    (rule of the square), or None. Meant for king and pawn endings only."""
    own_king, enemy_king = board.king(color), board.king(not color)
    if own_king is None or enemy_king is None:
        return None
    best = None
    for pawn in chess.scan_forward(board.pawns & board.occupied_co[color]):
        if not _passed(board, pawn, color):
            continue
        square, own, enemy = pawn, own_king, enemy_king
        if color == chess.BLACK:
            square, own, enemy = chess.square_mirror(pawn), chess.square_mirror(own_king), chess.square_mirror(enemy_king)
        if outruns_king(square, own, enemy, board.turn == color):
            moves = moves_to_queen(square)
            best = moves if best is None else min(best, moves)
    return best
