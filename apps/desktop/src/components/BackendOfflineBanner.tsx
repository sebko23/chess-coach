import { Alert, Button, Group, Text } from "@mantine/core";
import { IconPlugConnectedX } from "@tabler/icons-react";
import { useAtomValue, useSetAtom } from "jotai";
import { useCallback, useEffect, useState } from "react";
import { commands } from "@/bindings";
import { backendDescriptorAtom, loadDescriptor } from "@/state/atoms/coach";
import { startBundledBackend } from "@/utils/sidecar";

/**
 * App-shell "backend offline" banner (PR-B2).
 *
 * Sidecar discovery and start used to live only in `CoachPanel`, so a tester
 * who went to `/` or `/games` first saw no sign that the backend was not
 * running. This banner is rendered by the root layout on every route:
 * subscribing to `backendDescriptorAtom` runs its `onMount` descriptor read at
 * shell level, and when no descriptor is present the banner offers a one-click
 * start of the bundled sidecar (if it is present).
 *
 * Renders nothing while a descriptor is loaded; `CoachPanel` keeps the
 * detailed connection alert.
 */
export default function BackendOfflineBanner() {
  const descriptor = useAtomValue(backendDescriptorAtom);
  const setDescriptor = useSetAtom(backendDescriptorAtom);
  const [sidecarPresent, setSidecarPresent] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  const startBackend = useCallback(async () => {
    setStarting(true);
    setError(null);
    try {
      const failure = await startBundledBackend();
      await loadDescriptor(setDescriptor);
      if (failure) setError(failure);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(false);
    }
  }, [setDescriptor]);

  // While offline, re-probe periodically. A cold sidecar start can outlive the
  // Start button's timeout; once the gateway answers, the descriptor appears
  // and this banner clears without a manual reload.
  useEffect(() => {
    if (descriptor || !sidecarPresent) return;
    const id = setInterval(() => {
      loadDescriptor(setDescriptor);
    }, 5000);
    return () => clearInterval(id);
  }, [descriptor, sidecarPresent, setDescriptor]);

  if (descriptor) return null;

  return (
    <Alert color="yellow" icon={<IconPlugConnectedX size={16} />} title="Backend offline">
      <Group justify="space-between" gap="sm" wrap="wrap">
        <Text size="sm">
          {sidecarPresent
            ? "The chess-coach backend is not running. Start the bundled backend to enable analysis and coaching."
            : "The chess-coach backend is not running. Start chess-coach-gateway and reload the connection descriptor."}
        </Text>
        {sidecarPresent && (
          <Button size="xs" variant="light" loading={starting} onClick={startBackend}>
            Start the bundled backend
          </Button>
        )}
      </Group>
      {error && (
        <Text size="sm" c="red" mt="xs">
          {error}
        </Text>
      )}
    </Alert>
  );
}
