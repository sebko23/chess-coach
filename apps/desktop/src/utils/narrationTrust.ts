import type { NarrationResult } from "@/state/atoms/coach";

/** The trust classes the Coach panel shows for a narration result. */
export type NarrationTrustKind = "engine-only" | "ai-grounded" | "ai-unverified" | "unknown";

export interface NarrationTrustInfo {
    kind: NarrationTrustKind;
    label: string;
    color: string;
}

/**
 * Classify a narration result from its provenance fields (PR-B1 wire contract).
 *
 * - `source === "template"`                    -> Engine-only
 * - `source === "llm"` and `grounded === true` -> AI Explanation (engine-grounded)
 * - `source === "llm"` and not grounded        -> AI Explanation (unverified)
 * - absent or unrecognised `source`            -> Provenance unknown
 *
 * The last class is a disagreement, not a skip: older cached responses predate
 * `source` and a missing value must never be presented as engine output.
 */
export function narrationTrust(
    result: Pick<NarrationResult, "source" | "grounded">,
): NarrationTrustInfo {
    if (result.source === "template") {
        return { kind: "engine-only", label: "Engine-only", color: "gray" };
    }
    if (result.source === "llm") {
        if (result.grounded === true) {
            return {
                kind: "ai-grounded",
                label: "AI Explanation (engine-grounded)",
                color: "teal",
            };
        }
        return {
            kind: "ai-unverified",
            label: "AI Explanation (unverified)",
            color: "orange",
        };
    }
    return { kind: "unknown", label: "Provenance unknown", color: "orange" };
}

/** Whether a narration result must carry the OpenRouter egress notice. */
export function showsOpenRouterEgress(result: Pick<NarrationResult, "source">): boolean {
    return result.source !== "template";
}

/** One-line egress notice shown with any AI narration (OpenRouter call). */
export const OPENROUTER_EGRESS_NOTICE = "Sends this position and engine analysis to OpenRouter.";

/** One-line egress notice shown on the experimental PDF ingest page. */
export const CHESSVISION_EGRESS_NOTICE = "Experimental: sends page images to chessvision.ai.";
