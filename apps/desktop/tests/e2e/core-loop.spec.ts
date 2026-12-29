import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { makeFen } from "chessops/fen";
import { parsePgn, startingPosition } from "chessops/pgn";
import { parseSan } from "chessops/san";

/**
 * Beta-1 core-loop E2E (PR-B4): against a LIVE gateway with Stockfish,
 * exercise import PGN -> eval graph -> blunder row -> Explain -> Practice
 * using samples/beta-sample-game.pgn.
 *
 * Manual run (documented in the PR body):
 *   CHESS_COACH_DATA_DIR=... CHESS_COACH_PORT=18089 \
 *   CHESS_COACH_BACKEND_TOKEN=devtoken123 \
 *   CHESS_COACH_STOCKFISH_PATH=<stockfish> \
 *     python -m chess_coach.gateway &
 *   E2E_GATEWAY_PORT=18089 pnpm test:e2e tests/e2e/core-loop.spec.ts
 *
 * The frontend is served by Vite; a Tauri IPC stub (backend descriptor +
 * PGN lexer) is installed via addInitScript so the browser drives the real
 * React app without a Tauri window.
 */

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SAMPLE_PGN_PATH = path.resolve(HERE, "../../../../samples/beta-sample-game.pgn");
const SAMPLE_PGN = fs.readFileSync(SAMPLE_PGN_PATH, "utf8");

const GATEWAY_HOST = process.env.E2E_GATEWAY_HOST || "127.0.0.1";
const GATEWAY_PORT = Number(process.env.E2E_GATEWAY_PORT || "18089");
const GATEWAY_TOKEN = process.env.E2E_GATEWAY_TOKEN || "devtoken123";

const EXPECTED_PLY = 7;
const EXPECTED_MOVE = "Nxe5";

function annotateFens(pgn: string): string[] {
    const games = parsePgn(pgn);
    if (games.length === 0) return [];
    const game = games[0];
    const start = startingPosition(game.headers);
    if (start.isErr) return [];
    const pos = start.unwrap();
    const fens = [makeFen(pos.toSetup())];
    for (const node of game.moves.mainline()) {
        const move = parseSan(pos, node.san);
        if (!move) break;
        pos.play(move);
        fens.push(makeFen(pos.toSetup()));
    }
    return fens;
}

// Explain keeps the position AFTER the move; Practice drills the blunderer's
// own move from the position BEFORE it (White to move at ply 6, answer 4.Nxe5).
const SAMPLE_FENS = annotateFens(SAMPLE_PGN);
const FEN_AFTER_BLUNDER = SAMPLE_FENS[EXPECTED_PLY];
const PRACTICE_FEN = SAMPLE_FENS[EXPECTED_PLY - 1];
if (!FEN_AFTER_BLUNDER || !PRACTICE_FEN) {
    throw new Error("sample PGN did not yield FENs around the expected blunder ply");
}

