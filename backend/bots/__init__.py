"""Chess bot move selection."""

import chess

from .gotham import choose_grandpa_move as choose_grandpa_gotham_move
from .gotham import choose_move as choose_gotham_move
from .auntie_horizon import choose_move as choose_auntie_horizon_move
from .cousin_hunch import choose_move as choose_cousin_hunch_move
from .granny_know_it_all import choose_move as choose_granny_know_it_all_move
from .sister_sixth_sense import choose_move as choose_sister_sixth_sense_move
from .great_granny_grindstone import choose_move as choose_great_granny_grindstone_move
from .nephew_nitro import choose_move as choose_nephew_nitro_move
from .brother_switcheroo import choose_move as choose_brother_switcheroo_move
from .baby_brainwave import choose_move as choose_baby_brainwave_move
from .greedy_dumbo import choose_move as choose_greedy_dumbo_move
from .jumbo import choose_move as choose_jumbo_move
from .random import choose_move as choose_random_move
from .sir_castlot import choose_move as choose_sir_castlot_move
from .smart_greedy_dumbo import choose_move as choose_smart_greedy_dumbo_move
from .uncle_opposition import choose_move as choose_uncle_opposition_move

BOT_CHOOSERS = {
    "random": choose_random_move,
    "greedy_dumbo": choose_greedy_dumbo_move,
    "smart_greedy_dumbo": choose_smart_greedy_dumbo_move,
    "jumbo": choose_jumbo_move,
    "gotham": choose_gotham_move,
    "grandpa_gotham": choose_grandpa_gotham_move,
    "sir_castlot": choose_sir_castlot_move,
    "auntie_horizon": choose_auntie_horizon_move,
    "uncle_opposition": choose_uncle_opposition_move,
    "cousin_hunch": choose_cousin_hunch_move,
    "granny_know_it_all": choose_granny_know_it_all_move,
    "sister_sixth_sense": choose_sister_sixth_sense_move,
    "great_granny_grindstone": choose_great_granny_grindstone_move,
    "nephew_nitro": choose_nephew_nitro_move,
    "brother_switcheroo": choose_brother_switcheroo_move,
    "baby_brainwave": choose_baby_brainwave_move,
}


def choose_move(bot_name: str, board: chess.Board) -> chess.Move:
    chooser = BOT_CHOOSERS.get(bot_name)
    if chooser is None:
        raise ValueError(f"Unknown bot: {bot_name}")
    return chooser(board)
