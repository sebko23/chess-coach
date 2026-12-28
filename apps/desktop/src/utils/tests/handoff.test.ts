import { describe, expect, test } from "vitest";
import { parseHandoff } from "@/utils/handoff";

describe("parseHandoff (PR-B3)", () => {
    test("extracts fen, move and gameId", () => {
        const fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 1 1";
        const h = parseHandoff(`?fen=${encodeURIComponent(fen)}&move=Nf3&gameId=abc%3A0`);
        expect(h.fen).toBe(fen);
        expect(h.move).toBe("Nf3");
        expect(h.gameId).toBe("abc:0");
    });

    test("blank and missing values become null", () => {
        expect(parseHandoff("")).toEqual({ fen: null, move: null, gameId: null });
        expect(parseHandoff("?fen=&move=%20&gameId=%20")).toEqual({
            fen: null,
            move: null,
            gameId: null,
        });
    });

    test("keeps a provided fen without a move", () => {
        expect(parseHandoff("?fen=abc")).toEqual({ fen: "abc", move: null, gameId: null });
    });
});
