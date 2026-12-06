"""Double round-robin bot tournaments, played in parallel on CPU cores."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from concurrent.futures import Future, ProcessPoolExecutor

import chess

from bots import choose_move

MAX_PLIES = 512  # Adjudicated as a draw if reached.
WORKERS = max(1, (os.cpu_count() or 2) - 1)

_executor: ProcessPoolExecutor | None = None
_executor_lock = threading.Lock()
_running: set[str] = set()


def pairings(participants: list[str]) -> list[tuple[str, str]]:
    """Every pair plays twice, once with each colour."""
    games = []
    for index, first in enumerate(participants):
        for second in participants[index + 1:]:
            games += [(first, second), (second, first)]
    return games


def play_game(white: str, black: str, starting_fen: str) -> tuple[list[str], str, str]:
    """Play one bot game. Returns (UCI moves, result, termination)."""
    board = chess.Board(starting_fen)
    try:
        while len(board.move_stack) < MAX_PLIES and board.outcome(claim_draw=True) is None:
            bot = white if board.turn == chess.WHITE else black
            board.push(choose_move(bot, board))
    except Exception as error:  # A crashing bot shouldn't stop the tournament.
        return [move.uci() for move in board.move_stack], "*", f"error: {error}"

    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        return [move.uci() for move in board.move_stack], "1/2-1/2", "move_limit"
    return [move.uci() for move in board.move_stack], outcome.result(), outcome.termination.name.lower()


def _pool() -> ProcessPoolExecutor:
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = ProcessPoolExecutor(max_workers=WORKERS)
        return _executor


def is_running(tournament_id: str) -> bool:
    return tournament_id in _running


def run_tournament(
    tournament_id: str,
    games: list[tuple[str, str]],
    starting_fen: str,
    on_game_finished: Callable[[str, str, str, list[str], str, str], None],
) -> None:
    """Start every game in the background; ``on_game_finished`` saves each result."""
    _running.add(tournament_id)
    remaining = len(games)
    lock = threading.Lock()

    def finished(white: str, black: str, future: Future) -> None:
        nonlocal remaining
        try:
            moves, result, termination = future.result()
        except Exception as error:  # The worker process itself failed.
            moves, result, termination = [], "*", f"error: {error}"
        try:
            on_game_finished(tournament_id, white, black, moves, result, termination)
        finally:
            with lock:
                remaining -= 1
                if remaining == 0:
                    _running.discard(tournament_id)

    pool = _pool()
    for white, black in games:
        future = pool.submit(play_game, white, black, starting_fen)
        future.add_done_callback(lambda done, w=white, b=black: finished(w, b, done))


def standings(participants: list[str], results: list[tuple[str, str, str]]) -> list[dict]:
    """Leaderboard from (white, black, result) rows: 1 for a win, ½ for a draw.

    Ties are broken by Sonneborn–Berger (the points of the opponents you beat,
    plus half the points of those you drew), then by wins.
    """
    table = {
        bot: {"bot": bot, "points": 0.0, "played": 0, "wins": 0, "draws": 0, "losses": 0,
              "white_points": 0.0, "black_points": 0.0, "tiebreak": 0.0}
        for bot in participants
    }
    scored = [(w, b, r) for w, b, r in results if r in ("1-0", "0-1", "1/2-1/2")]
    for white, black, result in scored:
        white_points = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[result]
        for bot, points, colour in ((white, white_points, "white_points"), (black, 1 - white_points, "black_points")):
            row = table[bot]
            row["played"] += 1
            row["points"] += points
            row[colour] += points
            row["wins" if points == 1 else "draws" if points == 0.5 else "losses"] += 1
    for white, black, result in scored:
        white_points = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[result]
        table[white]["tiebreak"] += white_points * table[black]["points"]
        table[black]["tiebreak"] += (1 - white_points) * table[white]["points"]

    rows = sorted(table.values(), key=lambda row: (-row["points"], -row["tiebreak"], -row["wins"], row["bot"]))
    for index, row in enumerate(rows):
        previous = rows[index - 1] if index else None
        same = previous and (previous["points"], previous["tiebreak"], previous["wins"]) == (row["points"], row["tiebreak"], row["wins"])
        row["rank"] = previous["rank"] if same else index + 1
    return rows
