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


def order_moves(board: chess.Board, moves: list[chess.Move]) -> list[chess.Move]:
    """Prioritize mates, valuable captures, then checks for alpha-beta search."""
    def priority(move: chess.Move) -> tuple[int, int, int]:
        gives_check = board.gives_check(move)
        is_mate = False
        if gives_check:
            board.push(move)
            is_mate = board.is_checkmate()
            board.pop()
        return (int(is_mate), capture_value(board, move), int(gives_check))

    return sorted(moves, key=priority, reverse=True)


def _search_material_loss(
    board: chess.Board,
    depth: int,
    bot_turn: bool,
    alpha: float,
    beta: float,
) -> float:
    if depth == 0:
        return 0

    moves = order_moves(board, list(board.legal_moves))
    if not moves:
        if board.is_checkmate():
            return math.inf if bot_turn else -math.inf
        return 0

    if bot_turn:
        best_loss = math.inf
        for move in moves:
            board.push(move)
            loss = (
                -math.inf
                if board.is_checkmate()
                else _search_material_loss(board, depth, False, alpha, beta)
            )
            board.pop()

            best_loss = min(best_loss, loss)
            beta = min(beta, best_loss)
            if beta < alpha:
                break
        return best_loss

    worst_loss = -math.inf
    for move in moves:
        immediate_loss = capture_value(board, move)
        board.push(move)
        if board.is_checkmate():
            loss = math.inf
        else:
            loss = immediate_loss + _search_material_loss(
                board,
                depth - 1,
                True,
                alpha - immediate_loss,
                beta - immediate_loss,
            )
        board.pop()

        worst_loss = max(worst_loss, loss)
        alpha = max(alpha, worst_loss)
        if alpha > beta:
            break
    return worst_loss


def choose_material_safety_move(board: chess.Board, depth: int) -> chess.Move:
    """Minimize cumulative material lost over ``depth`` opponent replies."""
    legal_moves = order_moves(board, list(board.legal_moves))
    best_loss = math.inf
    safest_moves: list[chess.Move] = []

    for move in legal_moves:
        board.push(move)
        loss = (
            -math.inf
            if board.is_checkmate()
            else _search_material_loss(board, depth, False, -math.inf, best_loss)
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
