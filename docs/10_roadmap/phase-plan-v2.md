# Implementation Roadmap — v2 (Monolith-First, Scope-Reduced)

**Status**: Active. Supersedes `implementation-roadmap-v1.md` (kept for history).
**Trigger for the rewrite**: Claude.ai external architecture review (`docs/13_review_response/claude-review-received.md`) found the v1 plan over-ambitious for Phase 1. This v2 plan:

1. Adopts **monolith-first** deployment: 14 conceptual modules ship inside one Python service for Phase 1–3, with the option to extract each to its own process later.
2. **Reduces Phase 1 scope** to: en-croissant fork + Stockfish-only + SQLite + grounded LLM commentary + opening explorer.
3. **Blocks all implementation** on user decision U1 (GPL boundary — see `docs/13_review_response/response-to-review.md` § E).
4. Removes Redis as a hard dep for Phase 1 (it returns when a real workload needs it).
5. Defers Qdrant + saga + PDF/Vision + Psych Profiling + Repertoire + Training Planner + Research + Sync to later phases.

---

## Gate 0 (current, pre-implementation)

**Exit criteria**:
- [x] Phase-1 architecture package complete.
- [x] External (Claude) review received and integrated into `13_review_response/`.
- [ ] **User resolves U1** (GPL boundary). Until this resolves, the project does not start coding.
- [ ] User resolves U2 (scope reduction approval — this v2 plan).
- [ ] User resolves U8 (Stockfish-only Phase 1 confirmation).

U3, U5, U6, U7, U9 can be answered later (deferred to their respective phases).

---

## Phase 1 — Foundation skeleton + Stockfish analysis (weeks 1–6 of impl)

**Goal**: a user can open a PGN and see Stockfish-driven analysis with grounded LLM narration, inside a forked en-croissant shell. **One process** for the backend.

**Modules in this phase** (as Python packages, all inside one `chess_coach_backend` service):
- `gateway` (HTTP/WS entrypoint, session-token auth)
- `engine_orch` (Stockfish 18 only)
- `analysis` (game/position analysis using engine_orch)
- `memory` + `kb` (merged for Phase 1: SQLite + FTS5 only, no Qdrant)
- `llm_router` (OpenRouter primary; degraded-mode default since no Redis)
- `narration` (the grounded-narration pipeline producing coaching prose)
- `debug` (health, logs)
- `jobs` (SQLite-backed job queue; not Celery yet) — **not part of protocol v2.0**:
  the job surface is reserved for a future protocol version (FU-60, 2026-12-18)

**Frontend** (one workspace, `apps/desktop/`):
- Forked from a pinned en-croissant tag.
- New panels under `panels/coach/`: `GameAnalysisView`, `EngineLineStream`, `CommentaryPanel`, `DebugPanel`.
- Zustand stores under `lib/state/coach/`.
- TS client auto-generated from FastAPI OpenAPI.
- WS multiplex at `/ws` with topic subscriptions.

**Infra**:
- SQLite (WAL) only. No Redis. No Qdrant. No Celery.
- Dev: `chess_coach_backend` runs as a single Python process via `uvicorn`. The Tauri shell spawns it via `tauri-plugin-shell` in dev; production sidecar packaging is Phase 8.

**Out of scope this phase**:
- Leela / Maia / other engines.
- Vector DB / semantic search.
- PDF ingest.
- Psychological profiling.
- Repertoire management.
- Training plans.
- Cloud sync.
- Saga coordinator.
- Redis message bus.

**Exit criteria**:
- Round-trip works: import PGN → engine analyzes → blunders classified → user clicks a move → engine PV streams → LLM narrates → narration passes grounding validator → displayed in CommentaryPanel.
- Engine cache populated and persisted.
- Job queue handles concurrent analysis without blocking the HTTP handlers.
- Async/sync boundary rule (50 ms rule) enforced.
- Tier-rule namespace packaging enforced.
- Integration-surface tests against the pinned en-croissant tag are green.
- Performance budgets met (per `09_performance/`).
- Security checklist (loopback-only, token auth, secrets in Credential Manager, redaction filter, PGN comment sanitization) passes.

---

## Phase 2 — Engine expansion + cloud cache (weeks 7–9)

**Goal**: add a second engine (Leela) and cloud-eval caching from Lichess.

