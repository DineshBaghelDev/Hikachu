import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from typing import Literal
from uuid import uuid4

import chess
import chess.pgn
import chess.svg
from fastapi import FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field
from bots import BOT_CHOOSERS, choose_move
import tournament

DATABASE_PATH = Path(__file__).with_name("hikachu.sqlite3")
MAX_GAME_LENGTH = 512

app = FastAPI(title="Hikachu API")


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class MoveRequest(BaseModel):
    fen: str
    history: list[str] = Field(default_factory=list)
    starting_fen: str = chess.STARTING_FEN
    source: str
    destination: str
    promotion: Literal["q", "r", "b", "n"] | None = None


BotName = Literal["random", "greedy_dumbo", "smart_greedy_dumbo", "jumbo", "gotham", "grandpa_gotham", "sir_castlot", "auntie_horizon", "uncle_opposition", "cousin_hunch", "granny_know_it_all", "sister_sixth_sense", "great_granny_grindstone", "nephew_nitro", "brother_switcheroo", "baby_brainwave"]


class GameCreateRequest(BaseModel):
    white: Literal["human", "bot", "random", "greedy_dumbo", "smart_greedy_dumbo", "jumbo", "gotham", "grandpa_gotham", "sir_castlot", "auntie_horizon", "uncle_opposition", "cousin_hunch", "granny_know_it_all", "sister_sixth_sense", "great_granny_grindstone", "nephew_nitro", "brother_switcheroo", "baby_brainwave"]
    black: Literal["human", "bot", "random", "greedy_dumbo", "smart_greedy_dumbo", "jumbo", "gotham", "grandpa_gotham", "sir_castlot", "auntie_horizon", "uncle_opposition", "cousin_hunch", "granny_know_it_all", "sister_sixth_sense", "great_granny_grindstone", "nephew_nitro", "brother_switcheroo", "baby_brainwave"]
    fen: str = chess.STARTING_FEN


class GameMoveRequest(BaseModel):
    source: str
    destination: str
    promotion: Literal["q", "r", "b", "n"] | None = None


class BotPositionRequest(BaseModel):
    fen: str
    history: list[str] = Field(default_factory=list)
    starting_fen: str = chess.STARTING_FEN


class BotMoveResponse(BaseModel):
    move: str


class PositionResponse(BaseModel):
    fen: str
    legal_moves: list[str]
    in_check: bool
    game_over: bool
    result: str
    outcome: str | None

    @classmethod
    def from_board(
        cls, board: chess.Board, *, claim_draw: bool = True
    ) -> "PositionResponse":
        game_outcome = board.outcome(claim_draw=claim_draw)
        outcome = None
        legal_moves = list(board.legal_moves)
        if game_outcome is not None:
            if game_outcome.termination == chess.Termination.CHECKMATE:
                winner = "White" if game_outcome.winner else "Black"
                outcome = f"Checkmate. {winner} wins."
            elif game_outcome.termination == chess.Termination.STALEMATE:
                outcome = "Draw by stalemate."
            elif game_outcome.termination == chess.Termination.THREEFOLD_REPETITION:
                outcome = "Draw by threefold repetition."
            elif game_outcome.termination == chess.Termination.FIVEFOLD_REPETITION:
                outcome = "Draw by fivefold repetition."
            else:
                termination = game_outcome.termination.name.replace("_", " ").lower()
                outcome = f"Draw by {termination}."

        return cls(
            fen=board.fen(),
            legal_moves=[move.uci() for move in legal_moves],
            in_check=board.is_check(),
            game_over=game_outcome is not None,
            result=board.result(claim_draw=claim_draw),
            outcome=outcome,
        )


