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


@app.get(
    "/api/board.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def chessboard() -> Response:
    board = chess.Board()
    return Response(content=chess.svg.board(board), media_type="image/svg+xml")


@app.get("/api/health")
def health() -> HealthResponse:
    try:
        with closing(sqlite3.connect(DATABASE_PATH)) as connection:
            connection.execute("PRAGMA schema_version").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="SQLite unavailable") from exc

    return HealthResponse()
