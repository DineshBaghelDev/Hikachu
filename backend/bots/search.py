from __future__ import annotations

import math
import random
import time
from collections.abc import Callable

import chess

from .evaluation import MATERIAL_WEIGHT, PIECE_VALUES, is_endgame, move_order_bonus, static_score

EXACT, LOWER, UPPER = 0, 1, 2

# key -> (bound type, score, best move)
TranspositionTable = dict[tuple, tuple[int, float, chess.Move | None]]

# Evaluations are pure functions of the position, so their results are kept
# (per evaluation function) and reused across iterations and moves.
EVAL_CACHE_LIMIT = 200_000
_eval_caches: dict[Callable, dict] = {}


def cached(evaluate: Callable[[chess.Board, chess.Color], float]) -> Callable[[chess.Board, chess.Color], float]:
    cache = _eval_caches.setdefault(evaluate, {})

    def scored(board: chess.Board, color: chess.Color) -> float:
        key = (board._transposition_key(), color)
        value = cache.get(key)
        if value is None:
            if len(cache) >= EVAL_CACHE_LIMIT:
                cache.clear()
            value = cache[key] = evaluate(board, color)
        return value

    return scored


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


def _captures_first(
    board: chess.Board, first: chess.Move | None = None
) -> list[tuple[chess.Move, int, bool]]:
    """Cheap ordering by capture value only; the check flag is not computed."""
    scored = sorted(
        ((move, capture_value(board, move), False) for move in board.legal_moves),
        key=lambda item: item[1],
        reverse=True,
    )
    if first is not None:
        for index, item in enumerate(scored):
            if item[0] == first:
                scored.insert(0, scored.pop(index))
                break
    return scored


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


MATE_SCORE = 1_000_000


def _game_history(board: chess.Board) -> frozenset:
    """Positions since the last capture or pawn move, including this one.

    Earlier positions can never come back, so these are the only ones a
    search line can repeat.
    """
    past = board.copy()
    keys = {past._transposition_key()}
    for _ in range(min(board.halfmove_clock, len(past.move_stack))):
        past.pop()
        keys.add(past._transposition_key())
    return frozenset(keys)


def _search_position(
    board: chess.Board,
    depth: int,
    bot_turn: bool,
    alpha: float,
    beta: float,
    ply: int,
    color: chess.Color,
    history: frozenset,
    table: TranspositionTable,
    evaluate: Callable[[chess.Board, chess.Color], float] = static_score,
) -> float:
    """Full evaluation for ``color``: the bot maximizes, the opponent minimizes.

    Mates score MATE_SCORE minus the ply they happen at, so faster mates win.
    Repeating a game position, insufficient material and the fifty-move rule
    are draws. Cutoffs are strict, so ties stay exact.
    """
    position = board._transposition_key()
    if (
        position in history
        or board.is_insufficient_material()
        or board.halfmove_clock >= 100
    ):
        return 0

    # The fifty-move rule only matters near the limit; keep it in the key then.
    remaining_plies = 2 * depth + 1
    fifty = board.halfmove_clock if board.halfmove_clock + remaining_plies >= 100 else -1
    key = (position, depth, bot_turn, fifty)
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

    if bot_turn and depth == 0:
        if not any(board.legal_moves):
            score = -(MATE_SCORE - ply) if board.is_check() else 0
        else:
            score = evaluate(board, color)
        table[key] = (EXACT, score, None)
        return score

    if not bot_turn and depth == 1:
        # The opponent's last move before the leaves: ordering by captures is
        # nearly as good and much cheaper than checks plus positional bonus.
        moves = _captures_first(board, first=hash_move)
    else:
        moves = _scored_moves(board, checks_first=bot_turn, first=hash_move)
    if not moves:
        if board.is_check():
            score = -(MATE_SCORE - ply) if board.turn == color else MATE_SCORE - ply
        else:
            score = 0
        table[key] = (EXACT, score, None)
        return score

    alpha_start, beta_start = alpha, beta
    best_move = None
    if bot_turn:
        best = -math.inf
        for move, _, _ in moves:
            board.push(move)
            score = _search_position(
                board, depth, False, alpha, beta, ply + 1, color, history, table, evaluate
            )
            board.pop()
            if score > best:
                best, best_move = score, move
                alpha = max(alpha, best)
                if alpha > beta:
                    break
    else:
        best = math.inf
        for move, _, _ in moves:
            board.push(move)
            score = _search_position(
                board, depth - 1, True, alpha, beta, ply + 1, color, history, table, evaluate
            )
            board.pop()
            if score < best:
                best, best_move = score, move
                beta = min(beta, best)
                if beta < alpha:
                    break

    if best < alpha_start:
        bound = UPPER
    elif best > beta_start:
        bound = LOWER
    else:
        bound = EXACT
    table[key] = (bound, best, best_move)
    return best


