import {
  Alert,
  Autocomplete,
  Badge,
  Button,
  Checkbox,
  Code,
  Divider,
  Group,
  NumberInput,
  PasswordInput,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useAtomValue } from "jotai";
import { useCallback, useEffect, useMemo, useState } from "react";
import { backendBaseUrlAtom, backendTokenAtom } from "@/state/atoms/coach";

interface LlmProfile {
  id: string;
  label: string;
  kind: string;
  base_url: string;
  display_endpoint: string;
  primary_model: string;
  fallback_model: string | null;
  timeout_s: number;
  insecure_http: boolean;
  is_preset: boolean;
  key_optional: boolean;
  has_key: boolean;
  key_source: string;
  legacy_env_in_use: boolean;
  destination_label: string;
  suggested_models: string[];
}

interface LlmState {
  active_profile_id: string;
  destination_label: string;
  profiles: LlmProfile[];
  dev_secrets_enabled?: boolean;
  revision?: number;
}

interface Draft {
  id: string;
  base_url: string;
  primary_model: string;
  fallback_model: string;
  timeout_s: number;
  insecure_http: boolean;
}

function draftFromProfile(p: LlmProfile): Draft {
  return {
    id: p.id,
    base_url: p.base_url,
    primary_model: p.primary_model,
    fallback_model: p.fallback_model ?? "",
    timeout_s: p.timeout_s,
    insecure_http: p.insecure_http,
  };
}

function errorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object") {
    const detail = (payload as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object") {
      const message = (detail as { message?: unknown }).message;
      if (typeof message === "string") return message;
    }
  }
  return fallback;
}

/**
 * Settings -> AI / Models (Beta-2 PR-3).
 *
 * Per-profile provider choice over one OpenAI-compatible adapter. Keys are
 * write-only: the password field is never prefilled, never persisted to
 * localStorage, and only sent to the backend keyring endpoint.
 */
