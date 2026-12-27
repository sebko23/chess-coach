import { describe, expect, test } from "vitest";
import { MATE_CP, toDisplayEvalPoint, wireScoreToWhitePov } from "@/utils/evalPoints";

describe("evalPoints POV conversion (PR-B3b)", () => {
    test("side-to-move POV: odd ply flips sign, even ply keeps it", () => {
        expect(wireScoreToWhitePov({ ply: 0, score_cp: 20 })).toBe(20);
        expect(wireScoreToWhitePov({ ply: 1, score_cp: 350 })).toBe(-350);
        expect(wireScoreToWhitePov({ ply: 2, score_cp: -220 })).toBe(-220);
    });

    test("mate scores keep their sign in White POV", () => {
        expect(wireScoreToWhitePov({ ply: 0, score_mate: 2 })).toBe(MATE_CP);
        expect(wireScoreToWhitePov({ ply: 1, score_mate: 2 })).toBe(-MATE_CP);
        expect(wireScoreToWhitePov({ ply: 2, score_mate: -1 })).toBe(-MATE_CP);
        expect(wireScoreToWhitePov({ ply: 3, score_mate: -1 })).toBe(MATE_CP);
    });

    test("display point maps the wire fields", () => {
        const display = toDisplayEvalPoint({
            ply: 1,
            score_cp: 350,
            score_mate: null,
            move_san: "e4",
            classification: "blunder",
        });
        expect(display).toEqual({
            ply: 1,
            move_san: "e4",
            score_cp_white: -350,
            best_move: "",
            is_mate: false,
        });
    });

    test("mate display point carries is_mate and the white-POV sign", () => {
        const display = toDisplayEvalPoint({ ply: 2, score_mate: -1 });
        expect(display.is_mate).toBe(true);
        expect(display.score_cp_white).toBe(-MATE_CP);
    });
});
