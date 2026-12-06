from __future__ import annotations

import math
import random

import chess

from .evaluation import PIECE_VALUES, is_endgame, move_order_bonus

EXACT, LOWER, UPPER = 0, 1, 2

# key -> (bound type, score, best move)
TranspositionTable = dict[tuple, tuple[int, float, chess.Move | None]]


def captured_piece(board: chess.Board, move: chess.Move) -> chess.Piece | None:
    if board.is_en_passant(move):
        return chess.Piece(chess.PAWN, not board.turn)
    return board.piece_at(move.to_square)


def capture_value(board: chess.Board, move: chess.Move) -> int:
    piece = captured_piece(board, move)
    return PIECE_VALUES.get(piece.piece_type, 0) if piece else 0


def _discovered_check_blockers(board: chess.Board, king: int) -> int:
    """Mover's pieces that are the only thing between one of its sliders and ``king``."""
    mover = board.occupied_co[board.turn]
    rooks = (board.rooks | board.queens) & mover
    bishops = (board.bishops | board.queens) & mover
    snipers = (
        (chess.BB_RANK_ATTACKS[king][0] | chess.BB_FILE_ATTACKS[king][0]) & rooks
    ) | (chess.BB_DIAG_ATTACKS[king][0] & bishops)

    blockers = 0
    for sniper in chess.scan_reversed(snipers):
        between = chess.between(king, sniper) & board.occupied
        if between and between & mover and chess.popcount(between) == 1:
            blockers |= between
    return blockers


def _check_detector(board: chess.Board):
    """Build a bitboard ``gives_check`` for this position, avoiding push/pop."""
    king = board.king(not board.turn)
    if king is None:
        return lambda move: False

    king_mask = chess.BB_SQUARES[king]
    pawn_checks = chess.BB_PAWN_ATTACKS[not board.turn][king]
    blockers = _discovered_check_blockers(board, king)
    occupied = board.occupied

    def gives_check(move: chess.Move) -> bool:
        if move.promotion or board.is_castling(move) or board.is_en_passant(move):
            return board.gives_check(move)

        from_square, to_square = move.from_square, move.to_square
        from_mask = chess.BB_SQUARES[from_square]
        if blockers & from_mask and not chess.ray(king, from_square) & chess.BB_SQUARES[to_square]:
            return True

        piece = board.piece_type_at(from_square)
        if piece == chess.PAWN:
            return bool(pawn_checks & chess.BB_SQUARES[to_square])
        if piece == chess.KNIGHT:
            return bool(chess.BB_KNIGHT_ATTACKS[to_square] & king_mask)
        if piece == chess.KING:
            return False

        after = (occupied & ~from_mask) | chess.BB_SQUARES[to_square]
        attacks = 0
        if piece in (chess.BISHOP, chess.QUEEN):
            attacks |= chess.BB_DIAG_ATTACKS[to_square][chess.BB_DIAG_MASKS[to_square] & after]
        if piece in (chess.ROOK, chess.QUEEN):
            attacks |= (
                chess.BB_RANK_ATTACKS[to_square][chess.BB_RANK_MASKS[to_square] & after]
                | chess.BB_FILE_ATTACKS[to_square][chess.BB_FILE_MASKS[to_square] & after]
            )
        return bool(attacks & king_mask)

    return gives_check


def _scored_moves(
    board: chess.Board, *, checks_first: bool, first: chess.Move | None = None
) -> list[tuple[chess.Move, int, bool]]:
    """Return (move, capture value, gives check), ordered for likely cutoffs.

    Checks then captures for the bot, captures then checks for the opponent;
    the positional bonus breaks the remaining ties.
    """
    gives_check = _check_detector(board)
    endgame = is_endgame(board)
    ranked = [
        (move, capture_value(board, move), gives_check(move), move_order_bonus(board, move, endgame))
        for move in board.legal_moves
    ]
    if checks_first:
        ranked.sort(key=lambda item: (item[2], item[1], item[3]), reverse=True)
    else:
        ranked.sort(key=lambda item: (item[1], item[2], item[3]), reverse=True)
    scored = [(move, capture, check) for move, capture, check, _ in ranked]
    if first is not None:
        for index, item in enumerate(scored):
            if item[0] == first:
                scored.insert(0, scored.pop(index))
                break
    return scored