class GameResponse(BaseModel):
    id: str
    white: Literal["human", "bot", "random", "greedy_dumbo", "smart_greedy_dumbo", "jumbo", "gotham", "grandpa_gotham", "sir_castlot", "auntie_horizon", "uncle_opposition", "cousin_hunch", "granny_know_it_all", "sister_sixth_sense", "great_granny_grindstone", "nephew_nitro", "brother_switcheroo", "baby_brainwave"]
    black: Literal["human", "bot", "random", "greedy_dumbo", "smart_greedy_dumbo", "jumbo", "gotham", "grandpa_gotham", "sir_castlot", "auntie_horizon", "uncle_opposition", "cousin_hunch", "granny_know_it_all", "sister_sixth_sense", "great_granny_grindstone", "nephew_nitro", "brother_switcheroo", "baby_brainwave"]
    created_at: str
    pgn: str
    starting_fen: str
    moves: list[str]
    san_moves: list[str]
    captures: list[str | None]
    position: PositionResponse


# Per-game summary kept next to the PGN so lists never have to replay games.
SUMMARY_COLUMNS = (
    ("result", "TEXT"),
    ("game_over", "INTEGER"),
    ("outcome", "TEXT"),
    ("move_count", "INTEGER"),
    ("event", "TEXT"),
)
_initialized_databases: set[Path] = set()


def game_summary(pgn_text: str) -> tuple[str, int, str | None, int, str]:
    """(result, game_over, outcome, move_count, event) for a stored PGN."""
    pgn_game = chess.pgn.read_game(StringIO(pgn_text))
    if pgn_game is None:
        return "*", 0, None, 0, ""
    board = pgn_game.end().board()
    position = adjudicated_position(board, pgn_game.headers)
    move_count = sum(1 for _ in pgn_game.mainline_moves())
    return position.result, int(position.game_over), position.outcome, move_count, pgn_game.headers.get("Event", "")


def initialize_database() -> None:
    if DATABASE_PATH in _initialized_databases:
        return
    _initialize_database()
    _initialized_databases.add(DATABASE_PATH)


