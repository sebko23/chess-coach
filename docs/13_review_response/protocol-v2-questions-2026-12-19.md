# Legal Brief — Protocol v2.0.0: counsel review of the breaking amendment

**For**: external counsel specializing in open-source software licensing
**From**: CHESS COACH project lead
**Date**: 2026-12-19
**Estimated time to answer**: 1–2 hours of professional analysis
**Attachments**: `specs/v2.0/chess-coach-protocol-v2.md` (DRAFT 2.0.0), `specs/v1.0/chess-coach-protocol-v1.md` (STABLE, counsel-cleared 2026-05-18), `LICENSING.md` — all at the repository root of `sebko23/chess-coach` at the current `main`

---

## 0. How to read this document

This is a follow-up to your protocol assessment of 2026-05-18
(`legal-protocol-assessment-received.md`). That assessment is **settled and is not
re-opened here**: it concluded that protocol v1.0.0 supports the position that the
GUI and Backend are separate works in an aggregate under GPL-3.0 §5, and it applied
two revisions before publication — R1 (the §2.1 standard-bearer-credential
language) and R2 (the §5.1 advisory-only log-topic language). It also recorded two
**items to monitor** (`ground_truth_hash` and the `system.log.<level>` topic) and
one §6 observation.

What is open is one narrow thing: protocol **v2.0.0**, a breaking amendment that
is published as a **DRAFT** at `specs/v2.0/`, changes the normative surface in
several places, and whose own status line reads *"Not cleared for publication
until counsel review completes"*. The question is whether the amendment changes
any of the conclusions above, and whether any of its changes needs a further
revision before v2.0.0 is published.

The numbered **Questions** are pointed and intended to be answered individually,
with brief reasoning. Where a confidence level matters, please state it explicitly
("likely", "plausible but contested", "clear").

---

## 1. Factual context

### 1.1 What v2.0.0 is, and why it is a major version

The protocol document carries a SemVer-style version and a versioning policy (§9):
a **major** version is breaking, and a Backend MAY serve several majors side by
side under different base paths. The amendment removes endpoints, topics and error
codes and rewrites the narration result shape, so under the document's own §9 it is
a major version. A new major lives in its own directory (the repository's
versioning rule, `specs/README.md`), so v2.0.0 is `specs/v2.0/` and `specs/v1.0/` —
the counsel-cleared publication — is left **unchanged**.

Measured: `specs/v1.0/chess-coach-protocol-v1.md` is 559 lines / 26,548 bytes, was
added in the commit that published protocol v1.0.0 (2026-05-18), and **no later
commit has modified that file** (0 commits in its history since; 0-line diff
against `main` — later commits under `specs/v1.0/` added only the schemas and test
vectors alongside it). `specs/v2.0/chess-coach-protocol-v2.md` is 553 lines /
27,949 bytes. Diff v1 → v2: 87 lines added, 93 removed
(`git diff --no-index --numstat`).

### 1.2 What the amendment changes, and what it leaves byte-identical

The clauses your 2026-05-18 verdict rested on were extracted from both documents
and compared byte-for-byte. **Byte-identical in v1.0.0 and v2.0.0** (same SHA-256
of the extracted section):

| section | content |
|---|---|
| §1.1–§1.3 | transports, encoding, addressing and discovery |
| §1.5 | No Co-process Coupling |
| §2, §2.1 | Authentication, and the R1 standard-bearer-credential language |
| §4.3, §4.4 | Games and Positions endpoints |
| §5.1 | the R2 diagnostic-only log-topic language |
| §7 | Determinism and Caching |
| §13 | Out-of-Scope (explicitly not part of this protocol) |
| Appendix A | identical except its closing "before v1.0.0 is cut" → "before v2.0.0 is cut" |

**Changed in v2.0.0** — the full list:

- **§4.2, §4.10 — the job surface is removed from the tables** and reserved in
  prose: the three `/jobs` endpoints, the job resource shape, the two `debug/jobs`
  rows. `job.schema.json` stays in the Schema Index as a reserved future-version
  schema.
