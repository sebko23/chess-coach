"""LLM provider presets, validation, and per-profile settings.

Beta-2 PR-3 design (docs/16_audit/BBF-BETA2-LLM-CHOICE-2027-01-01.md):

* one ``openai_compatible`` adapter over the existing ``openai`` dependency;
* built-in presets stay in code, SQLite holds user overrides + the custom
  profile, and the active profile id lives in ``app_settings``;
* API keys live ONLY in the OS keyring via :mod:`chess_coach.keychain`;
  SQLite never stores keys, prefixes, lengths, or hashes;
* primary and fallback models share one profile/base_url, so there is no
  cross-provider fallback path;
* Option B: the legacy ``OPENROUTER_API_KEY`` environment variable fills the
  openrouter preset only when no keyring entry exists (warning + UI hint);
  non-OpenRouter environment fallbacks are ignored unless ``--dev-secrets``
  is enabled (dev-only ``CHESS_COACH_LLM_KEY_<PROFILE>`` variables).
"""

from __future__ import annotations

import contextlib
import ipaddress
import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from chess_coach.keychain import delete_secret, get_secret, set_secret
from chess_coach.log_redaction import register_redaction_secret

logger = logging.getLogger(__name__)

OPENROUTER_KEY_RING_REF = "OPENROUTER_API_KEY"
CUSTOM_PROFILE_ID = "custom"


class LLMSettingsError(ValueError):
    """Validation or settings error surfaced as a 4xx/5xx by the routes."""


class KeyringUnavailableError(LLMSettingsError):
    """The OS keyring refused a write/delete; no key was stored/changed."""


@dataclass(frozen=True, slots=True)
class Preset:
    id: str
    label: str
    base_url: str
    primary_model: str
    fallback_model: str | None
    timeout_s: float = 60.0
    key_optional: bool = False
    suggested_models: tuple[str, ...] = ()


PRESETS: dict[str, Preset] = {
    "openrouter": Preset(
        id="openrouter",
        label="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        primary_model="z-ai/glm-5.2",
        fallback_model="z-ai/glm-4.5-air",
        suggested_models=("z-ai/glm-5.2", "z-ai/glm-4.5-air"),
    ),
    "openai": Preset(
        id="openai",
        label="OpenAI",
        base_url="https://api.openai.com/v1",
        primary_model="gpt-4o-mini",
        fallback_model="gpt-4o",
        suggested_models=("gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"),
    ),
    "anthropic": Preset(
        id="anthropic",
        label="Anthropic (Claude)",
        base_url="https://api.anthropic.com/v1/",
        primary_model="claude-sonnet-4-5",
        fallback_model="claude-haiku-4-5",
        suggested_models=("claude-sonnet-4-5", "claude-haiku-4-5", "claude-opus-4-5"),
    ),
    "google": Preset(
        id="google",
        label="Google Gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        primary_model="gemini-2.5-flash",
        fallback_model="gemini-2.5-pro",
        suggested_models=("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite"),
    ),
    "minimax": Preset(
        id="minimax",
        label="MiniMax",
        base_url="https://api.minimax.io/v1",
        primary_model="MiniMax-M4",
        fallback_model="MiniMax-M4-Flash",
        suggested_models=("MiniMax-M4", "MiniMax-M4-Flash", "MiniMax-Text-01"),
    ),
    "ollama": Preset(
        id="ollama",
        label="Ollama (local)",
        base_url="http://localhost:11434/v1",
        primary_model="llama3.2",
        fallback_model=None,
        key_optional=True,
        suggested_models=("llama3.2", "qwen2.5:7b", "mistral"),
    ),
    "lmstudio": Preset(
        id="lmstudio",
        label="LM Studio (local)",
        base_url="http://localhost:1234/v1",
        primary_model="local-model",
        fallback_model=None,
        key_optional=True,
        suggested_models=("local-model",),
    ),
    CUSTOM_PROFILE_ID: Preset(
        id=CUSTOM_PROFILE_ID,
        label="Custom OpenAI-compatible",
        base_url="",
        primary_model="",
        fallback_model=None,
        suggested_models=(),
    ),
}

