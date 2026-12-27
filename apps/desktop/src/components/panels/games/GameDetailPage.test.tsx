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

const theme = createTheme({});

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const BLUNDER_FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  navigateMock.mockReset();
});

describe("GameDetailPage critical-moment actions (PR-B3)", () => {
  test("Explain this move navigates to /coach?fen&move; Practice navigates to /practice?fen", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/pgn")) {
        return Promise.resolve(jsonResponse({ pgn: "1. e4 e5" }));
      }
      // The eval-graph call with limit=1 feeds the blunder fetch; the full
      // eval-graph call fails so the recharts EvalGraph does not mount.
      if (url.includes("/eval-graph?limit=1")) {
        return Promise.resolve(
          jsonResponse([
            { ply: 1, score_cp: 20, score_mate: null, move_san: "e4", classification: null },
          ]),
        );
      }
      if (url.includes("/eval-graph")) {
        return Promise.resolve(jsonResponse({}, 404));
      }
      if (url.includes("/blunders/by-fen")) {
        return Promise.resolve(
          jsonResponse({
            blunders: [
              {
                fen: BLUNDER_FEN,
                ply: 1,
                move_san: "e4",
                classification: "blunder",
                score_cp: -120,
                score_mate: null,
              },
            ],
          }),
        );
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

    fireEvent.click(explain);
    expect(navigateMock).toHaveBeenCalledWith({
      to: "/coach",
      search: { fen: BLUNDER_FEN, move: "e4" },
    });

    fireEvent.click(screen.getByText("Practice this position"));
    expect(navigateMock).toHaveBeenCalledWith({
      to: "/practice",
      search: { fen: BLUNDER_FEN },
    });
  });
});
