"""Unit tests for engine + analysis routes (mock pool)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from chess_coach.engine_orch.pool import EnginePool, EngineSpec
from chess_coach.gateway.app import create_app
from chess_coach.gateway.auth import set_active_token
from chess_coach.gateway.config import GatewaySettings
from chess_coach.testkit.mock_uci import MockUCIEngine


@pytest.fixture
def app_with_mock():
    """Create an app with a mock engine pool and auth disabled for tests."""
    set_active_token(None)
    settings = GatewaySettings(data_dir="/tmp/test_engine_" + str(id(object())))
    app = create_app(settings)
    mock = MockUCIEngine()
    app.state.engine_pool = EnginePool([
        EngineSpec(engine_id="stockfish", path="/mock/stockfish"),
        EngineSpec(engine_id="sf", path="/mock/stockfish"),
    ])

    async def mock_acquire(spec, slot, options):
        # BBF-65.5: match the production EnginePool._acquire signature
        # (services/chess_coach/engine_orch/pool.py:327 -- BBF-36 added slot).
        # slot is unused by the mock but must be accepted so the bound method
        # matches the real _acquire call arity.
        await mock.start(options=options)
        return mock

    async def mock_release(engine, engine_id, slot):
        # BBF-65.5: match EnginePool._release signature
        # (services/chess_coach/engine_orch/pool.py:396 -- BBF-36 added slot).
        pass

    async def _engine_info_async(engine_id):
        if engine_id not in ("stockfish", "sf"):
            raise ValueError(f"Unknown engine: {engine_id}")
        return {
            "engine_id": engine_id,
            "name": "Mock Engine 1.0",
            "version": "1.0",
            "path": "/mock/stockfish",
            "state": "ready",
            "capabilities": [],
        }

    app.state.engine_pool._acquire = mock_acquire
    app.state.engine_pool._release = mock_release
    app.state.engine_pool.engine_info = _engine_info_async
    # Phase 8 BBF-2 Bug B fixture fix: Fix 3 Part B added
    # require_engine_available() as a 503 gate before _acquire() is
    # reached, so the existing _acquire/_release/engine_info mocks
    # are no longer enough to mock the pool from these tests' point
    # of view. is_available() now also needs a mock that mirrors
    # what it stands in for: "these two are registered and running."
    # Without this, the real (un-mocked) is_available() reads empty
    # slot state and returns False for every engine_id, including
    # the two the fixture explicitly registers, causing every route
    # in TestEngineRoutes to return 503.
    app.state.engine_pool.is_available = lambda engine_id: engine_id in ("stockfish", "sf")
    return app


@pytest.fixture
def client(app_with_mock):
    return TestClient(app_with_mock)


class TestEngineRoutes:
    def test_get_engine_info(self, client):
        resp = client.get("/v1/engines/stockfish")
        assert resp.status_code == 200
        info = resp.json()
        assert "data" not in info
        assert info["engine_id"] == "stockfish"

    def test_get_engine_info_not_found(self, client):
        resp = client.get("/v1/engines/nonexistent")
        assert resp.status_code == 404

    def test_analyze_returns_pvs(self, client):
        body = {
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "depth": 10,
            "multipv": 1,
        }
        resp = client.post("/v1/engines/stockfish/analyze", json=body)
        assert resp.status_code == 200
        data = resp.json()
        assert "data" not in data
        assert "pvs" in data
        assert len(data["pvs"]) >= 1

    def test_analysis_shortcut_route(self, client):
        body = {
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "depth": 10,
        }
        resp = client.post("/v1/analysis/positions", json=body)
        assert resp.status_code == 200
        data = resp.json()
        assert "data" not in data
        assert data["engine_id"] == "stockfish"

    def test_analyze_unknown_engine(self, client):
        body = {
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        }
        resp = client.post("/v1/engines/nonexistent/analyze", json=body)
        assert resp.status_code == 404
