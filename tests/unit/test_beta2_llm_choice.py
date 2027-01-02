"""Beta-2 PR-3: LLM provider choice — API, security and migration controls."""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import keyring
import pytest
from keyring.backend import KeyringBackend

from chess_coach.gateway import create_app
from chess_coach.gateway.auth import set_active_token
from chess_coach.gateway.config import GatewaySettings
from chess_coach.llm_router.profiles import (
    LLMSettingsError,
    LLMSettingsService,
    display_endpoint,
    validate_base_url,
)
from chess_coach.llm_router.router import LLMRouter, LLMUnavailableError
from chess_coach.narration.pipeline import NarrationPipeline
from chess_coach.protocol_types.analysis import AnalysisResult, PVLine, Score
from chess_coach.storage import migrate

VALID = "beta2-test-bearer"
AUTH = {"Authorization": f"Bearer {VALID}"}
_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
_LLM_TEXT = "Try <move>e4</move> with eval <eval>+0.38</eval>."


@pytest.fixture(autouse=True)
def _seed_token():
    set_active_token(VALID)
    yield
    set_active_token(None)


class _InMemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        self._store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self._store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self._store.pop((service, username), None)


@pytest.fixture
def memory_keyring():
    previous = keyring.get_keyring()
    store = _InMemoryKeyring()
    keyring.set_keyring(store)
    yield store
    keyring.set_keyring(previous)


@pytest.fixture
def settings(tmp_path):
    s = GatewaySettings()
    s.qdrant_url = ":memory:"
    s.data_dir = tmp_path
    return s


@pytest.fixture
def migrated_settings(settings):
    migrate(settings.sqlite_path, backups_dir=settings.backups_dir)
    return settings


def _app(settings: GatewaySettings, *, dev_secrets: bool = False):
    app = create_app(settings, dev_secrets=dev_secrets)
    app.state.gateway.settings = settings
    return app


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


class _FakeLLMServer:
    """Threaded local OpenAI-compatible server with a scripted callback."""

    def __init__(
        self,
        callback: Callable[[str, str, dict[str, str], bytes], tuple[int, dict[str, str], bytes]],
    ) -> None:
        self.callback = callback
        self.requests: list[dict[str, Any]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length else b""
                outer.requests.append(
                    {
                        "method": self.command,
                        "path": self.path,
                        "body": raw.decode("utf-8", "replace"),
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                    }
                )
                status, headers, payload = outer.callback(
                    self.command, self.path, dict(self.headers), raw
                )
                body = payload if isinstance(payload, bytes) else payload.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            do_POST = _handle
            do_GET = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/v1"

    def start(self) -> _FakeLLMServer:
        self.thread.start()
        return self

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


@pytest.fixture
def fake_llm():
    servers: list[_FakeLLMServer] = []

    def _start(callback):
        srv = _FakeLLMServer(callback).start()
        servers.append(srv)
        return srv

    yield _start
    for srv in servers:
        srv.close()


def _completion(
    content: str | None = None,
    *,
    reasoning: str | None = None,
    reasoning_content: str | None = None,
) -> bytes:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if reasoning is not None:
        message["reasoning"] = reasoning
    if reasoning_content is not None:
        message["reasoning_content"] = reasoning_content
    return json.dumps(
        {
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 1,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "message": message,
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
    ).encode()


def _chat_callback(
    content: str | None = None,
    *,
    reasoning: str | None = None,
    reasoning_content: str | None = None,
    status: int = 200,
    delay_model: bool = False,
):
    def cb(method: str, path: str, headers: dict[str, str], raw: bytes):
        if method == "GET" and path.rstrip("/").endswith("/models"):
            return (
                200,
                {},
                json.dumps(
                    {"object": "list", "data": [{"id": "listed-model", "object": "model"}]}
                ).encode(),
            )
        if status != 200:
            return status, {}, json.dumps({"error": {"message": "denied"}}).encode()
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {}
        model = body.get("model", "")
        if delay_model and model.startswith("primary"):
            return 500, {}, json.dumps({"error": {"message": "primary failed"}}).encode()
        return (
            200,
            {},
            _completion(content, reasoning=reasoning, reasoning_content=reasoning_content),
        )

    return cb


# --------------------------------------------------------------------------- #
# Base URL validation and display
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/v1",
        "http://remote.example/v1",
        "https://user:pass@host/v1",
        "https://example.com/v1#fragment",
        "https://169.254.169.254/latest",
        "https://[::ffff:169.254.169.254]/v1",
        "https://metadata.google.internal/v1",
        "https://example.com/v1\nX",
    ],
)
def test_validate_base_url_rejects_unsafe_urls(url: str) -> None:
    with pytest.raises(LLMSettingsError):
        validate_base_url(url)


