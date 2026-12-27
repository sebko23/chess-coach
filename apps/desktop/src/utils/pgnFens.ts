import { makeFen } from "chessops/fen";
import { parsePgn, startingPosition } from "chessops/pgn";
import { parseSan } from "chessops/san";

/**
 * FEN of every mainline position of the first game in a PGN.
 *
 * Index i is the FEN at ply i, with ply 0 = the starting position — the same
 * convention the backend uses when it builds the `positions` table at import
 * (`_walk_game` in pgn_import.py: ply N is the position reached after the
 * Nth mainline move, `move_san` is the move that reached it). The FEN
 * strings are byte-identical to python-chess's `board.fen()`.
 *
 * Returns [] when the PGN has no game or the start position cannot be parsed.
 */
export function pgnFens(pgn: string): string[] {
    const games = parsePgn(pgn);
    if (games.length === 0) {
        return [];
    }
    const game = games[0];
    const start = startingPosition(game.headers);
    if (start.isErr) {
        return [];
    }
    const pos = start.unwrap();
    const fens = [makeFen(pos.toSetup())];
    for (const node of game.moves.mainline()) {
        const move = parseSan(pos, node.san);
        if (!move) {
            break;
        }
        pos.play(move);
        fens.push(makeFen(pos.toSetup()));
    }
    return fens;
}