def _initialize_database() -> None:
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS games (
                id TEXT PRIMARY KEY,
                white TEXT NOT NULL CHECK (white IN ('human', 'bot', 'random', 'greedy_dumbo', 'smart_greedy_dumbo', 'jumbo', 'gotham', 'grandpa_gotham', 'sir_castlot', 'auntie_horizon', 'uncle_opposition', 'cousin_hunch', 'granny_know_it_all', 'sister_sixth_sense', 'great_granny_grindstone', 'nephew_nitro', 'brother_switcheroo', 'baby_brainwave')),
                black TEXT NOT NULL CHECK (black IN ('human', 'bot', 'random', 'greedy_dumbo', 'smart_greedy_dumbo', 'jumbo', 'gotham', 'grandpa_gotham', 'sir_castlot', 'auntie_horizon', 'uncle_opposition', 'cousin_hunch', 'granny_know_it_all', 'sister_sixth_sense', 'great_granny_grindstone', 'nephew_nitro', 'brother_switcheroo', 'baby_brainwave')),
                created_at TEXT NOT NULL,
                pgn TEXT NOT NULL
            )"""
        )
        schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'games'"
        ).fetchone()
        if schema and "'baby_brainwave'" not in schema[0]:
            # Keep tournament_games pointing at "games", not the renamed copy.
            connection.execute("PRAGMA legacy_alter_table = ON")
            connection.execute("ALTER TABLE games RENAME TO games_legacy")
            connection.execute(
                """CREATE TABLE games (
                    id TEXT PRIMARY KEY,
                    white TEXT NOT NULL CHECK (white IN ('human', 'bot', 'random', 'greedy_dumbo', 'smart_greedy_dumbo', 'jumbo', 'gotham', 'grandpa_gotham', 'sir_castlot', 'auntie_horizon', 'uncle_opposition', 'cousin_hunch', 'granny_know_it_all', 'sister_sixth_sense', 'great_granny_grindstone', 'nephew_nitro', 'brother_switcheroo', 'baby_brainwave')),
                    black TEXT NOT NULL CHECK (black IN ('human', 'bot', 'random', 'greedy_dumbo', 'smart_greedy_dumbo', 'jumbo', 'gotham', 'grandpa_gotham', 'sir_castlot', 'auntie_horizon', 'uncle_opposition', 'cousin_hunch', 'granny_know_it_all', 'sister_sixth_sense', 'great_granny_grindstone', 'nephew_nitro', 'brother_switcheroo', 'baby_brainwave')),
                    created_at TEXT NOT NULL,
                    pgn TEXT NOT NULL
                )"""
            )
            # Carry the stored summaries across instead of recomputing them all.
            legacy_columns = {row[1] for row in connection.execute("PRAGMA table_info(games_legacy)")}
            copied = ["id", "white", "black", "created_at", "pgn"]
            for name, column_type in SUMMARY_COLUMNS:
                connection.execute(f"ALTER TABLE games ADD COLUMN {name} {column_type}")
                if name in legacy_columns:
                    copied.append(name)
            column_list = ", ".join(copied)
            connection.execute(f"INSERT INTO games ({column_list}) SELECT {column_list} FROM games_legacy")
            connection.execute("DROP TABLE games_legacy")
        connection.execute(
            """CREATE TABLE IF NOT EXISTS tournaments (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                participants TEXT NOT NULL,
                starting_fen TEXT NOT NULL,
                total_games INTEGER NOT NULL
            )"""
        )
        connection.execute(
            """CREATE TABLE IF NOT EXISTS tournament_games (
                tournament_id TEXT NOT NULL REFERENCES tournaments (id),
                game_id TEXT NOT NULL REFERENCES games (id),
                white TEXT NOT NULL,
                black TEXT NOT NULL,
                result TEXT NOT NULL,
                termination TEXT NOT NULL,
                PRIMARY KEY (tournament_id, game_id)
            )"""
        )
        columns = {row[1] for row in connection.execute("PRAGMA table_info(games)")}
        for name, column_type in SUMMARY_COLUMNS:
            if name not in columns:
                connection.execute(f"ALTER TABLE games ADD COLUMN {name} {column_type}")
        connection.execute("CREATE INDEX IF NOT EXISTS games_created_at ON games (created_at)")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS tournament_games_tournament ON tournament_games (tournament_id)"
        )
        # Fill in summaries for games stored before the columns existed.
        missing = connection.execute("SELECT id, pgn FROM games WHERE move_count IS NULL").fetchall()
        for game_id, pgn_text in missing:
            connection.execute(
                "UPDATE games SET result = ?, game_over = ?, outcome = ?, move_count = ?, event = ? WHERE id = ?",
                (*game_summary(pgn_text), game_id),
            )
        connection.commit()


def insert_game_row(
    connection: sqlite3.Connection, game_id: str, white: str, black: str, created_at: str, pgn_text: str
) -> None:
    connection.execute(
        "INSERT INTO games (id, white, black, created_at, pgn, result, game_over, outcome, move_count, event) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (game_id, white, black, created_at, pgn_text, *game_summary(pgn_text)),
    )


def game_response(row: tuple[str, str, str, str, str]) -> GameResponse:
    game_id, white, black, created_at, pgn_text = row
    pgn_game = chess.pgn.read_game(StringIO(pgn_text))
    if pgn_game is None:
        raise HTTPException(status_code=500, detail="Stored PGN is empty.")

    board = pgn_game.board()
    starting_fen = board.fen()
    moves: list[str] = []
    san_moves: list[str] = []
    captures: list[str | None] = []
    for move in pgn_game.mainline_moves():
        san_moves.append(board.san(move))
        moves.append(move.uci())
        captured_piece = board.piece_at(move.to_square)
        if board.is_en_passant(move):
            captured_piece = chess.Piece(chess.PAWN, not board.turn)
        captures.append(captured_piece.symbol() if captured_piece else None)
        board.push(move)
    return GameResponse(
        id=game_id,
        white=white,  # type: ignore[arg-type]
        black=black,  # type: ignore[arg-type]
        created_at=created_at,
        pgn=pgn_text,
        starting_fen=starting_fen,
        moves=moves,
        san_moves=san_moves,
        captures=captures,
        position=adjudicated_position(board, pgn_game.headers),
    )


def adjudicated_position(board: chess.Board, headers: chess.pgn.Headers) -> PositionResponse:
    """Position summary, honouring a result recorded without the board being over
    (a tournament game stopped at the move limit)."""
    position = PositionResponse.from_board(board)
    recorded = headers.get("Result", "*")
    if position.game_over or recorded == "*":
        return position
    reason = headers.get("Termination", "adjudication").replace("_", " ")
    outcome = "Draw" if recorded == "1/2-1/2" else "White wins" if recorded == "1-0" else "Black wins"
    return position.model_copy(
        update={"game_over": True, "result": recorded, "outcome": f"{outcome} by {reason}.", "legal_moves": []}
    )


def read_game(game_id: str) -> tuple[str, str, str, str, str]:
    initialize_database()
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        row = connection.execute(
            "SELECT id, white, black, created_at, pgn FROM games WHERE id = ?",
            (game_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Game not found.")
    return row


def export_pgn(game: chess.pgn.Game) -> str:
    return game.accept(
        chess.pgn.StringExporter(headers=True, variations=False, comments=False)
    )


@app.get(
    "/api/board.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def chessboard(fen: str = chess.STARTING_FEN, pieces: bool = True) -> Response:
    try:
        board = chess.Board(fen) if pieces else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid FEN.") from exc

    svg = chess.svg.board(board)
    return Response(content=svg, media_type="image/svg+xml")


@app.get(
    "/api/pieces/{symbol}.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def chess_piece(symbol: str) -> Response:
    try:
        piece = chess.Piece.from_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Unknown chess piece.") from exc

    return Response(
        content=chess.svg.piece(piece),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/position")
def starting_position(fen: str = chess.STARTING_FEN) -> PositionResponse:
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid FEN.") from exc
    if not board.is_valid():
        raise HTTPException(status_code=400, detail="Invalid chess position.")
    return PositionResponse.from_board(board, claim_draw=False)


class GameSummaryResponse(BaseModel):
    id: str
    white: str
    black: str
    created_at: str
    result: str
    game_over: bool
    outcome: str | None
    move_count: int
    event: str


class GamePageResponse(BaseModel):
    items: list[GameSummaryResponse]
    total: int
    limit: int
    offset: int


class AnalyticsGameResponse(BaseModel):
    white: str
    black: str
    result: str
    move_count: int
    created_at: str


SUMMARY_SELECT = "SELECT id, white, black, created_at, result, game_over, outcome, move_count, event FROM games"


def summary_response(row: tuple) -> GameSummaryResponse:
    game_id, white, black, created_at, result, game_over, outcome, move_count, event = row
    return GameSummaryResponse(
        id=game_id, white=white, black=black, created_at=created_at, result=result or "*",
        game_over=bool(game_over), outcome=outcome, move_count=move_count or 0, event=event or "",
    )


def since(days: int | None) -> str | None:
    if days is None:
        return None
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


@app.get("/api/games")
def list_games(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: Literal["all", "active", "finished"] = "all",
    player: Literal["all", "human", "bot"] = "all",
    days: int | None = Query(None, ge=1),
    search: str = "",
    sort: Literal["newest", "oldest", "longest"] = "newest",
) -> GamePageResponse:
    """One page of game summaries, filtered and sorted by the database."""
    initialize_database()
    conditions: list[str] = []
    params: list[object] = []
    if status != "all":
        conditions.append("game_over = ?")
        params.append(1 if status == "finished" else 0)
    if player == "human":
        conditions.append("(white = 'human' OR black = 'human')")
    elif player == "bot":
        conditions.append("NOT (white = 'human' AND black = 'human')")
    if days is not None:
        conditions.append("created_at >= ?")
        params.append(since(days))
    query = search.strip().lower()
    if query:
        # "Grandpa Gotham" should find grandpa_gotham.
        patterns = [f"%{query}%", f"%{query.replace(' ', '_')}%"]
        conditions.append("(" + " OR ".join(["id LIKE ?", "white LIKE ?", "black LIKE ?"] * 2) + ")")
        params.extend([patterns[0]] * 3 + [patterns[1]] * 3)
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    order = {
        "newest": "created_at DESC",
        "oldest": "created_at ASC",
        "longest": "move_count DESC, created_at DESC",
    }[sort]
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        total = connection.execute(f"SELECT COUNT(*) FROM games{where}", params).fetchone()[0]
        rows = connection.execute(
            f"{SUMMARY_SELECT}{where} ORDER BY {order} LIMIT ? OFFSET ?", [*params, limit, offset]
        ).fetchall()
    return GamePageResponse(items=[summary_response(row) for row in rows], total=total, limit=limit, offset=offset)


@app.get("/api/analytics/games")
def analytics_games(days: int | None = Query(None, ge=1)) -> list[AnalyticsGameResponse]:
    """Finished games with at least one bot: just what the analytics page needs."""
    initialize_database()
    sql = (
        "SELECT white, black, result, move_count, created_at FROM games "
        "WHERE game_over = 1 AND NOT (white = 'human' AND black = 'human')"
    )
    params: list[object] = []
    if days is not None:
        sql += " AND created_at >= ?"
        params.append(since(days))
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        rows = connection.execute(sql, params).fetchall()
    return [
        AnalyticsGameResponse(white=white, black=black, result=result, move_count=move_count or 0, created_at=created_at)
        for white, black, result, move_count, created_at in rows
    ]


@app.post("/api/games")
def create_game(game: GameCreateRequest) -> GameResponse:
    initialize_database()
    game_id = str(uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    try:
        starting_board = chess.Board(game.fen)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid FEN.") from exc
    if not starting_board.is_valid():
        raise HTTPException(status_code=400, detail="Invalid chess position.")
    pgn_game = chess.pgn.Game.from_board(starting_board)
    pgn_game.headers["Event"] = "Hikachu game"
    pgn_game.headers["Site"] = "Hikachu"
    pgn_game.headers["Date"] = datetime.now(timezone.utc).strftime("%Y.%m.%d")
    pgn_game.headers["GameId"] = game_id
    pgn_game.headers["White"] = game.white.title()
    pgn_game.headers["Black"] = game.black.title()
    pgn_text = export_pgn(pgn_game)

    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        insert_game_row(connection, game_id, game.white, game.black, created_at, pgn_text)
        connection.commit()
    return game_response((game_id, game.white, game.black, created_at, pgn_text))


@app.get("/api/games/{game_id}")
def get_game(game_id: str) -> GameResponse:
    return game_response(read_game(game_id))


@app.post("/api/games/{game_id}/moves")
def move_in_game(game_id: str, move: GameMoveRequest) -> GameResponse:
    row = read_game(game_id)
    game_id, white, black, created_at, pgn_text = row
    pgn_game = chess.pgn.read_game(StringIO(pgn_text))
    if pgn_game is None:
        raise HTTPException(status_code=500, detail="Stored PGN is empty.")

    board = pgn_game.end().board()
    if sum(1 for _ in pgn_game.mainline_moves()) >= MAX_GAME_LENGTH:
        raise HTTPException(status_code=400, detail="The game history is too long.")
    if board.outcome(claim_draw=True) is not None:
        raise HTTPException(status_code=400, detail="The game is already over.")
    try:
        source = chess.parse_square(move.source)
        destination = chess.parse_square(move.destination)
        promotion = chess.Piece.from_symbol(move.promotion).piece_type if move.promotion else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid square or promotion.") from exc

    candidate = chess.Move(source, destination, promotion=promotion)
    if not board.is_valid() or not board.is_legal(candidate):
        raise HTTPException(status_code=400, detail="That move is illegal.")

    pgn_game.end().add_variation(candidate)
    board.push(candidate)
    pgn_game.headers["Result"] = board.result(claim_draw=True)
    updated_pgn = export_pgn(pgn_game)
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        connection.execute(
            "UPDATE games SET pgn = ?, result = ?, game_over = ?, outcome = ?, move_count = ?, event = ? "
            "WHERE id = ?",
            (updated_pgn, *game_summary(updated_pgn), game_id),
        )
        connection.commit()
    return game_response((game_id, white, black, created_at, updated_pgn))


def board_from_history(history: list[str], fen: str, starting_fen: str = chess.STARTING_FEN) -> chess.Board:
    if len(history) > MAX_GAME_LENGTH:
        raise HTTPException(status_code=400, detail="The game history is too long.")

    try:
        board = chess.Board(starting_fen)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid starting FEN.") from exc
    try:
        for uci in history:
            board.push_uci(uci)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid game history.") from exc

    if board.fen() != fen:
        raise HTTPException(
            status_code=400, detail="Game history does not match the position."
        )

    return board


@app.post("/api/bots/{bot_name}/move", response_model=BotMoveResponse)
def choose_bot_move(bot_name: str, position: BotPositionRequest) -> BotMoveResponse:
    if bot_name not in BOT_CHOOSERS:
        raise HTTPException(status_code=404, detail="Unknown bot.")
    board = board_from_history(position.history, position.fen, position.starting_fen)
    if not board.is_valid():
        raise HTTPException(status_code=400, detail="Invalid chess position.")
    if board.outcome(claim_draw=True) is not None:
        raise HTTPException(status_code=400, detail="The game is already over.")
    return BotMoveResponse(move=choose_move(bot_name, board).uci())


@app.post("/api/move")
def move_piece(move: MoveRequest) -> PositionResponse:
    try:
        board = board_from_history(move.history, move.fen, move.starting_fen)
        source = chess.parse_square(move.source)
        destination = chess.parse_square(move.destination)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid FEN or square.") from exc

    if not board.is_valid():
        raise HTTPException(status_code=400, detail="Invalid chess position.")

    promotion = chess.Piece.from_symbol(move.promotion).piece_type if move.promotion else None
    candidate = chess.Move(source, destination, promotion=promotion)
    if not board.is_legal(candidate):
        raise HTTPException(status_code=400, detail="That move is illegal.")

    board.push(candidate)
    return PositionResponse.from_board(board)


class TournamentCreateRequest(BaseModel):
    participants: list[BotName] = Field(min_length=2)
    fen: str = chess.STARTING_FEN


class TournamentGameResponse(BaseModel):
    game_id: str
    white: BotName
    black: BotName
    result: str
    termination: str
    moves: int


class StandingResponse(BaseModel):
    rank: int
    bot: BotName
    points: float
    played: int
    wins: int
    draws: int
    losses: int
    white_points: float
    black_points: float
    tiebreak: float


class TournamentResponse(BaseModel):
    id: str
    created_at: str
    participants: list[BotName]
    starting_fen: str
    total_games: int
    completed_games: int
    status: Literal["running", "finished", "interrupted"]
    standings: list[StandingResponse]
    games: list[TournamentGameResponse]


def insert_bot_game(
    connection: sqlite3.Connection,
    white: str,
    black: str,
    starting_fen: str,
    moves: list[str],
    result: str,
    termination: str,
    event: str,
    extra_headers: dict[str, str] | None = None,
) -> str:
    """Store a bot game played outside the move-by-move flow. Returns its id."""
    board = chess.Board(starting_fen)
    for move in moves:
        board.push_uci(move)

    game_id = str(uuid4())
    pgn_game = chess.pgn.Game.from_board(board)
    pgn_game.headers["Event"] = event
    pgn_game.headers["Site"] = "Hikachu"
    pgn_game.headers["Date"] = datetime.now(timezone.utc).strftime("%Y.%m.%d")
    pgn_game.headers["GameId"] = game_id
    for name, value in (extra_headers or {}).items():
        pgn_game.headers[name] = value
    pgn_game.headers["White"] = white.title()
    pgn_game.headers["Black"] = black.title()
    pgn_game.headers["Result"] = result
    pgn_game.headers["Termination"] = termination
    insert_game_row(
        connection, game_id, white, black, datetime.now(timezone.utc).isoformat(), export_pgn(pgn_game)
    )
    return game_id


def save_bot_game(
    white: str,
    black: str,
    starting_fen: str,
    moves: list[str],
    result: str,
    termination: str,
    event: str = "Hikachu test",
) -> str:
    """Store a standalone bot game, such as one played while testing a bot."""
    initialize_database()
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        game_id = insert_bot_game(connection, white, black, starting_fen, moves, result, termination, event)
        connection.commit()
    return game_id


def save_tournament_game(
    tournament_id: str, white: str, black: str, moves: list[str], result: str, termination: str
) -> None:
    """Store a finished tournament game as a normal game, linked to its tournament."""
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        row = connection.execute(
            "SELECT starting_fen FROM tournaments WHERE id = ?", (tournament_id,)
        ).fetchone()
        game_id = insert_bot_game(
            connection, white, black, row[0], moves, result, termination,
            "Hikachu tournament", {"TournamentId": tournament_id},
        )
        connection.execute(
            "INSERT INTO tournament_games (tournament_id, game_id, white, black, result, termination) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (tournament_id, game_id, white, black, result, termination),
        )
        connection.commit()


def tournament_response(
    connection: sqlite3.Connection, row: tuple, include_games: bool = True
) -> TournamentResponse:
    """Standings always; the game list only when asked (the detail view)."""
    tournament_id, created_at, participants_json, starting_fen, total_games = row
    participants = json.loads(participants_json)
    games = connection.execute(
        "SELECT tg.game_id, tg.white, tg.black, tg.result, tg.termination, g.move_count "
        "FROM tournament_games tg JOIN games g ON g.id = tg.game_id "
        "WHERE tg.tournament_id = ? ORDER BY g.created_at",
        (tournament_id,),
    ).fetchall()
    completed = len(games)
    if completed >= total_games:
        status = "finished"
    elif tournament.is_running(tournament_id):
        status = "running"
    else:
        status = "interrupted"  # The server restarted before every game finished.

    return TournamentResponse(
        id=tournament_id,
        created_at=created_at,
        participants=participants,
        starting_fen=starting_fen,
        total_games=total_games,
        completed_games=completed,
        status=status,
        standings=[
            StandingResponse(**standing)
            for standing in tournament.standings(
                participants, [(white, black, result) for _, white, black, result, _, _ in games]
            )
        ],
        games=[
            TournamentGameResponse(
                game_id=game_id, white=white, black=black, result=result,
                termination=termination, moves=move_count or 0,
            )
            for game_id, white, black, result, termination, move_count in games
        ] if include_games else [],
    )


@app.post("/api/tournaments")
def create_tournament(request: TournamentCreateRequest) -> TournamentResponse:
    initialize_database()
    participants = list(dict.fromkeys(request.participants))
    if len(participants) < 2:
        raise HTTPException(status_code=400, detail="Choose at least two different bots.")
    try:
        starting_board = chess.Board(request.fen)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid FEN.") from exc
    if not starting_board.is_valid() or starting_board.is_game_over():
        raise HTTPException(status_code=400, detail="Invalid starting position.")

    tournament_id = str(uuid4())
    games = tournament.pairings(participants)
    row = (
        tournament_id,
        datetime.now(timezone.utc).isoformat(),
        json.dumps(participants),
        starting_board.fen(),
        len(games),
    )
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        connection.execute(
            "INSERT INTO tournaments (id, created_at, participants, starting_fen, total_games) "
            "VALUES (?, ?, ?, ?, ?)",
            row,
        )
        connection.commit()
        tournament.run_tournament(tournament_id, games, starting_board.fen(), save_tournament_game)
        return tournament_response(connection, row)


@app.get("/api/tournaments")
def list_tournaments() -> list[TournamentResponse]:
    initialize_database()
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        rows = connection.execute(
            "SELECT id, created_at, participants, starting_fen, total_games "
            "FROM tournaments ORDER BY created_at DESC"
        ).fetchall()
        return [tournament_response(connection, row, include_games=False) for row in rows]


@app.get("/api/tournaments/{tournament_id}")
def get_tournament(tournament_id: str) -> TournamentResponse:
    initialize_database()
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        row = connection.execute(
            "SELECT id, created_at, participants, starting_fen, total_games "
            "FROM tournaments WHERE id = ?",
            (tournament_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Tournament not found.")
        return tournament_response(connection, row)


@app.get("/api/health")
def health() -> HealthResponse:
    try:
        initialize_database()
        with closing(sqlite3.connect(DATABASE_PATH)) as connection:
            connection.execute("PRAGMA schema_version").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="SQLite unavailable") from exc

    return HealthResponse()
