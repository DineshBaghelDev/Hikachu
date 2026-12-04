import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

import chess
import chess.svg
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel

DATABASE_PATH = Path(__file__).with_name("hikachu.sqlite3")

app = FastAPI(title="Hikachu API")


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class MoveRequest(BaseModel):
    fen: str
    source: str
    destination: str


class MoveResponse(BaseModel):
    fen: str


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


@app.post("/api/move")
def move_piece(move: MoveRequest) -> MoveResponse:
    try:
        board = chess.Board(move.fen)
        source = chess.parse_square(move.source)
        destination = chess.parse_square(move.destination)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid FEN or square.") from exc

    piece = board.piece_at(source)
    if piece is None:
        raise HTTPException(status_code=400, detail="The source square is empty.")

    target = board.piece_at(destination)
    if target is not None and target.color == piece.color:
        raise HTTPException(
            status_code=400, detail="That square holds a piece of the same color."
        )

    board.remove_piece_at(source)
    board.set_piece_at(destination, piece)
    return MoveResponse(fen=board.fen())


@app.get("/api/health")
def health() -> HealthResponse:
    try:
        with closing(sqlite3.connect(DATABASE_PATH)) as connection:
            connection.execute("PRAGMA schema_version").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="SQLite unavailable") from exc

    return HealthResponse()