**Modules added**:
- `engine_orch`: add Leela adapter; Maia OPTIONAL based on memory-tier mode.
- New: `cloud_eval` (subset of future `sync_agent` — only the cloud-cache-read path).

**Validations**:
- Engine memory tier system (Lite/Standard/Full) operational, enforced.
- Leela GPU path optional; CPU fallback never blocks the orchestrator.

**Exit criteria**:
- Multi-engine comparison view ships.
- Cloud-eval cache reduces local engine load by ≥ 30% on user-tested positions.

---

## Phase 3 — Semantic search + Qdrant introduction (weeks 10–13)

**Goal**: introduce vector retrieval. **First place we leave the monolith comfort zone**.

**Modules added**:
- `kb` separates from `memory` and gains a Qdrant adapter.
- `embedding_worker` (in-process, async): batch-embeds new content; backed by `nomic-embed-text` (Ollama local) by default, or cloud per U3.
- Vector retrieval interface (`VectorStore`) made provider-agnostic from day one.

**Infra**:
- Qdrant runs as a separate sidecar binary (Tauri `externalBin`) but Python still ships as one process.
- **No Redis yet** unless empirical evidence shows the in-process bus shim is constrained.

**Exit criteria**:
- Semantic search returns relevant positions/concepts from a seeded test corpus.
- Re-indexing utility exists (for embedding-model swaps).
- Vector retrieval interface is provider-agnostic (Qdrant + a stub `pgvector` adapter prove this).

---

## Phase 4 — Playing Style Patterns (rebrand of "Psychological Profiling") (weeks 14–16)

**Goal**: behavioral metrics with statistical rigor.

