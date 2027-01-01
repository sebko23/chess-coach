"""PR-B1 (Beta-1) — honest narration fallback and live health probes.

Test provenance (PR #253 review blocker 3). Every test carries one
category in its docstring. The categories were verified by replaying
this file against the pre-PR-B1 base
(225db2c48bcf05146733160de4c1eeeb6e7d9325) with JUnit classification:

* ``pre-fix regression`` — fails on the base at the behavioral assertion.
* ``positive control`` — passes on the base already; guards behaviour
  that must not regress.
* ``new-API guard`` — collects and executes on the base, then fails there
  because the required new API surface is absent: the additive ``source``
  response field, or the Qdrant HTTP probe (``_check_qdrant`` and the
  module's ``httpx`` client). It is NOT claimed to be a pre-fix regression.

Measured base outcome of this file (JUnit classification, base
225db2c48bcf05146733160de4c1eeeb6e7d9325, 24 collected): 19 failed,
5 passed — 13/13 pre-fix regressions fail, 5/5 positive controls pass,
6/6 new-API guards fail. Every positive control asserts only fields that
the base response also carries (top-level ``status``, not the per-component
list), so the pass/fail split does not depend on the new response shape.

Behavioural defects covered:

1. No engine evaluation present (synthetic path, no ``eval_cp``). With no
   evaluation there is nothing to validate prose against, so the pipeline
   must not ask the LLM at all: it returns the deterministic template
   (``source="template"``). Any wording — "The evaluation is +9.99",
   "The engine prefers e4.", "White is slightly better." — then cannot
   become ``source="llm"`` / ``grounded=True``. (Before this PR the
   template rendered the placeholder PVLine's ``+0.00`` as an engine
   verdict, and the LLM path accepted any prose.)
2. ``grounded`` was a prose-prefix guess (``not narration.startswith(...)``)
   rather than the pipeline's own statement. ``NarrationPipeline.explain``
   now returns ``NarrationResult`` carrying ``source`` ("llm" | "template");
   the route derives ``grounded`` from it.
3. ``GET /v1/system/health`` hardcoded ``storage: "ok"`` and reported
   nothing about the engine, the LLM key, or Qdrant. It now probes
   storage (read-only SELECT 1), engine availability, LLM key presence
   (boolean only), and Qdrant with a bounded live ``/healthz`` request.
   Only ``200 <= status < 300`` is healthy; a configured URL's userinfo
   is never echoed in a message.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
import pytest_asyncio

from chess_coach.gateway.auth import set_active_token
from chess_coach.llm_router.router import LLMUnavailableError
from chess_coach.narration.pipeline import NarrationPipeline
from chess_coach.narration.validator import validate_citations
from chess_coach.protocol_types.analysis import AnalysisResult, PVLine, Score

VALID = "unit-test-bearer"
AUTH = {"Authorization": f"Bearer {VALID}"}
_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
_TEMPLATE_NO_EVAL = "Narration unavailable: no engine evaluation was supplied with this request."

# Untagged statements an LLM could produce that assert a result, an
# advantage, a preferred move or a score. None of them may survive the
# no-evaluation path.
FALSE_CLAIM_PARAPHRASES = (
    "The evaluation is +9.99 and e2e4 is best.",
    "The engine prefers e4.",
    "White is slightly better.",
    "White is favored.",
    "The position is clearly better for White.",
    "White has a winning advantage.",
    "Mate in 3 for White.",
    "Stockfish rates this as clearly better for Black.",
)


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


def _placeholder_analysis() -> AnalysisResult:
    """The route-facing synthetic AnalysisResult (no engine evaluation)."""
    return AnalysisResult(
        engine_id="user-request",
        engine_version="n/a",
        fen=_FEN,
        depth_reached=1,
        multipv=1,
        settings_hash="",
        cpu_arch="unknown",
        thread_count=1,
        pvs=[
            PVLine(
                multipv=1,
                score=Score(kind="cp", value=0),
                depth=1,
                moves=[],
                nodes=None,
                time_ms=None,
                nps=None,
            )
        ],
    )


class _Outcome:
    """Dual-contract pipeline result: 2-tuple on the base, attributes at head.

    Lets one route-level test exercise both revisions without importing
    the new ``NarrationResult`` type.
    """

    def __init__(self, narration: str, corpus_entry_id: str | None = None,
                 source: str = "llm") -> None:
        self.narration = narration
        self.corpus_entry_id = corpus_entry_id
        self.source = source

    def __iter__(self):
        return iter((self.narration, self.corpus_entry_id))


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


def _patch_qdrant_http(monkeypatch: pytest.MonkeyPatch, handler) -> object:
    """Replace the system module's httpx with one routing through ``handler``."""
    from chess_coach.gateway.routes import system as system_mod

    real_client = httpx.AsyncClient

    def _fake_client(**kwargs: object) -> httpx.AsyncClient:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(**kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(
        system_mod,
        "httpx",
        SimpleNamespace(
            AsyncClient=_fake_client,
            HTTPError=httpx.HTTPError,
            InvalidURL=httpx.InvalidURL,
        ),
    )
    return system_mod


# --------------------------------------------------------------------------- #
# 1. No fabricated evaluation on the evaluation-less path
# --------------------------------------------------------------------------- #


class TestNoFabricatedEvaluation:
    async def test_template_without_eval_cp_does_not_claim_zero(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        """pre-fix regression — base renders the placeholder +0.00."""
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

    async def test_no_eval_path_never_consults_the_llm(self) -> None:
        """pre-fix regression — base asked the LLM and returned its prose.

        Structural contract: with no engine evaluation there is nothing to
        validate a claim against, so the pipeline does not call the model
        at all. Every false-claim paraphrase must come back as the
        deterministic template with source "template".
        """
        for paraphrase in FALSE_CLAIM_PARAPHRASES:
            router = MagicMock()
            router.complete = AsyncMock(return_value=paraphrase)
            pipeline = NarrationPipeline(router=router)
            out = await pipeline.explain_simple(fen=_FEN, eval_cp=None)
            assert router.complete.await_count == 0, (
                f"LLM consulted with no evaluation for {paraphrase!r}"
            )
            assert out.source == "template"
            assert out.narration == _TEMPLATE_NO_EVAL
            assert paraphrase not in out.narration

    async def test_route_no_eval_never_returns_model_claim(self) -> None:
        """pre-fix regression — base returned the LLM's claim as grounded."""
        for paraphrase in ("The evaluation is +9.99 and e2e4 is best.",
                           "The engine prefers e4.",
                           "White is slightly better."):
            app = _migrated_app()
            app.state.engine_pool = MagicMock(
                analyze=AsyncMock(return_value=_analysis())
            )
            router = MagicMock()
            router.complete = AsyncMock(return_value=paraphrase)
            app.state.narration_pipeline = NarrationPipeline(router=router)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test"
            ) as c:
                r = await c.post(
                    "/v1/narration/explain",
                    json={"fen": _FEN, "move_san": "e4"},
                    headers=AUTH,
                )
            assert r.status_code == 200, r.text
            b = r.json()
            assert paraphrase not in b["narration"], paraphrase
            assert b["grounded"] is False, paraphrase
            assert b["score_display"] == ""

    def test_tagged_eval_still_rejected_without_eval(self) -> None:
        """positive control — base already rejected the out-of-tolerance tag."""
        vr = validate_citations(
            "The eval is <eval>+9.99</eval>.",
            _placeholder_analysis(),
            grounding_match=None,
        )
        assert not vr.valid
        assert vr.missing_evals == ["+9.99"]

    async def test_synthetic_with_eval_cp_reports_it(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        """positive control — a caller-supplied eval_cp is still displayed."""
        r = await no_key_client.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "move_san": "e4", "eval_cp": 50},
            headers=AUTH,
        )
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["score_display"] == "+0.50"

    async def test_practice_shape_with_eval_cp_reaches_router(self) -> None:
        """The PracticePanel body with eval_cp must reach the LLM router."""
        app = _migrated_app()
        app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
        router = MagicMock()
        router.complete = AsyncMock(return_value="Stockfish sees an equal position.")
        app.state.narration_pipeline = NarrationPipeline(router=router)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as c:
            r = await c.post(
                "/v1/narration/explain",
                json={
                    "fen": _FEN,
                    "move_san": "e4",
                    "eval_cp": 20,
                    "game_phase": "opening",
                    "context": (
                        "Blunder review: the user played e4 but the correct "
                        "move was d4. Explain why the played move was a mistake."
                    ),
                },
                headers=AUTH,
            )
        assert r.status_code == 200, r.text
        assert router.complete.await_count == 1

    async def test_practice_shape_without_eval_cp_skips_router(self) -> None:
        """Negative control: the same Practice body without eval_cp stays local."""
        app = _migrated_app()
        app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
        router = MagicMock()
        router.complete = AsyncMock(return_value="Should never be called.")
        app.state.narration_pipeline = NarrationPipeline(router=router)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as c:
            r = await c.post(
                "/v1/narration/explain",
                json={
                    "fen": _FEN,
                    "move_san": "e4",
                    "game_phase": "opening",
                    "context": (
                        "Blunder review: the user played e4 but the correct "
                        "move was d4. Explain why the played move was a mistake."
                    ),
                },
                headers=AUTH,
            )
        assert r.status_code == 200, r.text
        assert router.complete.await_count == 0
        assert r.json()["source"] == "template"