- **§3.1** — the third REST envelope form, the "Job form", is removed.
- **§5** — the three job-scoped WebSocket topics (`jobs.<job_id>`,
  `engine.<job_id>`, `narration.<job_id>`) are removed and reserved; `system.health`
  and `system.log.<level>` remain.
- **§10** — three error codes (`engine_busy`, `job_not_found`, `job_cancelled`)
  are removed; 12 remain.
- **§4.7 — the narration endpoint and its result shape** are rewritten: two v1
  routes (`POST /narration/move`, `POST /narration/game-summary`) are replaced by
  one (`POST /narration/explain`), and the result shape changes from the v1 prose
  block to the eight-field `narration-result` JSON Schema. This is the one payload
  your assessment singled out, and it is the change most worth your attention —
  see §1.3 and §2.2 below.
- **§8 step 5** — the fallback path no longer sets a named field
  (`grounding.validator_result = "fallback_template_used"`); it says how a Backend
  signals the fallback is implementation-defined, and that the reference
  implementation returns `grounded: false` on the narration response.
- **§3.2 — error envelope**: the example's `trace_id` field is removed; `retriable`
  (boolean) and an optional `request_id` (echoing the `X-Request-Id` header) are
  added.
- **§3.3** — the `correlation_id` example sentence no longer mentions a job.
- **§6** — the `stream` field leaves the analysis request example and is reserved.
- **§4.1, §1.4, §9, §11, §12, §16** — version numbers, the reserved `/v3/…`
  namespace, conformance labels, paths, changelog. No new obligation.
- **§15** — the scope sentence now says what the nine published schemas cover and that not
  every §4 endpoint has one (it previously said "for every payload in §4–§6"). Accuracy
  only: no new obligation, no schema added or removed.

Counts: endpoints 30 → 24 (7 removed, 1 added); WS topics 5 → 2; error codes
15 → 12; schemas 9 → 9 (same nine names; every `$id` moved to the v2.0 path, and
description text changed in five of them).

### 1.3 The one payload you called "the most complex": what was in it, and what is there now

Your assessment said the grounded-narration metadata structure was "the most
complex payload" but "a well-defined validation metadata envelope" interpretable
from spec alone. That structure was the **v1.0 prose example** in §4.7: a block
naming `narration_id`, `text`, a nested `grounding` object (`engine_id`,
`engine_version`, `ground_truth_hash`, `validator_result`, `claims_checked`) and an
`llm` object (`task_profile`, `provider_route`, `tokens_in`, `tokens_out`,
`cached`).

Two measured facts about that block:

1. It was **not** the normative schema. The `narration-result` JSON Schema
   published with v1.0.0 has the same eight flat properties as the v2.0.0 shape —
   `fen`, `narration`, `score_display`, `pv_moves` (required) and `depth_reached`,
   `best_move`, `pv_moves_san`, `corpus_entry_id` (optional) — and no `grounding`
   or `llm` object; the two versions differ only in a description's file path.
   Both documents say in §15: "The schemas are normative; the prose in this
   document is explanatory." v2.0.0 rewrites §4.7 to that schema.
2. The fields in the prose block occur nowhere else. `ground_truth_hash` has one
   occurrence in v1.0 (that example), none in the v1.0 or v2.0 schemas, and none
   in the Python source. `validator_result` has three occurrences in v1.0 (the
   §4.7 example, the §4.7 trailing sentence, and §8 step 5) and none in v2.0.

What §4.7 says now: the schema shape above; "The four required members are `fen`,
`narration`, `score_display` and `pv_moves`"; a Backend MAY return additional
route-local fields alongside the schema shape (the reference implementation
returns `narration_id`, `grounded` and `created_at`), and a client MUST ignore
fields it does not know; and the v1 sentence about the fallback now reads "(the
reference implementation marks that response `grounded: false`)" instead of
setting `validator_result`.

