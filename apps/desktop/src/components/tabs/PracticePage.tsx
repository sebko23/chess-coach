import { Portal } from "@mantine/core";
import { useAtomValue } from "jotai";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Mosaic, type MosaicNode } from "react-mosaic-component";
import "react-mosaic-component/react-mosaic-component.css";
import "@/styles/react-mosaic.css";
import Board from "@/components/boards/Board";
import { TreeStateProvider } from "@/components/common/TreeStateContext";
import PracticePanel from "@/components/panels/practice/PracticePanel";
import { practiceStateAtom } from "@/state/atoms";
import { backendBaseUrlAtom, backendTokenAtom } from "@/state/atoms/coach";
import { parseHandoff } from "@/utils/handoff";

type PracticeViewId = "practiceBoard" | "practicePanel";

const PRACTICE_LAYOUT: MosaicNode<PracticeViewId> = {
  type: "split",
  direction: "row",
  children: ["practiceBoard", "practicePanel"],
};

const fullLayout: { [viewId in PracticeViewId]: ReactNode } = {
  practiceBoard: <div id="practiceBoard" />,
  practicePanel: <div id="practicePanel" />,
};

function PracticeSurface({
  handoffFen,
  handoffPgn,
  handoffLoading,
  handoffError,
  handoffEvalCp,
}: {
  handoffFen: string | null;
  handoffPgn: string | null;
  handoffLoading: boolean;
  handoffError: string | null;
  handoffEvalCp: number | null;
}) {
  const boardRef = useRef<HTMLDivElement | null>(null);
  const practiceState = useAtomValue(practiceStateAtom);
  const practicing = practiceState.phase === "waiting" || practiceState.phase === "correct";

  return (
    <>
      <Mosaic<PracticeViewId>
        renderTile={(id) => fullLayout[id] as React.ReactElement}
        value={PRACTICE_LAYOUT}
        onChange={() => undefined}
        resize={{ minimumPaneSizePercentage: 0 }}
      />
      <Portal target="#practiceBoard" style={{ height: "100%" }}>
        <Board practicing={practicing} editingMode={false} boardRef={boardRef} />
      </Portal>
      <Portal target="#practicePanel" style={{ height: "100%" }}>
        <PracticePanel
          handoffFen={handoffFen}
          handoffPgn={handoffPgn}
          handoffLoading={handoffLoading}
          handoffError={handoffError}
          handoffEvalCp={handoffEvalCp}
        />
      </Portal>
    </>
  );
}

export default function PracticePage() {
  // GameDetailPage -> Practice handoff: /practice?fen=...&gameId=...
  // The page fetches the game's PGN and hands it to the panel, which loads it
  // into the practice tree so the handed position can be drilled and scored.
  const { fen, gameId, evalCp } = parseHandoff(
    typeof window !== "undefined" ? window.location.search : "",
  );
  const baseUrl = useAtomValue(backendBaseUrlAtom);
  const token = useAtomValue(backendTokenAtom);
  const [handoffPgn, setHandoffPgn] = useState<string | null>(null);
  const [handoffLoading, setHandoffLoading] = useState(false);
  const [handoffError, setHandoffError] = useState<string | null>(null);

  useEffect(() => {
    if (!fen || !gameId || !baseUrl || !token) return;
    let cancelled = false;
    setHandoffLoading(true);
    setHandoffError(null);
    fetch(`${baseUrl}/v1/games/${encodeURIComponent(gameId)}/pgn`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async (resp) => {
        if (!resp.ok) throw new Error(`PGN: HTTP ${resp.status}`);
        return resp.text();
      })
      .then((text) => {
        if (!cancelled) {
          setHandoffPgn(text);
          setHandoffLoading(false);
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setHandoffError(e instanceof Error ? e.message : "Failed to load the game");
          setHandoffLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [fen, gameId, baseUrl, token]);

  return (
    <TreeStateProvider id="practice">
      <PracticeSurface
        handoffFen={fen}
        handoffPgn={handoffPgn}
        handoffLoading={handoffLoading}
        handoffError={handoffError}
        handoffEvalCp={evalCp}
      />
    </TreeStateProvider>
  );
}