**Modules added**:
- `profile` (internal name; UI label "Playing Style Patterns" pending U7).
- `metrics`: each metric is a Python module with explicit hypothesis, null hypothesis, sample-size requirement, effect-size threshold (Cohen's d ≥ 0.5 to surface), confidence band.

**Rules** (per `13_review_response/` § B4):
- No metric is shown to the user with statistical significance alone — must also pass effect-size threshold.
- All metrics carry a permanent "experimental" badge.
- Each profile dashboard view ships with a non-clinical disclaimer.
- An `/profile/explain/{metric}` endpoint shows methodology + raw inputs + intermediate values.

**Exit criteria**:
- 6 metrics shipped (tactical-vs-positional bias, time-pressure quality, opening comfort, conversion ability, blunder rate vs rating, decision-fatigue).
- Each metric has reviewed methodology doc + golden test fixtures.
- UI clearly communicates uncertainty.

---

## Phase 5 — Repertoire + Adaptive Training (weeks 17–20)

**Goal**: opening repertoire intelligence + FSRS-based training.

**Modules added**:
- `repertoire` (tree, gap detection, novelty detection).
- `training_scheduling` (FSRS algorithm — deterministic).
- `training_lessons` (LLM-mediated lesson generation, grounded).

**Note**: scheduling vs lesson generation kept as **separate libraries inside one service**, per review §2.1 (different change rates).

**Exit criteria**:
- Adding sample games surfaces real repertoire gaps.
- SRS queue advances daily.
- Lesson generation is grounded (no LLM commentary contradicting engine truth or known theory).

---

## Phase 6 — PDF/Vision (weeks 21–32, *not* 11–13 per v1)

**Critical change from v1**: this phase is **8–12 weeks**, not 3. The dataset and model work alone takes months per the review (§ 8.1).

**Workstreams** (largely parallel):
- W1: Dataset assembly (existing ChessPiece + synthetic augmentation + a curated set of book pages).
- W2: YOLOv8 fine-tune for diagram detection.
- W3: Piece classifier CNN training.
- W4: PaddleOCR + chess-syntax post-processing.
- W5: Validation pipeline (legal-position checks, low-confidence routing).
- W6: Pipeline integration as a **linear Celery chain** (no saga framework; review § B1).
- W7: PDF parser isolation (subprocess sandbox; review § A-F11).
- W8: Manual-review queue UI + user-correction feedback loop for re-training.

**Infra**:
- Celery introduced here (real long-running parallel work).
- Redis (Valkey on Windows) reintroduced here as Celery broker AND agent bus.
- Saga coordinator: NOT built. The ingest pipeline is a linear chain with per-step DLQ.

**Gate threshold** (U6, default per review § 11.1): ≥ 97% piece placement accuracy, ≥ 90% full-board FEN accuracy on a held-out test set of 500+ diverse book pages.

---

## Phase 7 — Cloud sync + autonomous research (weeks 33–36)

**Modules added**:
- `sync` (Lichess + Chess.com; OAuth/PAT; incremental cursor).
- `research` (curated-source monitor; LLM relevance judge under tight token budget).

**Exit criteria**:
- Daily sync runs without 429s.
- Weekly research digest produced.

---

## Phase 8 — Packaging + hardening (weeks 37–40)

**Workstreams**:
- PyInstaller sidecar binary (real cost: significant; AV false positives expected — budget time for it).
- Alternative considered (per review § 2.5): Docker-launcher shim. Final choice = U9.
- Tauri MSI/NSIS installer; auto-update signed (Ed25519).
- End-to-end perf budgets met.
- Security checklist signed off (incl. PDF sandbox, PGN sanitization, telemetry posture U5).
- User onboarding flow including separate-API-key recommendation.

---

## Phase 9 — v2 candidates (uncommitted)

- Local LLM mode (Ollama-served narration).
- Voice coaching (latency budget incompatible with multi-hop bus — measure first).
- macOS / Linux builds.
- Multi-user club server (Postgres upgrade path activates).
- Mobile companion (read-only).

---

## Validation strategy (unchanged from v1)

Unit + golden + integration + E2E + perf + security + tier-rule packaging enforcement. See v1 doc for the matrix; methodology is unchanged.

---

## Roadmap diff vs v1 (summary)

| Aspect | v1 | v2 |
|---|---|---|
| Phase 1 process count | ~5+ services + Redis + Qdrant | **1 Python service** + SQLite |
| Phase 1 engine roster | 6 engines pluggable | **Stockfish only** |
| Saga framework | Built in Phase 1 | **Never built** (linear chains only) |
| Vector DB | Phase 3 | Phase 3 (unchanged) — but separated from `memory` only here |
| PDF/Vision | 3 weeks, Phase 6 | **8–12 weeks**, Phase 6 |
| Redis | Hard dep from Phase 1 | Introduced when a workload needs it (Phase 6) |
| Psych profiling | Confidence bands only | + effect-size threshold + permanent "experimental" + UI rebrand |
| LLM narration | implicit | **Mandatory** grounded-narration pipeline |
| GPL boundary | Asserted (sep process = clean) | **Blocked on user U1** |


---

## Post-Legal-Opinion Amendments (2026-05-18)

External OSS counsel returned a plausibly-NO verdict on the combined-work question (U1) contingent on three pre-coding actions (P1/P2/P3). See `docs/13_review_response/legal-opinion-integration.md`. The plan is amended accordingly.

### Gate 0 (now)

Added exit criteria:
- [ ] User confirms acceptance of P1 (CLA with broad sublicensing grant), P2 (non-blocking auto-updater per GPL-3.0 §6), and P3 (public protocol spec) as binding architectural requirements.
- [x] Protocol contract draft sent back to counsel; precise §6 assessment received (2026-05-18). Counsel verdict: separate-works position supported. R1 (§2.1) and R2 (§5.1) revisions applied; protocol cut as v1.0.0 stable. See `docs/13_review_response/legal-protocol-assessment-received.md`.

**U1 is now RESOLVED.** Gate 0 closes when the user confirms U2 (monolith-first plan), U8 (Stockfish-only Phase 1), and U10 (Apache ICLA+CCLA template). Phase 1 may begin immediately after those three confirmations.

### Phase 1 — additional exit criteria

- [x] `CONTRIBUTING.md`, `CLA-ICLA.md`, `CLA-CCLA.md` published in repo root.
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked. Verified
  against the tree at `e90c6c14`: all three files are in the repo root --
  `CONTRIBUTING.md` (9,551 bytes), `CLA-ICLA.md` (9,082 bytes) and `CLA-CCLA.md`
  (5,580 bytes). The original unchecked box is preserved in this project's
  correction convention above.
- [x] CLA-bot or `cla-assistant.io` wired into CI as a hard merge gate for the Backend codebase.
  **Correction (2026-12-15, the gate is INSTALLED and ENFORCED).** The box is now
  checked. Measured on 2026-12-15:
  - the `cla-assistant` App (id `128106`) is installed on `sebko23/chess-coach`,
    *Only select repositories* -> that repository alone;
  - the App created webhook `725334849` (active; events `pull_request`,
    `merge_group`);
  - `main` REQUIRES the status check `license/cla`, bound to app_id `128106`;
  - the individual CLA gist is linked to the repository; both gists are public;
  - **the gate is proved in both directions**: a PR whose head had no
    `license/cla` status was `mergeable_state: blocked`, and was released once
    the App posted the status. Both control PRs and their branches were closed
    and deleted.

  **What remains is the CLA TEXT, not the gate.** The linked text is still the
  TEMPLATE; `CLA-ICLA.md` carries `[PROJECT ENTITY]` and `[JURISDICTION TO BE
  CHOSEN BY PROJECT OWNER]`, and `CLA-CCLA.md` carries `[PROJECT ENTITY]` and
  `[PROJECT EMAIL — TO BE SET]`. The counsel review that resolves those is
  scoped in `docs/16_audit/CLA-COUNSEL-REVIEW-PACKAGE-2026-12-15.md`; when it
  lands, the two gists must be **updated** (not recreated) so their ids persist
  and the App re-asks signers.

  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked and read as
  "nothing done". Verified against the tree at `e90c6c14`: the IN-REPO scope is
  complete -- `CONTRIBUTING.md` has a "Contributor License Agreement (CLA)" section
  pointing contributors at the signing UI, and `docs/16_audit/BBF-cla-bot-wire.md`
  records the plan, the owner's install instructions and a post-merge verification
  protocol. The remaining step is the `cla-assistant` GitHub App being INSTALLED on
  `sebko23/chess-coach`, which `CONTRIBUTING.md` records as a project-owner action
  requiring org-owner privileges, not a code change. The box therefore stays
  unchecked, but the reason is now recorded: it is blocked on the owner, not on
  work.
  **Correction (2026-12-14, CLA gate re-derivation).** Two of the four out-of-repo
  steps are now DONE, and the blocker is NOT what this correction recorded.
  **Step 2 (the Gists) is done**: `cla-individual.md`
  (https://gist.github.com/sebko23/57d644249997ff6a4d53ebdb930a8a72) and
  `cla-corporate.md`
  (https://gist.github.com/sebko23/ec0e7082fa48edb3f191e052bd0782ce) exist, are
  public, and their content is byte-identical to the committed `CLA-ICLA.md` and
  `CLA-CCLA.md` (sha256 `19eef4c66f72b5e7…` and `34feb1bbd8a20a20…`). They carry
  the current TEMPLATE text and must be republished once counsel review ships.
  **The blocker is a browser sign-in, not an org-owner grant**: the repo is
  PERSONAL (`owner.type` = `User`; there is no `sebko23` org), and the App
  install is not reachable by the REST API for a user token (all three install
  endpoints return 404; `GET /user/installations` returns 403 "must
  authenticate with an access token authorized to a GitHub App"). The owner
  installs it at `https://github.com/apps/cla-assistant/installations/new` and
  selects the repository.
  **One more fact the earlier correction missed**: `main` has NO branch
  protection at all, so the `CLA` check must be ADDED as a required status
  check -- but only after the App is installed and observed to post it. Adding
  it first produced a gate nothing satisfies (PR #231 went `clean` -> `blocked`)
  and was reverted. See `docs/16_audit/BBF-cla-bot-wire.md` for the measured
  detail and the order to follow.
- [x] `BUILDING.md` published with reproducible GUI build instructions.
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked. Verified
  against the tree at `e90c6c14`: `BUILDING.md` exists (21,320 bytes) and carries
  the reproducible GUI build instructions, including the Windows installer path
  (`pnpm build` in `apps/desktop/`) and the prerequisites each step needs.
- [x] `chess-coach-protocol-v1.md` published as protocol v1.0.0 (final, post-counsel-review).
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked. Verified
  against the tree at `e90c6c14`: the protocol is published at
  `specs/v1.0/chess-coach-protocol-v1.md` with **Document version 1.0.0** and
  **Status: STABLE**, "Cleared for publication 2026-05-18 following OSS counsel
  review (R1 and R2 applied)". It lives under `specs/v1.0/` rather than the repo
  root; the criterion's substance -- published, v1.0.0, post-counsel-review -- is
  met, and `specs/v1.0/README.md` is the index for that directory.
- [x] JSON Schema documents for every payload (§15 of the protocol) committed under `specs/v1.0/schemas/`.
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked and the
  reason was unrecorded. Verified against the tree at `e90c6c14`:
  `specs/v1.0/schemas/` contains only a `README.md`, whose own text says
  *"Schemas will be authored at Phase 1 once the Pydantic models exist."* There
  are ZERO `*.schema.json` files. The models it was waiting for now exist
  (`libs/chess_coach/protocol_types/`), so this is real work that was never
  picked up, not a criterion that cannot apply. Tracked as FU-54.
  **Correction (2026-12-14, box checked):** the criterion is now MET, and checked
  against the tree rather than against the branch that shipped it. MEASURED: the
  protocol's §15 Schema Index names **9** schema documents, and **9**
  `*.schema.json` files are committed under `specs/v1.0/schemas/` -- and the two
  sets are an **EXACT match**, not a superset: `analyze-request`,
  `analyze-result`, `engine`, `error`, `game`, `job`, `narration-result`,
  `position`, `ws-envelope`. They are GENERATED from the models and the CI job
  `protocol schemas codegen` asserts the committed set matches the regenerated
  set, so a model change cannot land without the published schemas changing.
  Four of the nine needed models that did not exist and now do; see FU-54.
  **The box was checked on `bbf/phase8-tail-doc-drift` (PR #231), which merged
  2026-12-15 as squash `7dc2b7b2`.**
- [ ] Reference test vectors (§14 of the protocol) committed under `specs/v1.0/tests/`.
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked and the
  reason was unrecorded. Verified against the tree at `e90c6c14`:
  `specs/v1.0/tests/` contains only a `README.md`; there are no vectors. The
  protocol itself marks the section as incomplete (§14: "Reference Test Vectors
  (sketch -- full vectors at v1.0 final)"). Tracked as FU-53.
  **Correction (2026-12-14, partially delivered -- the box stays UNCHECKED):** a
  conformance suite now EXISTS under `specs/v1.0/tests/` (27 generated cases, with
  the CI job `protocol vectors codegen` asserting them against the schemas), so the
  "there are no vectors" half is now false. But the criterion names §14, and §14
  asks for **50** HTTP pairs, **10** WS sessions including unsubscribe, **5**
  narration jobs, and **a linter that validates a captured trace** against the
  schemas. MEASURED: **5** HTTP cases, **5** WS cases with subscribe but **no**
  unsubscribe frame, **0** narration jobs, and a **coverage reporter** where the
  trace linter belongs. **The box stays unchecked** -- a shipped artifact is not a
  criterion met; the criterion is compared against the artifact, and here it does
  not match. The three gaps are filed separately (see the ledger) rather than left
  implied done.
  **Correction (2026-12-16, FU-57 quantity half): the event frame and 4
  schema-described HTTP shapes shipped; the box stays UNCHECKED.** MEASURED:
  **31** cases (**9** HTTP, **5** WS, **15** error, **2** auth); each of the **5**
  WS cases now carries the full trio (`subscribe_frame` / `event_frame` /
  `unsubscribe_frame`); the trace linter exists and reports **29 of 31** validate,
  **2** skipped. Still short of §14: **21** of the **25** named-but-unserved
  endpoint shapes have no published §15 payload schema (so no derivable vector),
  **5** WS sessions is short of **10**, and **0** narration jobs remain (FU-58).
  Named in the ledger as FU-57.
  **Correction (2026-12-18, protocol v2.0 amendment): the v2.0 suite supersedes the
  v1.0 suite as the current contract. The suites were regenerated under
  `specs/v2.0/` after the two contract decisions (FU-59 = 1-A, FU-60 = 2-B): the
  job surface is reserved for a future version, §4.7 is the served narration
  contract. The v2.0 suite has **23** cases (**9** HTTP, **2** WS, **12** error);
  the two schema-less "auth mode" cases of the v1.0 suite were withdrawn (they
  named a `local_loopback` mode §2 does not define, and no validator executed
  their `auth_mode` assertion). The trace linter reports **23 of 23** validate,
  **0** skipped; **15** of the **18** named-but-unserved endpoint shapes have no
  published §15 payload schema. The figures above remain
  the 2026-12-16 measurement of the v1.0 suite, which `specs/v1.0/` keeps
  published unchanged. The box stays UNCHECKED: the criterion's quantity targets
  are unmet in both suites.**

### Phase 8 — additional exit criteria

- [ ] P2 verification: GUI built from source on a clean Windows VM using only `BUILDING.md`, installed, and run against the Backend without any difference from our signed build.
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked and the
  reason was unrecorded. Verified against the tree at `e90c6c14`: this criterion
  compares against "our signed build", and no signed build exists to compare
  against -- `bundle.createUpdaterArtifacts` is `false` in
  `apps/desktop/src-tauri/tauri.conf.json`, so there is no signing key and no
  signed artifact. The criterion is blocked on a signing decision, not on code.
  `docs/08_security/security-strategy.md` records the same requirement. Tracked
  as FU-55.
- [ ] User-visible documentation of update opt-out and self-hosting paths.
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked and the
  reason was unrecorded. Verified against the tree at `e90c6c14`: there is no
  user-facing document covering either path; the only mentions are passing
  references in `docs/11_repo_structure/repository-structure.md`,
  `docs/08_security/security-strategy.md` and audit briefs. The opt-out half is
  currently moot -- with `createUpdaterArtifacts: false` there is no updater to
  opt out of -- so this is blocked on the same updater/signing decision as the
  criterion above. Tracked as FU-55.
  **Correction (2026-12-14, FU-55 resolution):** the **self-hosting** half is
  now documented -- `SELF-HOSTING.md` at the repository root is the user-facing
  document (data directory, connection descriptor, the two topologies, the
  limits, and how updates reach the user), and
  `scripts/dev/verify_self_hosting_doc.py` guards every claim it makes against
  the tree (CI job `self-hosting-doc`). The **opt-out** half has no
  user-facing document because there is no updater to opt out of: with
  updates out of band, section 5 of `SELF-HOSTING.md` states that no updater
  ships and that updates arrive out of band. The box therefore stays
  **UNCHECKED**: the criterion asks for documentation of an opt-out that does
  not exist, and a criterion is met when its own text is satisfied -- the
  self-hosting path is documented, the opt-out path is satisfied vacuously,
  and shipping an updater later would require the documentation to be written
  then.
- [x] Source-availability obligations for bundled engine binaries (Stockfish) documented and linked in installer notes.
  **Correction (2026-12-13, doc-drift fix-up):** the box was unchecked. Verified
  against the tree at `e90c6c14`: the obligations are documented in
  `BUILDING.md` (the source-availability table, naming every GPL component and
  how to obtain the corresponding source) and in `LICENSING.md` ("GPL-3.0 §6
  (Installation Information) compliance"). The installer notes they were to be
  "linked in" did not exist -- the table pointed at `infra/installer/COMPONENTS.md`,
  which was absent -- and that file has now been authored. The correction that
  file carries also records that NO engine binary is bundled: the gateway
  resolves Stockfish at runtime from `CHESS_COACH_STOCKFISH_PATH` or `PATH`
  (`services/chess_coach/gateway/app.py:136-140`), and `data/engines/` tracks
  only a `.gitkeep`.

---

## Actual Progress (as of 2026-07-28, commit `3722bbe`)

The phases below completed out of the originally planned order.
This table is refreshed as part of BBF-85 (narrowed); see
`docs/16_audit/BBF-86-release-readiness-audit.md` for the full
audit. Prior state was dated 2026-06-13 (commit `7c41b02`); since
then: BBF-77, 79, 80, 81, 82, 83, 84, 84A, 84B, 87, 87.1, 87.1.y,
88.x all shipped.

| Phase (Original Plan) | Completion | Notes |
|-----------------------|-----------|-------|
| Gate 0 — Legal + Planning | ✅ 100% | All ADRs, CLA, licensing, protocol spec committed. U1/U2/U8/U10 all confirmed in implementation. |
| Phase 1 — Foundation | ✅ 100% | Gateway, SQLite, Stockfish, auth, jobs, migration runner. |
| Phase 2 — Engine + Analysis | ✅ 90% | Stockfish 18 working in Docker (apt-installed). Leela/Maia adapters not built. Lazy eval-graph perf path shipped (BBF-25). |
| Phase 3 — Memory + KB + LLM | ⚠️ 70% | LLM router + narration pipeline working (BBF-87.1). v2 narrative corpus auto-derived (BBF-87); v0 archetype corpus auto-derived (BBF-88.x). Qdrant sidecar CI runs green (BBF-52); embedding/index path incomplete. |
| Phase 4 — Playing Style Patterns | ✅ 85% | 6 metric functions in `services/chess_coach/profile/stats.py`; UI card; kNN classifier with 7 archetypes. v0 corpus covers 4 of 7 archetypes (BBF-88.x); the other 3 (Tactician, Wildcard, Specialist) are honest gaps documented in `_metadata`. |
| Phase 5 — Repertoire + Training | ✅ 90% | All 15 routes working. Typed client. Options A/C/D complete, B in progress. BBF-84B shiped deterministic fixture for integration tests. |
| Phase 6 — PDF/Vision | ⚠️ 15% | Route isolated from Poppler (BBF-84A); DB tables in place; no ML models. |
| Phase 7 — Cloud Sync | ⚠️ 15% | Lichess import working (game + PGN imports). No Chess.com, no research agent. |
| Phase 8 — Packaging | ⚠️ 25% | Docker-only (`Dockerfile` builds a working image; CI smoke workflow exercises it). No PyInstaller, no MSI. Release asset hosting via GitHub Releases (used for `CHESS_COACH_Technology_Tutorial.pdf`). |

**User decisions still open:** None blocking. U1 (GPL boundary —
"plausibly-NO" per counsel), U2 (coaching not scouting scope),
U8 (Stockfish-only Phase 1-5) all confirmed in implementation.

**Next priorities (BBF-86 release-readiness queue):**

1. BBF-86.1 — `services/chess_coach/gateway/` Ruff slice (~55 errors).
2. BBF-86.2 — `services/chess_coach/profile/` Ruff slice (~30 errors).
3. Pre-BBF-87.1.y narrations rows backfill — find FEN-string rows
   in narrations.position_id and either delete or migrate.
4. `docs/20_datasets/` re-org — consolidate duplicate L2-gold
   docs; re-frame v1 narrative/archetype docs.
5. BBF-86.3 — `services/chess_coach/engine_orch/` Ruff slice.
6. BBF-86.4 — repo-wide Ruff parity check decision.
7. BBF-87.2 — online regen of v2 narrative corpus (lichess rate-limit).

Held back from earlier sessions: real engine-backed narration
path; real LLM integration (current route uses stub LLM router);
re-introduction of `positions.game_id` FK constraint (post-BBF-87.1.y).

### Gate 0 (closed)

All four user decisions are confirmed in implementation:

- [x] U1 (GPL boundary) — resolved as "plausibly-NO" per counsel.
- [x] U2 (scope) — confirmed coaching not scouting.
- [x] U8 (Stockfish-only Phase 1-5) — confirmed.
- [x] U10 (Apache ICLA + CCLA template) — both files committed.

## L-2 gold set (BBF-49, 2026-07-15)

A small, versioned, **labeled** corpus of chess positions is
now the project's test data for engine-eval work. See
`docs/20_datasets/L2-gold-v1.md` for the full spec, the
quality bar, and the label schema. v1 is a 12-position
corpus (5 opening / 4 middlegame / 3 endgame; 5 opening
theory / 3 GM game / 4 tactical motif) at
`tests/gold/L2/v1/corpus.json`. Loader and validator live
in `chess_coach.datasets.l2_gold` (re-exported from
`libs/chess_coach/datasets/l2_gold.py`).

**Phase 4, 5, and 6 will use `L2-gold-v1` as their initial
corpus.** Phase 4 (Playing Style Patterns) needs labeled
positions to validate metric effect-size thresholds; Phase
5 (Repertoire + Training) needs eval-delta labels for
training-data sanity checks; Phase 6 (PDF/Vision) needs
labeled positions to claim the >= 97% piece placement /
>= 90% FEN accuracy targets in its gate criteria. A v2
corpus (multi-PV labels, eval-delta labels, PGN game-level
labels, etc.) is in scope for a future BBF; the v1 spec
defines what triggers a v2 bump (label schema change,
engine config change, or quality-bar change).

The v1 corpus is intentionally **small** (12 positions).
The bar is engine-eval-based and reproducible: every
position is a single Stockfish 18 `go depth 25` call, with
the engine config recorded in the entry's `engine` field,
so any future contributor can re-run the labels and verify
they still match. The 12-position seed is a starting point;
the next BBF that touches a Phase 4/5/6 feature will likely
extend it.

