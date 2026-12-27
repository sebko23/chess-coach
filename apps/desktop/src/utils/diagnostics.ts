import type { BackendDescriptor } from "@/state/atoms/coach";

/** One `/v1/system/health` component entry (protocol-types HealthCheckComponent). */
export interface DiagnosticHealthComponent {
    name: string;
    status: string;
    message?: string | null;
}

/** The `/v1/system/health` payload shape the diagnostics card reads. */
export interface DiagnosticHealth {
    status: string;
    components?: DiagnosticHealthComponent[];
    uptime_seconds?: number;
}

export interface DiagnosticBundleInput {
    appVersion: string;
    platform: string;
    descriptor: BackendDescriptor | null;
    health: DiagnosticHealth | null;
    sidecarPresent: boolean | null;
}

/**
 * Build the plain-text diagnostic bundle for the "Copy Diagnostic Bundle" button.
 *
 * PR-B3 hard rule: the bundle never contains a secret. The descriptor's
 * `session_token` is deliberately not copied — only host/port are read — and
 * the health payload is secret-free by backend contract (PR-B1). No PGN, no
 * API key, no bearer token, no URL userinfo.
 */
export function buildDiagnosticBundle(input: DiagnosticBundleInput): string {
    const bundle = {
        app: "chess-coach",
        appVersion: input.appVersion,
        platform: input.platform,
        backend: input.descriptor
            ? {
                  host: input.descriptor.host,
                  port: input.descriptor.port,
                  backendVersion: input.descriptor.backend_version,
                  protocolVersion: input.descriptor.protocol_version,
              }
            : null,
        sidecarPresent: input.sidecarPresent,
        health: input.health,
    };
    return JSON.stringify(bundle, null, 2);
}
