"""Sister Sixth-Sense: Cousin Hunch's instinct, with a second look and tuned judgement.

She knows everything Hunch knows, but how much each idea is worth was
fitted to the results of the games our bots have played (a Texel-style
fit: the weights that best predict who went on to win), instead of being
guessed by hand. See WEIGHTS.

Like Hunch she plays quiet positions on instinct: one move ahead, letting
captures and checks settle. Unlike Hunch she then takes a second look at
the move she likes: she checks the opponent's best reply too. If the move
turns out much worse than it first seemed, something is going on, and she
calculates properly. So she no longer needs rules for "a piece is
attacked" or "material to win": her sixth sense notices.

She always calculates when:

- she is in check,
- it's a pawn ending with more than one pawn (KPK she knows exactly),
- the other side has only its king left,
- a passed pawn has reached its 5th rank or beyond past the opening,
- a pawn can promote,
- her king is under heavy fire.

When she calculates, she searches like Uncle, plus two speed-ups: quiet
moves that refuted other lines are tried first (killer and history
moves), and lines where even passing a move would be good enough are cut
short (null-move pruning).
"""

from __future__ import annotations

import random

import chess

from . import auntie_horizon as auntie
from . import cousin_hunch as hunch
from . import instinct, knowledge
from . import sir_castlot as castlot
from . import uncle_opposition as uncle
from .evaluation import MATERIAL_WEIGHT, _endgame_kings, manhattan_center_distance, material_balance
from .search import last_search_info, score_after, timed_search

# What each group of ideas is worth, relative to Hunch's hand-set values (1.0).
# Fitted by logistic regression on 22,154 quiet positions from 466 stored
# games (Random and human games left out), predicting each game's result;
# on held-out games the error fell from 0.0898 to 0.0875. Material is held
# at 1.0 to fix the scale. Technique terms that say how to make progress
# rather than who is winning (king activity in the endgame, the mating box,
# bishop-and-knight mate, pawn races) are held at 1.0 too: results can't
# measure them, and the fit would happily switch them off.
TERMS = (
    "material", "placement", "development", "king_safety", "endgame_kings",
    "pawns", "pieces", "threats", "trades", "rook_endings", "bishop_knight_mate",
    "pawn_race", "imbalance", "pawn_shape", "piece_quality", "king_danger", "mating_box",
)
WEIGHTS = {
    "material": 1.0, "placement": 0.76, "development": 1.71, "king_safety": 1.61,
    "endgame_kings": 1.0, "pawns": 2.64, "pieces": 1.55, "threats": 1.16, "trades": 1.18,
    "rook_endings": 1.21, "bishop_knight_mate": 1.0, "pawn_race": 1.0, "imbalance": 0.0,
    "pawn_shape": 1.06, "piece_quality": 1.7, "king_danger": 1.14, "mating_box": 1.0,
}

INSTINCT_TIME = 1.0  # A safety cap; one move ahead normally takes a fraction of this.
SECOND_LOOK_DEPTH = 1  # The opponent's best reply to her instinctive move.
SECOND_LOOK_MARGIN = 50  # Worse than her first impression by more than this: calculate.
KING_DANGER = 4  # Attacked squares around her king that make her sit up.

# Why the last move was played on instinct or after thinking, for inspection.
last_decision: dict[str, str] = {}


