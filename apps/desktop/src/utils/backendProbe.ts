import type { BackendDescriptor } from "@/state/atoms/coach";

/**
 * Minimal connection fields needed to build the backend base URL and probe it.
 * Kept structural so callers do not need the full descriptor type.
 */
export interface BackendConnection {
    host: string;
    port: number;
    session_token: string;
}

/** Normalise the descriptor host to a routable loopback address. */
export function resolveDescriptorHost(host: string): string {
    return host === "0.0.0.0" ? "127.0.0.1" : host;
}

/** Full base URL for a connection descriptor. */
export function descriptorBaseUrl(descriptor: BackendConnection): string {
    return `http://${resolveDescriptorHost(descriptor.host)}:${descriptor.port}`;
}

/**
 * Check that a backend is actually answering on the descriptor's host/port
 * with its token.
 *
 * A descriptor file can outlive the gateway process (for example after a
 * reboot or a hard kill). Treating file presence as connectivity produced a
 * false "Connected to backend" state with no way to restart the sidecar, so
 * callers must probe `/v1/system/info` before trusting the descriptor.
 */
export async function probeBackend(
    descriptor: Pick<BackendDescriptor, "host" | "port" | "session_token">,
    timeoutMs = 1500,
    fetchImpl: typeof fetch = fetch,
): Promise<boolean> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
        const resp = await fetchImpl(`${descriptorBaseUrl(descriptor)}/v1/system/info`, {
            headers: { Authorization: `Bearer ${descriptor.session_token}` },
            signal: controller.signal,
        });
        return resp.ok;
    } catch {
        return false;
    } finally {
        clearTimeout(timer);
    }
}
