"""CORS preflight coverage for the browser origins that call the gateway.

The installed Windows Tauri webview runs from ``http://tauri.localhost``; if
that origin is not allowed by CORSMiddleware, every fetch (health, games,
narration) rejects with "Failed to fetch" even though the sidecar is up.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from chess_coach.gateway.app import create_app
from chess_coach.gateway.config import GatewaySettings


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(GatewaySettings(data_dir=str(tmp_path))))


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:1420",
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
    ],
)
def test_tauri_and_dev_origins_pass_preflight(client: TestClient, origin: str) -> None:
    resp = client.options(
        "/v1/system/health",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers.get("access-control-allow-origin") == origin
    allowed_headers = (resp.headers.get("access-control-allow-headers") or "").lower()
    assert "authorization" in allowed_headers


def test_unknown_origin_is_rejected(client: TestClient) -> None:
    resp = client.options(
        "/v1/system/health",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert resp.status_code == 400
    assert resp.headers.get("access-control-allow-origin") is None
