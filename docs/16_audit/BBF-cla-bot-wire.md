# BBF-cla-bot-wire — wire CLA-bot / cla-assistant.io as a Backend merge gate

**Sprint intent:** wire the `cla-assistant.io` GitHub App onto
`sebko23/chess-coach` so every PR that touches the Backend codebase
(`services/chess_coach/**`) is gated on a signed CLA. The App
itself posts the merge-gate check; this BBF's in-repo work is
the brief + a `CONTRIBUTING.md` link update.

**Root cause / context:**

- `docs/10_roadmap/phase-plan-v2.md:247` (Phase 1 additional exit
  criteria): "CLA-bot or `cla-assistant.io` wired into CI as a
  hard merge gate for the Backend codebase."
- `CLA-ICLA.md` (Apache ASF ICLA template, P1 binding
  architectural requirement per `docs/13_review_response/legal-opinion-integration.md`
  §C.1) and `CLA-CCLA.md` (corporate variant) are already in
  the repo root. The TEMPLATE status header in `CLA-ICLA.md:3`
  notes these are placeholders pending counsel review; the
  *signing flow* itself can be wired before counsel review, but
  the App installation is the project owner's action, not a
  code change.
- `CONTRIBUTING.md` currently has a "Submitting a Pull Request"
  section (lines 32-48) with no CLA mention. Contributors opening
  a PR today have no signal that a CLA signature will be required
  at the new merge gate.
- The `cla-assistant.io` App (SAP-hosted, free for OSS) is the
  canonical recipe: it comments on each opened PR, posts a status
  check named "CLA", and fails the check until the contributor
  signs the CLA via the App's PR comment UI. The App's check is
  the merge gate; no custom in-repo CI job is required.

**Scope (in-repo, this BBF):**

- `docs/16_audit/BBF-cla-bot-wire.md` — this brief (creates a
  tracked record per the v0.7.92 lost-briefs incident convention
  that briefs live at `docs/16_audit/BBF-*.md`).
- `CONTRIBUTING.md` — add a "Contributor License Agreement" section
  in the "Submitting a Pull Request" flow that points contributors
  at the CLA-signing UI on first PR. This is the only in-repo
  contributor-visible change.

**Scope (out-of-repo, project-owner action, deferred):**