def best_evaluated_moves(
    board: chess.Board,
    depth: int,
    evaluate: Callable[[chess.Board, chess.Color], float] = static_score,
    root_bonus: Callable[[chess.Board, chess.Move], float] | None = None,
) -> list[chess.Move]:
    """Moves with the best full evaluation after ``depth`` opponent replies.

    ``evaluate`` scores leaf positions for the side to move at the root;
    ``root_bonus`` adds a per-move adjustment that a position alone can't
    express, such as moving the same piece twice in the opening.
    """
    color = board.turn
    evaluate = cached(evaluate)
    history = _game_history(board)
    table: TranspositionTable = {}
    best_score = -math.inf
    best_moves: list[chess.Move] = []

    for move, _, _ in _scored_moves(board, checks_first=True):
        bonus = root_bonus(board, move) if root_bonus else 0
        board.push(move)
        # Shift the window by the bonus so ties against best_score stay exact.
        score = _search_position(
            board, depth, False, best_score - bonus, math.inf, 1, color, history, table, evaluate
        ) + bonus
        board.pop()

        if score > best_score:
            best_score = score
            best_moves = [move]
        elif score == best_score:
            best_moves.append(move)
    return best_moves


# --- Timed search: iterative deepening, quiescence, check extensions, LMR ---

MAX_CHECK_EXTENSIONS = 4  # Extra plies a line may gain from checks.
MAX_QUIESCENCE_PLIES = 8
LMR_FULL_MOVES = 3  # Moves searched at full depth before reductions start.
LMR_MIN_DEPTH = 3
MATE_THRESHOLD = MATE_SCORE - 1000
DELTA_MARGIN = 200  # Quiescence: skip captures that can't get within two pawns of alpha.
# Pawn pushes to these squares (6th and 7th rank for each side) may be extended.
LATE_PAWN_SQUARES = {chess.WHITE: chess.BB_RANK_6 | chess.BB_RANK_7, chess.BLACK: chess.BB_RANK_3 | chess.BB_RANK_2}


LAZY_MARGIN = 350  # The full score is within this of material in 99% of middlegames.
LAZY_PIECES = 2  # Only while both sides have this many pieces: endgame knowledge strays further.
FUTILITY_DEPTH = 2
FUTILITY_MARGIN = 150  # Per remaining ply.
MOVE_HINT_LIMIT = 500_000
NULL_MOVE_MIN_DEPTH = 3
NULL_MOVE_REDUCTION = 2
PROMOTING_RANK = {chess.WHITE: chess.BB_RANK_7, chess.BLACK: chess.BB_RANK_2}
SEE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
CONTEMPT_MARGIN = 100  # Root score (centipawns) that counts as ahead or behind.