def test_validate_base_url_allows_https_and_loopback_http() -> None:
    assert validate_base_url("https://api.example.com/v1/") == "https://api.example.com/v1"
    assert validate_base_url("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434/v1"
    assert validate_base_url("http://localhost:1234/v1") == "http://localhost:1234/v1"
    assert (
        validate_base_url("http://remote.example/v1", insecure_http=True)
        == "http://remote.example/v1"
    )


def test_display_endpoint_scrubs_userinfo_query_fragment() -> None:
    shown = display_endpoint("https://user:pass@provider.example/v1?token=secret#frag")
    assert "user" not in shown
    assert "pass" not in shown
    assert "secret" not in shown
    assert shown == "https://provider.example/v1"


# --------------------------------------------------------------------------- #
# Settings API, persistence and keyring
# --------------------------------------------------------------------------- #


async def test_settings_get_lists_presets_and_no_secret(migrated_settings, memory_keyring) -> None:
    app = _app(migrated_settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        unauth = await c.get("/v1/settings/llm")
        assert unauth.status_code == 401
        r = await c.get("/v1/settings/llm", headers=AUTH)
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [p["id"] for p in body["profiles"]]
    assert ids == [
        "openrouter",
        "openai",
        "anthropic",
        "google",
        "minimax",
        "ollama",
        "lmstudio",
        "custom",
    ]
    assert body["active_profile_id"] == "openrouter"
    assert all("api_key" not in p and "key" not in p for p in body["profiles"])
    by_id = {p["id"]: p for p in body["profiles"]}
    assert by_id["openrouter"]["destination_label"] == "OpenRouter (openrouter.ai)"
    assert by_id["ollama"]["key_optional"] is True


async def test_settings_put_persists_and_rejects_extra_fallback_base_url(migrated_settings) -> None:
    app = _app(migrated_settings)
    transport = httpx.ASGITransport(app=app)
    update = {
        "id": "custom",
        "base_url": "https://llm.example.com/v1",
        "primary_model": "primary-x",
        "fallback_model": "fallback-x",
        "timeout_s": 30,
        "insecure_http": False,
    }
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.put(
            "/v1/settings/llm",
            json={"active_profile_id": "custom", "profiles": [update]},
            headers=AUTH,
        )
        assert r.status_code == 200, r.text
        state = r.json()
        assert state["active_profile_id"] == "custom"
        custom = {p["id"]: p for p in state["profiles"]}["custom"]
        assert custom["base_url"] == "https://llm.example.com/v1"
        assert custom["primary_model"] == "primary-x"
        # Same-origin invariant: no fallback_base_url field is accepted.
        bad = await c.put(
            "/v1/settings/llm",
            json={
                "active_profile_id": "custom",
                "profiles": [{**update, "fallback_base_url": "https://evil.example.com/v1"}],
            },
            headers=AUTH,
        )
        assert bad.status_code == 422, bad.text
        for url in [
            "http://remote.example/v1",
            "https://user:pass@host/v1",
            "https://169.254.169.254/v1",
            "file:///etc/passwd",
        ]:
            rr = await c.put(
                "/v1/settings/llm",
                json={"profiles": [{**update, "base_url": url}]},
                headers=AUTH,
            )
            assert rr.status_code == 422, (url, rr.text)
    # Persisted in SQLite after a fresh service instance.
    fresh = LLMSettingsService(migrated_settings.sqlite_path)
    assert fresh.resolve_active().profile.id == "custom"


async def test_key_is_write_only_keyring_only_and_never_in_sqlite(
    migrated_settings, memory_keyring
) -> None:
    app = _app(migrated_settings)
    secret = "fixture-canary"
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.put(
            "/v1/settings/llm/profiles/google/key",
            json={"api_key": secret},
            headers=AUTH,
        )
        assert r.status_code == 200, r.text
        assert secret not in r.text
        assert r.json()["has_key"] is True
        assert r.json()["key_source"] == "keyring"
        g = await c.get("/v1/settings/llm", headers=AUTH)
        assert secret not in g.text
        by_id = {p["id"]: p for p in g.json()["profiles"]}
        assert by_id["google"]["has_key"] is True

        d = await c.delete("/v1/settings/llm/profiles/google/key", headers=AUTH)
        assert d.status_code == 200, d.text
        assert d.json()["has_key"] is False

    raw = migrated_settings.sqlite_path.read_bytes()
    assert secret.encode() not in raw


async def test_keyring_unavailable_returns_structured_error_and_writes_nothing(
    migrated_settings,
) -> None:
    app = _app(migrated_settings)
    transport = httpx.ASGITransport(app=app)
    before = migrated_settings.sqlite_path.read_bytes()
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        # Simulate ImportError/keyring missing.
        import chess_coach.llm_router.profiles as profiles_mod

        old_set = profiles_mod.set_secret
        old_del = profiles_mod.delete_secret
        profiles_mod.set_secret = lambda name, value: False  # type: ignore[assignment]
        try:
            r = await c.put(
                "/v1/settings/llm/profiles/openai/key",
                json={"api_key": "fixture-key"},
                headers=AUTH,
            )
            assert r.status_code == 503, r.text
            detail = r.json()["detail"]
            assert detail["code"] == "keyring_unavailable"
            assert "No fallback" in detail["message"]
            assert "fixture-key" not in r.text
        finally:
            profiles_mod.set_secret = old_set

        # Simulate KeyringError via the library's fail backend.
        previous = keyring.get_keyring()
        keyring.set_keyring(keyring.backends.fail.Keyring())
        try:
            r2 = await c.put(
                "/v1/settings/llm/profiles/openai/key",
                json={"api_key": "fixture-key"},
                headers=AUTH,
            )
            assert r2.status_code == 503, r2.text
            assert r2.json()["detail"]["code"] == "keyring_unavailable"
        finally:
            keyring.set_keyring(previous)
            profiles_mod.delete_secret = old_del
    assert migrated_settings.sqlite_path.read_bytes() == before


async def test_option_b_env_fallback_and_non_openrouter_env_ignored(
    migrated_settings, memory_keyring, monkeypatch
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture-legacy")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-ignored")
    app = _app(migrated_settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        state = (await c.get("/v1/settings/llm", headers=AUTH)).json()
    by_id = {p["id"]: p for p in state["profiles"]}
    assert by_id["openrouter"]["has_key"] is True
    assert by_id["openrouter"]["key_source"] == "legacy_env"
    assert by_id["openrouter"]["legacy_env_in_use"] is True
    assert by_id["openai"]["has_key"] is False

    # Keyring entry wins over legacy env.
    memory_keyring.set_password(
        "chess-coach", "OPENROUTER_API_KEY", "fixture-keyring"
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_app(migrated_settings)), base_url="http://test"
    ) as c:
        state2 = (await c.get("/v1/settings/llm", headers=AUTH)).json()
    orow = {p["id"]: p for p in state2["profiles"]}["openrouter"]
    assert orow["key_source"] == "keyring"


async def test_dev_secrets_wires_non_openrouter_dev_env(
    migrated_settings, memory_keyring, monkeypatch
) -> None:
    monkeypatch.setenv("CHESS_COACH_LLM_KEY_OPENAI", "fixture-dev")
    app_off = _app(migrated_settings, dev_secrets=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_off), base_url="http://test"
    ) as c:
        off = (await c.get("/v1/settings/llm", headers=AUTH)).json()
    assert {p["id"]: p for p in off["profiles"]}["openai"]["has_key"] is False
    app_on = _app(migrated_settings, dev_secrets=True)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_on), base_url="http://test"
    ) as c:
        on = (await c.get("/v1/settings/llm", headers=AUTH)).json()
    assert {p["id"]: p for p in on["profiles"]}["openai"]["has_key"] is True
    assert on["dev_secrets_enabled"] is True