1. Sebastian installs the `cla-assistant` GitHub App on the
   `sebko23/chess-coach` repo. The App is free for OSS use.
   Installation requires org-owner / repo-admin privileges
   (outside the agent's tool scope). **Re-derived 2026-12-14: the
   repo is PERSONAL (`owner.type` = `User`), there is no `sebko23`
   org, and the blocker is a browser sign-in as `sebko23` -- the App
   install is not API-permitted for a user token. See the status
   update below.**
2. Sebastian creates two public GitHub Gists:
   - `cla-individual.md` — content of `CLA-ICLA.md` (after the
     counsel-reviewed final version is committed).
   - `cla-corporate.md` — content of `CLA-CCLA.md` (same).
   **DONE 2026-12-14** (the gists exist; they carry the current
   TEMPLATE text, and must be republished after counsel review).
3. Sebastian links the Gists to the `sebko23` org via the
   `cla-assistant.io` web UI.
4. Sebastian configures the path filter in the App settings to
   match `services/chess_coach/**` (the Backend codebase). PRs that
   touch only frontend / docs / CI do NOT trigger the gate.

**Scope (out of scope, NOT this BBF):**

- A custom in-repo CI check for CLA. The App's own check is the
  gate. Adding a second in-repo check would race with the App's
  check and produce noise. The App's check is also the merge
  gate in the GitHub UI's "branch protection" settings; a
  custom in-repo check would require manual branch-protection
  configuration that the App handles automatically.
- The counsel review of `CLA-ICLA.md` / `CLA-CCLA.md`. The
  placeholders in those files are P1 (per the legal-opinion
  binding architectural requirement). Until counsel review
  ships, the Gists linked to the App point at the
  placeholder text. The signing flow works regardless of the
  text content; the text is what counsel is reviewing.
- A `GITHUB_ADMIN_USERS` configuration in the App. The
  `cla-assistant.io` App has a separate config for which users
  can administer the org's CLA settings. Out of scope; default
  (any org owner) is fine for now.

**Precise edits (in-repo, this BBF):**

1. **`CONTRIBUTING.md` insertion** at the start of the
   "Submitting a Pull Request" section (currently line 32):

   ```markdown
   ## Contributor License Agreement (CLA)

   Before your pull request can be merged, you must sign the
   CHESS COACH CLA. We use the [cla-assistant](https://cla-assistant.io)
   bot to track signatures:

   - The bot comments on every opened PR with a one-click link to
     sign the CLA (individual or corporate variant).
   - Once you sign, the bot updates the PR's CLA status check to
     "success" and your PR is eligible to merge.
   - The CLA check fires only for PRs that touch the Backend
     codebase (`services/chess_coach/**`). Frontend-only and
     docs-only PRs are not gated.

   The CLA text is at [`CLA-ICLA.md`](./CLA-ICLA.md) (individual)
   and [`CLA-CCLA.md`](./CLA-CCLA.md) (corporate). Both are
   derived from the Apache Software Foundation CLA template,
   adapted for the chess-coach project's binding architectural
   requirements (see
   `docs/13_review_response/legal-opinion-integration.md` §C.1).

   **Status (BBF-cla-bot-wire):** the `cla-assistant` GitHub App
   must be installed on `sebko23/chess-coach` by the repo owner
   before the gate takes effect. Until the App is installed, the
   CONTRIBUTING.md link update is informational; PRs do not
   actually fail the CLA check.

   ## Submitting a Pull Request

   1. Fork the repo
   ...
   ```

   The "Submitting a Pull Request" section's existing 1-7 list
   remains unchanged.

**Verification protocol (post-merge, project owner does these):**

- V1: Visit `https://github.com/sebko23/chess-coach/settings/installations`
  (requires org owner). Verify the `cla-assistant` App is
  installed on the repo.
- V2: Visit `https://cla-assistant.io/` and sign in with the
  `sebko23` GitHub account. Verify the two Gists
  (`cla-individual.md`, `cla-corporate.md`) are listed and
  linked to the `sebko23/chess-coach` repo.
- V3: In the App's repo settings, verify the path filter is set
  to `services/chess_coach/**` (the Backend codebase).
- V4: Open a test PR that touches `services/chess_coach/gateway/`
  with a non-owner GitHub account. Verify the App posts a "Please
  sign the CLA" comment on the PR and the CLA status check is
  "failure" until the contributor signs.
- V5: After signing, verify the CLA status check transitions to
  "success" and the PR is eligible to merge.
- V6: Open a test PR that touches ONLY `apps/desktop/` (frontend).
  Verify the App does NOT comment and the CLA status check is
  not posted (path filter working).

**Out of scope (explicit):**

- Branch-protection rule changes. The `cla-assistant` App's
  check is the merge gate in the branch-protection rule; no
  change to the existing `main` branch protection rule is
  required by this BBF. **Corrected 2026-12-14: `main` has NO
  protection at all, so the required status check must be added --
  but only AFTER the App is installed and observed to post a `CLA`
  check. Adding it earlier produces a gate nothing satisfies. See
  the status update below.**
- Backend test-enforcement (FU-28) wiring. Out of scope; the
  `cla` check is orthogonal to the test glob.
- The `pnpm-workspace.yaml` / `pnpm.overrides` block (FU-34 +
  FU-37). Out of scope; pnpm advisories are FU-37 (v1.x
  deferral).

**Final report format:** the squash-merge commit body documents
this BBF's two-file diff (1 brief + 1 CONTRIBUTING.md section
insert) + the deferred project-owner action items 1-4.

**Hermes verification (re-derive, post-merge):**

- `git log -1 --format=%B HEAD` on `main` shows the squash
  commit body documents the deferred items explicitly.
- `git show main:CONTRIBUTING.md | grep -A 2 "Contributor
  License Agreement"` returns the new section header.
- `git show main:docs/16_audit/BBF-cla-bot-wire.md | head -5`
  returns the brief's "Sprint intent" paragraph.
- The repo does NOT have a custom CLA CI job in
  `.github/workflows/` (the App's check is the gate; no
  duplicate).

---

## Dated correction note — BBF-pnpm-override-prose-correction (2026-12-05)

*Appended, not substituted; the brief above is preserved verbatim.*

The bullet at line 148 above ("The `pnpm-workspace.yaml` / `pnpm.overrides` block (FU-34 +
FU-37). Out of scope…") was a **scope exclusion** and was correct as written —
it deferred pnpm advisory work, it did not assert where overrides live. One
clarification is recorded for future readers (2026-12-05):

- The live override mechanism is the `overrides:` block in
  `apps/desktop/pnpm-workspace.yaml`. The legacy `pnpm.overrides` block in
  `apps/desktop/package.json` was removed in FU-17 (commit `356f532b`) and is
  dead code under pnpm 11, which reads only the workspace file.
- This note changes nothing about the BBF's scope decision; the pnpm advisory
  work stayed out of scope, as stated.

Measured evidence: `docs/16_audit/BBF-pnpm-override-prose-correction.md`.

**Status update (2026-12-14, re-derived against the tree).** Two of the four
out-of-repo steps are now DONE, and the reason the other two need the owner is
**not** the one this brief recorded.

**Step 2 is DONE: the two Gists exist, and their content is byte-identical to
the committed CLA files.**

| gist | file | content | url |
|---|---|---|---|
| `57d644249997ff6a4d53ebdb930a8a72` | `cla-individual.md` | `CLA-ICLA.md`, sha256 `19eef4c66f72b5e7…`, 9,082 bytes | https://gist.github.com/sebko23/57d644249997ff6a4d53ebdb930a8a72 |
| `ec0e7082fa48edb3f191e052bd0782ce` | `cla-corporate.md` | `CLA-CCLA.md`, sha256 `34feb1bbd8a20a20…`, 5,580 bytes | https://gist.github.com/sebko23/ec0e7082fa48edb3f191e052bd0782ce |

Both are **public** (the vendor requires a readable gist) and each carries
exactly the file the App's `path-to-document` expects. Verified by comparing the
gist's content against `GET /repos/sebko23/chess-coach/contents/<file>` --
identical, byte for byte.

**Steps 1 and 3 remain, and the reason is narrower than "org-owner".**

This brief says the App install "requires org-owner / repo-admin privileges
(outside the agent's tool scope)". Measured:

- `sebko23/chess-coach` is a **personal** repository -- `owner.type` is `User`,
  and there is **no** organisation named `sebko23` (`GET /orgs/sebko23` -> 404).
  So there is no org to be an owner of.
- The App is **`cla-assistant`**, app id **128106**, owned by the organisation
  `cla-assistant`. Its permissions are exactly what the gate needs
  (`statuses: write`, `pull_requests: write`, `gists: write`) and it subscribes
  to `pull_request`.
- The App's install is **not reachable by the REST API for a user token**:
  `POST /repos/sebko23/chess-coach/installations`, `POST /user/installations`
  and `POST /users/sebko23/installations` all return **404**, while
  `GET /user/installations` returns **403 "You must authenticate with an access
  token authorized to a GitHub App"**. Installing an App is a browser flow by
  design; the token cannot perform it.
- The browser has **no authenticated GitHub session**, and the install page
  (`https://github.com/apps/cla-assistant/installations/new`) is a sign-in wall.

So the remaining blocker is **a browser sign-in as `sebko23`**, not an org-owner
grant. The owner performs it at that URL and selects the repository.

**Step 4 (the path filter) is the App's own dashboard setting** -- it is
configured on `cla-assistant.io` after sign-in, not in this repository.

**A correction to the brief's "no branch-protection change is required".** The
App's `CLA` check only *becomes* the merge gate once branch protection requires
it, and `main` had **no protection at all** (`GET /branches/main/protection` ->
404 "Branch not protected"; `GET /rulesets` -> `[]`). Creating that requirement
**before** the App is installed produces a gate nothing satisfies: it was tried,
and PR #231's `mergeable_state` went `clean` -> `blocked`. It was reverted
immediately (`DELETE` -> 204; `GET` -> 404 again; PR #231 -> `clean`). The
correct order is: **install the App, confirm it posts a `CLA` check, and only
then add the required status check.** The App's own settings are not sufficient
for this repository, because the repository's protection is what makes the check
mandatory.

**The CLA files are still TEMPLATE.** `CLA-ICLA.md` carries
`[PROJECT ENTITY]` and `[JURISDICTION TO BE CHOSEN BY PROJECT OWNER]`;
`CLA-CCLA.md` carries `[PROJECT ENTITY]` and `[PROJECT EMAIL — TO BE SET]`. The
gists therefore carry the placeholder text, which is what this brief's step 2
anticipated ("the Gists linked to the App point at the placeholder text. The
signing flow works regardless of the text content"). They must be **republished
from the counsel-reviewed files** once counsel ships, because the App "asks
users to re-sign the CLA for each new pull request in the event the associated
Gist & CLA has changed" -- and a gist edit is a revision the App tracks.

**The gate has a real subject.** `GET /repos/sebko23/chess-coach/contributors`
returns two users: `sebko23` (304 contributions) and **`Rafa-Ross` (33)**. The
external contributor's commits are on `main` (e.g. `a395d118` fix(deps), `913652c3`
feat(security) BBF-FU-20-impl-windows -- the **Backend**), so the gate is not
hypothetical. Note also that `GET /forks` returns **0**: the
external contributor commits **directly**, so a PR-triggered gate would not have
fired for those commits -- the protection must be enforced on `main`, not only on
PRs from forks.

*(Corrected 2026-12-15: the original text said the `services/chess_coach/**`
path filter "is not hypothetical". The App has no path filter at all -- see
the dated resolution below -- so every PR is gated and the point is stronger
than the original claim, not weaker.)*


---

## Dated resolution (2026-12-15): the gate is installed and ENFORCED

*Appended, not substituted; the brief above is preserved verbatim.*

**What changed.** The four out-of-repo owner actions are **DONE**, and the
gate is **live and enforced** on `main`.

| step | state |
|---|---|
| 1 — install the App | **DONE.** `cla-assistant` (app id `128106`), installed on `sebko23/chess-coach`, *Only select repositories* -> that repository alone. |
| 2 — create the Gists | **DONE 2026-12-14**; individual gist `57d644249997ff6a4d53ebdb930a8a72`, corporate gist `ec0e7082fa48edb3f191e052bd0782ce`. Both public. |
| 3 — link the Gists | **DONE.** The individual gist is linked to `sebko23/chess-coach`. The App created webhook id `725334849` (active; events `pull_request`, `merge_group`). |
| 4 — the "path filter" | **NOT A REAL STEP -- see the correction below.** |
| +  branch protection | **DONE.** `main` requires the status check `license/cla`, bound to app_id `128106`. |

### Correction: the App has NO path filter

The brief's step 4 ("Sebastian configures the path filter in the App settings
to match `services/chess_coach/**`") **describes a setting that does not
exist.** This is measured against the vendor's own source, not inferred from
the UI:

- A search of the vendor's repository for `pathfilter` / `path_filter` /
  `pathToDocument` returns **nothing**.
- The App's per-repository model (`src/server/src/documents/repo.js`) holds
  exactly: `repoId`, `repo`, `owner`, `gist`, `token`, `sharedGist`,
  `minFileChanges`, `minCodeChanges`, `allowListPattern`,
  `allowListPatternOrgs`, `privacyPolicy`, `updated_at`. **There is no
  path field.**
- The dashboard's own Edit modal (`editLinkedItem.html`) exposes exactly:
  the CLA gist, *Share the Gist*, *Minimum File Number Changes*, *Minimum
  Line Number Changes*, the username exemption list, the organisation
  exemption list, and the privacy-policy URL.

**Consequence.** The check fires on **every** PR, not only Backend PRs.
The brief's V6 verification step ("open a test PR that touches ONLY
`apps/desktop/` ... the App does NOT comment ... path filter working") is
**not satisfiable** and was removed as a verification step.

The only trigger knobs are the two **numeric thresholds**, and they are an
**OR**: `changed_files >= minFileChanges` **or**
`additions + deletions >= minCodeChanges`. Configured here as
`minFileChanges = 0`, so every PR qualifies.

`CONTRIBUTING.md` carried the same false claim ("The CLA check fires only for
PRs that touch the Backend codebase (`services/chess_coach/**`)"). It is
corrected in the same commit as this note.

### Correction: `minFileChanges` must be a NUMBER

The brief implied the thresholds could be left unset. They cannot: the API
schema is `minFileChanges: Joi.number()`, and the service assigns the raw
form value, so an empty string is rejected with
`"minFileChanges" must be a number`. `0` is the value that means "every PR".

### Correction: the status context is `license/cla`, not `CLA`

The App posts a **commit status** (`statuses: write`), not a check-run. The
context is the literal string `license/cla`, and that is what branch
protection must require. A check-runs query will not show it -- the
statuses API (`GET /repos/{owner}/{repo}/commits/{ref}/status`) will.

### The corporate CLA cannot be attached to this repository

The App derives the corporate flag from the **organisation** link, not from a
second gist: `argsToCreate.org_cla = !!item.orgId`. `sebko23` is a personal
account with no organisation (`GET /orgs/sebko23` -> 404), so there is no
mechanism by which `CLA-CCLA.md` can be attached to this repository as a
signable instrument. Additionally, the App renders the **first non-`metadata`
file** of a gist, so a second file in the same gist is not an alternative
CLA. **A corporate contributor signs the individual CLA and countersigns
`CLA-CCLA.md` by the wet-ink route** (`CLA-CCLA.md` §11).

### The exemption list, and why it holds those names

The App asks the **commit authors** to sign, matching on the author's
GitHub login when the commit is linked to an account, and on the author's
**name** when it is not (`extractUserFromCommit` ->
`name: committer.login || committer.name`). The email is never used for
matching.

The phase-8 branch carries commits under three identities that resolve to
no GitHub account, so they can never sign:

| identity | linked? | name the App matches on |
|---|---|---|
| `Hermes Agent <agent@localhost>` | no | `Hermes Agent` |
| `Agent Zero <agent-zero@localhost>` | no | `Agent Zero` |
| `Sebastian Wasielewski <lesson@o2.pl>` | yes -> `sebko23` | `sebko23` |

Hence the exemption list `sebko23,dependabot[bot],github-actions[bot],
*copilot*,Hermes Agent,Agent Zero`.

`Rafa-Ross` is **deliberately absent** from it. Their 9 commits authored as
`Hermes Agent <hermes@nousresearch.com>` **are linked to their GitHub
account**, so the App can and should ask them to sign a real CLA -- exempting
an identified human contributor would defeat the instrument.

**But those commits are NOT in this PR.** Measured from the PR's own
endpoint (`GET /repos/sebko23/chess-coach/pulls/231/commits`):

- the PR's **identities** are exactly three -- `sebko23`, `Hermes Agent`,
  and `Agent Zero` -- and **`Rafa-Ross` is not among them**;
- the two identities that cannot sign are a **closed set of 11 specific
  SHAs** (9 `Hermes Agent <agent@localhost>`, 2 `Agent Zero
  <agent-zero@localhost>`), both covered by the exemption list;
- the `Rafa-Ross` commits are **ancestors already on `main`**, confirmed by
  `GET /repos/sebko23/chess-coach/compare/main...bbf/phase8-tail-doc-drift`
  -> `behind_by: 0` (the branch adds commits and removes none).

**The per-identity commit COUNTS are deliberately not stated here.** The
`sebko23` count grows by one with every commit added to this PR -- including
the commit that would state the count -- so any such figure is
self-referential and true only of the commit that carries it. The
**identity set** and the **unlinked-identity set** are the invariants the
gate depends on, and both are stated above. (The cross-check that keeps
those honest: `compare` reports `ahead_by` equal to the PR's commit count --
21 at this commit -- so the two endpoints agree.)

**The consequence is therefore narrower than it first appeared:** PR #231 will
**not** go to `pending` asking `Rafa-Ross` to sign. A future PR that
*contains* one of their commits will.

### Proof the gate is enforced, in both directions

A gate that cannot fail is not a gate. Measured on 2026-12-15:

| observation | result |
|---|---|
| a PR whose head had **no** `license/cla` status | `mergeable_state: **blocked**` |
| the same PR once the App posted the status | `mergeable_state: unstable` (released) |
| PR #231 (`a2799b9`) and PR #232 (`539f941`) | `mergeable_state: clean` |

Both control PRs and their branches were closed and deleted afterwards.

### What is still open

The linked CLA text is still the **TEMPLATE**. `CLA-ICLA.md` carries
`[PROJECT ENTITY]` and `[JURISDICTION TO BE CHOSEN BY PROJECT OWNER]`;
`CLA-CCLA.md` carries `[PROJECT ENTITY]` and `[PROJECT EMAIL — TO BE SET]`.
Counsel review is outside this BBF. When the reviewed files are committed,
the two gists must be **updated** (not recreated) so the gist ids stay the
same; the App then re-asks every signer for the new version.

**The review is now scoped.** `docs/16_audit/CLA-COUNSEL-REVIEW-PACKAGE-2026-12-15.md`
isolates the three open questions (the jurisdiction, the Project Owner's legal
designation, and the contact email), records what counsel has **already**
decided (the template family, the DCO rejection, the broad-sublicensing grant,
the CI gate, and the GPL-boundary verdict of 2026-05-18), and lists the
measured facts counsel needs. Two of the three questions are answered by the
project owner rather than counsel; the third is a jurisdiction choice with
four sub-questions.

**Also owed:** the ADR that `legal-opinion-integration.md` §C.1 promised as
`ADR-0002-cla-policy.md`. **That number is taken** -- `ADR-0002` is
`error-envelope.md` -- so the next free number is **`ADR-0010`**. The ADR should
record the *reviewed* outcome, so it belongs after the review, not before.

**The review is DEFERRED by the project owner (2026-12-15).** The owner
directed that the CLA templates be put aside for later. The templates stay
TEMPLATE, the five placeholders stay unreplaced, and the linked gists keep
carrying the TEMPLATE text. The gate is installed and enforced either way;
what it enforces is the template text, and every signer is asked to agree to
it as it stands. The scoping package
`docs/16_audit/CLA-COUNSEL-REVIEW-PACKAGE-2026-12-15.md` is retained as the
record of what is outstanding when the review happens.
