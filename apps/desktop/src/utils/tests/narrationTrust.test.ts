import { describe, expect, test } from "vitest";
import {
    CHESSVISION_EGRESS_NOTICE,
    narrationTrust,
    OPENROUTER_EGRESS_NOTICE,
    showsOpenRouterEgress,
} from "@/utils/narrationTrust";

describe("narrationTrust badge (PR-B3)", () => {
    test("template narration is Engine-only", () => {
        const t = narrationTrust({ source: "template", grounded: false });
        expect(t.kind).toBe("engine-only");
        expect(t.label).toBe("Engine-only");
    });

    test("missing or unrecognised provenance is NOT Engine-only (fails closed)", () => {
        expect(narrationTrust({}).kind).toBe("unknown");
        expect(narrationTrust({}).label).toBe("Provenance unknown");
        expect(narrationTrust({ grounded: false }).kind).toBe("unknown");
        expect(narrationTrust({ source: "something-else" }).kind).toBe("unknown");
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

    test("the egress notice shows unless provenance is template", () => {
        expect(showsOpenRouterEgress({ source: "template" })).toBe(false);
        expect(showsOpenRouterEgress({ source: "llm" })).toBe(true);
        expect(showsOpenRouterEgress({})).toBe(true);
        expect(showsOpenRouterEgress({ source: "strange" })).toBe(true);
    });

    test("egress notices name the external service", () => {
        expect(OPENROUTER_EGRESS_NOTICE).toContain("OpenRouter");
        expect(CHESSVISION_EGRESS_NOTICE).toContain("chessvision.ai");
    });
});
