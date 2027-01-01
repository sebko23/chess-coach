# BBF — Beta-2 LLM Choice Tab (design brief)

**Date:** 2027-01-01
**Status:** DRAFT for Agent Zero review + Sebastian sign-off (PR-2; no PR-3 code until approved)
**Baseline:** `f924334a8de5fc7d60eee95bccbc2783dc2e38b6` (`v0.1.0-beta.5`)
**Inputs:** `HANDOFF-TO-HERMES-BETA-2-2027-01-01.md`, external audit `external-audit-review-2027-01-01.md`

## 1. Goal & locked scope

Let the app user choose their LLM provider and models via a new **Settings → AI / Models** tab, using one **`openai_compatible`** adapter over the existing `openai` / `AsyncOpenAI` dependency. No new Python SDKs (`anthropic`, `google-genai`) in slice 1. Engine-only mode remains the zero-setup default and must keep working with no key/provider configured.

Built-in presets (`id`, label, default `base_url`, notes):

| Preset | Default base URL | Notes / defaults |
|---|---|---|
| `openrouter` (default) | `https://openrouter.ai/api/v1` | keyring ref `OPENROUTER_API_KEY`; defaults `z-ai/glm-5.2` / `z-ai/glm-4.5-air` |
| `openai` | `https://api.openai.com/v1` | `sk-…` key |
| `anthropic` | `https://api.anthropic.com/v1/` | `sk-ant-…`; compat layer limitations vs native Messages API; verify chat narration + `/models` |
| `google` | `https://generativelanguage.googleapis.com/v1beta/openai/` | non-`sk-` key (e.g. `AIza…`); beta compat layer; exact-value redaction mandatory |
| `minimax` | `https://api.minimax.io/v1` | global default; URL editable to `https://api-us.minimax.io/v1` (US note in UI/help) |
| `ollama` | `http://localhost:11434/v1` | loopback; key optional; local egress label |
| `lmstudio` | `http://localhost:1234/v1` | loopback; key optional; local egress label |
| `custom` | user-supplied | `https://` required for remote; `http://` loopback-only unless explicit insecure opt-in |

**No silent cross-provider fallback.** `primary_model` and `fallback_model` are on the same preset/origin; a chess position can never egress to a second vendor without consent. No per-feature overrides in slice 1; narration is the only live consumer, while the schema stays extensible. Out of scope: multi-agent routing, tool calling, OAuth, plaintext secret files (`config.yaml` with keys), boot-time catalog downloads, automatic cross-vendor failover.

## 2. Configuration & storage

- **SQLite (non-secret, local data dir, written via migration `0010_llm_settings.sql`):**
  - `app_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)` with `llm.active_profile_id`.
  - `llm_profiles(id TEXT PRIMARY KEY, label TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'openai_compatible', base_url TEXT NOT NULL, api_key_ref TEXT NOT NULL, primary_model TEXT NOT NULL, fallback_model TEXT, timeout_s REAL NOT NULL DEFAULT 60, insecure_http INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)`.
  - Built-in presets are seeded/recognised by ID; user edits persist for that profile. No secret material in SQLite.
- **Secrets:** OS keyring via `chess_coach.keychain` (`SERVICE_NAME = "chess-coach"`), one entry per profile `llm_key:<profile_id>`; `openrouter` uses legacy `OPENROUTER_API_KEY` when present. Never SQLite, `localStorage`, logs, or diagnostic bundles.
- **Migration / Option B precedence:** UI profile + keyring entry wins. `OPENROUTER_API_KEY` env var fills the `openrouter` preset only when no keyring entry exists; UI shows a gentle hint to move it to the keyring. Legacy OpenRouter env support is logged when used; non-OpenRouter env vars are not accepted.
- **`--dev-secrets` fix (F2):** pass the flag into runtime state so it actually controls the legacy env fallback; never read env unconditionally for arbitrary providers. Plain dev error text ("add it to .env") is removed from user-facing errors.

## 3. Gateway API (all behind `require_bearer`)

| Endpoint | Purpose |
|---|---|
| `GET /v1/settings/llm` | Active profile, profiles with `_display_endpoint`-scrubbed URL, primary/fallback model, `has_key` boolean, preset metadata, env-legacy hint; **never** keys/prefixes/lengths/hashes. |
| `PUT /v1/settings/llm` | Validate and update active profile / profiles / models / timeout / insecure flag; bump config revision. |
| `PUT /v1/settings/llm/profiles/{id}/key` | Write key to OS keyring only (or legacy `OPENROUTER_API_KEY` for openrouter); never echo key. |
| `DELETE /v1/settings/llm/profiles/{id}/key` | Delete keyring entry; never echo key. |
| `POST /v1/settings/llm/test` | Explicit minimal completion with short `max_tokens` and bounded timeout; never called automatically at boot or from `/v1/system/health`. |
| `POST /v1/settings/llm/profiles/{id}/models` (optional) | On-demand `GET {base_url}/models`; cached in memory/UI only; no boot call. |

