import { Alert, Badge, Button, Card, Code, Group, Stack, Text, Title } from "@mantine/core";
import { getVersion } from "@tauri-apps/api/app";
import { useAtomValue } from "jotai";
import { useCallback, useEffect, useState } from "react";
import { commands } from "@/bindings";
import { backendBaseUrlAtom, backendDescriptorAtom, backendTokenAtom } from "@/state/atoms/coach";
import {
  buildDiagnosticBundle,
  type DiagnosticHealth,
  type DiagnosticHealthComponent,
} from "@/utils/diagnostics";

const STATUS_COLORS: Record<string, string> = {
  ok: "green",
  degraded: "yellow",
  unhealthy: "red",
};

function statusColor(status: string | undefined | null): string {
  if (!status) return "gray";
  return STATUS_COLORS[status] ?? "gray";
}

function Pill({ label, status }: { label: string; status: string | null }) {
  return (
    <Group gap="xs">
      <Text size="sm" fw={500} w={110}>
        {label}
      </Text>
      <Badge color={statusColor(status)} variant="light">
        {status ?? "unknown"}
      </Badge>
    </Group>
  );
}

/**
 * Compact Setup & Diagnostics card (PR-B3).
 *
 * Live status pills from `/v1/system/health` (Backend, Stockfish, AI
 * Narration) plus a "Copy Diagnostic Bundle" button. The bundle is built by
 * `buildDiagnosticBundle` — no bearer token, API key or PGN ever leaves the
 * app (see utils/diagnostics.ts).
 */
export default function SetupDiagnosticsCard() {
  const descriptor = useAtomValue(backendDescriptorAtom);
  const baseUrl = useAtomValue(backendBaseUrlAtom);
  const token = useAtomValue(backendTokenAtom);

  const [health, setHealth] = useState<DiagnosticHealth | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [destinationLabel, setDestinationLabel] = useState<string | null>(null);
  const [sidecarPresent, setSidecarPresent] = useState<boolean | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    commands
      .sidecarAvailable()
      .then((available) => {
        if (!cancelled) setSidecarPresent(available);
      })
      .catch(() => {
        if (!cancelled) setSidecarPresent(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!baseUrl || !token) {
      setHealth(null);
      setHealthError(null);
      return;
    }
    let cancelled = false;
    fetch(`${baseUrl}/v1/system/health`, {
      headers: { Authorization: `Bearer ${token}` } as HeadersInit,
    })
      .then(async (resp) => {
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        return (await resp.json()) as DiagnosticHealth;
      })
      .then((data) => {
        if (!cancelled) {
          setHealth(data);
          setHealthError(null);
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setHealth(null);
          setHealthError(e instanceof Error ? e.message : String(e));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [baseUrl, token]);

  useEffect(() => {
    if (!baseUrl || !token) {
      setDestinationLabel(null);
      return;
    }
    let cancelled = false;
    fetch(`${baseUrl}/v1/settings/llm`, {
      headers: { Authorization: `Bearer ${token}` } as HeadersInit,
    })
      .then(async (resp) =>
        resp.ok ? ((await resp.json()) as { destination_label?: string }) : null,
      )
      .then((data) => {
        if (!cancelled) setDestinationLabel(data?.destination_label ?? null);
      })
      .catch(() => {
        if (!cancelled) setDestinationLabel(null);
      });
    return () => {
      cancelled = true;
    };
  }, [baseUrl, token]);

  const component = (name: string): DiagnosticHealthComponent | null =>
    health?.components?.find((c) => c.name === name) ?? null;

  const engine = component("engine");
  const llm = component("llm");

  const copyBundle = useCallback(async () => {
    let appVersion = "unknown";
    try {
      appVersion = await getVersion();
    } catch {
      // not running under Tauri (browser / tests)
    }
    const platform = typeof navigator !== "undefined" ? navigator.platform : "unknown";
    const text = buildDiagnosticBundle({
      appVersion,
      platform,
      descriptor,
      health,
      sidecarPresent,
    });
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // clipboard unavailable (permissions / insecure context) — nothing to do
    }
  }, [descriptor, health, sidecarPresent]);

  return (
    <Card withBorder p="md" radius="sm">
      <Stack gap="sm">
        <Title order={4}>Setup &amp; Diagnostics</Title>

        <Stack gap={6}>
          <Pill label="Backend" status={health ? health.status : baseUrl ? "unknown" : null} />
          <Pill label="Stockfish" status={engine?.status ?? null} />
          <Pill label="AI Narration" status={llm?.status ?? null} />
        </Stack>

        {!baseUrl && (
          <Alert color="yellow" variant="light">
            <Text size="sm">
              Backend not connected. Start the chess-coach-gateway backend (or the bundled sidecar
              from the banner at the top of the window).
            </Text>
          </Alert>
        )}
        {healthError && (
          <Text size="xs" c="red">
            Health check failed: {healthError}
          </Text>
        )}

        {engine && engine.status !== "ok" && (
          <Alert color="orange" variant="light" title="Stockfish not found">
            <Text size="sm">
              {engine.message ?? "Stockfish is not available."} Install Stockfish and put it on
              PATH, or point <Code>CHESS_COACH_STOCKFISH_PATH</Code> at the binary, then restart the
              backend.
            </Text>
          </Alert>
        )}

        <Text size="sm">
          {llm && llm.status === "ok"
            ? `AI narration is enabled for ${destinationLabel ?? "the configured provider"}. Narration is still validated against engine output.`
            : "Engine-only mode works without any key: the Coach panel shows engine analysis and a deterministic explanation. AI narration is optional."}
        </Text>
        {!(llm && llm.status === "ok") && (
          <Text size="xs" c="dimmed">
            To enable optional AI narration, open <Code>Settings → AI / Models</Code>, choose a
            provider and model, and add an API key there. Keys are stored in the OS keyring; no
            restart is needed.
          </Text>
        )}

        <Group justify="space-between">
          <Text size="xs" c="dimmed">
            The bundle contains app version, OS, backend host/port, health status and sidecar
            presence. It never contains your bearer token, API keys or games.
          </Text>
          <Button size="xs" variant="light" onClick={copyBundle}>
            {copied ? "Copied" : "Copy Diagnostic Bundle"}
          </Button>
        </Group>
      </Stack>
    </Card>
  );
}
