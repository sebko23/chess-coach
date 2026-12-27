import { Alert, Text } from "@mantine/core";
import { IconAlertTriangle } from "@tabler/icons-react";
import { useAtomValue } from "jotai";
import { useEffect, useState } from "react";
import { backendBaseUrlAtom, backendTokenAtom } from "@/state/atoms/coach";
import type { DiagnosticHealth } from "@/utils/diagnostics";

/**
 * Conditional top banner for a degraded environment on every page (PR-B3).
 *
 * The backend-offline case is covered by BackendOfflineBanner (PR-B2). This
 * banner covers the other Beta-1 setup failure: the backend answers but
 * Stockfish is missing, so analyses cannot run. It renders nothing while
 * everything is healthy.
 */
export default function SetupStatusBanner() {
  const baseUrl = useAtomValue(backendBaseUrlAtom);
  const token = useAtomValue(backendTokenAtom);
  const [engineMessage, setEngineMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!baseUrl || !token) {
      setEngineMessage(null);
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
      .then((health) => {
        if (cancelled) return;
        const engine = health.components?.find((c) => c.name === "engine");
        if (engine && engine.status !== "ok") {
          setEngineMessage(
            engine.message ??
              "Stockfish is not available. Install it on PATH or set CHESS_COACH_STOCKFISH_PATH.",
          );
        } else {
          setEngineMessage(null);
        }
      })
      .catch(() => {
        if (!cancelled) setEngineMessage(null);
      });
    return () => {
      cancelled = true;
    };
  }, [baseUrl, token]);

  if (!engineMessage) return null;

  return (
    <Alert
      color="orange"
      icon={<IconAlertTriangle size={16} />}
      title="Stockfish not available"
      mb="sm"
    >
      <Text size="sm">
        {engineMessage} Install Stockfish and add it to PATH (or set CHESS_COACH_STOCKFISH_PATH),
        then restart the backend. Settings → Diagnostics shows the live status.
      </Text>
    </Alert>
  );
}
