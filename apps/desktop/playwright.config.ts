import { defineConfig, devices } from "@playwright/test";

// Manual/local E2E entry for Beta-1 (PR-B4). Bring up a live gateway first,
// then run:
//   E2E_GATEWAY_PORT=18089 pnpm test:e2e tests/e2e/core-loop.spec.ts
// Vite serves the frontend in a browser; the spec installs a Tauri IPC stub
// (descriptor + lex_pgn) via addInitScript so no Tauri window is needed.
//
// PLAYWRIGHT_CHROMIUM_EXECUTABLE lets a host reuse an already-installed
// Chromium instead of downloading the pinned Playwright build.
const chromiumExecutable = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE || undefined;

export default defineConfig({
    testDir: "./tests/e2e",
    outputDir: "test-results",
    fullyParallel: false,
    forbidOnly: !!process.env.CI,
    retries: 0,
    workers: 1,
    reporter: [["list"], ["html", { outputFolder: "playwright-report" }]],
    use: {
        baseURL: process.env.E2E_BASE_URL || "http://localhost:1420",
        trace: "on-first-retry",
        screenshot: "only-on-failure",
        launchOptions: chromiumExecutable ? { executablePath: chromiumExecutable } : {},
    },
    projects: [
        {
            name: "chromium",
            use: { ...devices["Desktop Chrome"] },
        },
    ],
    webServer: {
        command: "pnpm start-vite",
        url: "http://localhost:1420",
        reuseExistingServer: true,
        timeout: 120000,
    },
});