def see(board: chess.Board, move: chess.Move) -> int:
    """Static exchange evaluation: pawns won by ``move`` if both sides keep
    recapturing on its square with their cheapest piece, each free to stop
    when going on would lose. Pieces behind the capturers (x-rays) join in;
    pins are ignored."""
    to_square = move.to_square
    occupied = board.occupied & ~chess.BB_SQUARES[move.from_square]
    if board.is_en_passant(move):
        captured = chess.PAWN
        occupied &= ~chess.BB_SQUARES[to_square + (-8 if board.turn == chess.WHITE else 8)]
    else:
        captured = board.piece_type_at(to_square)
    gains = [SEE_VALUES[captured] if captured else 0]
    on_square = board.piece_type_at(move.from_square)
    if move.promotion:
        gains[0] += SEE_VALUES[move.promotion] - SEE_VALUES[chess.PAWN]
        on_square = move.promotion
    color = not board.turn
    while True:
        attackers = board.attackers_mask(color, to_square, occupied) & occupied
        if not attackers:
            break
        for piece_type in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING):
            candidates = attackers & board.pieces_mask(piece_type, color)
            if candidates:
                break
        square = chess.lsb(candidates)
        remaining = occupied & ~chess.BB_SQUARES[square]
        if piece_type == chess.KING and board.attackers_mask(not color, to_square, remaining) & remaining:
            break  # The king can't take into a defended square.
        gains.append(SEE_VALUES[on_square] - gains[-1])
        occupied, on_square, color = remaining, piece_type, not color
    # Each side takes only when it pays: fold the sequence back to the start.
    for index in range(len(gains) - 1, 0, -1):
        gains[index - 1] = -max(-gains[index - 1], gains[index])
    return gains[0]


def late_pawn_push(board: chess.Board, move: chess.Move) -> bool:
    """A pawn stepping to its 6th or 7th rank, close enough to queen that
    the search should look one move further."""
    return bool(
        board.pawns & chess.BB_SQUARES[move.from_square]
        and LATE_PAWN_SQUARES[board.turn] & chess.BB_SQUARES[move.to_square]
    )


def _has_pieces(board: chess.Board, count: int) -> bool:
    pieces = board.occupied & ~board.pawns & ~board.kings
    return (
        chess.popcount(pieces & board.occupied_co[chess.WHITE]) >= count
        and chess.popcount(pieces & board.occupied_co[chess.BLACK]) >= count
    )


class _SearchTimeout(Exception):
    pass


# Depth reached and nodes searched by the last timed_search, for inspection.
last_search_info: dict[str, int] = {}


def _to_table(score: int, ply: int) -> int:
    """Store mate scores relative to the node so they stay valid at any ply."""
    if score > MATE_THRESHOLD:
        return score + ply
    if score < -MATE_THRESHOLD:
        return score - ply
    return score


def _from_table(score: int, ply: int) -> int:
    if score > MATE_THRESHOLD:
        return score - ply
    if score < -MATE_THRESHOLD:
        return score + ply
    return score


