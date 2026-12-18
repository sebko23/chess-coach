"""Protocol models for the four shapes section 15 names but the models package lacks.

Mirrors protocol §4.2 (Job -- reserved for a future version since v2.0), §4.3
(Game), §4.4 (Position) and §3.3 (WebSocket message envelope). The protocol is
NORMATIVE; these models mirror it, and the schemas generated from them are the
published contract.

Written 2026-12-13 for FU-54. The schemas README forbids hand-edited schemas and
names this generator path (``tools/gen/regen_schemas.py``), so a shape with no
model cannot get a schema until the model exists -- these four are the
prerequisite for the four missing schemas.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from .envelopes import _ProtocolModel

JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
AnalysisStatus = Literal["not_started", "running", "completed", "failed"]
WSMessageType = Literal["event", "subscribe", "unsubscribe", "ack", "error"]


class Job(_ProtocolModel):
    """Reserved future-version job resource (protocol v1.0 §4.2; NOT part of v2.0).

    Protocol v2.0 removed the job surface from its tables and reserved it for a
    future version. The model and its schema are retained as reserved
    future-version artefacts so a later version can reintroduce the shape
    without inventing it. A v2.0 implementation does not serve this shape.

    The v1.0 shape::

        {
          "job_id": "<uuid7>",
          "kind": "engine.analyze_game" | "narration.generate" | "book.ingest" | ...,
          "status": "queued" | "running" | "completed" | "failed" | "cancelled",
          "created_at": "...",
          "started_at": "...|null",
          "completed_at": "...|null",
          "progress": 0.0,
          "result": { ... | null },
          "error": { ... | null }
        }
    """

    job_id: str = Field(..., description="UUIDv7 job identifier.")
    kind: str = Field(..., description="Job kind, e.g. 'engine.analyze_game'.")
    status: JobStatus = Field(..., description="Job lifecycle state.")
    created_at: str = Field(..., description="Creation timestamp (ISO 8601).")
    started_at: str | None = Field(
        default=None, description="Start timestamp; null while queued."
    )
    completed_at: str | None = Field(
        default=None, description="Completion timestamp; null until terminal."
    )
    progress: float = Field(default=0.0, ge=0.0, le=1.0, description="Progress in [0, 1].")
    result: Any | None = Field(default=None, description="Job result; null unless completed.")
    error: Any | None = Field(default=None, description="Error detail; null unless failed.")


class GameMove(_ProtocolModel):
    """One move of a game's move list (protocol §4.3)."""

    ply: int = Field(..., ge=1, description="1-indexed ply number.")
    uci: str = Field(..., description="UCI move, e.g. 'e2e4'.")
    san: str = Field(..., description="SAN move, e.g. 'e4'.")
    fen_after: str = Field(..., description="FEN of the position after the move.")
    time_spent_ms: int | None = Field(
        default=None, ge=0, description="Time spent on the move, in milliseconds."
    )


class Game(_ProtocolModel):
    """Protocol §4.3 game shape."""

    id: str = Field(..., description="UUIDv7 game identifier.")
    pgn: str = Field(..., description="The game in PGN form.")
    headers: dict[str, str] = Field(
        default_factory=dict,
        description="PGN headers, e.g. Event, White, Black, Result, Date.",
    )
    moves: list[GameMove] = Field(default_factory=list, description="Parsed moves, in order.")
    created_at: str = Field(..., description="Creation timestamp (ISO 8601).")
    analysis_status: AnalysisStatus = Field(
        default="not_started", description="Analysis lifecycle state for this game."
    )


class Position(_ProtocolModel):
    """Protocol §4.4 canonicalized position view.

    §4.4 describes the endpoint as returning "legal moves, side-to-move,
    castling rights, ECO if known". ``eco`` is optional because the spec
    qualifies it with "if known".
    """

    fen: str = Field(..., description="The canonical FEN of the position.")
    side_to_move: Literal["white", "black"] = Field(..., description="Side to move.")
    legal_moves: list[str] = Field(
        default_factory=list, description="Legal moves, in UCI form."
    )
    castling_rights: str = Field(
        default="-", description="Castling availability, in FEN notation."
    )
    eco: str | None = Field(default=None, description="ECO code, when known.")


class WSEnvelope(_ProtocolModel):
    """Protocol §3.3 WebSocket message envelope.

    Every WS frame in either direction is::

        {
          "id": "<uuid7>",
          "ts": "2026-05-18T01:55:00Z",
          "type": "event" | "subscribe" | "unsubscribe" | "ack" | "error",
          "topic": "<topic-name>",
          "correlation_id": "<uuid7-or-null>",
          "payload": { ... topic-specific ... },
          "schema_version": 1
        }
    """

    id: str = Field(..., description="UUIDv7 frame identifier.")
    ts: str = Field(..., description="Frame timestamp (ISO 8601).")
    type: WSMessageType = Field(..., description="Frame type.")
    topic: str = Field(..., description="Topic name, e.g. 'system.health'.")
    correlation_id: str | None = Field(
        default=None,
        description=(
            "Ties a stream to the REST request that initiated it; null when not applicable."
        ),
    )
    payload: Any | None = Field(default=None, description="Topic-specific message body.")
    schema_version: int = Field(default=1, description="Envelope schema version.")
