import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { createStore, Provider } from "jotai";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MantineProvider, createTheme } from "@mantine/core";
import { TreeStateProvider } from "@/components/common/TreeStateContext";
import { defaultTree } from "@/utils/treeReducer";
import PracticePanel from "./PracticePanel";
import { activeTabAtom, practiceStateFamily, tabsAtom } from "@/state/atoms";

vi.mock("@/bindings", () => ({
  commands: {
    lexPgn: vi.fn(async (pgn: string) => {
      const tokens: unknown[] = [];
      const headerRe = /^\[(\w+)\s+"((?:[^"\\]|\\.)*)"\]\s*$/gm;
      let hm: RegExpExecArray | null;
      while ((hm = headerRe.exec(pgn)) !== null) {
        tokens.push({ type: "Header", value: { tag: hm[1], value: hm[2] } });
      }
      const movetext = pgn.replace(/^\[.*\]\s*$/gm, "");
      const re = /\(|\)|\{[^}]*\}|\$\d+|[^\s()]+/g;
      let m: RegExpExecArray | null;
      while ((m = re.exec(movetext)) !== null) {
        const t = m[0];
        if (t === "(") tokens.push({ type: "ParenOpen" });
        else if (t === ")") tokens.push({ type: "ParenClose" });
        else if (t.startsWith("{")) tokens.push({ type: "Comment", value: t.slice(1, -1) });
        else if (/^\d+\.+$/.test(t)) continue;
        else if (["1-0", "0-1", "1/2-1/2", "*"].includes(t))
          tokens.push({ type: "Outcome", value: t });
        else tokens.push({ type: "San", value: t });
      }
      return { status: "ok", data: tokens };
    }),
  },
}));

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

function renderWithHandoff(handoffFen: string, store = makeStore(), handoffPgn?: string) {
  render(
    <Provider store={store}>
      <MantineProvider theme={theme}>
        <TreeStateProvider id={TAB} initial={makeTree()}>
          <PracticePanel handoffFen={handoffFen} handoffPgn={handoffPgn} />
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

  test("a handed FEN at the end of the tree is not presented as playable", async () => {
    const store = renderWithHandoff(AFTER_NF3);
    await waitFor(() =>
      expect(screen.getByText("Position has no continuation to practise")).toBeTruthy(),
    );
    expect(store.get(practiceStateFamily(TAB)).phase).toBe("idle");
  });

  test("a handed-off game PGN is loaded into the practice tree when the FEN is missing", async () => {
    const pgn = '[Event "Test"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 1-0\n';
    const store = renderWithHandoff(AFTER_E5, makeStore(), pgn);

    await waitFor(() =>
      expect(screen.getByText("Position handed off from game detail")).toBeTruthy(),
    );
    await waitFor(() => expect(store.get(practiceStateFamily(TAB)).phase).toBe("waiting"));
    expect(store.get(practiceStateFamily(TAB)).currentFen).toBe(AFTER_E5);
    expect(screen.queryByText("Position not in the loaded practice tree")).toBeNull();
  });
});