### 1.4 The live implementation and publication state

- The reference Backend on `main` advertises protocol min/max **1.0.0**
  (`services/chess_coach/gateway/app.py`), writes `protocol_version` 1.0.0 to the
  connection descriptor, and serves its routes under `/v1`; no `/v2` route exists.
  It therefore continues to advertise and serve v1 only and does not claim v2
  support.
- The v1.0.0 document remains published, `Status: STABLE`, unchanged; the v2.0.0
  document is `Status: DRAFT 2.0.0 — breaking amendment for OSS counsel review …
  Not cleared for publication until counsel review completes`.

---

## 2. Questions

### 2.1 Does the amendment preserve the separate-works conclusion? (Q1–Q2)

**Q1.** The clauses your 2026-05-18 assessment rested on — §1.1–§1.3, §1.5, §2 and
§2.1 (R1), §5.1 (R2), §7, §13 and Appendix A — are byte-identical in v2.0.0
(Appendix A differs only in the version string of its closing sentence). Given
that, do you agree the separate-works conclusion stands for protocol v2.0.0 as it
did for v1.0.0, or does any change listed in §1.2 reopen it?

**Q2.** The amendment narrows the protocol: it removes the job surface (three
endpoints, two debug rows, three topics, the job envelope form, three error codes)
and adds one narration endpoint. Your semantics finding listed "generic job
envelopes" among the data exchanged. Does removing surface area — with no new
data types beyond a boolean `retriable` and an opaque `request_id` — raise any
concern? For example, is there any argument that the aggregate position depended
on the job envelopes?

### 2.2 The narration payload and the item you asked to monitor (Q3–Q5)

**Q3.** **`ground_truth_hash`.** Your assessment recorded it as an item to monitor
and concluded: "This is fine. It is a standard content-addressable reference
pattern (like a git commit hash), not a shared internal data structure." In
v2.0.0 the field is **removed from the specification** (it had one occurrence, in
the v1.0 §4.7 prose example; it was never in the normative JSON Schema, in either
version, and no code in the repository emits it). Does removing it change your
assessment — is its absence neutral, or did its presence carry a property you
relied on?

**Q4.** **`validator_result` and "implementation-defined".** In v1.0 §8 step 5 a
fallback narration was signalled by a named field
(`grounding.validator_result = "fallback_template_used"`). v2.0 §8 keeps the
mandatory grounding check and the fallback, but says how a Backend signals the
fallback is *implementation-defined* (the reference implementation returns
`grounded: false`). Your independence finding described the protocol's structural
design choices as "observable and verifiable". Does making the fallback signal
implementation-defined weaken that property, and would you prefer the spec to name
a normative signal (for example, a boolean `grounded` on the narration response)?

**Q5.** **The `llm` block.** The v1.0 §4.7 prose example also carried an `llm`
block naming the provider route and token counts (`task_profile`, `provider_route`,
`tokens_in`, `tokens_out`, `cached`). The v2.0.0 shape drops it; §4.7 says a
Backend MAY return additional route-local fields alongside the schema shape, and
the reference implementation returns `narration_id`, `grounded` and `created_at`.
Is reclassifying such metadata as optional and route-local acceptable from the
standalone-analysis perspective?

### 2.3 The error envelope (Q6)

**Q6.** §3.2's example loses `trace_id` (an OTel trace id) and gains `retriable`
(boolean) and an optional `request_id` that echoes the HTTP `X-Request-Id`
header. Does that change your view of the envelope's semantics (your finding was
that the data types exchanged are standard, publicly documented types)?

### 2.4 Publication mechanics (Q7–Q8)

