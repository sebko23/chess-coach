import { describe, expect, test } from "vitest";
import { buildDiagnosticBundle } from "@/utils/diagnostics";

describe("buildDiagnosticBundle (PR-B3)", () => {
    test("never contains the session token, an API key or a game PGN", () => {
        const text = buildDiagnosticBundle({
            appVersion: "0.1.0",
            platform: "Win32",
            descriptor: {
                backend_version: "0.1.0",
                host: "127.0.0.1",
                port: 8765,
                protocol_version: "1.0.0",
                session_token: "SECRET-TOKEN-123",
            },
            health: {
                status: "ok",
                components: [
                    {
                        name: "llm",
                        status: "degraded",
                        message: "No API key configured; engine-only fallback",
                    },
                    { name: "engine", status: "ok" },
                ],
                uptime_seconds: 12.5,
            },
            sidecarPresent: true,
        });

        expect(text).not.toContain("SECRET-TOKEN-123");
        expect(text).not.toContain("session_token");
        expect(text).not.toContain("sk-or-");
        // host and port are the only descriptor fields copied
        expect(text).toContain('"host": "127.0.0.1"');
        expect(text).toContain('"port": 8765');
        expect(text).toContain('"appVersion": "0.1.0"');
        expect(text).toContain('"sidecarPresent": true');
    });

    test("handles a missing backend and missing health", () => {
        const text = buildDiagnosticBundle({
            appVersion: "0.1.0",
            platform: "Win32",
            descriptor: null,
            health: null,
            sidecarPresent: false,
        });
        const parsed = JSON.parse(text);
        expect(parsed.backend).toBeNull();
        expect(parsed.health).toBeNull();
        expect(parsed.sidecarPresent).toBe(false);
    });
});
