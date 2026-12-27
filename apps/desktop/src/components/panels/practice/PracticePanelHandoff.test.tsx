import { afterEach, beforeEach, describe, expect, test } from "vitest";
import { createStore, Provider } from "jotai";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";
import { TreeStateProvider } from "@/components/common/TreeStateContext";
import { defaultTree } from "@/utils/treeReducer";
import PracticePanel from "./PracticePanel";
import { activeTabAtom, practiceStateFamily, tabsAtom } from "@/state/atoms";

const theme = createTheme({});
const TAB = "handoff-test-tab";
const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 1 1";
const AFTER_E5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2";
const AFTER_NF3 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2";
const OTHER_GAME_FEN = "8/8/8/8/8/8/8/K6k w - - 0 1";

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

function makeTree() {
  const tree = defaultTree();
  tree.root.children = [
    node(AFTER_E4, "e4", 1, [node(AFTER_E5, "e5", 2, [node(AFTER_NF3, "Nf3", 3, [])])]),
  ] as never;
  return tree;
}

function makeStore() {
  const store = createStore();
  store.set(tabsAtom, [
    { name: "handoff test", value: TAB, type: "new", gameOrigin: { kind: "none" } },
  ]);
  store.set(activeTabAtom, TAB);
  return store;
}

beforeEach(() => {
  localStorage.setItem(
    "backend-descriptor",
    JSON.stringify({
      backend_version: "0.1.0",
      host: "127.0.0.1",
      port: 8765,
      protocol_version: "1.0.0",
      session_token: "test-token",
    }),
  );
});

afterEach(() => {
  cleanup();
  localStorage.clear();
});

function renderWithHandoff(handoffFen: string, store = makeStore()) {
  render(
    <Provider store={store}>
      <MantineProvider theme={theme}>
        <TreeStateProvider id={TAB} initial={makeTree()}>
          <PracticePanel handoffFen={handoffFen} />
        </TreeStateProvider>
      </MantineProvider>
    </Provider>,
  );
  return store;
}

describe("PracticePanel handoff (PR-B3)", () => {
  test("a handed-off FEN absent from the loaded tree is NOT presented as being practised", async () => {
    const store = renderWithHandoff(OTHER_GAME_FEN);

    await waitFor(() =>
      expect(screen.getByText("Position not in the loaded practice tree")).toBeTruthy(),
    );
    // the in-tree banner is not shown and the panel stays idle (not waiting)
    expect(screen.queryByText("Position handed off from game detail")).toBeNull();
    expect(store.get(practiceStateFamily(TAB)).phase).toBe("idle");
    expect(screen.queryByText(/MakeYourMove/)).toBeNull();
  });

  test("a handed-off FEN present in the loaded tree enters the waiting state", async () => {
    const store = renderWithHandoff(AFTER_E5);

    await waitFor(() =>
      expect(screen.getByText("Position handed off from game detail")).toBeTruthy(),
    );
    await waitFor(() => expect(store.get(practiceStateFamily(TAB)).phase).toBe("waiting"));
    expect(store.get(practiceStateFamily(TAB)).currentFen).toBe(AFTER_E5);
    expect(screen.queryByText("Position not in the loaded practice tree")).toBeNull();
    expect(START_FEN).not.toBe(AFTER_E5);
  });
});
