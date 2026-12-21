"""PR-B1 (Beta-1) — honest narration fallback and live health probes.

Covers the three contract defects the Beta-1 handoff named, each with a
regression that fails on the pre-PR-B1 code:

1. ``POST /v1/narration/explain`` fabricates an evaluation on the synthetic
   path when the caller supplied no ``eval_cp`` (pre-fix: the placeholder
   PVLine's ``+0.00`` was rendered by the template as if Stockfish had
   spoken). Now the template says no evaluation is available.
2. ``grounded`` was a prose-prefix guess (``not narration.startswith(...)``)
   rather than what the pipeline did. ``NarrationPipeline.explain`` now
   returns a ``NarrationResult`` carrying ``source`` ("llm" | "template"),
   the route derives ``grounded`` from it, and the response exposes
   ``source`` (additive).
3. ``GET /v1/system/health`` hardcoded ``storage: "ok"`` and reported
   nothing about the engine, the LLM key, or Qdrant. It now probes storage
   (read-only SELECT 1), engine availability, LLM key presence (boolean
   only — never the key), and Qdrant configuration. ``llm`` and ``qdrant``
   are informational: they do not flip the overall rollup, because a
   key-less engine-only setup is a supported Beta-1 configuration.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
import pytest_asyncio

from chess_coach.gateway.auth import set_active_token
from chess_coach.llm_router.router import LLMUnavailableError
from chess_coach.narration.pipeline import NarrationPipeline
from chess_coach.protocol_types.analysis import AnalysisResult, PVLine, Score

VALID = "unit-test-bearer"
AUTH = {"Authorization": f"Bearer {VALID}"}
_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


@pytest.fixture(autouse=True)
def _seed_token():
    set_active_token(VALID)
    yield
    set_active_token(None)


def _analysis(cp: int = 38) -> AnalysisResult:
    return AnalysisResult(
        engine_id="stockfish",
        engine_version="18",
        fen=_FEN,
        depth_reached=12,
        multipv=1,
        settings_hash="x",
        cpu_arch="x86_64",
        thread_count=1,
        pvs=[
            PVLine(
                multipv=1,
                score=Score(kind="cp", value=cp),
                depth=12,
                moves=["e2e4", "e7e5", "g1f3"],
            )
        ],
    )


def _migrated_app():
    from chess_coach.gateway import create_app
    from chess_coach.gateway.config import GatewaySettings
    from chess_coach.storage import migrate

    settings = GatewaySettings()
    settings.qdrant_url = ":memory:"
    migrate(settings.sqlite_path, backups_dir=settings.backups_dir)
    app = create_app(settings)
    app.state.gateway.settings = settings
    return app


def _no_key_pipeline() -> NarrationPipeline:
    router = MagicMock()
    router.complete = AsyncMock(side_effect=LLMUnavailableError("no key"))
    return NarrationPipeline(router=router)


@pytest_asyncio.fixture
async def no_key_client() -> httpx.AsyncClient:
    """Real gateway: real pipeline (no LLM key), engine returning a fixed PV."""
    app = _migrated_app()
    app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
    app.state.narration_pipeline = _no_key_pipeline()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# --------------------------------------------------------------------------- #
# 1. No fabricated evaluation on the synthetic path
# --------------------------------------------------------------------------- #


class TestNoFabricatedEvaluation:
    async def test_template_without_eval_cp_does_not_claim_zero(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        r = await no_key_client.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "move_san": "e4"},
            headers=AUTH,
        )
        assert r.status_code == 200, r.text
        b = r.json()
        assert "+0.00" not in b["narration"]
        assert "centipawns" not in b["narration"]
        assert b["score_display"] == ""
        assert b["grounded"] is False
        assert b["source"] == "template"

    async def test_synthetic_with_eval_cp_reports_it(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        r = await no_key_client.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "move_san": "e4", "eval_cp": 50},
            headers=AUTH,
        )
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["score_display"] == "+0.50"
        assert b["source"] == "template"


# --------------------------------------------------------------------------- #
# 2. Template fallback keeps the engine PV; grounded comes from source
# --------------------------------------------------------------------------- #


class TestTemplateFallbackKeepsEnginePv:
    async def test_engine_path_template_keeps_pv_san_and_score(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        r = await no_key_client.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["pv_moves"] == ["e2e4", "e7e5", "g1f3"]
        assert b["pv_moves_san"] == ["e4", "e5", "Nf3"]
        assert b["score_display"] == "+0.38"
        assert b["grounded"] is False
        assert b["source"] == "template"

    async def test_llm_unavailable_exception_keeps_engine_pv(self) -> None:
        """If the pipeline itself raises (network down mid-call), the route
        must still return the PV it already computed from Stockfish."""
        app = _migrated_app()
        app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
        mock_pipeline = MagicMock(spec=NarrationPipeline)
        mock_pipeline.explain = AsyncMock(side_effect=LLMUnavailableError("down"))
        app.state.narration_pipeline = mock_pipeline
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.post(
                "/v1/narration/explain",
                json={"fen": _FEN, "depth": 12},
                headers=AUTH,
            )
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["pv_moves"] == ["e2e4", "e7e5", "g1f3"]
        assert b["score_display"] == "+0.38"
        assert b["grounded"] is False
        assert b["source"] == "template"


class TestGroundedFromSourceNotProse:
    async def test_validated_llm_output_is_grounded(self) -> None:
        app = _migrated_app()
        app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
        router = MagicMock()
        router.complete = AsyncMock(
            return_value="Try <move>e4</move> with eval <eval>+0.38</eval>."
        )
        app.state.narration_pipeline = NarrationPipeline(router=router)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.post(
                "/v1/narration/explain",
                json={"fen": _FEN, "depth": 12},
                headers=AUTH,
            )
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["source"] == "llm"
        assert b["grounded"] is True

    async def test_template_text_that_lacks_the_prefix_is_still_not_grounded(self) -> None:
        """The pre-fix code used `not narration.startswith("Stockfish...")`,
        so a template text not starting with that phrase was mislabelled
        grounded. `source` is the pipeline's own statement."""
        from chess_coach.narration.pipeline import NarrationResult

        app = _migrated_app()
        app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
        mock_pipeline = MagicMock(spec=NarrationPipeline)
        mock_pipeline.explain = AsyncMock(
            return_value=NarrationResult(
                narration="No engine evaluation is available for this position.",
                corpus_entry_id=None,
                source="template",
            )
        )
        app.state.narration_pipeline = mock_pipeline
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.post(
                "/v1/narration/explain",
                json={"fen": _FEN, "depth": 12},
                headers=AUTH,
            )
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["grounded"] is False
        assert b["source"] == "template"


