import { describe, expect, test } from "vitest";
import {
    CHESSVISION_EGRESS_NOTICE,
    egressNotice,
    narrationTrust,
    showsAiEgress,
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
        expect(showsAiEgress({ source: "template" })).toBe(false);
        expect(showsAiEgress({ source: "llm" })).toBe(true);
        expect(showsAiEgress({})).toBe(true);
        expect(showsAiEgress({ source: "strange" })).toBe(true);
    });

    test("egress notices name the configured destination dynamically", () => {
        expect(egressNotice("OpenRouter (openrouter.ai)")).toContain("OpenRouter (openrouter.ai)");
        const custom = egressNotice("Ollama (local 127.0.0.1:11434)");
        expect(custom).toContain("Ollama (local 127.0.0.1:11434)");
        expect(custom).not.toContain("OpenRouter");
        expect(egressNotice(null)).toBe(
            "Sends this position and engine analysis to the configured AI provider.",
        );
        expect(egressNotice(null)).not.toContain("OpenRouter");
        expect(CHESSVISION_EGRESS_NOTICE).toContain("chessvision.ai");
    });
});