def terms(board: chess.Board, color: chess.Color) -> tuple[list[float], dict]:
    """Hunch's judgement split into named groups (see TERMS), before scaling."""
    phase = castlot.game_phase(board)
    advantage = material_balance(board, color)
    own_placement, own_attacks, own_by_type = uncle._placement(board, color)
    their_placement, their_attacks, their_by_type = uncle._placement(board, not color)

    development = king_safety = endgame_kings = 0.0
    if phase > 0:
        development = phase * (castlot._development(board, color) - castlot._development(board, not color))
        king_safety = phase * phase * (
            castlot._king_safety(board, color, their_attacks, auntie.KING_SAFETY)
            - castlot._king_safety(board, not color, own_attacks, auntie.KING_SAFETY)
        )
    if phase < 1:
        endgame = _endgame_kings(board, color)
        own_king, their_king = board.king(color), board.king(not color)
        if own_king is not None and their_king is not None:
            endgame += auntie.KING_CENTRALIZATION * (
                manhattan_center_distance(their_king) - manhattan_center_distance(own_king)
            )
        endgame_kings = (1 - phase) * endgame

    pawn_table = knowledge.pawn_terms(board)
    own_mg, own_eg, own_passed = pawn_table[color]
    their_mg, their_eg, their_passed = pawn_table[not color]
    own_support = knowledge.passer_support(board, color, own_passed)
    their_support = knowledge.passer_support(board, not color, their_passed)
    pawns = phase * (own_mg - their_mg + own_support[0] - their_support[0]) + (1 - phase) * (
        own_eg - their_eg + own_support[1] - their_support[1]
    )

    pawn_race = 0
    if board.occupied == board.kings | board.pawns:
        pawn_race = uncle._pawn_ending_runners(board, color)

    own, theirs = instinct.imbalance(board, color), instinct.imbalance(board, not color)
    imbalance = phase * (own[0] - theirs[0]) + (1 - phase) * (own[1] - theirs[1])
    own = instinct.pawn_structure(board, color, own_passed)
    theirs = instinct.pawn_structure(board, not color, their_passed)
    pawn_shape = phase * (own[0] - theirs[0]) + (1 - phase) * (own[1] - theirs[1])

    values = [
        MATERIAL_WEIGHT * advantage,
        own_placement - their_placement,
        development,
        king_safety,
        endgame_kings,
        pawns,
        knowledge.piece_terms(board, color) - knowledge.piece_terms(board, not color),
        knowledge.threats(board, color, their_by_type, own_attacks)
        - knowledge.threats(board, not color, own_by_type, their_attacks),
        knowledge.trade_terms(board, color, advantage),
        knowledge.rook_ending_terms(board, color, own_passed)
        - knowledge.rook_ending_terms(board, not color, their_passed),
        knowledge.bishop_knight_mate(board, color),
        pawn_race,
        imbalance,
        pawn_shape,
        instinct.piece_quality(board, color) - instinct.piece_quality(board, not color),
        phase * (instinct.king_danger(board, color) - instinct.king_danger(board, not color)),
        instinct.mating_box(board, color),
    ]
    return values, {"phase": phase, "own_passed": own_passed, "their_passed": their_passed}


_WEIGHT_LIST: list[float] = []


def _judgement(board: chess.Board, color: chess.Color) -> int:
    if len(_WEIGHT_LIST) != len(TERMS):
        _WEIGHT_LIST[:] = [WEIGHTS[name] for name in TERMS]
    values, _ = terms(board, color)
    return uncle.scaled(board, color, sum(w * v for w, v in zip(_WEIGHT_LIST, values)))


def evaluate(board: chess.Board, color: chess.Color) -> int:
    known = hunch.kpk(board)
    if known is None:
        return _judgement(board, color)
    return hunch.evaluate(board, color)  # King and pawn against king: the exact table.


def must_calculate(board: chess.Board) -> str | None:
    """Positions she never trusts to instinct."""
    us, them = board.turn, not board.turn
    if board.is_check():
        return "in check"
    if board.occupied == board.kings | board.pawns and chess.popcount(board.pawns) == 1:
        return None  # KPK: she knows the answer.
    if board.occupied_co[them] == board.kings & board.occupied_co[them]:
        return "mating a lone king"
    if board.occupied == board.kings | board.pawns:
        return "pawn ending to count out"
    if castlot.game_phase(board) < hunch.PASSER_RACE_PHASE:
        pawns = knowledge.pawn_terms(board)
        for color in chess.COLORS:
            if any(knowledge.relative_rank(square, color) >= 4 for square in pawns[color][2]):
                return "passed pawn running"
    if board.pawns & (chess.BB_RANK_7 if us == chess.WHITE else chess.BB_RANK_2) & board.occupied_co[us]:
        for move in board.generate_legal_moves(to_mask=chess.BB_RANK_8 | chess.BB_RANK_1):
            if move.promotion:
                return "a pawn can promote"
    king = board.king(us)
    if king is not None:
        danger = sum(1 for square in chess.scan_forward(chess.BB_KING_ATTACKS[king]) if board.is_attacked_by(them, square))
        if danger >= KING_DANGER:
            return "king under fire"
    return None


def _think(board: chess.Board) -> list[chess.Move]:
    return timed_search(
        board, evaluate, uncle.time_for(board), auntie.tempo_penalty,
        extend_pawn_pushes=True, see_pruning=True, contempt=uncle.CONTEMPT,
        killers=True, null_move=True,
    )


def choose_move(board: chess.Board) -> chess.Move:
    reason = must_calculate(board)
    if reason is None:
        moves = timed_search(
            board, evaluate, INSTINCT_TIME, auntie.tempo_penalty,
            max_depth=1, see_pruning=True, contempt=uncle.CONTEMPT,
        )
        first = last_search_info.get("score", 0)
        move = random.choice(moves)
        second = score_after(board, move, evaluate, SECOND_LOOK_DEPTH) + auntie.tempo_penalty(board, move)
        if second >= first - SECOND_LOOK_MARGIN:
            last_decision.update(mode="instinct", reason="quiet", depth="1")
            return move
        reason = f"second look: {first} became {second}"
    moves = _think(board)
    last_decision.update(mode="think", reason=reason, depth=str(last_search_info.get("depth", 0)))
    return random.choice(moves)