PRESET_ORDER: tuple[str, ...] = (
    "openrouter",
    "openai",
    "anthropic",
    "google",
    "minimax",
    "ollama",
    "lmstudio",
    CUSTOM_PROFILE_ID,
)


@dataclass(frozen=True, slots=True)
class LLMProfile:
    id: str
    label: str
    kind: str
    base_url: str
    api_key_ref: str
    primary_model: str
    fallback_model: str | None
    timeout_s: float
    insecure_http: bool
    is_preset: bool
    key_optional: bool
    suggested_models: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ResolvedLLM:
    profile: LLMProfile
    api_key: str | None
    key_source: str
    destination_label: str
    revision: int

    @property
    def usable_without_key(self) -> bool:
        if self.api_key:
            return True
        return self.profile.key_optional or is_loopback_url(self.profile.base_url)

    @property
    def auth_key(self) -> str:
        return self.api_key or ("local-no-key" if self.usable_without_key else "")


def _canonical_api_key_ref(profile_id: str) -> str:
    if profile_id == "openrouter":
        return OPENROUTER_KEY_RING_REF
    return f"llm_key:{profile_id}"


def validate_base_url(
    url: str,
    *,
    insecure_http: bool = False,
    preset_local: bool = False,
) -> str:
    """Validate an OpenAI-compatible base URL.

    Rules: http(s) only; no userinfo, fragment, control characters or
    whitespace; host required; https required for remote hosts unless the
    caller explicitly opts into ``insecure_http``; link-local/metadata hosts
    rejected; ``http://`` loopback is allowed for local presets and custom
    local servers.
    """
    if not isinstance(url, str):
        raise LLMSettingsError("Base URL must be a string.")
    candidate = url.strip()
    if not candidate:
        raise LLMSettingsError("Base URL is required.")
    if len(candidate) > 2048:
        raise LLMSettingsError("Base URL is too long.")
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in candidate):
        raise LLMSettingsError("Base URL contains control characters or whitespace.")
    try:
        parts = urlsplit(candidate)
        hostname = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise LLMSettingsError("Base URL is not a valid URL.") from exc
    if parts.scheme not in {"http", "https"}:
        raise LLMSettingsError("Base URL must use https:// (or http:// for a local server).")
    if not hostname:
        raise LLMSettingsError("Base URL must include a host.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise LLMSettingsError("Base URL must not contain userinfo credentials.")
    if parts.fragment:
        raise LLMSettingsError("Base URL must not contain a fragment.")
    host = hostname.lower()
    if host in {"metadata.google.internal", "metadata"}:
        raise LLMSettingsError("Base URL targets a cloud metadata host.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (ip.is_link_local or ip.is_unspecified):
        raise LLMSettingsError("Base URL targets a link-local or unspecified address.")
    loopback = is_loopback_host(host)
    if parts.scheme == "http" and not loopback and not insecure_http and not preset_local:
        raise LLMSettingsError(
            "Remote providers require https://. Enable insecure HTTP only for a "
            "local or explicitly trusted custom endpoint."
        )
    if port is not None and not (1 <= port <= 65535):
        raise LLMSettingsError("Base URL port is out of range.")
    return candidate.rstrip("/")


def is_loopback_host(host: str) -> bool:
    host = host.strip("[]").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_loopback_url(url: str) -> bool:
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return False
    return bool(host and is_loopback_host(host))


def display_endpoint(url: str) -> str:
    """Return a scrubbed endpoint safe for logs/UI (no userinfo/query/fragment)."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if not host:
            return "(invalid endpoint)"
        try:
            port = parts.port
        except ValueError:
            port = None
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        netloc = f"{host}:{port}" if port else host
        path = parts.path.rstrip("/")
        return f"{parts.scheme}://{netloc}{path}" if parts.scheme else netloc
    except ValueError:
        return "(invalid endpoint)"


def destination_label(profile: LLMProfile) -> str:
    """Human-readable egress destination for the UI notice."""
    try:
        parts = urlsplit(profile.base_url)
        host = (parts.hostname or "").lower()
        try:
            port = parts.port
        except ValueError:
            port = None
    except ValueError:
        host, port = "", None
    if profile.id == "openrouter":
        return "OpenRouter (openrouter.ai)"
    if host and is_loopback_host(host):
        port_text = f":{port}" if port else ""
        return f"{profile.label} (local {host}{port_text})"
    if profile.id == CUSTOM_PROFILE_ID:
        return f"custom endpoint ({host or 'unknown host'})"
    return f"{profile.label} ({host or 'unknown host'})"


def _profile_from_preset(preset: Preset, *, is_preset: bool = True) -> LLMProfile:
    return LLMProfile(
        id=preset.id,
        label=preset.label,
        kind="openai_compatible",
        base_url=preset.base_url,
        api_key_ref=_canonical_api_key_ref(preset.id),
        primary_model=preset.primary_model,
        fallback_model=preset.fallback_model,
        timeout_s=preset.timeout_s,
        insecure_http=False,
        is_preset=is_preset,
        key_optional=preset.key_optional,
        suggested_models=preset.suggested_models,
    )


def _sanitize_provider_error(exc: BaseException) -> str:
    """Return a short provider error WITHOUT the raw exception text."""
    status = getattr(exc, "status_code", None)
    name = type(exc).__name__
    if isinstance(status, int):
        return f"Provider request failed ({name}, HTTP {status})"
    return f"Provider request failed ({name})"


class LLMSettingsService:
    """SQLite + keyring backed settings for the active LLM profile."""

    def __init__(self, sqlite_path: Path | str, *, dev_secrets: bool = False) -> None:
        self.sqlite_path = Path(sqlite_path)
        self.dev_secrets = bool(dev_secrets)
        self.revision = 0
        self._legacy_warned = False
        self._models_cache: dict[str, list[str]] = {}
        self._last_test_status: dict[str, dict[str, Any]] = {}

    # ---- DB helpers -------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.sqlite_path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _rows(self) -> dict[str, sqlite3.Row]:
        if not self.sqlite_path.exists():
            return {}
        try:
            with self._connect() as conn:
                rows = conn.execute("SELECT * FROM llm_profiles").fetchall()
            return {str(r["id"]): r for r in rows}
        except sqlite3.Error:
            return {}

    def _active_from_db(self) -> str:
        if not self.sqlite_path.exists():
            return "openrouter"
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT value FROM app_settings WHERE key = ?",
                    ("llm.active_profile_id",),
                ).fetchone()
            if row and str(row["value"]) in PRESETS:
                return str(row["value"])
        except sqlite3.Error:
            pass
        return "openrouter"

    def _build_profile(self, profile_id: str, row: sqlite3.Row | None) -> LLMProfile:
        preset = PRESETS[profile_id]
        base = _profile_from_preset(preset, is_preset=profile_id != CUSTOM_PROFILE_ID)
        if row is None:
            return base
        try:
            fallback = row["fallback_model"]
            timeout = float(row["timeout_s"])
        except (sqlite3.Error, TypeError, ValueError):
            return base
        label = str(row["label"]) if row["label"] else base.label
        return LLMProfile(
            id=profile_id,
            label=base.label if base.is_preset else label,
            kind=str(row["kind"] or "openai_compatible"),
            base_url=str(row["base_url"] or base.base_url),
            api_key_ref=base.api_key_ref,
            primary_model=str(row["primary_model"] or base.primary_model),
            fallback_model=(str(fallback) if fallback else None),
            timeout_s=timeout,
            insecure_http=bool(row["insecure_http"]),
            is_preset=base.is_preset,
            key_optional=base.key_optional,
            suggested_models=base.suggested_models,
        )

    def list_profiles(self) -> list[LLMProfile]:
        rows = self._rows()
        return [self._build_profile(pid, rows.get(pid)) for pid in PRESET_ORDER]

    def get_profile(self, profile_id: str) -> LLMProfile:
        if profile_id not in PRESETS:
            raise LLMSettingsError(f"Unknown LLM profile: {profile_id}")
        return self._build_profile(profile_id, self._rows().get(profile_id))

    # ---- Key resolution --------------------------------------------

    def _resolve_key(self, profile: LLMProfile, *, log_legacy: bool) -> tuple[str | None, str]:
        value = get_secret(profile.api_key_ref, dev_fallback=False)
        if value:
            register_redaction_secret(value)
            return value, "keyring"
        if profile.id == "openrouter":
            env_value = os.environ.get("OPENROUTER_API_KEY")
            if env_value:
                register_redaction_secret(env_value)
                if log_legacy and not self._legacy_warned:
                    logger.warning(
                        "legacy OPENROUTER_API_KEY environment fallback in use for "
                        "the openrouter preset; migrate the key to the OS keyring "
                        "in Settings -> AI / Models."
                    )
                    self._legacy_warned = True
                return env_value, "legacy_env"
        if self.dev_secrets:
            env_name = f"CHESS_COACH_LLM_KEY_{profile.id.upper().replace('-', '_')}"
            dev_value = os.environ.get(env_name)
            if dev_value:
                register_redaction_secret(dev_value)
                if log_legacy:
                    logger.warning(
                        "--dev-secrets: reading %s from the environment for profile %s.",
                        env_name,
                        profile.id,
                    )
                return dev_value, "dev_env"
        return None, "none"

    def _public_profile(self, profile: LLMProfile) -> dict[str, Any]:
        key, source = self._resolve_key(profile, log_legacy=False)
        return {
            "id": profile.id,
            "label": profile.label,
            "kind": profile.kind,
            "base_url": display_endpoint(profile.base_url),
            "primary_model": profile.primary_model,
            "fallback_model": profile.fallback_model,
            "timeout_s": profile.timeout_s,
            "insecure_http": profile.insecure_http,
            "is_preset": profile.is_preset,
            "key_optional": profile.key_optional,
            "has_key": bool(key),
            "key_source": source,
            "legacy_env_in_use": source == "legacy_env",
            "destination_label": destination_label(profile),
            "suggested_models": list(profile.suggested_models),
        }

    def get_state(self) -> dict[str, Any]:
        profiles = self.list_profiles()
        active_id = self._active_from_db()
        by_id = {p.id: p for p in profiles}
        active = by_id.get(active_id, by_id["openrouter"])
        return {
            "active_profile_id": active.id,
            "destination_label": destination_label(active),
            "profiles": [self._public_profile(p) for p in profiles],
            "last_test": self._last_test_status.get(active.id),
            "dev_secrets_enabled": self.dev_secrets,
            "revision": self.revision,
        }

    def destination_label_for_active(self) -> str:
        active_id = self._active_from_db()
        profile = self.get_profile(active_id if active_id in PRESETS else "openrouter")
        return destination_label(profile)

    def resolve_active(self, *, log_legacy: bool = True) -> ResolvedLLM:
        active_id = self._active_from_db()
        profile = self.get_profile(active_id if active_id in PRESETS else "openrouter")
        key, source = self._resolve_key(profile, log_legacy=log_legacy)
        return ResolvedLLM(
            profile=profile,
            api_key=key,
            key_source=source,
            destination_label=destination_label(profile),
            revision=self.revision,
        )

    def resolve_profile(self, profile_id: str, *, log_legacy: bool = True) -> ResolvedLLM:
        profile = self.get_profile(profile_id)
        key, source = self._resolve_key(profile, log_legacy=log_legacy)
        return ResolvedLLM(
            profile=profile,
            api_key=key,
            key_source=source,
            destination_label=destination_label(profile),
            revision=self.revision,
        )

    # ---- Validation / writes ---------------------------------------

    def _validated_update(self, update: dict[str, Any], current: LLMProfile) -> LLMProfile:
        allowed = {
            "id",
            "label",
            "base_url",
            "primary_model",
            "fallback_model",
            "timeout_s",
            "insecure_http",
        }
        extra = set(update) - allowed
        if extra:
            raise LLMSettingsError(f"Unsupported profile field(s): {sorted(extra)}")
        profile_id = str(update.get("id") or current.id)
        if profile_id not in PRESETS:
            raise LLMSettingsError(f"Unknown LLM profile: {profile_id}")
        if profile_id != current.id:
            raise LLMSettingsError("Profile id cannot be changed.")
        label = str(update.get("label") or current.label).strip()
        if not label or len(label) > 80:
            raise LLMSettingsError("Profile label must be 1-80 characters.")
        if current.is_preset:
            label = PRESETS[profile_id].label
        base_url = validate_base_url(
            str(update.get("base_url", current.base_url)),
            insecure_http=bool(update.get("insecure_http", current.insecure_http)),
            preset_local=current.key_optional,
        )
        primary = str(update.get("primary_model", current.primary_model)).strip()
        if not primary or len(primary) > 200:
            raise LLMSettingsError("Primary model is required.")
        fallback_raw = update.get("fallback_model", current.fallback_model)
        fallback = str(fallback_raw).strip() if fallback_raw else None
        if fallback is not None and len(fallback) > 200:
            raise LLMSettingsError("Fallback model is too long.")
        if fallback == "":
            fallback = None
        try:
            timeout = float(update.get("timeout_s", current.timeout_s))
        except (TypeError, ValueError) as exc:
            raise LLMSettingsError("Timeout must be a number.") from exc
        if not (0.5 <= timeout <= 300):
            raise LLMSettingsError("Timeout must be between 0.5 and 300 seconds.")
        return LLMProfile(
            id=profile_id,
            label=label,
            kind="openai_compatible",
            base_url=base_url,
            api_key_ref=_canonical_api_key_ref(profile_id),
            primary_model=primary,
            fallback_model=fallback,
            timeout_s=timeout,
            insecure_http=bool(update.get("insecure_http", current.insecure_http)),
            is_preset=current.is_preset,
            key_optional=current.key_optional,
            suggested_models=current.suggested_models,
        )

    def update_settings(
        self,
        *,
        active_profile_id: str | None = None,
        profiles: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if active_profile_id is not None and active_profile_id not in PRESETS:
            raise LLMSettingsError(f"Unknown active LLM profile: {active_profile_id}")
        validated: list[LLMProfile] = []
        for update in profiles or []:
            if not isinstance(update, dict):
                raise LLMSettingsError("Each profile update must be an object.")
            current_id = str(update.get("id") or "")
            if current_id not in PRESETS:
                raise LLMSettingsError(f"Unknown LLM profile: {current_id}")
            current = self.get_profile(current_id)
            validated.append(self._validated_update(update, current))
        if not self.sqlite_path.exists():
            raise LLMSettingsError("Settings database is not initialized.")
        now = datetime.now(UTC).isoformat()
        try:
            with self._connect() as conn:
                for profile in validated:
                    conn.execute(
                        """INSERT INTO llm_profiles
                           (id, label, kind, base_url, api_key_ref,
                            primary_model, fallback_model, timeout_s,
                            insecure_http, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(id) DO UPDATE SET
                             label=excluded.label,
                             kind=excluded.kind,
                             base_url=excluded.base_url,
                             api_key_ref=excluded.api_key_ref,
                             primary_model=excluded.primary_model,
                             fallback_model=excluded.fallback_model,
                             timeout_s=excluded.timeout_s,
                             insecure_http=excluded.insecure_http,
                             updated_at=excluded.updated_at""",
                        (
                            profile.id,
                            profile.label,
                            profile.kind,
                            profile.base_url,
                            profile.api_key_ref,
                            profile.primary_model,
                            profile.fallback_model,
                            profile.timeout_s,
                            1 if profile.insecure_http else 0,
                            now,
                        ),
                    )
                if active_profile_id is not None:
                    conn.execute(
                        """INSERT INTO app_settings (key, value)
                           VALUES ('llm.active_profile_id', ?)
                           ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                        (active_profile_id,),
                    )
                conn.commit()
        except sqlite3.Error as exc:
            raise LLMSettingsError("Could not save LLM settings.") from exc
        self.revision += 1
        self._models_cache.clear()
        return self.get_state()

    def set_key(self, profile_id: str, api_key: str) -> dict[str, Any]:
        profile = self.get_profile(profile_id)
        value = (api_key or "").strip()
        if not value:
            raise LLMSettingsError("API key is empty.")
        if any(ch in value for ch in ("\n", "\r", "\x00")):
            raise LLMSettingsError("API key contains control characters.")
        if len(value) > 8192:
            raise LLMSettingsError("API key is too long.")
        if not set_secret(profile.api_key_ref, value):
            raise KeyringUnavailableError(
                "OS keyring is unavailable; the key was not saved. No fallback storage was written."
            )
        register_redaction_secret(value)
        self.revision += 1
        self._models_cache.clear()
        return self._public_profile(profile)

    def delete_key(self, profile_id: str) -> dict[str, Any]:
        profile = self.get_profile(profile_id)
        if not delete_secret(profile.api_key_ref):
            raise KeyringUnavailableError(
                "OS keyring is unavailable; the stored key was not changed."
            )
        self.revision += 1
        self._models_cache.clear()
        return self._public_profile(profile)

    # ---- On-demand provider calls ----------------------------------

    def _client(self, resolved: ResolvedLLM, *, timeout: float, max_retries: int = 0) -> Any:
        import httpx
        from openai import AsyncOpenAI

        timeout_s = max(0.5, min(float(timeout), 300.0))
        http_client = httpx.AsyncClient(
            follow_redirects=False,
            timeout=httpx.Timeout(timeout_s),
        )
        return AsyncOpenAI(
            api_key=resolved.auth_key or "missing",
            base_url=resolved.profile.base_url,
            timeout=timeout_s,
            max_retries=max_retries,
            http_client=http_client,
        )

    async def test_connection(self, profile_id: str) -> dict[str, Any]:
        resolved = self.resolve_profile(profile_id, log_legacy=True)
        profile = resolved.profile
        if not resolved.usable_without_key:
            result = {
                "ok": False,
                "status": "error",
                "model": profile.primary_model,
                "destination_label": resolved.destination_label,
                "message": "No API key configured. Add one in Settings -> AI / Models.",
            }
            self._last_test_status[profile_id] = result
            return result
        client = self._client(resolved, timeout=min(profile.timeout_s, 15.0), max_retries=0)
        try:
            await client.chat.completions.create(
                model=profile.primary_model,
                messages=[{"role": "user", "content": "Reply with OK."}],
                max_tokens=8,
                temperature=0.0,
            )
            result = {
                "ok": True,
                "status": "ok",
                "model": profile.primary_model,
                "destination_label": resolved.destination_label,
                "message": "Connection succeeded.",
            }
        except Exception as exc:  # noqa: BLE001 — sanitize provider failures
            result = {
                "ok": False,
                "status": "error",
                "model": profile.primary_model,
                "destination_label": resolved.destination_label,
                "message": _sanitize_provider_error(exc),
            }
        finally:
            with contextlib.suppress(Exception):
                await client.close()
        self._last_test_status[profile_id] = result
        return result

    async def list_models(self, profile_id: str) -> dict[str, Any]:
        resolved = self.resolve_profile(profile_id, log_legacy=True)
        profile = resolved.profile
        if not resolved.usable_without_key:
            raise LLMSettingsError("No API key configured. Add one in Settings -> AI / Models.")
        if profile_id in self._models_cache:
            return {
                "profile_id": profile_id,
                "models": self._models_cache[profile_id],
            }
        client = self._client(resolved, timeout=min(profile.timeout_s, 15.0), max_retries=0)
        try:
            page = await client.models.list()
            models = sorted(
                {
                    str(getattr(m, "id", "")).strip()
                    for m in getattr(page, "data", []) or []
                    if str(getattr(m, "id", "")).strip()
                }
            )
        except Exception as exc:  # noqa: BLE001
            raise LLMSettingsError(_sanitize_provider_error(exc)) from exc
        finally:
            with contextlib.suppress(Exception):
                await client.close()
        self._models_cache[profile_id] = models
        return {"profile_id": profile_id, "models": models}

    def health(self) -> tuple[str, str | None]:
        """Return (status, message) for the system health `llm` component."""
        resolved = self.resolve_active(log_legacy=False)
        profile = resolved.profile
        if resolved.usable_without_key:
            return "ok", None
        return (
            "degraded",
            f"No API key configured for {profile.label}; narration uses engine-only fallback",
        )


__all__ = [
    "CUSTOM_PROFILE_ID",
    "KeyringUnavailableError",
    "LLMProfile",
    "LLMSettingsError",
    "LLMSettingsService",
    "OPENROUTER_KEY_RING_REF",
    "PRESETS",
    "PRESET_ORDER",
    "Preset",
    "ResolvedLLM",
    "destination_label",
    "display_endpoint",
    "is_loopback_host",
    "is_loopback_url",
    "validate_base_url",
]
