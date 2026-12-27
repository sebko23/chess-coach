import { afterEach, describe, expect, test, vi } from "vitest";
import { createStore, Provider } from "jotai";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";

const navigateMock = vi.fn();

vi.mock("@tanstack/react-router", () => ({
  useNavigate: () => navigateMock,
  useParams: () => ({ gameId: "game-1" }),
}));

import GameDetailPage from "./GameDetailPage";
import { backendDescriptorAtom } from "@/state/atoms/coach";
import type { components } from "@/services/coach/api";

const theme = createTheme({});

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

// The FEN of the position after 1. e4 (ply 1) — what the positions table
// stores and what the by-fen route matches against.
const FEN_AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";

// The fixture is the generated wire schema: BlunderOut has NO move_san.
const BLUNDER: components["schemas"]["BlunderOut"] = {
  position_id: "game-1:1",
  fen: FEN_AFTER_E4,
  game_id: "game-1",
  ply: 1,
  score_cp: -120,
  classification: "blunder",
  cp_delta: -140,
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  navigateMock.mockReset();
});

describe("GameDetailPage critical-moment actions (PR-B3)", () => {
  test("BlunderOut fixture carries no move_san (the wire cannot produce one)", () => {
    expect("move_san" in BLUNDER).toBe(false);
  });

  test("blunder by-fen lookup sends a real FEN; actions carry fen + move from the eval graph", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/pgn")) {
          return Promise.resolve(jsonResponse({ pgn: "1. e4 e5" }));
        }
        if (url.includes("/eval-graph")) {
          return Promise.resolve(
            jsonResponse([
              { ply: 1, score_cp: 20, score_mate: null, move_san: "e4", classification: null },
            ]),
          );
        }
        if (url.includes("/blunders/by-fen")) {
          return Promise.resolve(jsonResponse({ blunders: [BLUNDER] }));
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
          <GameDetailPage />
        </MantineProvider>
      </Provider>,
    );

    const explain = await screen.findByText("Explain this move");
    expect(screen.getByText("Practice this position")).toBeTruthy();

    // The by-fen query is the encoded real position FEN, never the SAN move.
    const called = fetchSpy.mock.calls.map((c) => String(c[0]));
    const blunderUrl = called.find((u) => u.includes("/blunders/by-fen")) ?? "";
    expect(blunderUrl).toContain(`fen=${encodeURIComponent(FEN_AFTER_E4)}`);
    expect(blunderUrl).not.toContain("fen=e4");

    fireEvent.click(explain);
    expect(navigateMock).toHaveBeenCalledWith({
      to: "/coach",
      search: { fen: FEN_AFTER_E4, move: "e4" },
    });

    fireEvent.click(screen.getByText("Practice this position"));
    expect(navigateMock).toHaveBeenCalledWith({
      to: "/practice",
      search: { fen: FEN_AFTER_E4 },
    });
  });
});