export default function LlmModelsTab() {
  const baseUrl = useAtomValue(backendBaseUrlAtom);
  const token = useAtomValue(backendTokenAtom);
  const [state, setState] = useState<LlmState | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string>("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [keyMessage, setKeyMessage] = useState<string | null>(null);
  const [keyError, setKeyError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [suggestions, setSuggestions] = useState<string[]>([]);

  const headers = useMemo(
    (): HeadersInit => ({
      Authorization: `Bearer ${token ?? ""}`,
      "Content-Type": "application/json",
    }),
    [token],
  );

  const load = useCallback(async () => {
    if (!baseUrl || !token) {
      setState(null);
      return;
    }
    try {
      const resp = await fetch(`${baseUrl}/v1/settings/llm`, { headers });
      const payload = await resp.json();
      if (!resp.ok) throw new Error(errorMessage(payload, `HTTP ${resp.status}`));
      const next = payload as LlmState;
      setState(next);
      setLoadError(null);
      setSelectedId((current) => {
        const keep = next.profiles.some((p) => p.id === current) ? current : next.active_profile_id;
        const profile = next.profiles.find((p) => p.id === keep);
        if (profile) {
          setDraft(draftFromProfile(profile));
          setSuggestions(profile.suggested_models ?? []);
        }
        return keep;
      });
    } catch (e: unknown) {
      setLoadError(e instanceof Error ? e.message : String(e));
    }
  }, [baseUrl, token, headers]);

  useEffect(() => {
    void load();
  }, [load]);

  const selectedProfile = state?.profiles.find((p) => p.id === selectedId) ?? null;
  const isActive = state?.active_profile_id === selectedId;

  const selectProfile = (id: string | null) => {
    if (!id || !state) return;
    const profile = state.profiles.find((p) => p.id === id);
    if (!profile) return;
    setSelectedId(id);
    setDraft(draftFromProfile(profile));
    setSuggestions(profile.suggested_models ?? []);
    setApiKey("");
    setMessage(null);
    setError(null);
    setKeyMessage(null);
    setKeyError(null);
    setTestResult(null);
  };

  const saveProfile = async () => {
    if (!baseUrl || !token || !draft) return;
    setBusy("save");
    setMessage(null);
    setError(null);
    try {
      const resp = await fetch(`${baseUrl}/v1/settings/llm`, {
        method: "PUT",
        headers,
        body: JSON.stringify({
          active_profile_id: draft.id,
          profiles: [
            {
              id: draft.id,
              base_url: draft.base_url,
              primary_model: draft.primary_model,
              fallback_model: draft.fallback_model.trim() ? draft.fallback_model : null,
              timeout_s: Number(draft.timeout_s),
              insecure_http: draft.insecure_http,
            },
          ],
        }),
      });
      const payload = await resp.json();
      if (!resp.ok) throw new Error(errorMessage(payload, `HTTP ${resp.status}`));
      const next = payload as LlmState;
      setState(next);
      const profile = next.profiles.find((p) => p.id === draft.id);
      if (profile) {
        setDraft(draftFromProfile(profile));
        setSuggestions(profile.suggested_models ?? []);
      }
      setMessage("Saved and set as the active AI narration profile.");
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const saveKey = async () => {
    if (!baseUrl || !token || !draft || !apiKey.trim()) return;
    setBusy("key");
    setKeyMessage(null);
    setKeyError(null);
    try {
      const resp = await fetch(
        `${baseUrl}/v1/settings/llm/profiles/${encodeURIComponent(draft.id)}/key`,
        {
          method: "PUT",
          headers,
          body: JSON.stringify({ api_key: apiKey }),
        },
      );
      const payload = await resp.json();
      if (!resp.ok) throw new Error(errorMessage(payload, `HTTP ${resp.status}`));
      setApiKey("");
      setKeyMessage("Key saved to the OS keyring.");
      await load();
    } catch (e: unknown) {
      setKeyError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const clearKey = async () => {
    if (!baseUrl || !token || !draft) return;
    setBusy("clear");
    setKeyMessage(null);
    setKeyError(null);
    try {
      const resp = await fetch(
        `${baseUrl}/v1/settings/llm/profiles/${encodeURIComponent(draft.id)}/key`,
        { method: "DELETE", headers },
      );
      const payload = await resp.json();
      if (!resp.ok) throw new Error(errorMessage(payload, `HTTP ${resp.status}`));
      setApiKey("");
      setKeyMessage("Stored key removed from the OS keyring.");
      await load();
    } catch (e: unknown) {
      setKeyError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const testConnection = async () => {
    if (!baseUrl || !token || !draft) return;
    setBusy("test");
    setTestResult(null);
    try {
      const resp = await fetch(`${baseUrl}/v1/settings/llm/test`, {
        method: "POST",
        headers,
        body: JSON.stringify({ profile_id: draft.id }),
      });
      const payload = await resp.json();
      if (!resp.ok) throw new Error(errorMessage(payload, `HTTP ${resp.status}`));
      setTestResult({ ok: Boolean(payload.ok), message: String(payload.message ?? "") });
    } catch (e: unknown) {
      setTestResult({ ok: false, message: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(null);
    }
  };

  const refreshModels = async () => {
    if (!baseUrl || !token || !draft) return;
    setBusy("models");
    setKeyError(null);
    try {
      const resp = await fetch(
        `${baseUrl}/v1/settings/llm/profiles/${encodeURIComponent(draft.id)}/models`,
        { method: "POST", headers },
      );
      const payload = await resp.json();
      if (!resp.ok) throw new Error(errorMessage(payload, `HTTP ${resp.status}`));
      const models = Array.isArray(payload.models) ? (payload.models as string[]) : [];
      setSuggestions(models);
      setKeyMessage(`Loaded ${models.length} model(s) from the provider.`);
    } catch (e: unknown) {
      setKeyError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  if (!baseUrl || !token) {
    return (
      <Alert color="yellow" variant="light">
        Backend not connected. Start the bundled backend to configure AI narration.
      </Alert>
    );
  }

  const destination = selectedProfile?.destination_label ?? state?.destination_label ?? "";
  const isLocalDestination = destination.toLowerCase().includes("local");
  const keySource = selectedProfile?.key_source ?? "none";

  return (
    <Stack gap="md" data-testid="llm-models-tab">
      <div>
        <Title order={4}>AI / Models</Title>
        <Text size="sm" c="dimmed">
          Choose which OpenAI-compatible provider and models narrate positions. Engine-only analysis
          always works with no key; AI narration is optional. Primary and fallback models stay on
          the same provider - positions are never sent to a second vendor.
        </Text>
      </div>

      {loadError && (
        <Alert color="red" variant="light">
          Could not load AI settings: {loadError}
        </Alert>
      )}

      {state && (
        <>
          <Select
            label="Provider / profile"
            data={state.profiles.map((p) => ({
              value: p.id,
              label: `${p.label}${p.id === state.active_profile_id ? " (active)" : ""}`,
            }))}
            value={selectedId || null}
            onChange={selectProfile}
            allowDeselect={false}
            data-testid="llm-profile-select"
          />

          {selectedId === "minimax" && (
            <Text size="xs" c="dimmed">
              Global endpoint is shown. For the US endpoint, set Base URL to{" "}
              <Code>https://api-us.minimax.io/v1</Code>.
            </Text>
          )}

          {draft && (
            <>
              <Group gap="xs">
                {isActive ? (
                  <Badge color="teal" variant="light">
                    Active
                  </Badge>
                ) : (
                  <Badge color="gray" variant="light">
                    Not active
                  </Badge>
                )}
                <Badge color={selectedProfile?.has_key ? "green" : "gray"} variant="light">
                  {selectedProfile?.has_key ? "Key configured" : "No key"}
                </Badge>
                {selectedProfile?.key_optional && (
                  <Badge color="blue" variant="light">
                    Key optional
                  </Badge>
                )}
                {keySource === "legacy_env" && (
                  <Badge color="yellow" variant="light">
                    Legacy environment key
                  </Badge>
                )}
              </Group>

              <Text size="sm" data-testid="llm-egress">
                <strong>Egress:</strong> request narration sends the current position and engine
                analysis to <strong>{destination}</strong>.{" "}
                {isLocalDestination
                  ? "This destination is a local server."
                  : "This destination is a remote provider."}{" "}
                Engine-only analysis stays local.
              </Text>

              {selectedProfile?.legacy_env_in_use && (
                <Alert color="yellow" variant="light">
                  Using the legacy <Code>OPENROUTER_API_KEY</Code> environment variable for the
                  openrouter preset. Enter the key below to migrate it to the OS keyring.
                </Alert>
              )}

              <Divider label="Provider and models" labelPosition="left" />

              <TextInput
                label="Base URL"
                description="HTTPS is required for remote providers; http:// is allowed for local servers (localhost / 127.0.0.1). Editable for Custom and MiniMax presets."
                value={draft.base_url}
                disabled={!["custom", "minimax"].includes(selectedId)}
                onChange={(event) => setDraft({ ...draft, base_url: event.currentTarget.value })}
                data-testid="llm-base-url"
              />
              <Autocomplete
                label="Primary model"
                data={suggestions}
                value={draft.primary_model}
                onChange={(value) => setDraft({ ...draft, primary_model: value })}
                data-testid="llm-primary-model"
              />
              <Autocomplete
                label="Fallback model (optional)"
                description="Used only if the primary fails; it stays on this same provider/origin."
                data={suggestions}
                value={draft.fallback_model}
                onChange={(value) => setDraft({ ...draft, fallback_model: value })}
              />
              <Group align="flex-end">
                <NumberInput
                  label="Timeout (seconds)"
                  min={0.5}
                  max={300}
                  step={1}
                  value={draft.timeout_s}
                  onChange={(value) =>
                    setDraft({
                      ...draft,
                      timeout_s: typeof value === "number" ? value : Number(value) || 60,
                    })
                  }
                  style={{ maxWidth: 180 }}
                />
                <Checkbox
                  label="Allow insecure http:// for a custom endpoint"
                  checked={draft.insecure_http}
                  onChange={(event) =>
                    setDraft({ ...draft, insecure_http: event.currentTarget.checked })
                  }
                />
              </Group>

              <Group>
                <Button variant="light" onClick={refreshModels} loading={busy === "models"}>
                  Refresh models
                </Button>
                <Button onClick={saveProfile} loading={busy === "save"}>
                  {isActive ? "Save profile" : "Save and activate"}
                </Button>
                <Button
                  variant="default"
                  onClick={() => {
                    if (selectedProfile) setDraft(draftFromProfile(selectedProfile));
                    setMessage(null);
                    setError(null);
                  }}
                >
                  Reset
                </Button>
                <Button variant="light" onClick={testConnection} loading={busy === "test"}>
                  Test connection
                </Button>
              </Group>
              {message && (
                <Text size="sm" c="green">
                  {message}
                </Text>
              )}
              {error && (
                <Text size="sm" c="red">
                  {error}
                </Text>
              )}
              {testResult && (
                <Alert color={testResult.ok ? "green" : "red"} variant="light">
                  {testResult.message}
                </Alert>
              )}

              <Divider label="API key" labelPosition="left" />

              <PasswordInput
                label="API key"
                description="Stored only in the OS keyring. Never saved to SQLite, localStorage or logs; it is write-only and never shown again."
                placeholder={
                  selectedProfile?.has_key
                    ? "Saved in OS keyring - enter a new key to replace"
                    : "Enter API key"
                }
                value={apiKey}
                onChange={(event) => setApiKey(event.currentTarget.value)}
                autoComplete="off"
                data-testid="llm-api-key"
              />
              <Group>
                <Button onClick={saveKey} disabled={!apiKey.trim()} loading={busy === "key"}>
                  Save key
                </Button>
                <Button
                  variant="light"
                  color="red"
                  onClick={clearKey}
                  loading={busy === "clear"}
                  disabled={!selectedProfile?.has_key && keySource !== "keyring"}
                >
                  Clear stored key
                </Button>
              </Group>
              {keyMessage && (
                <Text size="sm" c="green">
                  {keyMessage}
                </Text>
              )}
              {keyError && (
                <Text size="sm" c="red">
                  {keyError}
                </Text>
              )}
            </>
          )}
        </>
      )}

      <Text size="xs" c="dimmed">
        Engine-only mode needs no provider or key. AI narration is optional; responses are labelled
        AI Explanation (engine-grounded), AI Explanation (unverified), or Engine-only.
      </Text>
    </Stack>
  );
}
