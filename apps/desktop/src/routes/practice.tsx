import { createFileRoute } from "@tanstack/react-router";
import PracticePage from "@/components/tabs/PracticePage";

export interface PracticeSearch {
  fen?: string;
  gameId?: string;
  evalCp?: number;
}

export const Route = createFileRoute("/practice")({
  validateSearch: (search: Record<string, unknown>): PracticeSearch => ({
    fen: typeof search.fen === "string" ? search.fen : undefined,
    gameId: typeof search.gameId === "string" ? search.gameId : undefined,
    evalCp: typeof search.evalCp === "number" ? search.evalCp : undefined,
  }),
  component: PracticePage,
});