def order_moves(
    board: chess.Board, moves: list[chess.Move], *, checks_first: bool = False
) -> list[chess.Move]:
    """Prioritize likely cutoffs; maximizing nodes see high captures first."""
    gives_check = _check_detector(board)
    endgame = is_endgame(board)

    def priority(move: chess.Move) -> tuple[int, int, int]:
        check = int(gives_check(move))
        capture = capture_value(board, move)
        bonus = move_order_bonus(board, move, endgame)
        return (check, capture, bonus) if checks_first else (capture, check, bonus)

    return sorted(moves, key=priority, reverse=True)


def _search_material_loss(
    board: chess.Board,
    depth: int,
    bot_turn: bool,
    alpha: float,
    beta: float,
    table: TranspositionTable,
) -> float:
    """Net material the bot loses from here. Cutoffs are strict, so ties stay exact."""
    if depth == 0:
        if board.is_check() and not any(board.legal_moves):
            return math.inf if bot_turn else -math.inf
        return 0

    # Bitboards, side to move, castling rights and en passant square.
    key = (board._transposition_key(), depth, bot_turn)
    hash_move = None
    entry = table.get(key)
    if entry is not None:
        bound, score, hash_move = entry
        if (
            bound == EXACT
            or (bound == LOWER and score > beta)
            or (bound == UPPER and score < alpha)
        ):
            return score

    moves = _scored_moves(board, checks_first=bot_turn, first=hash_move)
    if not moves:
        score = (math.inf if bot_turn else -math.inf) if board.is_check() else 0
        table[key] = (EXACT, score, None)
        return score

    alpha_start, beta_start = alpha, beta
    best_move = None

    if bot_turn:
        best = math.inf
        for move, gain, _ in moves:
            board.push(move)
            loss = _search_material_loss(
                board, depth, False, alpha + gain, beta + gain, table
            ) - gain
            board.pop()
            if loss < best:
                best, best_move = loss, move
                beta = min(beta, best)
                if beta < alpha:
                    break
    else:
        best = -math.inf
        for move, immediate_loss, gives_check in moves:
            if depth == 1 and not gives_check:
                # The bot's depth-0 reply can only score a mate, which needs a check.
                loss = immediate_loss
            else:
                board.push(move)
                loss = immediate_loss + _search_material_loss(
                    board,
                    depth - 1,
                    True,
                    alpha - immediate_loss,
                    beta - immediate_loss,
                    table,
                )
                board.pop()
            if loss > best:
                best, best_move = loss, move
                alpha = max(alpha, best)
                if alpha > beta:
                    break

    if best < alpha_start:
        bound = UPPER
    elif best > beta_start:
        bound = LOWER
    else:
        bound = EXACT
    table[key] = (bound, best, best_move)
    return best


def choose_material_safety_move(board: chess.Board, depth: int) -> chess.Move:
    """Pick a safest move, preferring captures and checks."""
    safest = safest_moves(board, depth)
    tactical_moves = [
        move for move in safest
        if board.is_capture(move) or board.gives_check(move)
    ]
    return random.choice(tactical_moves or safest)


def safest_moves(board: chess.Board, depth: int) -> list[chess.Move]:
    """Moves minimizing net material lost (opponent captures minus ours) over ``depth`` replies."""
    best_loss = math.inf
    safest: list[chess.Move] = []
    table: TranspositionTable = {}

    for move, gain, _ in _scored_moves(board, checks_first=True):
        board.push(move)
        loss = _search_material_loss(
            board, depth, False, -math.inf, best_loss + gain, table
        ) - gain
        board.pop()

        if loss < best_loss:
            best_loss = loss
            safest = [move]
        elif loss == best_loss:
            safest.append(move)
    return safest
