import { afterEach, describe, expect, test, vi } from "vitest";
import { createStore, Provider } from "jotai";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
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

// GET /v1/games/{id}/pgn is a PlainTextResponse (OpenAPI: "text/plain": string)
// — the raw PGN text, not a JSON envelope.
const PGN_TEXT = '[Event "Test"]\n[Result "*"]\n\n1. e4 e5';

const textResponse = (body: string) =>
  new Response(body, { status: 200, headers: { "Content-Type": "text/plain" } });

// The FEN of the position after 1. e4 (ply 1) — what the positions table
// stores (python-chess board.fen()).
const FEN_AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";
const FEN_BEFORE_E4 = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

// GET /v1/games/{id}/eval-graph returns list[EvalPoint] ordered by ply and
// ALWAYS starts at ply 0 (the starting position). The fixture is typed as the
// generated schema and includes ply 0 so it is a shape the wire can produce.
const EVAL_POINTS: components["schemas"]["EvalPoint"][] = [
  { ply: 0, score_cp: 20, score_mate: null, move_san: null, classification: "book" },
  { ply: 1, score_cp: -120, score_mate: null, move_san: "e4", classification: "blunder" },
  { ply: 2, score_cp: 10, score_mate: null, move_san: "e5", classification: "good" },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  navigateMock.mockReset();
});

function renderPage() {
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
}

describe("GameDetailPage critical-moment actions (PR-B3)", () => {
  test("actions come from this game's classified eval points; fen from the PGN", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/pgn")) {
          return Promise.resolve(textResponse(PGN_TEXT));
        }
        if (url.includes("/eval-graph")) {
          return Promise.resolve(jsonResponse(EVAL_POINTS));
        }
        return Promise.resolve(jsonResponse({}, 404));
      });

    renderPage();

    const explain = await screen.findByText("Explain this move");
    expect(screen.getByText("Practice this position")).toBeTruthy();
    // Only the blunder at ply 1 is listed; book/good positions are not.
    expect(screen.getByText("Blunders & Mistakes (1)")).toBeTruthy();
    expect(screen.queryByText("e5")).toBeNull();

    // The rows come from the game's own eval graph — no single-FEN lookup
    // (which would match the same FEN across every game in the database).
    const called = fetchSpy.mock.calls.map((c) => String(c[0]));
    expect(called.some((u) => u.includes("/blunders/"))).toBe(false);

    fireEvent.click(explain);
    expect(navigateMock).toHaveBeenCalledWith({
      to: "/coach",
      search: { fen: FEN_AFTER_E4, move: "e4", gameId: "game-1", ply: 1, evalCp: 120 },
    });

    fireEvent.click(screen.getByText("Practice this position"));
    // Drill the blunderer's own move: the position BEFORE 1. e4, White to move.
    expect(navigateMock).toHaveBeenCalledWith({
      to: "/practice",
      search: { fen: FEN_BEFORE_E4, gameId: "game-1", evalCp: 20 },
    });
  });

  test("a game with no classified critical moment shows no actions or rows", async () => {
    const benign: components["schemas"]["EvalPoint"][] = [
      { ply: 0, score_cp: 20, score_mate: null, move_san: null, classification: "book" },
      { ply: 1, score_cp: 20, score_mate: null, move_san: "e4", classification: "good" },
    ];
    vi.spyOn(globalThis, "fetch").mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/pgn")) {
        return Promise.resolve(textResponse(PGN_TEXT));
      }
      if (url.includes("/eval-graph")) {
        return Promise.resolve(jsonResponse(benign));
      }
      return Promise.resolve(jsonResponse({}, 404));
    });

    renderPage();

    await screen.findByText("Evaluation Graph");
    await waitFor(() => expect(screen.queryByText("Loading game details…")).toBeNull());
    expect(screen.queryByText("Explain this move")).toBeNull();
    expect(screen.queryByText(/Blunders & Mistakes/)).toBeNull();
  });
});