# --------------------------------------------------------------------------- #
# 3. Live health probes
# --------------------------------------------------------------------------- #


class TestHealthProbes:
    async def test_health_reports_all_five_components(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        r = await no_key_client.get("/v1/system/health", headers=AUTH)
        assert r.status_code == 200, r.text
        names = {c["name"] for c in r.json()["components"]}
        assert {"gateway", "storage", "engine", "llm", "qdrant"} <= names

    async def test_storage_degraded_when_db_missing(self) -> None:
        from chess_coach.gateway import create_app
        from chess_coach.gateway.config import GatewaySettings

        settings = GatewaySettings()
        settings.qdrant_url = ":memory:"
        app = create_app(settings)  # no migrate(): DB absent
        app.state.gateway.settings = settings
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        comp = {x["name"]: x for x in r.json()["components"]}["storage"]
        assert comp["status"] == "degraded"
        assert comp["message"]

    async def test_storage_ok_when_db_migrated(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        r = await no_key_client.get("/v1/system/health", headers=AUTH)
        comp = {x["name"]: x for x in r.json()["components"]}["storage"]
        assert comp["status"] == "ok"

    async def test_engine_reports_unavailable_with_actionable_message(self) -> None:
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=False)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        comp = {x["name"]: x for x in r.json()["components"]}["engine"]
        assert comp["status"] == "degraded"
        assert "Stockfish" in comp["message"]
        assert "CHESS_COACH_STOCKFISH_PATH" in comp["message"]
        # The engine IS part of the rollup: an unavailable engine is degraded overall.
        assert r.json()["status"] == "degraded"

    async def test_engine_ok_when_pool_has_a_live_slot(self) -> None:
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        comp = {x["name"]: x for x in r.json()["components"]}["engine"]
        assert comp["status"] == "ok"
        # llm + qdrant being informational, a running engine + storage = ok.
        assert r.json()["status"] == "ok"

    async def test_llm_key_presence_is_reported_but_never_leaked(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        sentinel = "sk-or-v1-THIS-MUST-NEVER-APPEAR-IN-HEALTH"
        monkeypatch.setenv("OPENROUTER_API_KEY", sentinel)
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        assert r.status_code == 200
        assert sentinel not in r.text
        comp = {x["name"]: x for x in r.json()["components"]}["llm"]
        assert comp["status"] == "ok"

    async def test_llm_degraded_without_key_but_does_not_flip_rollup(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        body = r.json()
        comp = {x["name"]: x for x in body["components"]}["llm"]
        assert comp["status"] == "degraded"
        assert "engine-only" in comp["message"]
        # Supported Beta-1 setup: no key must not make the gateway read unhealthy.
        assert body["status"] == "ok"

    async def test_qdrant_memory_is_informational(self) -> None:
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        body = r.json()
        comp = {x["name"]: x for x in body["components"]}["qdrant"]
        assert comp["status"] == "degraded"
        assert body["status"] == "ok"
