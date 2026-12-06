"""Brother Switcheroo: Cousin Hunch in the opening, Nephew Nitro after it.

With most pieces on the board he plays like Hunch: quick, on instinct and
judgement, calculating only when the position is messy. Once the trades
start (game phase below SWITCH_PHASE: about a queen trade, or three minor
pieces), Hunch tends to drift, so he switches to Nitro: Uncle's judgement
and endgame knowledge with the fast search, calculating every move.
"""

from __future__ import annotations

import chess

from . import cousin_hunch as hunch
from . import nephew_nitro as nitro
from . import sir_castlot as castlot

SWITCH_PHASE = 0.75  # 1.0 with every piece on the board, 0.0 with only kings and pawns.

# Who played the last move, for inspection.
last_decision: dict[str, str] = {}


def choose_move(board: chess.Board) -> chess.Move:
    if castlot.game_phase(board) >= SWITCH_PHASE:
        last_decision["mode"] = "hunch"
        return hunch.choose_move(board)
    last_decision["mode"] = "nitro"
    return nitro.choose_move(board)