## 4. Security rules

- **`base_url` validation:** allow only `http`/`https`; reject embedded userinfo (`user:pass@`), fragments, control chars; require `https` for non-loopback hosts unless the profile explicitly opts into insecure HTTP; reject loopback-looking remote bypasses and block link-local metadata (`169.254.169.254`, etc.); disable or strictly validate HTTP redirects so bearer headers cannot bounce to another host/scheme.
- **Redaction:** wire the F1 handler filter in production (done in PR-1). In PR-3, expand patterns and register **exact currently loaded secret values** for redaction so non-`sk-` keys (Google `AIza…`, custom bearer tokens) can never leak; scrub `user:pass@`; sanitize exception strings before logging or returning HTTP errors. Never return raw provider response bodies that may echo headers.
- **Reuse `_display_endpoint`** (extracted to a shared helper) for UI/diagnostics/log display; diagnostic bundle may include only active preset ID or `"custom (remote)"` / `"custom (loopback)"`, active model ID, and boolean `key_configured` per profile — never keys, prefixes, lengths, hashes, URL userinfo or query strings.
- **Runtime invalidation:** recreate `AsyncOpenAI` when config revision or key changes (no restart); cache key per revision, not forever; fallback stays same origin.

## 5. Health & diagnostics

- Keep `llm` in `_INFORMATIONAL_COMPONENTS` (alongside `qdrant`, `narration_grounding`); a missing/unreachable optional LLM must not degrade the Backend pill.
- Report `configured_profile`, `model`, `has_key`, and optional in-memory `last_test_status`; `/v1/system/health` performs **no outbound calls**.

## 6. Dynamic egress & docs

- Backend supplies `destination_label` (e.g. `"OpenRouter (openrouter.ai)"`, `"local server (127.0.0.1:11434)"`, `"custom endpoint (example.com)"`); replace static `OPENROUTER_EGRESS_NOTICE` in `narrationTrust.ts`, the static line in `CoachPanel.tsx`, and `SetupDiagnosticsCard.tsx` guidance with it. Keep `grounded`/`source` trust semantics.
- Update `SELF-HOSTING.md` with provider tables and the MiniMax US note; `BETA-START-HERE.md` stays ≤700 words by replacing the OpenRouter-only key setup with a 1–2 sentence pointer to **Settings → AI / Models** and keeping engine-only zero-setup; privacy table distinguishes local vs remote destinations; "no telemetry" remains true. No licensing change.

## 7. UI — Settings → AI / Models

- New tab (not an onboarding gate): profile/preset selector; editable URL for Custom/MiniMax; primary + fallback model (curated dropdown + free-text ID + manual **Refresh models** button); password-masked key field (never pre-filled from backend) + **Clear saved key**; **Test connection**; Save/Reset; explicit local-vs-remote egress line; Option B legacy env migration hint.
- Missing/invalid key leaves engine-only working with clear status; no key in `localStorage`; masked field never round-trips a saved key.

## 8. Required tests & negative controls (PR-3)

1. Fake local OpenAI-compatible HTTP server driving `/v1/narration/explain` through `LLMRouter`: primary, fallback, empty-content `reasoning`/`reasoning_content`, malformed response → template fallback preserving `pv_moves`/`pv_moves_san`/`score_display`, and mid-process profile/key switch with no restart.
2. Redaction integration: non-`sk-` canary key + `user:pass@` URL, forced 401/error at DEBUG, assert 0 hits in logs, HTTP error body, health, diagnostic bundle.
3. URL/SSRF negative controls: reject `file://`, `ftp://`, `http://remote.example`, `https://user:pass@host`, `169.254.169.254`, and a local 302 redirect to a second server (second server receives 0 requests).
4. Migration: empty SQLite + legacy `OPENROUTER_API_KEY` keyring (and Option B env fallback only when keyring empty) works out of the box.
5. UI/egress: non-OpenRouter profile → "OpenRouter" absent from CoachPanel egress notice and SetupDiagnosticsCard; masked key never in `localStorage`; missing key keeps engine-only working.
6. Point 3 proof: fake/live LLM server `request_count >= 1` for the tested path.
7. Live smoke with at least one real keyed provider; spot-check Anthropic/Gemini/MiniMax compat quirks when keys are available.
8. Owner to confirm release tag: `v0.1.0-beta.6` or `v0.2.0-beta.1`.

## 9. Open items for review

- Confirm the SQLite shape (`llm_profiles` + `app_settings` vs single-row JSON) and whether preset defaults live in code with DB overrides.
- Confirm whether `--dev-secrets` gates only legacy OpenRouter env fallback in Beta-2 (Option B) or all env-provider reads.
- Confirm tag name for the Beta-2 artifact.
- Branch protection on `main` (lightweight required review/CI excluding known audit reds) is owner-locked; setup timing to be agreed with Sebastian.
