import { createFileRoute } from "@tanstack/react-router";
import PracticePage from "@/components/tabs/PracticePage";

export interface PracticeSearch {
  fen?: string;
  gameId?: string;
}

export const Route = createFileRoute("/practice")({
  validateSearch: (search: Record<string, unknown>): PracticeSearch => ({
    fen: typeof search.fen === "string" ? search.fen : undefined,
    gameId: typeof search.gameId === "string" ? search.gameId : undefined,
  }),
  component: PracticePage,
});
