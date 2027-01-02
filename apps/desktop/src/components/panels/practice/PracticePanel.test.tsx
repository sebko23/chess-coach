import { afterEach, describe, expect, test, vi } from "vitest";
import { Provider, createStore } from "jotai";
import { act, render, cleanup, screen, waitFor } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";
import { TreeStateProvider } from "@/components/common/TreeStateContext";
import { defaultTree } from "@/utils/treeReducer";
import PracticePanel from "./PracticePanel";
import { activeTabAtom, practiceStateFamily, tabsAtom } from "@/state/atoms";
import { backendDescriptorAtom } from "@/state/atoms/coach";

// FU-62: PracticePanel reads the narration out of the /v1/narration/explain
// response. The contract field is `narration` (NarrationResponse in
// libs/chess_coach/protocol_types/narration.py), not `text`. This test renders
// the panel in the "incorrect" phase with a backend descriptor atom and a
// mocked fetch, and asserts the narration is shown rather than the
// "No narration in response" error branch. The panel must not read a
// nonexistent localStorage key ("backend-descriptor") for the connection.

const theme = createTheme({});
const TAB = "fu62-test-tab";
const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 1 1";

function node(fen: string, san: string, halfMoves: number, children: unknown[]) {
  return {
    fen,
    move: null,
    san,
    children,
    score: null,
    depth: null,
    halfMoves,
    shapes: [],
    annotations: [],
    comment: "",
  };
}

// The panel rebuilds its deck from the current tree. buildFromTree skips the
// root (it is a prefix of the empty `start`), skips leaves, and takes a node
// whose first child carries a SAN and whose halfMoves is even for White, so a
// three-ply chain is the shortest tree that yields one practice position.
function makeTree() {
  const tree = defaultTree();
  tree.root.children = [
    node(AFTER_E4, "e4", 1, [node("after-e5", "e5", 2, [node("after-nf3", "Nf3", 3, [])])]),
  ] as never;
  return tree;
}

function makeStore() {
  const store = createStore();
  store.set(tabsAtom, [
    {
      name: "FU-62 test",
      value: TAB,
      type: "new",
      gameOrigin: { kind: "none" },
    },
  ]);
  store.set(activeTabAtom, TAB);
  store.set(practiceStateFamily(TAB), {
    phase: "incorrect",
    currentFen: START_FEN,
    playedMove: "e4",
    answer: "d4",
  });
  store.set(backendDescriptorAtom, {
    backend_version: "0.1.0",
    host: "127.0.0.1",
    port: 8765,
    protocol_version: "1.0.0",
    session_token: "test-token",
  });
  return store;
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("PracticePanel blunder narration (FU-62)", () => {
  test("renders the narration from the response's `narration` field, not the error", async () => {
    const narration = "After 1. e4, Black can answer with <move>e5</move> and the centre holds.";
    const renderedNarration = "After 1. e4, Black can answer with e5 and the centre holds.";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          narration,
          source: "llm",
          grounded: true,
          destination_label: "OpenRouter (openrouter.ai)",
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        },
      ),
    );

    render(
      <Provider store={makeStore()}>
        <MantineProvider theme={theme}>
          <TreeStateProvider id={TAB} initial={makeTree()}>
            <PracticePanel handoffEvalCp={20} />
          </TreeStateProvider>
        </MantineProvider>
      </Provider>,
    );

    await waitFor(() => {
      expect(screen.getByText(renderedNarration)).toBeTruthy();
    });
    expect(screen.getByText("AI Explanation (engine-grounded)")).toBeTruthy();
    expect(
      screen.getByText("Sends this position and engine analysis to OpenRouter (openrouter.ai)."),
    ).toBeTruthy();
    expect(fetchSpy).toHaveBeenCalled();
    expect(screen.queryByText("No narration in response")).toBeNull();
    const narrationCall = fetchSpy.mock.calls.find(([url]) =>
      String(url).endsWith("/v1/narration/explain"),
    );
    expect(narrationCall).toBeTruthy();
    const body = JSON.parse(String((narrationCall?.[1] as RequestInit).body));
    expect(body.eval_cp).toBe(20);
    const narrationCalls = fetchSpy.mock.calls.filter(([url]) =>
      String(url).endsWith("/v1/narration/explain"),
    );
    expect(narrationCalls).toHaveLength(1);
  });

  test("does not re-POST the same wrong move when descriptor atoms churn (F-B8-02)", async () => {
    const narration = "After 1. e4, Black can answer with e5 and the centre holds.";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ narration }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const store = makeStore();

    render(
      <Provider store={store}>
        <MantineProvider theme={theme}>
          <TreeStateProvider id={TAB} initial={makeTree()}>
            <PracticePanel handoffEvalCp={20} />
          </TreeStateProvider>
        </MantineProvider>
      </Provider>,
    );

    await waitFor(() => {
      expect(screen.getByText(narration)).toBeTruthy();
    });

    // Simulate the descriptor/token atoms changing while the wrong-move phase
    // is still displayed (the field duplicate-POST report). The idempotence
    // guard must keep the narration to one request for this wrong move.
    act(() => {
      store.set(backendDescriptorAtom, {
        backend_version: "0.1.0",
        host: "127.0.0.1",
        port: 8766,
        protocol_version: "1.0.0",
        session_token: "rotated-token",
      });
    });
    await new Promise((r) => setTimeout(r, 20));

    const narrationCalls = fetchSpy.mock.calls.filter(([url]) =>
      String(url).endsWith("/v1/narration/explain"),
    );
    expect(narrationCalls).toHaveLength(1);
  });
});
