from __future__ import annotations

import math
import random

import chess

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}


def captured_piece(board: chess.Board, move: chess.Move) -> chess.Piece | None:
    if board.is_en_passant(move):
        return chess.Piece(chess.PAWN, not board.turn)
    return board.piece_at(move.to_square)


def capture_value(board: chess.Board, move: chess.Move) -> int:
    piece = captured_piece(board, move)
    return PIECE_VALUES.get(piece.piece_type, 0) if piece else 0


def order_moves(
    board: chess.Board, moves: list[chess.Move], *, checks_first: bool = False
) -> list[chess.Move]:
    """Prioritize likely cutoffs; maximizing nodes see high captures first."""
    def priority(move: chess.Move) -> tuple[int, int]:
        gives_check = board.gives_check(move)
        capture = capture_value(board, move)
        return (int(gives_check), capture) if checks_first else (capture, int(gives_check))

    return sorted(moves, key=priority, reverse=True)


def _search_material_loss(
    board: chess.Board,
    depth: int,
    bot_turn: bool,
    alpha: float,
    beta: float,
    transposition_table: dict[tuple[str, int, bool], float],
) -> tuple[float, bool]:
    if depth == 0:
        if board.is_check() and not any(board.legal_moves):
            return (math.inf if bot_turn else -math.inf), True
        return 0, True

    # The first four FEN fields describe all legal moves from this position.
    position_key = " ".join(board.fen().split()[:4])
    key = (position_key, depth, bot_turn)
    cached = transposition_table.get(key)
    if cached is not None:
        return cached, True

    moves = order_moves(board, list(board.legal_moves), checks_first=bot_turn)
    if not moves:
        if board.is_checkmate():
            score = math.inf if bot_turn else -math.inf
        else:
            score = 0
        transposition_table[key] = score
        return score, True

    exact = True
    if bot_turn:
        best_loss = math.inf
        for move in moves:
            board.push(move)
            loss, child_exact = _search_material_loss(
                board, depth, False, alpha, beta, transposition_table
            )
            board.pop()
            exact = exact and child_exact

            best_loss = min(best_loss, loss)
            beta = min(beta, best_loss)
            if beta < alpha:
                exact = False
                break
        if exact:
            transposition_table[key] = best_loss
        return best_loss, exact

    worst_loss = -math.inf
    for move in moves:
        immediate_loss = capture_value(board, move)
        board.push(move)
        loss, child_exact = _search_material_loss(
            board,
            depth - 1,
            True,
            alpha - immediate_loss,
            beta - immediate_loss,
            transposition_table,
        )
        board.pop()
        exact = exact and child_exact

        worst_loss = max(worst_loss, loss)
        alpha = max(alpha, worst_loss)
        if alpha > beta:
            exact = False
            break
    if exact:
        transposition_table[key] = worst_loss
    return worst_loss, exact


def choose_material_safety_move(board: chess.Board, depth: int) -> chess.Move:
    """Minimize cumulative material lost over ``depth`` opponent replies."""
    legal_moves = order_moves(board, list(board.legal_moves), checks_first=True)
    best_loss = math.inf
    safest_moves: list[chess.Move] = []
    transposition_table: dict[tuple[str, int, bool], float] = {}

    for move in legal_moves:
        board.push(move)
        loss, _ = _search_material_loss(
            board, depth, False, -math.inf, best_loss, transposition_table
        )
        board.pop()

        if loss < best_loss:
            best_loss = loss
            safest_moves = [move]
        elif loss == best_loss:
            safest_moves.append(move)

    tactical_moves: list[chess.Move] = []
    for move in safest_moves:
        if board.is_capture(move) or board.gives_check(move):
            tactical_moves.append(move)
    return random.choice(tactical_moves or safest_moves)
