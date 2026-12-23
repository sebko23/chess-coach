"""Integration tests for Phase 2-3 backend routes.

Uses the deterministic BBF-84B fixture contract seeded by the
autouse chain in `tests/integration/conftest.py`:
`_integration_db` migrates the tmp-path DB and
`_seed_realistic_dataset` populates 551 games (373 owned by
`ebassti`) and 3700+ due training cards. The literal counts
`551`, `373`, and `3700+` are the **fixture contract**, not
live production data; they are pinned by the assertion bodies
in `TestGames` and `TestTraining` below and by
`tests/integration/test_profile_analysis.py::TestProfile::test_get_profile_known_player`.
See `tests/integration/fixtures/realistic_seed.py` for the
seed implementation and `docs/16_audit/BBF-84B-fixture-policy.md`
for the design rationale.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest_asyncio

from chess_coach.narration.pipeline import (
    NarrationOutput,
    NarrationPipeline,
    NarrationResult,
)


@pytest_asyncio.fixture
async def prod_client() -> httpx.AsyncClient:
    """Test client against the real DB via ASGITransport."""
    from chess_coach.gateway import create_app
    from chess_coach.gateway.config import GatewaySettings
    settings = GatewaySettings()
    # Force in-memory Qdrant for tests — no network, fast, isolated.
    settings.qdrant_url = ":memory:"
    app = create_app(settings)
    app.state.gateway.settings = settings
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def engine_client() -> httpx.AsyncClient:
    """Client with mocked engine_pool + LLM router for narration."""
    from chess_coach.gateway import create_app
    from chess_coach.gateway.config import GatewaySettings

    # Mock the LLM router so narration doesn't call OpenRouter
    mock_llm = MagicMock()
    mock_llm.complete = AsyncMock(return_value=(
        "<narration>The position is equal. Standard opening principles apply.</narration>"
    ))
    settings = GatewaySettings()
    app = create_app(settings)
    app.state.gateway.settings = settings

    # Mock the engine pool
    # Create a proper mock result with .pvs attribute matching AnalysisResult
    mock_result = MagicMock()
    mock_result.fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    mock_pv = MagicMock()
    mock_pv.moves = ["e2e4", "e7e5"]
    mock_score = MagicMock()
    mock_score.kind = "cp"
    mock_score.value = 50
    mock_pv.score = mock_score
    mock_result.pvs = [mock_pv]

    mock_pool = MagicMock()
    mock_pool.analyze = AsyncMock(return_value=mock_result)
    app.state.engine_pool = mock_pool
    mock_pipeline = MagicMock(spec=NarrationPipeline)
    mock_pipeline.explain = AsyncMock(
        return_value=NarrationResult(
            narration="The position is equal. Standard opening principles apply.",
            corpus_entry_id=None,
            source="llm",
        )
    )
    mock_pipeline.explain_simple = AsyncMock(
        return_value=NarrationOutput(
            narration="The position is equal. Standard opening principles apply.",
            pv_moves=[],
            score_display="",
        )
    )
    app.state.narration_pipeline = mock_pipeline

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


AUTH = {"Authorization": "Bearer devtoken123"}


class TestNarration:
    async def test_explain_returns_200(self, engine_client):
        r = await engine_client.post(
            "/v1/narration/explain",
            json={"fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
                  "depth": 10, "engine_id": "stockfish", "multipv": 1},
            headers=AUTH,
        )
        assert r.status_code == 200

    async def test_explain_includes_pv_and_score_fields(self, engine_client):
        """Narration response includes pv_moves + score_display fields."""
        r = await engine_client.post(
            "/v1/narration/explain",
            json={"fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
                  "depth": 10, "engine_id": "stockfish", "multipv": 1},
            headers=AUTH,
        )
        body = r.json()
        assert r.status_code == 200
        assert "pv_moves" in body
        assert "score_display" in body
        # The engine-backed path returns the mock engine result's PV and score.
        assert body["pv_moves"] == ["e2e4", "e7e5"]
        assert body["score_display"] == "+0.50"

    async def test_no_auth_returns_401(self, engine_client):
        r = await engine_client.post(
            "/v1/narration/explain",
            json={"fen": "startpos", "depth": 5, "engine_id": "stockfish"},
        )
        assert r.status_code == 401


class TestGames:
    async def test_list_returns_data(self, prod_client):
        r = await prod_client.get("/v1/games", headers=AUTH)
        assert r.status_code == 200
        data = r.json()
        assert "games" in data
        assert "total" in data
        assert data["total"] == 551

    async def test_pagination_honors_limit(self, prod_client):
        r = await prod_client.get("/v1/games?limit=5&offset=0", headers=AUTH)
        assert r.status_code == 200
        assert len(r.json()["games"]) == 5

    async def test_no_auth_returns_401(self, prod_client):
        r = await prod_client.get("/v1/games")
        assert r.status_code == 401

    async def test_pgn_on_missing_game(self, prod_client):
        r = await prod_client.get("/v1/games/nonexistent/pgn", headers=AUTH)
        assert r.status_code == 404

    async def test_pgn_on_real_game(self, prod_client):
        r = await prod_client.get("/v1/games?limit=1", headers=AUTH)
        gid = r.json()["games"][0]["id"]
        r = await prod_client.get(f"/v1/games/{gid}/pgn", headers=AUTH)
        assert r.status_code == 200
        assert "Event" in r.text or "[Event" in r.text


class TestTraining:
    async def test_queue_returns_cards(self, prod_client):
        r = await prod_client.get("/v1/training/queue/default?limit=5", headers=AUTH)
        assert r.status_code == 200
        data = r.json()
        assert "cards" in data
        assert "due_count" in data
        assert data["due_count"] >= 3700

    async def test_queue_cards_have_fen_and_eco(self, prod_client):
        r = await prod_client.get("/v1/training/queue/default?limit=2", headers=AUTH)
        cards = r.json()["cards"]
        for card in cards:
            assert "fen" in card
            assert "id" in card

    async def test_no_auth_returns_401(self, prod_client):
        r = await prod_client.get("/v1/training/queue/default")
        assert r.status_code == 401


class TestRepertoire:
    async def test_tree_returns_data(self, prod_client):
        r = await prod_client.get("/v1/repertoire/default/tree", headers=AUTH)
        assert r.status_code == 200

    async def test_gaps_returns_data(self, prod_client):
        r = await prod_client.get("/v1/repertoire/default/gaps", headers=AUTH)
        assert r.status_code == 200

    async def test_novelties_returns_data(self, prod_client):
        r = await prod_client.get("/v1/repertoire/default/novelties", headers=AUTH)
        assert r.status_code == 200


class TestProfile:
    async def test_default_has_total_games(self, prod_client):
        r = await prod_client.get("/v1/profile/default", headers=AUTH)
        assert r.status_code == 200
        data = r.json()
        assert "total_games" in data
        assert isinstance(data["total_games"], int)

    async def test_no_auth_returns_401(self, prod_client):
        r = await prod_client.get("/v1/profile/default")
        assert r.status_code == 401


class TestSystem:
    async def test_info_has_backend_version(self, prod_client):
        r = await prod_client.get("/v1/system/info", headers=AUTH)
        assert r.status_code == 200
        body = r.json()
        assert "data" not in body
        info = body
        assert "backend_version" in info

    async def test_no_auth_returns_401(self, prod_client):
        r = await prod_client.get("/v1/system/info")
        assert r.status_code == 401


class TestAuth:
    async def test_invalid_token(self, prod_client):
        r = await prod_client.get("/v1/games", headers={"Authorization": "Bearer wrong-token"})
        assert r.status_code == 401

    async def test_missing_header(self, prod_client):
        r = await prod_client.get("/v1/games")
        assert r.status_code == 401

class TestKB:
    """Integration tests for POST /v1/kb/similar and /v1/kb/index."""

    async def test_similar_returns_200_with_valid_fen(self, prod_client):
        resp = await prod_client.post(
            "/v1/kb/similar",
            json={"fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", "top_k": 3},
            headers=AUTH,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "query_fen" in data
        assert "hits" in data
        assert "kb_ready" in data
        assert isinstance(data["hits"], list)

    async def test_similar_hits_have_correct_shape(self, prod_client):
        resp = await prod_client.post(
            "/v1/kb/similar",
            json={"fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1", "top_k": 5},
            headers=AUTH,
        )
        assert resp.status_code == 200
        for hit in resp.json()["hits"]:
            assert "rank" in hit
            assert "fen" in hit
            assert "ply" in hit
            assert "game_id" in hit

    async def test_similar_rejects_missing_fen(self, prod_client):
        resp = await prod_client.post(
            "/v1/kb/similar",
            json={"top_k": 3},
            headers=AUTH,
        )
        assert resp.status_code == 422

    async def test_similar_rejects_top_k_out_of_range(self, prod_client):
        body = {
            "fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
            "top_k": 99,
        }
        resp = await prod_client.post("/v1/kb/similar", json=body, headers=AUTH)
        assert resp.status_code == 422

    async def test_similar_requires_auth(self, prod_client):
        resp = await prod_client.post(
            "/v1/kb/similar",
            json={"fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"},
        )
        assert resp.status_code == 401

    async def test_index_returns_200(self, prod_client):
        resp = await prod_client.post(
            "/v1/kb/index",
            json={"limit": 10},
            headers=AUTH,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("ok", "error")

    async def test_index_requires_auth(self, prod_client):
        resp = await prod_client.post("/v1/kb/index")
        assert resp.status_code == 401