class _TimedSearch:
    """Negamax alpha-beta; ``evaluate(board, color)`` must return integers
    that mirror exactly between the two colours."""

    def __init__(
        self,
        board: chess.Board,
        evaluate: Callable[[chess.Board, chess.Color], int],
        deadline: float,
        extend_pawn_pushes: bool = False,
        see_pruning: bool = False,
        draw_score: int = 0,
        killers: bool = False,
        null_move: bool = False,
        move_hints: dict | None = None,
        futility: bool = False,
        lazy_eval: Callable[[chess.Board, chess.Color], int] | None = None,
    ) -> None:
        self.board = board
        self.lazy_eval = lazy_eval
        self.move_hints = move_hints  # Best move per position, whatever the depth.
        self.futility = futility
        self.use_killers = killers
        self.null_move = null_move
        self.killers: dict[int, list[chess.Move]] = {}
        self.move_history: dict[tuple[bool, int, int], int] = {}
        self.extend_pawn_pushes = extend_pawn_pushes
        self.see_pruning = see_pruning
        self.draw_score = draw_score  # A draw's value for the side moving at the root.
        self.evaluate = cached(evaluate)
        self.deadline = deadline
        self.root_color = board.turn
        self.history = _game_history(board)
        self.table: TranspositionTable = {}
        self.nodes = 0
        self.enforce_deadline = False

    def _tick(self) -> None:
        self.nodes += 1
        if self.enforce_deadline and self.nodes & 63 == 0 and time.perf_counter() > self.deadline:
            raise _SearchTimeout

    def _order_quiet(self, moves: list, ply: int, hash_move: chess.Move | None) -> list:
        """Keep the hash move, checks and captures where they are; among the
        remaining quiet moves try this ply's killers first, then the moves
        that caused cutoffs most often elsewhere (history)."""
        forcing = [item for item in moves if item[1] or item[2] or item[0].promotion or item[0] == hash_move]
        quiet = [item for item in moves if not (item[1] or item[2] or item[0].promotion or item[0] == hash_move)]
        killers = self.killers.get(ply, ())
        turn = self.board.turn
        quiet.sort(key=lambda item: (
            item[0] not in killers,
            -self.move_history.get((turn, item[0].from_square, item[0].to_square), 0),
        ))
        return forcing + quiet

    def _remember_cutoff(self, move: chess.Move, ply: int, depth: int) -> None:
        killers = self.killers.setdefault(ply, [])
        if move not in killers:
            killers.insert(0, move)
            del killers[2:]
        key = (self.board.turn, move.from_square, move.to_square)
        self.move_history[key] = self.move_history.get(key, 0) + depth * depth

    def _draw(self) -> int:
        return self.draw_score if self.board.turn == self.root_color else -self.draw_score

    def negamax(self, depth: int, alpha: int, beta: int, ply: int, extensions: int) -> int:
        board = self.board
        self._tick()
        position = board._transposition_key()
        if position in self.history or board.is_insufficient_material() or board.halfmove_clock >= 100:
            return self._draw()
        if depth <= 0:
            return self.quiesce(alpha, beta, ply, 0)

        fifty = board.halfmove_clock if board.halfmove_clock + depth + MAX_QUIESCENCE_PLIES >= 100 else -1
        key = (position, depth, fifty)
        hash_move = None
        entry = self.table.get(key)
        if entry is not None:
            bound, stored, hash_move = entry
            score = _from_table(stored, ply)
            if (
                bound == EXACT
                or (bound == LOWER and score >= beta)
                or (bound == UPPER and score <= alpha)
            ):
                return score
        if hash_move is None and self.move_hints is not None:
            hash_move = self.move_hints.get(position)

        in_check = board.is_check()
        static = None
        if self.futility and not in_check and depth <= FUTILITY_DEPTH and abs(beta) < MATE_THRESHOLD:
            static = self.evaluate(board, board.turn)
            if static - FUTILITY_MARGIN * depth >= beta:
                return static  # Far above beta: a quiet move won't drop that much.
        if (
            self.null_move and depth >= NULL_MOVE_MIN_DEPTH and not in_check
            and abs(beta) < MATE_THRESHOLD
            and board.occupied_co[board.turn] & ~(board.pawns | board.kings)  # Zugzwang is rare with pieces.
            and self.evaluate(board, board.turn) >= beta
        ):
            # Pass: if a shallower search still beats beta, a real move will too.
            reduction = NULL_MOVE_REDUCTION + (1 if depth > 6 else 0)
            board.push(chess.Move.null())
            try:
                score = -self.negamax(depth - 1 - reduction, -beta, -beta + 1, ply + 1, extensions)
            finally:
                board.pop()
            if score >= beta:
                return beta
        moves = _scored_moves(board, checks_first=board.turn == self.root_color, first=hash_move)
        if not moves:
            return -(MATE_SCORE - ply) if in_check else self._draw()
        if self.use_killers:
            moves = self._order_quiet(moves, ply, hash_move)

        alpha_start = alpha
        best, best_move = -MATE_SCORE - 1, None
        # Far below alpha near the leaves: quiet moves can't catch up.
        hopeless = static is not None and static + FUTILITY_MARGIN * depth <= alpha
        for index, (move, capture, gives_check) in enumerate(moves):
            forcing = gives_check or (self.extend_pawn_pushes and late_pawn_push(board, move))
            if hopeless and index and not (capture or forcing or move.promotion):
                best = max(best, static + FUTILITY_MARGIN * depth)  # Still at most alpha: an upper bound.
                continue
            extend = 1 if forcing and extensions < MAX_CHECK_EXTENSIONS else 0
            child_depth = depth - 1 + extend
            reduce = int(
                depth >= LMR_MIN_DEPTH
                and index >= LMR_FULL_MOVES
                and not (capture or forcing or move.promotion or in_check)
            )
            board.push(move)
            try:
                if index == 0:
                    score = -self.negamax(child_depth, -beta, -alpha, ply + 1, extensions + extend)
                else:
                    # Null window first; search again fully only if it might be better.
                    score = -self.negamax(child_depth - reduce, -alpha - 1, -alpha, ply + 1, extensions + extend)
                    if score > alpha and (reduce or score < beta):
                        score = -self.negamax(child_depth, -beta, -alpha, ply + 1, extensions + extend)
            finally:
                board.pop()
            if score > best:
                best, best_move = score, move
            if score > alpha:
                alpha = score
            if alpha >= beta:
                if self.use_killers and not capture and not move.promotion:
                    self._remember_cutoff(move, ply, depth)
                break

        bound = UPPER if best <= alpha_start else LOWER if best >= beta else EXACT
        self.table[key] = (bound, _to_table(best, ply), best_move)
        if self.move_hints is not None and best_move is not None and bound != UPPER:
            if len(self.move_hints) > MOVE_HINT_LIMIT:
                self.move_hints.clear()
            self.move_hints[position] = best_move
        return best

    def quiesce(self, alpha: int, beta: int, ply: int, qply: int) -> int:
        """Keep searching captures and promotions (and checks on the first
        ply) until the position is quiet, so a leaf is never scored halfway
        through an exchange."""
        board = self.board
        self._tick()
        in_check = board.is_check()
        if in_check:
            moves = list(board.legal_moves)
            if not moves:
                return -(MATE_SCORE - ply)
            best = -MATE_SCORE - 1
            if qply >= MAX_QUIESCENCE_PLIES:
                return self.evaluate(board, board.turn)
        else:
            if not board.legal_moves:
                return self._draw()  # Stalemate: no static score can see this.
            stand_pat = None
            if self.lazy_eval is not None and _has_pieces(board, LAZY_PIECES):
                # A cheap score first: if it's far outside the window, the full
                # judgement can't bring it back.
                rough = self.lazy_eval(board, board.turn)
                if rough - LAZY_MARGIN >= beta:
                    return rough - LAZY_MARGIN
                if rough + LAZY_MARGIN <= alpha:
                    stand_pat = rough + LAZY_MARGIN  # At most alpha: an upper bound.
            if stand_pat is None:
                stand_pat = self.evaluate(board, board.turn)
            if stand_pat >= beta or qply >= MAX_QUIESCENCE_PLIES:
                return stand_pat
            best = stand_pat
            alpha = max(alpha, stand_pat)
            moves = [
                move for move in board.generate_legal_captures()
                # Delta pruning: even winning this piece can't catch up with alpha.
                if move.promotion
                or (
                    stand_pat + MATERIAL_WEIGHT * capture_value(board, move) + DELTA_MARGIN > alpha
                    # Captures that lose material in the exchange aren't worth a look.
                    and not (self.see_pruning and see(board, move) < 0)
                )
            ]
            # Promotions need a pawn on the 7th: only those pawns are generated.
            moves += list(board.generate_legal_moves(
                from_mask=board.pawns & board.occupied_co[board.turn] & PROMOTING_RANK[board.turn],
                to_mask=~board.occupied,
            ))
            if qply == 0:
                gives_check = _check_detector(board)
                moves += [
                    move for move in board.generate_legal_moves(to_mask=~board.occupied)
                    if not move.promotion and not board.is_en_passant(move) and gives_check(move)
                ]

        # Most valuable victim first, then least valuable attacker.
        moves.sort(
            key=lambda move: (capture_value(board, move), -PIECE_VALUES.get(board.piece_type_at(move.from_square), 0)),
            reverse=True,
        )
        for move in moves:
            board.push(move)
            try:
                score = -self.quiesce(-beta, -alpha, ply + 1, qply + 1)
            finally:
                board.pop()
            if score > best:
                best = score
            if score > alpha:
                alpha = score
            if alpha >= beta:
                break
        return best


