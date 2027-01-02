/**
 * Query-string handoff between pages (PR-B3).
 *
 * GameDetailPage navigates to `/coach?fen=...&move=...` or `/practice?fen=...`
 * so the destination panel opens on the exact critical position. The route
 * files declare the same shape in `validateSearch`; the panels read it from
 * `window.location.search` at mount (the panels also render outside a router
 * context in component tests).
 */
export interface PageHandoff {
    fen: string | null;
    move: string | null;
    gameId: string | null;
    /** White-POV centipawns for the handed position (Practice or Coach), when known. */
    evalCp: number | null;
    /** Eval-graph ply for the handed position, when known. */
    ply: number | null;
}

/** Parse `fen` / `move` / `gameId` / `evalCp` from a location search string. Blank values -> null. */
export function parseHandoff(search: string): PageHandoff {
    const params = new URLSearchParams(search);
    const fen = params.get("fen");
    const move = params.get("move");
    const gameId = params.get("gameId");
    const rawEval = params.get("evalCp");
    const evalCp =
        rawEval !== null && /^-?\d+$/.test(rawEval.trim()) ? Number(rawEval.trim()) : null;
    const rawPly = params.get("ply");
    const ply = rawPly !== null && /^\d+$/.test(rawPly.trim()) ? Number(rawPly.trim()) : null;
    return {
        fen: fen && fen.trim() ? fen : null,
        move: move && move.trim() ? move : null,
        gameId: gameId && gameId.trim() ? gameId : null,
        evalCp,
        ply,
    };
}
