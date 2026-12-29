import { commands } from "@/bindings";
import { probeBackend } from "@/utils/backendProbe";

/** How often the start helper polls for the sidecar's descriptor file. */
export const DESCRIPTOR_POLL_INTERVAL_MS = 500;

/** How long the start helper waits for the sidecar to publish its descriptor. */
export const DESCRIPTOR_START_TIMEOUT_MS = 15_000;

/** Error text shown when the sidecar was spawned but never published a descriptor. */
export const SIDECAR_START_TIMEOUT_ERROR =
    "The bundled backend did not start. Its output is in the sidecar.log file next to the " +
    "connection descriptor (in the backend data directory).";

/**
 * Spawn the bundled sidecar and wait for the descriptor it writes once it binds.
 *
 * Returns `null` once a live backend answers on the descriptor, or an error
 * message to show the user. A descriptor file can outlive the process that
 * wrote it, so presence alone is not success: each poll probes
 * `/v1/system/info` and only returns once the backend answers with its token.
 * The caller re-reads the descriptor afterwards (`loadDescriptor`) so the
 * connection atoms pick the new backend up.
 */
export async function startBundledBackend(): Promise<string | null> {
    const spawned = await commands.spawnBackend();
    if (spawned.status === "error") {
        return spawned.error;
    }
    const deadline = Date.now() + DESCRIPTOR_START_TIMEOUT_MS;
    while (Date.now() < deadline) {
        await new Promise((resolve) => setTimeout(resolve, DESCRIPTOR_POLL_INTERVAL_MS));
        const descriptor = await commands.readBackendDescriptor();
        if (descriptor.status === "ok" && descriptor.data) {
            try {
                const parsed = JSON.parse(descriptor.data) as {
                    host: string;
                    port: number;
                    session_token: string;
                };
                if (await probeBackend(parsed)) {
                    return null;
                }
            } catch {
                // Descriptor not readable yet; keep polling until the deadline.
            }
        }
    }
    return SIDECAR_START_TIMEOUT_ERROR;
}
