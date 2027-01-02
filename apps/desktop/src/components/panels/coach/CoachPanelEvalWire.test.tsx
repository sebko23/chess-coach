import { afterEach, describe, expect, test, vi } from "vitest";
import { atom, createStore, Provider } from "jotai";
import { cleanup, render, waitFor } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";

vi.mock("@/bindings", () => ({
  commands: {
    sidecarAvailable: vi.fn(async () => false),
    readBackendDescriptor: vi.fn(async () => ({
      status: "ok",
      data: JSON.stringify({
        backend_version: "0.1.0",
        host: "127.0.0.1",
        port: 8765,
        protocol_version: "1.0.0",
        session_token: "test-token",
      }),
    })),
    backendPaths: vi.fn(async () => ({ status: "error" })),
  },
}));

vi.mock("@/utils/backendProbe", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/utils/backendProbe")>();
  return { ...actual, probeBackend: vi.fn(async () => true) };
});

// CoachPanel's only import from "@/state/atoms" is the active-tab game id.
vi.mock("@/state/atoms", async () => {
  const { atom } = await import("jotai");
  return { currentGameIdAtom: atom<string | null>("game-1") };
});

import CoachPanel from "./CoachPanel";
import { backendDescriptorAtom } from "@/state/atoms/coach";
import type { components } from "@/services/coach/api";

const theme = createTheme({});

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const LIVE_FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";

// Real wire shape: list[EvalPoint] directly.
const WIRE_POINTS: components["schemas"]["EvalPoint"][] = [
  { ply: 0, score_cp: 20, score_mate: null, move_san: null, classification: "book" },
  { ply: 1, score_cp: 350, score_mate: null, move_san: "e4", classification: "blunder" },
];

const NARRATION = {
  fen: LIVE_FEN,
  narration: "Engine-only narration.",
  depth_reached: 10,
  best_move: "e2e4",
  score_display: "+0.20",
  pv_moves: ["e2e4"],
  source: "template",
  grounded: false,
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  sessionStorage.clear();
});

describe("CoachPanel eval-graph wire shape (PR-B3b)", () => {
  test("populates eval points from list[EvalPoint] and sends white-POV eval_cp", async () => {
    sessionStorage.setItem(
      "tabs",
      JSON.stringify([{ name: "t", value: "tab-1", type: "analysis" }]),
    );
    sessionStorage.setItem("activeTab", "tab-1");
    sessionStorage.setItem(
      "tab-1",
      JSON.stringify({ state: { root: { fen: LIVE_FEN, children: [] }, position: [] } }),
    );

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/v1/narration/explain")) {
          return Promise.resolve(jsonResponse(NARRATION));
        }
        if (url.includes("/eval-graph")) {
          return Promise.resolve(jsonResponse(WIRE_POINTS));
        }
        if (url.includes("/blunders/by-fen")) {
          return Promise.resolve(jsonResponse({ blunders: [] }));
        }
        return Promise.resolve(jsonResponse({}, 404));
      });

    const store = createStore();
    store.set(backendDescriptorAtom, {
      backend_version: "0.1.0",
      host: "127.0.0.1",
      port: 8765,
      protocol_version: "1.0.0",
      session_token: "test-token",
    });

    render(
      <Provider store={store}>
        <MantineProvider theme={theme}>
          <CoachPanel />
        </MantineProvider>
      </Provider>,
    );

    await waitFor(
      () => {
        const call = fetchSpy.mock.calls.find(([u]) => String(u).includes("/v1/narration/explain"));
        expect(call).toBeTruthy();
      },
      { timeout: 5000 },
    );

    const narrationCall = fetchSpy.mock.calls.find(([u]) =>
      String(u).includes("/v1/narration/explain"),
    );
    const init = narrationCall?.[1] as RequestInit;
    const body = JSON.parse(String(init.body)) as {
      fen: string;
      eval_cp: number | null;
      move_san: string | null;
    };
    // currentPly = last wire point (ply 1); its side-to-move score +350
    // (Black POV) is -350 from White POV.
    expect(body.fen).toBe(LIVE_FEN);
    expect(body.eval_cp).toBe(-350);
    expect(body.move_san).toBe("e4");

    const calls = fetchSpy.mock.calls.map(([u]) => String(u));
    expect(calls.some((u) => u.includes("/v1/games/game-1/eval-graph"))).toBe(true);
  });

  test("handoff evalCp and ply reach narration even when the eval graph is empty (F-02)", async () => {
    window.history.replaceState(
      {},
      "",
      `/coach?fen=${encodeURIComponent(LIVE_FEN)}&move=Nxe5&gameId=game-1&ply=7&evalCp=-307`,
    );
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/v1/narration/explain")) {
          return Promise.resolve(jsonResponse(NARRATION));
        }
        if (url.includes("/eval-graph")) {
          return Promise.resolve(jsonResponse([]));
        }
        if (url.includes("/blunders/by-fen")) {
          return Promise.resolve(jsonResponse({ blunders: [] }));
        }
        return Promise.resolve(jsonResponse({}, 404));
      });

    const store = createStore();
    store.set(backendDescriptorAtom, {
      backend_version: "0.1.0",
      host: "127.0.0.1",
      port: 8765,
      protocol_version: "1.0.0",
      session_token: "test-token",
    });

    render(
      <Provider store={store}>
        <MantineProvider theme={theme}>
          <CoachPanel />
        </MantineProvider>
      </Provider>,
    );

    await waitFor(
      () => {
        const call = fetchSpy.mock.calls.find(([u]) => String(u).includes("/v1/narration/explain"));
        expect(call).toBeTruthy();
      },
      { timeout: 5000 },
    );

    const narrationCall = fetchSpy.mock.calls.find(([u]) =>
      String(u).includes("/v1/narration/explain"),
    );
    const init = narrationCall?.[1] as RequestInit;
    const body = JSON.parse(String(init.body)) as {
      fen: string;
      eval_cp: number | null;
      move_san: string | null;
      game_phase?: string | null;
    };
    expect(body.fen).toBe(LIVE_FEN);
    expect(body.eval_cp).toBe(-307);
    expect(body.move_san).toBe("Nxe5");
    expect(body.game_phase).toBe("opening");
  });
});
