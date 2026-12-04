from __future__ import annotations

import chess
import random

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}
INFINITE_LOSS = float("inf")


def _captured_piece(board: chess.Board, move: chess.Move) -> chess.Piece | None:
    if board.is_en_passant(move):
        return chess.Piece(chess.PAWN, not board.turn)
    return board.piece_at(move.to_square)


def opponent_reply_losses(board: chess.Board) -> dict[str, float]:
    """Map each legal move to the opponent's worst one-move material gain.

    Negative infinity means the move checkmates immediately. Positive infinity
    means the opponent can checkmate on the reply, representing king loss.
    """
    losses: dict[str, float] = {}
    for candidate in list(board.legal_moves):
        board.push(candidate)
        if board.is_checkmate():
            losses[candidate.uci()] = float("-inf")
            board.pop()
            continue

        worst_loss = 0
        for reply in list(board.legal_moves):
            captured = _captured_piece(board, reply) if board.is_capture(reply) else None
            reply_loss = (
                INFINITE_LOSS
                if captured is not None and captured.piece_type == chess.KING
                else PIECE_VALUES.get(captured.piece_type, 0) if captured else 0
            )
            board.push(reply)
            if board.is_checkmate():
                reply_loss = INFINITE_LOSS
            board.pop()

            if reply_loss == INFINITE_LOSS:
                worst_loss = INFINITE_LOSS
                break
            worst_loss = max(worst_loss, reply_loss)

        losses[candidate.uci()] = worst_loss
        board.pop()
    return losses


def choose_move(board: chess.Board) -> chess.Move:
    legal_moves = list(board.legal_moves)
    losses = opponent_reply_losses(board)
    minimum_loss = min(losses[move.uci()] for move in legal_moves)
    safest_moves = [move for move in legal_moves if losses[move.uci()] == minimum_loss]

    tactical_moves: list[chess.Move] = []
    for move in safest_moves:
        if board.is_capture(move):
            tactical_moves.append(move)
            continue
        board.push(move)
        gives_check = board.is_check()
        board.pop()
        if gives_check:
            tactical_moves.append(move)
    return random.choice(tactical_moves or safest_moves)
