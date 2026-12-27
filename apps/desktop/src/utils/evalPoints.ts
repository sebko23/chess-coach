import type { components } from "@/services/coach/api";

/** Wire shape of GET /v1/games/{game_id}/eval-graph (list[EvalPoint]). */
export type WireEvalPoint = components["schemas"]["EvalPoint"];

/** Display shape consumed by SuggestionList / the graph (White POV). */
export interface DisplayEvalPoint {
    ply: number;
    move_san: string;
    score_cp_white: number;
    best_move: string;
    is_mate: boolean;
}

/** Synthetic centipawn value used for a mate score in the display. */
export const MATE_CP = 10000;

/**
 * POV contract: the wire's score_cp / score_mate are stored side-to-move POV
 * (UCI convention; the backend classifier computes cp loss from that basis).
 * For a standard game the side to move is White at even ply and Black at odd
 * ply, so White POV = raw at even ply and -raw at odd ply.
 */
export function wireScoreToWhitePov(point: WireEvalPoint): number {
    const raw =
        point.score_mate != null
            ? point.score_mate > 0
                ? MATE_CP
                : -MATE_CP
            : (point.score_cp ?? 0);
    return point.ply % 2 === 0 ? raw : -raw;
}

export function toDisplayEvalPoint(point: WireEvalPoint): DisplayEvalPoint {
    return {
        ply: point.ply,
        move_san: point.move_san ?? "",
        score_cp_white: wireScoreToWhitePov(point),
        best_move: "",
        is_mate: point.score_mate != null,
    };
}
