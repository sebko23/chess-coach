"""Async OpenAI-compatible router for the active LLM profile.

The client is created lazily on the first ``complete()`` call so the gateway
can boot and serve engine analysis with no key configured. With an
:class:`~chess_coach.llm_router.profiles.LLMSettingsService`, the profile is
re-resolved per call and the client is rebuilt on config/key revision changes
(no restart needed). Redirects are disabled on the HTTP client.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
from typing import Any

from openai import AsyncOpenAI

from .config import (
    FALLBACK_MODEL,
    FALLBACK_TIMEOUT,
    OPENROUTER_BASE_URL,
    PRIMARY_MODEL,
    PRIMARY_TIMEOUT,
    get_api_key,
)
from .profiles import LLMSettingsService, ResolvedLLM

logger = logging.getLogger(__name__)


class LLMUnavailableError(RuntimeError):
    """Raised when no model is reachable (after all retries)."""


# Hard cap for the reasoning-field fallback: some models return only their
# internal deliberation in reasoning/reasoning_content when content is empty.
# A 6,195-char trace reached narration storage on beta.9; never forward an
# unbounded reasoning field as narration.
MAX_REASONING_FALLBACK_CHARS = 1500


class LLMRouter:
    """Completions router with primary/fallback model on one origin.

    Accepts a full ``messages`` list (OpenAI chat format) so callers
    can express multi-turn conversations, not just single system+user pairs.

    Without ``settings`` the legacy OpenRouter defaults are used (tests /
    embedded use). The gateway passes an ``LLMSettingsService`` so the
    active profile drives base URL, models, timeout and API key.
    """

    def __init__(self, settings: LLMSettingsService | None = None) -> None:
        self._settings = settings
        self._client: AsyncOpenAI | None = None
        self._cache_key: tuple[Any, ...] | None = None
        self._current_models: list[tuple[str, float]] | None = None

    async def _client_for(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout_s: float,
        cache_key: tuple[Any, ...],
    ) -> AsyncOpenAI:
        if self._client is not None and self._cache_key == cache_key:
            return self._client
        if self._client is not None:
            old = self._client
            self._client = None
            self._cache_key = None
            with contextlib.suppress(Exception):
                await old.close()
        import httpx

        http_client = httpx.AsyncClient(
            follow_redirects=False,
            timeout=httpx.Timeout(timeout_s),
        )
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_s,
            http_client=http_client,
        )
        self._cache_key = cache_key
        return self._client

    async def _resolve(self) -> ResolvedLLM | None:
        if self._settings is None:
            return None
        return self._settings.resolve_active(log_legacy=True)

    async def _get_client(self) -> AsyncOpenAI:
        if self._settings is None:
            api_key = get_api_key()
            if not api_key:
                raise LLMUnavailableError(
                    "No API key is configured for OpenRouter. Add a key in Settings -> AI / Models."
                )
            self._current_models = [
                (PRIMARY_MODEL, PRIMARY_TIMEOUT),
                (FALLBACK_MODEL, FALLBACK_TIMEOUT),
            ]
            key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
            return await self._client_for(
                api_key=api_key,
                base_url=OPENROUTER_BASE_URL,
                timeout_s=PRIMARY_TIMEOUT,
                cache_key=("legacy", key_hash),
            )
        resolved = await self._resolve()
        assert resolved is not None
        profile = resolved.profile
        if not resolved.usable_without_key:
            raise LLMUnavailableError(
                f"No API key is configured for {profile.label}. Add a key in "
                "Settings -> AI / Models."
            )
        models: list[tuple[str, float]] = [(profile.primary_model, profile.timeout_s)]
        if profile.fallback_model:
            models.append((profile.fallback_model, profile.timeout_s))
        self._current_models = models
        key = resolved.auth_key
        key_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return await self._client_for(
            api_key=key,
            base_url=profile.base_url,
            timeout_s=profile.timeout_s,
            cache_key=(
                resolved.revision,
                key_hash,
                profile.base_url,
                profile.primary_model,
                profile.fallback_model,
                profile.timeout_s,
            ),
        )

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 2000,
        temperature: float = 0.3,
    ) -> str:
        """Return the completed text, trying primary then fallback.

        Reasoning models (e.g. ``z-ai/glm-5.2``) consume the
        ``max_tokens`` budget on internal thinking and may return
        ``content=None`` with the actual answer in ``reasoning`` or
        ``reasoning_content``. We transparently fall back to the
        reasoning field and skip empty replies so the next model gets a turn.
        """
        client = await self._get_client()
        models = self._current_models or [
            (PRIMARY_MODEL, PRIMARY_TIMEOUT),
            (FALLBACK_MODEL, FALLBACK_TIMEOUT),
        ]
        for model, timeout in models:
            try:
                client.timeout = timeout
                resp = await client.chat.completions.create(
                    model=model,
                    messages=messages,  # type: ignore[arg-type]
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                choice = resp.choices[0]
                msg = choice.message
                content = (msg.content or "").strip()
                if content:
                    return content
                # Reasoning-model fallback: extract internal reasoning.
                reasoning = getattr(msg, "reasoning", None)
                if not (isinstance(reasoning, str) and reasoning.strip()):
                    alt = getattr(msg, "reasoning_content", None)
                    reasoning = alt if isinstance(alt, str) and alt.strip() else reasoning
                if isinstance(reasoning, str) and reasoning.strip():
                    cleaned_reasoning = reasoning.strip()
                    if len(cleaned_reasoning) > MAX_REASONING_FALLBACK_CHARS:
                        logger.warning(
                            "Model %s reasoning fallback ignored: %d chars exceeds %d-char cap",
                            model,
                            len(cleaned_reasoning),
                            MAX_REASONING_FALLBACK_CHARS,
                        )
                        continue
                    logger.info(
                        "Model %s returned no content; using reasoning field",
                        model,
                    )
                    return cleaned_reasoning
                logger.warning(
                    "Model %s returned empty content and no reasoning (finish_reason=%s)",
                    model,
                    getattr(choice, "finish_reason", "unknown"),
                )
            except Exception as exc:
                # Never log the raw exception string: provider errors and URLs
                # can contain arbitrary bearer tokens not matched by the sk-
                # regex. The exception class name is enough for diagnosis.
                logger.warning("Model %s failed: %s", model, type(exc).__name__)
        raise LLMUnavailableError("All models unavailable")