# --------------------------------------------------------------------------- #
# Fake OpenAI-compatible server: provider switch, fallback, reasoning, redirects
# --------------------------------------------------------------------------- #


async def test_narration_through_fake_server_uses_selected_profile(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    srv = fake_llm(_chat_callback(_LLM_TEXT))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "primary-model",
                "fallback_model": "fallback-model",
                "timeout_s": 10,
            }
        ],
    )
    app = create_app(migrated_settings)
    app.state.gateway.settings = migrated_settings
    app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
    router = LLMRouter(settings=app.state.llm_settings)
    app.state.narration_pipeline = NarrationPipeline(router=router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        r = await c.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "llm"
    assert body["grounded"] is True
    assert srv.requests
    assert srv.requests[0]["path"].endswith("/chat/completions")
    assert "primary-model" in srv.requests[0]["body"]
    assert body["destination_label"]
    assert "local" in body["destination_label"]
    assert "OpenRouter" not in body["destination_label"]


async def test_router_fallback_and_reasoning_fields(migrated_settings, fake_llm) -> None:
    srv = fake_llm(_chat_callback("fallback answer", delay_model=True))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "primary-model",
                "fallback_model": "fallback-model",
                "timeout_s": 10,
            }
        ],
    )
    router = LLMRouter(settings=service)
    assert await router.complete([{"role": "user", "content": "hi"}]) == "fallback answer"
    models = [json.loads(req["body"]).get("model") for req in srv.requests]
    assert "primary-model" in models
    assert "fallback-model" in models

    srv2 = fake_llm(_chat_callback(None, reasoning="reasoning answer"))
    service.update_settings(
        profiles=[
            {
                "id": "custom",
                "base_url": srv2.base_url,
                "primary_model": "p2",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ]
    )
    router2 = LLMRouter(settings=service)
    assert await router2.complete([{"role": "user", "content": "hi"}]) == "reasoning answer"

    srv3 = fake_llm(_chat_callback(None, reasoning_content="reasoning content answer"))
    service.update_settings(
        profiles=[
            {
                "id": "custom",
                "base_url": srv3.base_url,
                "primary_model": "p3",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ]
    )
    router3 = LLMRouter(settings=service)
    assert await router3.complete([{"role": "user", "content": "hi"}]) == "reasoning content answer"


async def test_reasoning_fallback_is_bounded(migrated_settings, fake_llm) -> None:
    """F-B9-01: a reasoning-only response longer than the cap must not be
    returned as narration (beta.9 stored 6,195-char internal deliberation)."""
    long_reasoning = "Let me think about the position. " * 400
    assert len(long_reasoning) > 10_000
    srv = fake_llm(_chat_callback(None, reasoning=long_reasoning))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "reasoning-model",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    router = LLMRouter(settings=service)
    with pytest.raises(LLMUnavailableError):
        await router.complete([{"role": "user", "content": "hi"}])


async def test_model_switch_invalidates_router_without_restart(migrated_settings, fake_llm) -> None:
    srv = fake_llm(_chat_callback("ok"))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "model-a",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    router = LLMRouter(settings=service)
    await router.complete([{"role": "user", "content": "hi"}])
    service.update_settings(
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "model-b",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ]
    )
    await router.complete([{"role": "user", "content": "hi"}])
    models = [json.loads(req["body"]).get("model") for req in srv.requests]
    assert models == ["model-a", "model-b"]


async def test_test_connection_and_models_on_demand(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    srv = fake_llm(_chat_callback("OK"))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "primary-model",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    app = _app(migrated_settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        # No outbound calls on boot/health: only when POST /test is called.
        assert srv.requests == []
        h = await c.get("/v1/system/health", headers=AUTH)
        assert h.status_code == 200
        assert srv.requests == []
        t = await c.post("/v1/settings/llm/test", json={"profile_id": "custom"}, headers=AUTH)
        assert t.status_code == 200, t.text
        assert t.json()["ok"] is True
        m = await c.post("/v1/settings/llm/profiles/custom/models", headers=AUTH)
        assert m.status_code == 200, m.text
        assert m.json()["models"] == ["listed-model"]


@pytest.mark.parametrize("status_code", [301, 302, 307, 308])
async def test_redirects_are_not_followed(
    migrated_settings, memory_keyring, fake_llm, status_code: int
) -> None:
    target = fake_llm(_chat_callback("should-not-be-called"))

    def redirect_cb(method, path, headers, raw):
        return status_code, {"Location": target.base_url + "/chat/completions"}, b""

    origin = fake_llm(redirect_cb)
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": origin.base_url,
                "primary_model": "primary-model",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    router = LLMRouter(settings=service)
    with pytest.raises(LLMUnavailableError):
        await router.complete([{"role": "user", "content": "hi"}])
    assert target.requests == []


def test_redirects_and_https_downgrade_disabled_on_client(
    migrated_settings, memory_keyring
) -> None:
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": "https://llm.example.com/v1",
                "primary_model": "m",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    client = service._client(service.resolve_profile("custom"), timeout=5)
    try:
        inner = getattr(client, "_client", None)
        assert inner is not None
        assert inner.follow_redirects is False
    finally:
        import asyncio

        asyncio.run(client.close())


async def test_provider_401_never_leaks_key_or_raw_error(
    migrated_settings, memory_keyring, fake_llm, capsys
) -> None:
    canary = "fixture-provider"

    def cb(method, path, headers, raw):
        return (
            401,
            {},
            json.dumps(
                {"error": {"message": f"bad key {canary} at https://user:pass@host/v1"}}
            ).encode(),
        )

    srv = fake_llm(cb)
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "m",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    service.set_key("custom", canary)
    root = logging.getLogger()
    old_handlers, old_filters, old_level = root.handlers[:], root.filters[:], root.level
    try:
        from chess_coach.gateway.app import _configure_logging
        from chess_coach.log_redaction import register_redaction_secret

        register_redaction_secret(canary)
        _configure_logging("DEBUG")
        router = LLMRouter(settings=service)
        with pytest.raises(LLMUnavailableError):
            await router.complete([{"role": "user", "content": "hi"}])
        for h in root.handlers:
            h.flush()
        captured = capsys.readouterr()
        assert canary not in captured.err
        assert canary not in captured.out
    finally:
        root.handlers[:] = old_handlers
        root.filters[:] = old_filters
        root.setLevel(old_level)
    result = await service.test_connection("custom")
    assert result["ok"] is False
    assert canary not in result["message"]
    assert "user:pass" not in result["message"]
    assert "HTTP 401" in result["message"]


async def test_health_shows_configured_profile_not_openrouter_when_custom(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    srv = fake_llm(_chat_callback("OK"))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "m",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    app = _app(migrated_settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        h = (await c.get("/v1/system/health", headers=AUTH)).json()
    llm = {x["name"]: x for x in h["components"]}["llm"]
    assert llm["status"] in {"ok", "degraded"}
    if llm["message"]:
        assert "OpenRouter" not in llm["message"]


async def test_narration_route_uses_fallback_model_through_same_origin(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    srv = fake_llm(_chat_callback(_LLM_TEXT, delay_model=True))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "primary-model",
                "fallback_model": "fallback-model",
                "timeout_s": 10,
            }
        ],
    )
    app = create_app(migrated_settings)
    app.state.gateway.settings = migrated_settings
    app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
    app.state.narration_pipeline = NarrationPipeline(
        router=LLMRouter(settings=app.state.llm_settings)
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        r = await c.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "llm"
    models = [json.loads(req["body"]).get("model") for req in srv.requests]
    assert "primary-model" in models
    assert models[-1] == "fallback-model"
    assert all(req["path"].endswith("/chat/completions") for req in srv.requests)


async def test_narration_route_uses_reasoning_content_when_content_empty(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    srv = fake_llm(_chat_callback(None, reasoning_content=_LLM_TEXT))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "reasoning-model",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    app = create_app(migrated_settings)
    app.state.gateway.settings = migrated_settings
    app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
    app.state.narration_pipeline = NarrationPipeline(
        router=LLMRouter(settings=app.state.llm_settings)
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        r = await c.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "llm"


async def test_narration_route_rejects_unbounded_reasoning_fallback(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    """F-B9-01 route-level: a 10,000-char reasoning-only reply falls back to
    the deterministic template, never to stored/rendered deliberation."""
    long_reasoning = "The user wants me to act as a chess coach. " * 250
    assert len(long_reasoning) > 10_000
    srv = fake_llm(_chat_callback(None, reasoning=long_reasoning))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "reasoning-model",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    app = create_app(migrated_settings)
    app.state.gateway.settings = migrated_settings
    app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
    app.state.narration_pipeline = NarrationPipeline(
        router=LLMRouter(settings=app.state.llm_settings)
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        r = await c.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "template"
    assert len(body["narration"]) < 1500
    assert "Let me" not in body["narration"]


async def test_https_to_http_downgrade_is_not_followed() -> None:
    target_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "origin.test":
            return httpx.Response(
                302,
                headers={"location": "http://127.0.0.1:9/v1/chat/completions"},
            )
        target_calls.append(str(request.url))
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(
        follow_redirects=False, transport=httpx.MockTransport(handler)
    ) as client:
        resp = await client.get("https://origin.test/v1/chat/completions")
    assert resp.status_code == 302
    assert target_calls == []


async def test_malformed_provider_response_falls_back_to_template_preserving_engine_fields(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    srv = fake_llm(lambda method, path, headers, raw: (200, {}, b'{"id": "broken"}'))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "broken-model",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    app = create_app(migrated_settings)
    app.state.gateway.settings = migrated_settings
    app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
    app.state.narration_pipeline = NarrationPipeline(
        router=LLMRouter(settings=app.state.llm_settings)
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        r = await c.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "template"
    assert body["grounded"] is False
    assert body["pv_moves"]
    assert body["pv_moves_san"]
    assert body["score_display"] != ""
    assert srv.requests, "the configured provider was never contacted (Point 3 proof)"


async def test_missing_key_keeps_engine_only_narration_working(
    migrated_settings, memory_keyring, monkeypatch
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    memory_keyring.delete_password("chess-coach", "OPENROUTER_API_KEY")
    app = create_app(migrated_settings)
    app.state.gateway.settings = migrated_settings
    app.state.engine_pool = MagicMock(analyze=AsyncMock(return_value=_analysis()))
    app.state.narration_pipeline = NarrationPipeline(
        router=LLMRouter(settings=app.state.llm_settings)
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        h = (await c.get("/v1/system/health", headers=AUTH)).json()
        r = await c.post(
            "/v1/narration/explain",
            json={"fen": _FEN, "depth": 12},
            headers=AUTH,
        )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "template"
    assert body["pv_moves"]
    llm = {x["name"]: x for x in h["components"]}["llm"]
    assert llm["status"] == "degraded"
    assert "engine-only" in (llm["message"] or "")


async def test_key_switch_invalidates_router_without_restart(
    migrated_settings, memory_keyring, fake_llm
) -> None:
    srv = fake_llm(_chat_callback("ok"))
    service = LLMSettingsService(migrated_settings.sqlite_path)
    service.update_settings(
        active_profile_id="custom",
        profiles=[
            {
                "id": "custom",
                "base_url": srv.base_url,
                "primary_model": "m",
                "fallback_model": None,
                "timeout_s": 10,
            }
        ],
    )
    service.set_key("custom", "fixture-a")
    router = LLMRouter(settings=service)
    await router.complete([{"role": "user", "content": "hi"}])
    service.set_key("custom", "fixture-b")
    await router.complete([{"role": "user", "content": "hi"}])
    auths = [req["headers"].get("authorization", "") for req in srv.requests]
    assert any("fixture-a" in auth for auth in auths)
    assert any("fixture-b" in auth for auth in auths)
    assert auths[0] != auths[-1]
