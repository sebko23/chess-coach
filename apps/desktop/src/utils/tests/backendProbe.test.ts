import { describe, expect, test, vi } from "vitest";
import { descriptorBaseUrl, probeBackend } from "../backendProbe";

const DESCRIPTOR = {
    host: "127.0.0.1",
    port: 18080,
    session_token: "test-token",
};

describe("backendProbe", () => {
    test("builds the base URL and normalizes the 0.0.0.0 wildcard host", () => {
        expect(descriptorBaseUrl(DESCRIPTOR)).toBe("http://127.0.0.1:18080");
        expect(descriptorBaseUrl({ ...DESCRIPTOR, host: "0.0.0.0" })).toBe(
            "http://127.0.0.1:18080",
        );
    });

    test("returns true when /v1/system/info answers ok with the descriptor token", async () => {
        const fetchImpl = vi.fn(
            async () => new Response(JSON.stringify({ backend_version: "0.1.0" }), { status: 200 }),
        ) as unknown as typeof fetch;
        await expect(probeBackend(DESCRIPTOR, 1500, fetchImpl)).resolves.toBe(true);
        expect(fetchImpl).toHaveBeenCalledTimes(1);
        const [url, init] = vi.mocked(fetchImpl).mock.calls[0] as [string, RequestInit];
        expect(url).toBe("http://127.0.0.1:18080/v1/system/info");
        expect(new Headers(init.headers).get("Authorization")).toBe("Bearer test-token");
    });

    test("returns false for a non-2xx response (e.g. a stale token)", async () => {
        const fetchImpl = vi.fn(
            async () => new Response("unauthorized", { status: 401 }),
        ) as unknown as typeof fetch;
        await expect(probeBackend(DESCRIPTOR, 1500, fetchImpl)).resolves.toBe(false);
    });

    test("returns false when the backend is not listening (connection failure)", async () => {
        const fetchImpl = vi.fn(async () => {
            throw new TypeError("fetch failed");
        }) as unknown as typeof fetch;
        await expect(probeBackend(DESCRIPTOR, 1500, fetchImpl)).resolves.toBe(false);
    });
});
