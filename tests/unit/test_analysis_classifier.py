"""PR-B3b — minimal move classifier and eval-graph classification pass.

Covers the shared classifier (``chess_coach.analysis.classifier``), the
eval-graph route emitting/persisting classifications, the legacy-cache
rewrite path, and the backfill helper reusing the same pass.

POV contract under test: ``analyses.score_cp`` / ``score_mate`` are stored
**side-to-move POV** (UCI). A move's cp loss is ``max(0, s[p-1] + s[p])``
where both scores are side-to-move POV; ``cp_delta`` persisted is that
non-negative loss.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import aiosqlite
import httpx
import pytest

from chess_coach.analysis.classifier import (
    MATE_CP,
    EvalSample,
    classify_cp_loss,
    classify_game,
)
from chess_coach.gateway.auth import set_active_token
from chess_coach.protocol_types.analysis import AnalysisResult, PVLine, Score

VALID = "unit-test-bearer"
AUTH = {"Authorization": f"Bearer {VALID}"}


def _result(fen: str, cp: int | None = None, mate: int | None = None) -> AnalysisResult:
    score = Score(kind="mate", value=mate) if mate is not None else Score(kind="cp", value=cp or 0)
    return AnalysisResult(
        engine_id="stockfish",
        engine_version="fake",
        fen=fen,
        depth_reached=6,
        multipv=1,
        settings_hash="fake",
        cpu_arch="fake",
        thread_count=1,
        pvs=[PVLine(multipv=1, score=score, depth=6, moves=["e2e4"])],
    )


class _FakePool:
    """Deterministic engine pool: fen -> (score_cp, score_mate)."""

    def __init__(self, scores: dict[str, tuple[int | None, int | None]]) -> None:
        self._scores = scores
        self.calls: list[str] = []

    def is_available(self, engine_id: str) -> bool:
        return True

    async def analyze(self, request: Any, engine_id: str = "stockfish") -> AnalysisResult:
        self.calls.append(request.fen)
        cp, mate = self._scores[request.fen]
        return _result(request.fen, cp, mate)


def _migrated_app(pool: Any) -> tuple[Any, Any]:
    from chess_coach.gateway import create_app
    from chess_coach.gateway.config import GatewaySettings
    from chess_coach.storage import migrate

    settings = GatewaySettings()
    settings.qdrant_url = ":memory:"
    migrate(settings.sqlite_path, backups_dir=settings.backups_dir)
    app = create_app(settings)
    app.state.gateway.settings = settings
    app.state.engine_pool = pool
    set_active_token(VALID)
    return app, settings


async def _seed_positions(
    db_path: Path,
    positions: list[tuple[int, str, str | None]],
    *,
    cached: list[tuple[int, int | None, int | None]] | None = None,
) -> None:
    """Insert game-1 and its positions; optionally pre-seed legacy analyses."""
    async with aiosqlite.connect(str(db_path)) as db:
        await db.execute(
            "INSERT INTO games (id, pgn_raw) VALUES (?, ?)",
            ("game-1", "1. e4 e5 2. Nf3 Nc6"),
        )
        for ply, fen, move_san in positions:
            await db.execute(
                "INSERT INTO positions (id, game_id, fen, move_san, ply) "
                "VALUES (?, ?, ?, ?, ?)",
                (f"game-1:{ply}", "game-1", fen, move_san, ply),
            )
        for ply, score_cp, score_mate in cached or []:
            await db.execute(
                "INSERT INTO analyses (id, position_id, engine_id, depth, score_cp, "
                "score_mate, pv_moves, result_json, classification, cp_delta) "
                "VALUES (?, ?, 'stockfish', 6, ?, ?, 'e2e4', '{}', 'book', 0)",
                (f"game-1:{ply}:stockfish:6", f"game-1:{ply}", score_cp, score_mate),
            )
        await db.commit()


async def _read_persisted(db_path: Path) -> list[tuple[int, str | None, float | None, int | None]]:
    async with aiosqlite.connect(str(db_path)) as db:
        cur = await db.execute(
            "SELECT p.ply, a.classification, a.cp_delta, a.score_cp "
            "FROM positions p JOIN analyses a ON a.position_id = p.id "
            "  AND a.engine_id = 'stockfish' AND a.depth = 6 "
            "WHERE p.game_id = 'game-1' ORDER BY p.ply ASC"
        )
        return list(await cur.fetchall())


# ---------------------------------------------------------------------------
# Pure classifier
# ---------------------------------------------------------------------------


class TestClassifierThresholds:
    def test_white_blunder(self) -> None:
        # s[0]=+20 (White to move), s[1]=+350 (Black to move): White lost 370.
        out = classify_game([EvalSample(0, 20, None), EvalSample(1, 350, None)])
        assert out[1].classification == "blunder"
        assert out[1].cp_delta == 370

    def test_black_blunder_same_magnitude(self) -> None:
        # ply 1: Black to move +0; ply 2: White to move +320 -> Black lost 320.
        out = classify_game(
            [
                EvalSample(0, 0, None),
                EvalSample(1, 0, None),
                EvalSample(2, 320, None),
            ]
        )
        assert out[1].classification == "good"
        assert out[2].classification == "blunder"
        assert out[2].cp_delta == 320

    def test_mistake_inaccuracy_good(self) -> None:
        out = classify_game(
            [
                EvalSample(0, 20, None),
                EvalSample(1, 120, None),  # 140 -> mistake
                EvalSample(2, -30, None),  # 120 + (-30) = 90 -> inaccuracy
                EvalSample(3, 50, None),   # -30 + 50 = 20 -> good
            ]
        )
        assert [c.classification for c in out] == ["book", "mistake", "inaccuracy", "good"]
        assert [c.cp_delta for c in out] == [0, 140, 90, 20]

    def test_threshold_boundaries(self) -> None:
        assert classify_cp_loss(299) == "mistake"
        assert classify_cp_loss(300) == "blunder"
        assert classify_cp_loss(99) == "inaccuracy"
        assert classify_cp_loss(100) == "mistake"
        assert classify_cp_loss(49) == "good"
        assert classify_cp_loss(50) == "inaccuracy"

    def test_ply_zero_not_a_blunder(self) -> None:
        out = classify_game([EvalSample(0, 20, None)])
        assert out[0].classification == "book"
        assert out[0].classification not in {"blunder", "mistake", "inaccuracy"}

    def test_blundering_into_forced_mate(self) -> None:
        # Before: +50 for the mover. After: opponent has mate in 2 (+2 for
        # the side to move) -> mover's POV is -MATE_CP; loss is huge.
        out = classify_game([EvalSample(0, 50, None), EvalSample(1, None, 2)])
        assert out[1].classification == "blunder"
        assert out[1].cp_delta == 50 + MATE_CP

    def test_missed_mate_is_a_blunder(self) -> None:
        # Before: mover has mate in 1; after: opponent is +0 cp.
        out = classify_game([EvalSample(0, None, 1), EvalSample(1, 0, None)])
        assert out[1].classification == "blunder"
        assert out[1].cp_delta == MATE_CP


# ---------------------------------------------------------------------------
# Eval-graph route
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_eval_graph_emits_and_persists_classifications() -> None:
    positions = [
        (0, "fen-0", None),
        (1, "fen-1", "e4"),
        (2, "fen-2", "e5"),
        (3, "fen-3", "Nf3"),
        (4, "fen-4", "Nc6"),
    ]
    scores: dict[str, tuple[int | None, int | None]] = {
        "fen-0": (20, None),
        "fen-1": (350, None),
        "fen-2": (-220, None),
        "fen-3": (290, None),
        "fen-4": (-270, None),
    }
    pool = _FakePool(scores)
    app, settings = _migrated_app(pool)
    await _seed_positions(settings.sqlite_path, positions)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        first = await client.get("/v1/games/game-1/eval-graph", headers=AUTH)
        assert first.status_code == 200
        body = first.json()
        assert [p["ply"] for p in body] == [0, 1, 2, 3, 4]
        assert [p["classification"] for p in body] == [
            "book",
            "blunder",
            "mistake",
            "inaccuracy",
            "good",
        ]
        # Wire score_cp stays the stored side-to-move POV value.
        assert [p["score_cp"] for p in body] == [20, 350, -220, 290, -270]

        calls_after_first = len(pool.calls)
        persisted = await _read_persisted(settings.sqlite_path)
        assert [(row[0], row[1], row[2]) for row in persisted] == [
            (0, "book", 0),
            (1, "blunder", 370),
            (2, "mistake", 130),
            (3, "inaccuracy", 70),
            (4, "good", 20),
        ]

        # Cache hit: no new engine calls, same classifications.
        second = await client.get("/v1/games/game-1/eval-graph", headers=AUTH)
        assert second.status_code == 200
        assert [p["classification"] for p in second.json()] == [
            "book",
            "blunder",
            "mistake",
            "inaccuracy",
            "good",
        ]
        assert len(pool.calls) == calls_after_first


@pytest.mark.asyncio
async def test_eval_graph_rewrites_legacy_book_cache() -> None:
    """Legacy cached rows (classification 'book', cp_delta 0) are recomputed."""
    positions = [
        (0, "fen-0", None),
        (1, "fen-1", "e4"),
        (2, "fen-2", "e5"),
        (3, "fen-3", "Nf3"),
    ]
    cached = [
        (0, 0, None),
        (1, 400, None),
        (2, -250, None),
        (3, 200, None),
    ]
    scores: dict[str, tuple[int | None, int | None]] = {
        "fen-0": (0, None),
        "fen-1": (400, None),
        "fen-2": (-250, None),
        "fen-3": (200, None),
    }
    pool = _FakePool(scores)
    app, settings = _migrated_app(pool)
    await _seed_positions(settings.sqlite_path, positions, cached=cached)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/v1/games/game-1/eval-graph", headers=AUTH)
        assert r.status_code == 200
        assert [p["classification"] for p in r.json()] == ["book", "blunder", "mistake", "good"]

    # No engine call was needed: cached scores were present.
    assert pool.calls == []
    persisted = await _read_persisted(settings.sqlite_path)
    assert [(row[0], row[1], row[2]) for row in persisted] == [
        (0, "book", 0),
        (1, "blunder", 400),
        (2, "mistake", 150),
        (3, "good", 0),
    ]
    # Scores are untouched by the classifier pass.
    assert [row[3] for row in persisted] == [0, 400, -250, 200]


# ---------------------------------------------------------------------------
# Backfill helper reuses the same pass
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_backfill_classifier_updates_legacy_rows() -> None:
    from chess_coach.gateway.routes.backfill_analyses import _classify_game_analyses

    app, settings = _migrated_app(_FakePool({}))
    del app
    await _seed_positions(
        settings.sqlite_path,
        [(0, "fen-0", None), (1, "fen-1", "e4"), (2, "fen-2", "e5")],
        cached=[(0, 20, None), (1, 350, None), (2, -220, None)],
    )

    async with aiosqlite.connect(str(settings.sqlite_path)) as db:
        updated = await _classify_game_analyses(db, "game-1", 6)
        await db.commit()
        again = await _classify_game_analyses(db, "game-1", 6)
    assert updated == 2
    assert again == 0
    persisted = await _read_persisted(settings.sqlite_path)
    assert [(row[0], row[1], row[2]) for row in persisted] == [
        (0, "book", 0),
        (1, "blunder", 370),
        (2, "mistake", 130),
    ]