# --------------------------------------------------------------------------- #
# 2. Template fallback keeps the engine PV; grounded comes from pipeline state
# --------------------------------------------------------------------------- #


class TestTemplateFallbackKeepsEnginePv:
    async def test_engine_path_template_keeps_pv_san_and_score(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        """positive control — base already kept PV/SAN/score on this path."""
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

    async def test_llm_unavailable_exception_keeps_engine_pv(self) -> None:
        """pre-fix regression — base returned pv_moves=[] when explain raised."""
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


class TestGroundedFromPipelineState:
    async def test_template_text_that_lacks_the_prefix_is_still_not_grounded(
        self,
    ) -> None:
        """pre-fix regression — base guessed grounded from the prose prefix.

        A template output that does not start with "Stockfish evaluates
        this position as" was labelled grounded=True pre-fix. The route
        must take grounded from the pipeline's stated source.
        """
        app = _migrated_app()
        app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
        mock_pipeline = MagicMock(spec=NarrationPipeline)
        mock_pipeline.explain = AsyncMock(
            return_value=_Outcome(
                "Narration unavailable: no engine evaluation was supplied with this request.",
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
        assert r.json()["grounded"] is False

    async def test_validated_llm_output_is_grounded(self) -> None:
        """positive control — base already classified valid LLM text grounded."""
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
        assert b["grounded"] is True
        assert "e4" in b["narration"]


class TestAdditiveSourceField:
    """new-API guard — `source` does not exist on base; NOT a pre-fix claim."""

    async def test_response_exposes_source(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        r = await no_key_client.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
        assert r.status_code == 200, r.text
        assert r.json()["source"] == "template"

    async def test_llm_output_reports_llm_source(self) -> None:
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
        assert r.json()["source"] == "llm"


# --------------------------------------------------------------------------- #
# 3. Live health probes
# --------------------------------------------------------------------------- #


class TestHealthProbes:
    async def test_health_reports_all_five_components(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        """pre-fix regression — base reported only gateway/storage."""
        r = await no_key_client.get("/v1/system/health", headers=AUTH)
        assert r.status_code == 200, r.text
        names = {c["name"] for c in r.json()["components"]}
        expected = {"gateway", "storage", "engine", "llm", "qdrant"}
        assert expected <= names, (
            f"health must report {sorted(expected)}; got {sorted(names)}"
        )

    async def test_storage_degraded_when_db_missing(self) -> None:
        """pre-fix regression — base hardcoded storage ok."""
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
        assert comp["status"] == "degraded", (
            "a missing SQLite DB must not be reported healthy"
        )
        assert comp["message"]

    async def test_health_overall_ok_with_migrated_db(
        self, no_key_client: httpx.AsyncClient,
    ) -> None:
        """positive control — base already reported overall ok here.

        Asserts the top-level rollup only, not the per-component list, so
        it holds on base and head regardless of response shape: a migrated
        SQLite DB plus a live engine pool and no LLM key reads ``ok``.
        """
        r = await no_key_client.get("/v1/system/health", headers=AUTH)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "ok"

    async def test_engine_reports_unavailable_with_actionable_message(self) -> None:
        """pre-fix regression — base had no engine component."""
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=False)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        by_name = {x["name"]: x for x in r.json()["components"]}
        assert "engine" in by_name, "health must report an engine component"
        comp = by_name["engine"]
        assert comp["status"] == "degraded"
        assert "Stockfish" in comp["message"]
        assert "CHESS_COACH_STOCKFISH_PATH" in comp["message"]
        assert r.json()["status"] == "degraded"

    async def test_engine_ok_when_pool_has_a_live_slot(self) -> None:
        """pre-fix regression — engine component must report ok when available."""
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        by_name = {x["name"]: x for x in r.json()["components"]}
        assert "engine" in by_name, "health must report an engine component"
        comp = by_name["engine"]
        assert comp["status"] == "ok"
        assert r.json()["status"] == "ok"

    async def test_llm_key_presence_is_reported_but_never_leaked(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """pre-fix regression — llm component absent on base."""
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
        by_name = {x["name"]: x for x in r.json()["components"]}
        assert "llm" in by_name, "health must report an llm component"
        assert by_name["llm"]["status"] == "ok"

    async def test_llm_degraded_without_key_but_does_not_flip_rollup(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """pre-fix regression — llm status must be reported as degraded."""
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        body = r.json()
        by_name = {x["name"]: x for x in body["components"]}
        assert "llm" in by_name, "health must report an llm component"
        comp = by_name["llm"]
        assert comp["status"] == "degraded"
        assert "engine-only" in comp["message"]
        assert body["status"] == "ok"

    async def test_qdrant_memory_is_informational(self) -> None:
        """pre-fix regression — qdrant component absent on base."""
        app = _migrated_app()
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        body = r.json()
        by_name = {x["name"]: x for x in body["components"]}
        assert "qdrant" in by_name, "health must report a qdrant component"
        assert by_name["qdrant"]["status"] == "degraded"
        assert body["status"] == "ok"

    async def test_qdrant_unreachable_is_not_healthy(self) -> None:
        """pre-fix regression — blocker 2: unreachable URL read as healthy.

        Port 1 on loopback refuses immediately, so this is a real
        transport failure, not a slow DNS timeout.
        """
        from chess_coach.gateway import create_app
        from chess_coach.gateway.config import GatewaySettings
        from chess_coach.storage import migrate

        settings = GatewaySettings()
        settings.qdrant_url = "http://127.0.0.1:1/definitely-not-running"
        migrate(settings.sqlite_path, backups_dir=settings.backups_dir)
        app = create_app(settings)
        app.state.gateway.settings = settings
        pool = MagicMock()
        pool.is_available = MagicMock(return_value=True)
        app.state.engine_pool = pool
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/v1/system/health", headers=AUTH)
        body = r.json()
        by_name = {x["name"]: x for x in body["components"]}
        assert "qdrant" in by_name, "health must report a qdrant component"
        comp = by_name["qdrant"]
        assert comp["status"] == "unhealthy", (
            "an unreachable Qdrant URL must not be reported healthy"
        )
        assert "unreachable" in (comp["message"] or "")
        # informational: a dead vector store does not flip the keyless rollup
        assert body["status"] == "ok"

    async def test_qdrant_reachable_reports_ok(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """new-API guard — the base system module has no HTTP client."""
        seen: list[str] = []

        def _handler(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            return httpx.Response(200, json={"status": "ok"})

        system_mod = _patch_qdrant_http(monkeypatch, _handler)
        status, message = await system_mod._check_qdrant("http://qdrant.local:6333")
        assert status == "ok"
        assert message is None
        assert seen == ["http://qdrant.local:6333/healthz"]

    async def test_qdrant_only_2xx_is_healthy(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """new-API guard — status handling only exists in the new probe."""
        for code in (200, 204):
            system_mod = _patch_qdrant_http(
                monkeypatch, lambda req, c=code: httpx.Response(c, json={})
            )
            status, _ = await system_mod._check_qdrant("http://qdrant.local:6333")
            assert status == "ok", f"HTTP {code} should be ok"
        for code in (302, 304, 400, 500):
            system_mod = _patch_qdrant_http(
                monkeypatch, lambda req, c=code: httpx.Response(c, json={})
            )
            status, message = await system_mod._check_qdrant("http://qdrant.local:6333")
            assert status == "unhealthy", f"HTTP {code} must not read as healthy"
            assert f"HTTP {code}" in (message or "")

    async def test_qdrant_timeout_is_unhealthy(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """new-API guard — the base system module has no HTTP client."""

        def _raise_timeout(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=request)

        system_mod = _patch_qdrant_http(monkeypatch, _raise_timeout)
        status, message = await system_mod._check_qdrant("http://qdrant.local:6333")
        assert status == "unhealthy"
        assert "ReadTimeout" in (message or "")

    async def test_qdrant_credential_url_is_not_echoed(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """new-API guard — the base system module has no HTTP client."""
        sentinel = "password-SENTINEL-MUST-NOT-LEAK"

        def _raise_connect(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        system_mod = _patch_qdrant_http(monkeypatch, _raise_connect)
        url = f"http://user:{sentinel}@127.0.0.1:1/"
        status, message = await system_mod._check_qdrant(url)
        assert status == "unhealthy"
        assert sentinel not in (message or "")
        assert "user" not in (message or "")
        assert "127.0.0.1:1" in (message or "")