def timed_search(
    board: chess.Board,
    evaluate: Callable[[chess.Board, chess.Color], int],
    time_limit: float,
    root_bonus: Callable[[chess.Board, chess.Move], int] | None = None,
    max_depth: int = 30,
    extend_pawn_pushes: bool = False,
    see_pruning: bool = False,
    contempt: int = 0,
    killers: bool = False,
    null_move: bool = False,
    move_hints: dict | None = None,
    futility: bool = False,
    lazy_eval: Callable[[chess.Board, chess.Color], int] | None = None,
) -> list[chess.Move]:
    """Best moves from the deepest iteration finished within ``time_limit``.

    Checks extend the search by a ply (up to MAX_CHECK_EXTENSIONS per line);
    with ``extend_pawn_pushes`` so do pawn pushes to the 6th and 7th rank.
    ``see_pruning`` skips captures that lose material in quiescence.
    ``killers`` orders quiet moves by killer and history heuristics;
    ``null_move`` prunes lines where passing still beats beta.
    ``move_hints``: a dict the caller keeps (across moves, if it likes) of
    the best move found in each position, tried first at any depth.
    ``futility`` cuts nodes near the leaves that are far above beta, and
    skips quiet moves where the position is far below alpha.
    ``lazy_eval``: a cheap score tried first in quiescence while pieces
    remain; the full evaluation runs only when it lands near the window.
    ``contempt``: when the root side is ahead by CONTEMPT_MARGIN, a draw
    counts as that much below zero for it (it avoids repetitions); when
    behind, that much above (it welcomes them).
    Depth 1 always completes. Ties at the root are kept: each root move is
    searched with a window just below the best score, so equal scores are exact.
    """
    legal = list(board.legal_moves)
    if len(legal) <= 1:
        return legal

    draw_score = 0
    if contempt:
        standing = evaluate(board, board.turn)
        draw_score = -contempt if standing > CONTEMPT_MARGIN else contempt if standing < -CONTEMPT_MARGIN else 0
    search = _TimedSearch(
        board, evaluate, time.perf_counter() + time_limit, extend_pawn_pushes, see_pruning, draw_score,
        killers, null_move, move_hints, futility, lazy_eval,
    )
    last_search_info.clear()
    gives_check = _check_detector(board)
    order = [move for move, _, _ in _scored_moves(board, checks_first=True)]
    bonuses = {move: root_bonus(board, move) if root_bonus else 0 for move in order}
    best_moves = order[:1]

    for depth in range(1, max_depth + 1):
        search.enforce_deadline = depth > 1
        scores: dict[chess.Move, int] = {}
        best = -MATE_SCORE - 1
        try:
            for move in order:
                bonus = bonuses[move]
                forcing = gives_check(move) or (extend_pawn_pushes and late_pawn_push(board, move))
                extend = 1 if MAX_CHECK_EXTENSIONS and forcing else 0
                board.push(move)
                try:
                    score = -search.negamax(depth - 1 + extend, -MATE_SCORE - 1, -(best - bonus - 1), 1, extend) + bonus
                finally:
                    board.pop()
                scores[move] = score
                best = max(best, score)
        except _SearchTimeout:
            break

        best_moves = [move for move in order if scores[move] == best]
        last_search_info.update(depth=depth, nodes=search.nodes, score=best)
        # Next iteration: try the best moves first.
        order.sort(key=lambda move: scores[move], reverse=True)
        if abs(best) > MATE_THRESHOLD:
            break  # A forced mate either way; deeper search won't change it.
    return best_moves


def score_after(
    board: chess.Board,
    move: chess.Move,
    evaluate: Callable[[chess.Board, chess.Color], int],
    depth: int,
    see_pruning: bool = True,
) -> int:
    """The mover's score for ``move``, looking ``depth`` replies ahead
    (plus quiescence). For checking one candidate move cheaply."""
    search = _TimedSearch(board, evaluate, math.inf, see_pruning=see_pruning)
    board.push(move)
    try:
        return -search.negamax(depth, -MATE_SCORE - 1, MATE_SCORE + 1, 1, 0)
    finally:
        board.pop()
