import { describe, expect, test } from "vitest";
import { parseHandoff } from "@/utils/handoff";

describe("parseHandoff (PR-B3)", () => {
    test("reads fen and move from the search string", () => {
        const fen = "8/8/8/8/8/8/8/K6k w - - 0 1";
        const h = parseHandoff(`?fen=${encodeURIComponent(fen)}&move=Nf3`);
        expect(h.fen).toBe(fen);
        expect(h.move).toBe("Nf3");
    });

    test("blank or absent params are null", () => {
        expect(parseHandoff("")).toEqual({ fen: null, move: null });
        expect(parseHandoff("?fen=&move=%20")).toEqual({ fen: null, move: null });
    });

    test("a coach handoff without move is allowed", () => {
        expect(parseHandoff("?fen=abc")).toEqual({ fen: "abc", move: null });
    });
});
