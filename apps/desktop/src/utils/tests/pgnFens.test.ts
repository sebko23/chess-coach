import { describe, expect, test } from "vitest";
import { pgnFens } from "@/utils/pgnFens";

describe("pgnFens (PR-B3)", () => {
    test("index is the ply; ply 0 is the starting position (positions-table convention)", () => {
        const fens = pgnFens("1. e4 e5 2. Nf3");
        expect(fens).toHaveLength(4);
        expect(fens[0]).toBe("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        expect(fens[1]).toBe("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1");
        expect(fens[2]).toBe("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2");
        expect(fens[3]).toBe("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2");
    });

    test("a FEN header is honoured as the ply-0 position", () => {
        const startFen = "8/8/8/8/8/8/8/K6k w - - 0 1";
        const fens = pgnFens(`[FEN "${startFen}"]\n\n1. Ka2`);
        expect(fens[0]).toBe(startFen);
        expect(fens).toHaveLength(2);
    });

    test("empty or unparseable PGN yields an empty list", () => {
        expect(pgnFens("")).toEqual([]);
    });
});
