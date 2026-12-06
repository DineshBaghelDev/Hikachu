"""Exact king and pawn against king knowledge.

Every KPK position (White has the pawn; Black's is mirrored) is solved once
by working backwards from promotions, mates and stalemates, and stored as
one bit per position in data/kpk.bin (64 KB). Building it takes about a
minute; afterwards it loads instantly.

    python -m bots.kpk_table   # from backend/, rebuilds the file
"""

from __future__ import annotations

from pathlib import Path

import chess

TABLE_PATH = Path(__file__).with_name("data") / "kpk.bin"
SIZE = 64 * 64 * 64 * 2

_table: bytes | None = None


def _index(white_king: int, black_king: int, pawn: int, white_to_move: bool) -> int:
    return ((white_king * 64 + black_king) * 64 + pawn) * 2 + (0 if white_to_move else 1)


def _adjacent(a: int, b: int) -> bool:
    return chess.square_distance(a, b) <= 1


def _promotion_wins(white_king: int, black_king: int, queening: int) -> bool:
    """After promoting (to a queen, or a rook if the queen stalemates):
    won unless Black takes the new piece or has no move and isn't in check."""
    if _adjacent(black_king, queening) and not _adjacent(white_king, queening):
        return False
    board = chess.Board(None)
    board.set_piece_at(white_king, chess.Piece(chess.KING, chess.WHITE))
    board.set_piece_at(black_king, chess.Piece(chess.KING, chess.BLACK))
    for piece_type in (chess.QUEEN, chess.ROOK):
        board.set_piece_at(queening, chess.Piece(piece_type, chess.WHITE))
        board.turn = chess.BLACK
        if not board.is_stalemate():
            return True
    return False


def build() -> bytearray:
    """Fixed-point iteration: a position is won when White has a move to a
    won position, or every Black move leads to one."""
    won = bytearray(SIZE)
    legal = []
    for white_king in chess.SQUARES:
        for black_king in chess.SQUARES:
            if _adjacent(white_king, black_king):
                continue
            for pawn in range(8, 56):
                if pawn in (white_king, black_king):
                    continue
                for white_to_move in (True, False):
                    if white_to_move and chess.BB_PAWN_ATTACKS[chess.WHITE][pawn] & chess.BB_SQUARES[black_king]:
                        continue  # Black would be in check with White to move.
                    legal.append((white_king, black_king, pawn, white_to_move))
    king_moves = [list(chess.scan_forward(chess.BB_KING_ATTACKS[square])) for square in chess.SQUARES]
    changed = True
    while changed:
        changed = False
        for white_king, black_king, pawn, white_to_move in legal:
            index = _index(white_king, black_king, pawn, white_to_move)
            if won[index]:
                continue
            if white_to_move:
                win = any(
                    target != pawn and not _adjacent(target, black_king) and won[_index(target, black_king, pawn, False)]
                    for target in king_moves[white_king]
                )
                ahead = pawn + 8
                if not win and ahead not in (white_king, black_king):
                    if ahead >= 56:
                        win = _promotion_wins(white_king, black_king, ahead)
                    else:
                        win = bool(won[_index(white_king, black_king, ahead, False)])
                        if not win and pawn < 16 and pawn + 16 not in (white_king, black_king):
                            win = bool(won[_index(white_king, black_king, pawn + 16, False)])
            else:
                attacks = chess.BB_PAWN_ATTACKS[chess.WHITE][pawn]
                moves = [
                    target for target in king_moves[black_king]
                    if not _adjacent(target, white_king) and not attacks & chess.BB_SQUARES[target]
                ]
                if not moves:
                    win = bool(attacks & chess.BB_SQUARES[black_king])  # Mate; otherwise stalemate.
                elif pawn in moves:
                    win = False  # Black takes the undefended pawn.
                else:
                    win = all(won[_index(white_king, target, pawn, True)] for target in moves)
            if win:
                won[index] = 1
                changed = True
    return won


def save(won: bytearray) -> None:
    packed = bytearray(SIZE // 8)
    for index, value in enumerate(won):
        if value:
            packed[index >> 3] |= 1 << (index & 7)
    TABLE_PATH.parent.mkdir(exist_ok=True)
    TABLE_PATH.write_bytes(bytes(packed))


def white_wins(white_king: int, black_king: int, pawn: int, white_to_move: bool) -> bool:
    """True if White (with the pawn) wins with best play."""
    global _table
    if _table is None:
        if not TABLE_PATH.exists():
            save(build())
        _table = TABLE_PATH.read_bytes()
    index = _index(white_king, black_king, pawn, white_to_move)
    return bool(_table[index >> 3] >> (index & 7) & 1)


if __name__ == "__main__":
    save(build())
    print("wrote", TABLE_PATH)
