"""LLM provider choice settings API (Beta-2 PR-3).

All endpoints are bearer-protected. API keys are write-only: no response ever
contains a key, prefix, length, hash, or raw provider error body.
"""
from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from chess_coach.llm_router.profiles import (
    KeyringUnavailableError,
    LLMSettingsError,
    LLMSettingsService,
)

from ..auth import require_bearer
from ..route_guard import route_guard

router = APIRouter(
    prefix="/v1/settings/llm",
    tags=["settings"],
    dependencies=[Depends(require_bearer)],
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LLMProfileUpdate(_StrictModel):
    id: str = Field(..., min_length=1, max_length=64)
    label: str | None = Field(default=None, max_length=80)
    base_url: str = Field(..., max_length=2048)
    primary_model: str = Field(..., max_length=200)
    fallback_model: str | None = Field(default=None, max_length=200)
    timeout_s: float = Field(default=60.0, ge=0.5, le=300.0)
    insecure_http: bool = False


class LLMUpdateRequest(_StrictModel):
    active_profile_id: str | None = Field(default=None, max_length=64)
    profiles: list[LLMProfileUpdate] = Field(default_factory=list)


class KeySetRequest(_StrictModel):
    api_key: str = Field(..., min_length=1)


class TestRequest(_StrictModel):
    profile_id: str | None = Field(default=None, max_length=64)


def _service(request: Request) -> LLMSettingsService:
    service = getattr(request.app.state, "llm_settings", None)
    if service is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "llm_settings_unavailable",
                "message": "LLM settings service is not ready.",
            },
        )
    return cast(LLMSettingsService, service)


def _error(exc: Exception, *, status_code: int = 422) -> JSONResponse:
    code = (
        "keyring_unavailable"
        if isinstance(exc, KeyringUnavailableError)
        else "invalid_llm_settings"
    )
    return JSONResponse(
        status_code=503 if isinstance(exc, KeyringUnavailableError) else status_code,
        content={"detail": {"code": code, "message": str(exc)}},
    )


@router.get("")
@route_guard
async def get_llm_settings(request: Request) -> dict[str, Any]:
    return _service(request).get_state()


@router.put("")
@route_guard
async def put_llm_settings(
    body: LLMUpdateRequest, request: Request
) -> Any:
    service = _service(request)
    try:
        return service.update_settings(
            active_profile_id=body.active_profile_id,
            profiles=[p.model_dump() for p in body.profiles],
        )
    except LLMSettingsError as exc:
        return _error(exc)


@router.put("/profiles/{profile_id}/key")
@route_guard
async def put_llm_key(
    profile_id: str, body: KeySetRequest, request: Request
) -> Any:
    try:
        return _service(request).set_key(profile_id, body.api_key)
    except LLMSettingsError as exc:
        return _error(exc)


@router.delete("/profiles/{profile_id}/key")
@route_guard
async def delete_llm_key(profile_id: str, request: Request) -> Any:
    try:
        return _service(request).delete_key(profile_id)
    except LLMSettingsError as exc:
        return _error(exc)


@router.post("/test")
@route_guard
async def test_llm_connection(
    body: TestRequest, request: Request
) -> Any:
    service = _service(request)
    profile_id = body.profile_id or service.get_state()["active_profile_id"]
    try:
        return await service.test_connection(profile_id)
    except LLMSettingsError as exc:
        return _error(exc)


@router.post("/profiles/{profile_id}/models")
@route_guard
async def list_llm_models(profile_id: str, request: Request) -> Any:
    try:
        return await _service(request).list_models(profile_id)
    except LLMSettingsError as exc:
        return _error(exc, status_code=502)