**Q7.** v2.0.0 carries `Status: DRAFT 2.0.0 — breaking amendment for OSS counsel
review … Not cleared for publication until counsel review completes`. The v1.0.0
document remains published unchanged and the live Backend serves v1 only. On
clearance, do you want the v2.0.0 status line to carry your clearance wording (as
v1.0.0's does)? Is there anything you would want stated about the supersession of
v1.0.0?

**Q8.** Appendix A asks counsel "to review §1–§8 for any clauses that would weaken
this position … and to recommend revisions before v2.0.0 is cut". Is §1–§8 still
the right scope for this amendment, or would you extend it (for example to §4.7,
§8, §10)?

---

## 3. What has already been decided — do not re-litigate

- **U1, the GPL boundary question**: resolved 2026-05-18; protocol v1.0.0 is
  STABLE and counsel-cleared.
- **R1 (§2.1) and R2 (§5.1)**: applied before v1.0.0 publication and byte-identical
  in v2.0.0.
- **`ground_truth_hash` as a content-addressable reference**: assessed "fine, no
  change required" on 2026-05-18. Q3 asks only about its removal, not about
  re-opening that assessment.
- **The licence posture**: protocol specification CC-BY-4.0, reference tests MIT,
  Backend Apache-2.0, GUI GPL-3.0-only — unchanged by the amendment.

---

## 4. Measured facts counsel can rely on

| fact | value | measured how |
|---|---|---|
| v1.0.0 document | 559 lines, 26,548 bytes; STABLE; unchanged since publication (2026-05-18) | diff over `specs/v1.0/chess-coach-protocol-v1.md` |
| v2.0.0 draft | 553 lines, 27,949 bytes; `Status: DRAFT 2.0.0` | file in `specs/v2.0/` |
| diff v1 → v2 | 87 lines added, 93 removed | line diff |
| byte-identical sections | §1.1–1.3, §1.5, §2 & §2.1, §4.3, §4.4, §5.1, §7, §13; Appendix A except the version string | per-section SHA-256 |
| endpoints | 30 → 24 (7 removed: 3 `/jobs`, 2 debug-job, 2 narration; 1 added: `POST /narration/explain`) | §4 tables parsed from both documents |
| WS topics | 5 → 2 (`system.health`, `system.log.<level>` remain) | §5 tables parsed |
| error codes | 15 → 12 (`engine_busy`, `job_not_found`, `job_cancelled` removed) | §10 tables parsed |
| JSON Schemas | 9 → 9, same nine names; structurally equal modulo `$id` and `description` | JSON deep compare |
| `narration-result` schema | same 8 properties, same 4 required (`fen`, `narration`, `score_display`, `pv_moves`) in both versions; only description text differs (a `specs/v1.0/` → `specs/v2.0/` path) | JSON deep compare |
| `ground_truth_hash` | 1 occurrence in v1.0 (the §4.7 prose example); 0 in v2.0; 0 in the v1.0 and v2.0 schemas; 0 in the Python source | grep |
| `validator_result` | 3 occurrences in v1.0; 0 in v2.0 | grep |
| reference Backend on `main` | protocol min/max 1.0.0; descriptor `protocol_version` 1.0.0; routes under `/v1`; no `/v2` route | grep of the gateway |

---

## 5. Materials available on request

- Both specification documents (attached), both `specs/*/schemas/` directories,
  `LICENSING.md`.
- `docs/13_review_response/legal-protocol-assessment-received.md` — your 2026-05-18
  assessment, verbatim.
- `docs/13_review_response/legal-opinion-integration.md` — the integrated opinion
  and P1/P2/P3.
- Commit-level history of either specification document.

---

## 6. What we are asking you to do

In order of importance:

1. **Answer Q1–Q2** — whether the byte-identical restatement preserves the
   separate-works conclusion for v2.0.0, and whether narrowing the protocol raises
   any concern.
2. **Answer Q3–Q5** — the narration payload: the removed `ground_truth_hash`, the
   "implementation-defined" fallback signal, and the removed `llm` block.
3. **Answer Q6** — the §3.2 envelope change.
4. **Answer Q7–Q8** — the DRAFT/clearance mechanics and the review scope.
5. **Flag any factual gap** in §1 that would change your analysis.

Thank you. Please bill us your standard hourly rate; we expect 1–2 hours.
