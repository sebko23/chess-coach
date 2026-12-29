import { afterEach, describe, expect, test, vi } from "vitest";
import { createStore, Provider } from "jotai";
import { cleanup, render, screen } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";

vi.mock("@/bindings", () => ({
  commands: {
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

import EvalGraph from "./EvalGraph";
import { backendDescriptorAtom } from "@/state/atoms/coach";
import type { components } from "@/services/coach/api";

const theme = createTheme({});

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

// A real wire payload: list[EvalPoint] (no {points} envelope, no score_cp_white).
const WIRE_POINTS: components["schemas"]["EvalPoint"][] = [
  { ply: 0, score_cp: 20, score_mate: null, move_san: null, classification: "book" },
  { ply: 1, score_cp: 350, score_mate: null, move_san: "e4", classification: "blunder" },
  { ply: 2, score_cp: -220, score_mate: null, move_san: "e5", classification: "mistake" },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function renderGraph(gameId: string | null) {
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
        <EvalGraph gameId={gameId} />
      </MantineProvider>
    </Provider>,
  );
}

describe("EvalGraph wire shape (PR-B3b)", () => {
  test("renders from the real list[EvalPoint] payload", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(WIRE_POINTS));
    renderGraph("game-1");

    expect(await screen.findByText("Evaluation Curve")).toBeTruthy();
    const called = fetchSpy.mock.calls.map((c) => String(c[0]));
    expect(called.some((u) => u.includes("/v1/games/game-1/eval-graph"))).toBe(true);
  });

  test("renders nothing with fewer than two points", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(WIRE_POINTS.slice(0, 1)));
    renderGraph("game-1");

    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByText("Evaluation Curve")).toBeNull();
  });

  test("does not fetch without a game id", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(WIRE_POINTS));
    renderGraph(null);

    await new Promise((r) => setTimeout(r, 20));
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(screen.queryByText("Evaluation Curve")).toBeNull();
  });
});
