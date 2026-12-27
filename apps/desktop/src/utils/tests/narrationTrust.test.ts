import { describe, expect, test } from "vitest";
import {
    CHESSVISION_EGRESS_NOTICE,
    narrationTrust,
    OPENROUTER_EGRESS_NOTICE,
} from "@/utils/narrationTrust";

describe("narrationTrust badge (PR-B3)", () => {
    test("template narration is Engine-only", () => {
        const t = narrationTrust({ source: "template", grounded: false });
        expect(t.kind).toBe("engine-only");
        expect(t.label).toBe("Engine-only");
    });

    test("missing provenance falls back to Engine-only", () => {
        expect(narrationTrust({}).label).toBe("Engine-only");
    });

    test("llm + grounded is AI Explanation (engine-grounded)", () => {
        const t = narrationTrust({ source: "llm", grounded: true });
        expect(t.kind).toBe("ai-grounded");
        expect(t.label).toBe("AI Explanation (engine-grounded)");
    });

    test("llm without grounded is AI Explanation (unverified)", () => {
        const t = narrationTrust({ source: "llm", grounded: false });
        expect(t.kind).toBe("ai-unverified");
        expect(t.label).toBe("AI Explanation (unverified)");
        expect(narrationTrust({ source: "llm" }).kind).toBe("ai-unverified");
    });

    test("egress notices name the external service", () => {
        expect(OPENROUTER_EGRESS_NOTICE).toContain("OpenRouter");
        expect(CHESSVISION_EGRESS_NOTICE).toContain("chessvision.ai");
    });
});
