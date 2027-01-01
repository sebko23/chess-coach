-- Beta-2 PR-3: user-selectable LLM provider profiles.
-- Secrets are NEVER stored here: API keys live in the OS keyring under
-- api_key_ref. Built-in presets stay in code; rows here hold user overrides
-- and the custom profile.

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_profiles (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'openai_compatible',
    base_url TEXT NOT NULL,
    api_key_ref TEXT NOT NULL,
    primary_model TEXT NOT NULL,
    fallback_model TEXT,
    timeout_s REAL NOT NULL DEFAULT 60,
    insecure_http INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

INSERT OR IGNORE INTO app_settings (key, value)
VALUES ('llm.active_profile_id', 'openrouter');
