import { createFileRoute } from "@tanstack/react-router";
import CoachPanel from "@/components/panels/coach/CoachPanel";

export interface CoachSearch {
  fen?: string;
  move?: string;
  gameId?: string;
  ply?: number;
  evalCp?: number;
}

export const Route = createFileRoute("/coach")({
  validateSearch: (search: Record<string, unknown>): CoachSearch => ({
    fen: typeof search.fen === "string" ? search.fen : undefined,
    move: typeof search.move === "string" ? search.move : undefined,
    gameId: typeof search.gameId === "string" ? search.gameId : undefined,
    ply: typeof search.ply === "number" ? search.ply : undefined,
    evalCp: typeof search.evalCp === "number" ? search.evalCp : undefined,
  }),
  component: CoachPanel,
});