test("core loop: import -> eval graph -> blunder row -> Explain -> Practice", async ({ page }) => {
    const narrationRequests: Array<Record<string, unknown>> = [];
    page.on("request", (req) => {
        if (req.url().includes("/v1/narration/explain")) {
            try {
                narrationRequests.push(req.postDataJSON());
            } catch {
                // ignore malformed capture
            }
        }
    });

    await page.addInitScript(
        ({ host, port, token }: { host: string; port: number; token: string }) => {
            let cbId = 0;
            const callbacks: Record<number, unknown> = {};
            function lexPgn(pgn: string) {
                const tokens: unknown[] = [];
                const headerRe = /^\[(\w+)\s+"((?:[^"\\]|\\.)*)"\]\s*$/gm;
                let hm: RegExpExecArray | null;
                while ((hm = headerRe.exec(pgn)) !== null) {
                    tokens.push({
                        type: "Header",
                        value: { tag: hm[1], value: hm[2].replace(/\\"/g, '"') },
                    });
                }
                const movetext = pgn.replace(/^\[.*\]\s*$/gm, "");
                const re = /\(|\)|\{[^}]*\}|\$\d+|[^\s()]+/g;
                let m: RegExpExecArray | null;
                while ((m = re.exec(movetext)) !== null) {
                    const t = m[0];
                    if (t === "(") tokens.push({ type: "ParenOpen" });
                    else if (t === ")") tokens.push({ type: "ParenClose" });
                    else if (t.startsWith("{"))
                        tokens.push({ type: "Comment", value: t.slice(1, -1) });
                    else if (t.startsWith("$")) tokens.push({ type: "Nag", value: t.slice(1) });
                    else if (/^\d+\.+$/.test(t)) continue;
                    else if (["1-0", "0-1", "1/2-1/2", "*"].includes(t))
                        tokens.push({ type: "Outcome", value: t });
                    else tokens.push({ type: "San", value: t });
                }
                return tokens;
            }
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            const w = window as any;
            w.__TAURI_OS_PLUGIN_INTERNALS__ = {
                eol: "\r\n",
                platform: "win32",
                version: "10.0.19045",
                family: "windows",
                os_type: "windows",
                arch: "x86_64",
                exe_extension: "exe",
            };
            w.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener: () => {} };
            w.__TAURI_INTERNALS__ = {
                metadata: {
                    currentWindow: { label: "main" },
                    currentWebview: { label: "main", windowLabel: "main" },
                },
                transformCallback: (cb: unknown) => {
                    const id = ++cbId;
                    callbacks[id] = cb;
                    return id;
                },
                unregisterCallback: (id: number) => {
                    delete callbacks[id];
                },
                convertFileSrc: (p: string) => p,
                invoke: async (cmd: string, args?: { pgn?: string }) => {
                    if (cmd === "lex_pgn") return lexPgn((args && args.pgn) || "");
                    if (cmd === "read_backend_descriptor")
                        return JSON.stringify({
                            backend_version: "0.1.0",
                            host,
                            port,
                            protocol_version: "1.0.0",
                            session_token: token,
                        });
                    if (cmd === "sidecar_available") return false;
                    if (cmd === "backend_paths")
                        return {
                            descriptorPath: "C:/tmp/backend.json",
                            dataDir: "C:/tmp",
                            sqlitePath: "C:/tmp/db",
                        };
                    if (cmd === "plugin:event|listen") return 1;
                    if (cmd === "plugin:app|version") return "0.1.0";
                    if (cmd === "plugin:path|resolve_directory") return "C:/tmp";
                    if (cmd === "plugin:path|resolve") return "C:/tmp/x";
                    if (cmd === "plugin:fs|exists") return false;
                    if (cmd === "plugin:os|locale") return "en-US";
                    if (cmd === "plugin:os|hostname") return "host";
                    return null;
                },
            };
        },
        { host: GATEWAY_HOST, port: GATEWAY_PORT, token: GATEWAY_TOKEN },
    );

    // 1. Import the sample PGN through the Games page file input.
    await page.goto("/games");
    await expect(page.getByText("Imported Games")).toBeVisible();
    await page.locator('input[type="file"]').setInputFiles(SAMPLE_PGN_PATH);
    await expect(page.getByText(/Imported 1 game/)).toBeVisible({ timeout: 30000 });

    // 2. Open the imported game row (fires the PGN text fetch and route change).
    const gameRow = page
        .locator("table tbody tr")
        .filter({ hasText: "Sample Player" })
        .filter({ hasText: "Sample Opponent" })
        .first();
    await expect(gameRow).toBeVisible();
    await gameRow.click();
    await expect(page).toHaveURL(/\/games\/.+/);
    await expect(page.getByRole("heading", { name: "Game Detail" })).toBeVisible();

    // 3. The eval graph is computed lazily; wait for the classified rows.
    await expect(page.getByText(/Blunders & Mistakes \(/)).toBeVisible({ timeout: 90000 });
    const blunderRow = page.locator("table tbody tr").filter({ hasText: "blunder" }).first();
    await expect(blunderRow).toContainText(EXPECTED_MOVE);
    const cells = await blunderRow.locator("td").allInnerTexts();
    expect(Number(cells[0].trim())).toBe(EXPECTED_PLY);
    expect(cells[1].trim()).toBe(EXPECTED_MOVE);
    expect(cells[2].trim().toLowerCase()).toBe("blunder");
    await test.info().attach("blunder-row.png", {
        body: await page.screenshot({ fullPage: true }),
        contentType: "image/png",
    });

    // 4. Explain this move -> Coach handoff; the narration request must carry
    //    the blunder position's own FEN and move.
    await blunderRow.getByRole("button", { name: "Explain this move" }).click();
    await expect(page).toHaveURL(/\/coach/);
    await expect(page.getByText("Coach Analysis")).toBeVisible({ timeout: 30000 });
    expect(narrationRequests.length).toBeGreaterThan(0);
    expect(narrationRequests[0].fen).toBe(FEN_AFTER_BLUNDER);
    expect(narrationRequests[0].move_san).toBe(EXPECTED_MOVE);
    await test.info().attach("coach-handoff.png", {
        body: await page.screenshot({ fullPage: true }),
        contentType: "image/png",
    });

    // 5. Back to the detail page, Practice this position -> /practice handoff.
    await page.goBack();
    await expect(page.getByRole("heading", { name: "Game Detail" })).toBeVisible();
    const blunderRowAgain = page.locator("table tbody tr").filter({ hasText: "blunder" }).first();
    await expect(blunderRowAgain).toContainText(EXPECTED_MOVE);
    await blunderRowAgain.getByRole("button", { name: "Practice this position" }).click();
    await expect(page).toHaveURL(/\/practice/);
    const practiceUrl = new URL(page.url());
    expect(practiceUrl.searchParams.get("fen")).toBe(PRACTICE_FEN);
    expect(practiceUrl.searchParams.get("gameId")).toBeTruthy();
    // The game PGN is fetched and loaded into the practice tree, so the handed
    // position becomes drillable and the panel enters the waiting state.
    await expect(page.getByText("Position handed off from game detail")).toBeVisible({
        timeout: 30000,
    });
    await expect(page.getByText("Make your move on the board...")).toBeVisible();
    await expect(page.getByText("Position not in the loaded practice tree")).toHaveCount(0);
    await test.info().attach("practice-handoff.png", {
        body: await page.screenshot({ fullPage: true }),
        contentType: "image/png",
    });

    // Make the blunderer's own move 4.Nxe5 (White knight f3 -> e5) on the
    // white-oriented board (White to move at the handed position) and assert
    // the drill scores it.
    const board = page.locator("cg-board").first();
    await expect(board).toBeVisible({ timeout: 15000 });
    const bbox = await board.boundingBox();
    if (!bbox) throw new Error("chess board has no bounding box");
    const squareSize = bbox.width / 8;
    const clickSquare = async (file: number, rank: number) => {
        // orientation is white: x = file * size, y = (8 - rank) * size
        const x = bbox.x + (file + 0.5) * squareSize;
        const y = bbox.y + (8 - rank + 0.5) * squareSize;
        await page.mouse.click(x, y);
    };
    await clickSquare(5, 3); // f3
    await page.waitForTimeout(150);
    await clickSquare(4, 5); // e5
    await expect(page.getByText("Correct!")).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("How difficult was this?")).toBeVisible();
    await test.info().attach("practice-correct.png", {
        body: await page.screenshot({ fullPage: true }),
        contentType: "image/png",
    });
});
