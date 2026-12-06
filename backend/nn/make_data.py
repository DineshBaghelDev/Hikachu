"""Collect quiet positions from games and let Stockfish score them.

Sources: every game in our database, then Lichess game archives
(nn_data/lichess/*.pgn.zst). From each game a few positions are sampled:
past the opening moves, not in check, and with no capture that wins
material (the network is asked to judge settled positions, as the search's
quiescence does). Stockfish scores each one at a fixed depth from the side
to move's point of view.

Output: nn_data/positions.tsv, one "fen<TAB>centipawns" per line. Appends,
and skips positions already scored, so it can be stopped and restarted.

    python -m nn.make_data --max-positions 2000000 --hours 3
"""

from __future__ import annotations

import argparse
import io
import random
import sqlite3
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import chess
import chess.engine
import chess.pgn

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from bots.search import see  # noqa: E402

DATA = BACKEND / "nn_data"
POSITIONS = DATA / "positions.tsv"
STOCKFISH = BACKEND / "engines" / "stockfish" / "stockfish" / "stockfish-windows-x86-64-universal.exe"
DEPTH = 10
MATE_CP = 3000  # Mate scores are capped here: sigmoid(3000/400) is a certain win.
SKIP_PLIES = 8  # Skip the first moves: openings repeat across games.
SAMPLE_RATE = 0.12  # Chance of taking each later position.

_engine: chess.engine.SimpleEngine | None = None


def quiet(board: chess.Board) -> bool:
    if board.is_check() or board.is_game_over():
        return False
    return not any(move.promotion or see(board, move) > 0 for move in board.generate_legal_captures())


def _key(fen: str) -> str:
    return " ".join(fen.split()[:4])  # Without the move counters.


def sample_game(game: chess.pgn.Game, rng: random.Random):
    board = game.board()
    for ply, move in enumerate(game.mainline_moves()):
        board.push(move)
        if ply >= SKIP_PLIES and rng.random() < SAMPLE_RATE and quiet(board):
            yield board.fen()


def our_games():
    connection = sqlite3.connect(BACKEND / "hikachu.sqlite3")
    for (pgn,) in connection.execute("SELECT pgn FROM games"):
        game = chess.pgn.read_game(io.StringIO(pgn))
        if game is not None:
            yield game


def lichess_games():
    import zstandard

    for path in sorted((DATA / "lichess").glob("*.pgn.zst")):
        with path.open("rb") as raw:
            stream = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(raw), encoding="utf-8")
            while True:
                game = chess.pgn.read_game(stream)
                if game is None:
                    break
                yield game


def candidate_fens(seen: set[str], rng: random.Random):
    for source in (our_games(), lichess_games()):
        for game in source:
            for fen in sample_game(game, rng):
                key = _key(fen)
                if key not in seen:
                    seen.add(key)
                    yield fen


def _start_engine() -> None:
    global _engine
    _engine = chess.engine.SimpleEngine.popen_uci(str(STOCKFISH))
    _engine.configure({"Threads": 1, "Hash": 16})


def label(fen: str) -> str:
    board = chess.Board(fen)
    info = _engine.analyse(board, chess.engine.Limit(depth=DEPTH))
    cp = info["score"].pov(board.turn).score(mate_score=MATE_CP)
    return f"{fen}\t{max(-MATE_CP, min(MATE_CP, cp))}\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-positions", type=int, default=2_000_000)
    parser.add_argument("--hours", type=float, default=3.0)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()

    DATA.mkdir(exist_ok=True)
    seen: set[str] = set()
    done = 0
    if POSITIONS.exists():
        with POSITIONS.open(encoding="utf-8") as existing:
            for line in existing:
                seen.add(_key(line.split("\t")[0]))
                done += 1
    print(f"{done} positions already scored", flush=True)
    deadline = time.time() + args.hours * 3600
    start, new = time.time(), 0
    with Pool(args.workers, initializer=_start_engine) as pool, POSITIONS.open("a", encoding="utf-8") as out:
        for line in pool.imap_unordered(label, candidate_fens(seen, random.Random(done)), chunksize=32):
            out.write(line)
            new += 1
            if new % 5000 == 0:
                out.flush()
                rate = new / (time.time() - start)
                print(f"{done + new} positions ({rate:.0f}/s)", flush=True)
            if done + new >= args.max_positions or time.time() > deadline:
                pool.terminate()
                break
    print(f"finished: {done + new} positions", flush=True)


if __name__ == "__main__":
    main()
