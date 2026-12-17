# CLA counsel review package — CHESS COACH (2026-12-15)

**Purpose.** The two CLA templates in the repository root are still marked
**TEMPLATE**. This package isolates exactly what counsel must decide, what has
**already** been decided, and what only the project owner can supply. It is a
scoping brief for one focused review round — not a re-opened legal question.

**Status of the CLA gate itself: DONE and ENFORCED.** The `cla-assistant` App
is installed on `sebko23/chess-coach`, the individual CLA gist is linked, and
`main` requires the `license/cla` status check (bound to app_id `128106`).
The gate blocks a PR without the status and releases it once the status
arrives — proved in both directions. **The templates' legal TEXT is the only
thing outstanding.**

---

## 1. What has already been decided — do NOT re-litigate

Counsel's 2026-05-18 opinion is in the repository and its outcome is settled.
The relevant parts, verbatim from the project record
(`docs/13_review_response/legal-opinion-integration.md` §C.1):

> **New binding requirement.** Before any **external** contributor submits a PR
> to the Backend, a CLA must be: 1. Drafted with a **broad sublicensing grant**
> to the project entity (sufficient to allow later relicensing if needed — e.g.
> Apache → GPL, dual-license commercial offerings, etc.). 2. Wired into CI as
> a hard merge gate (no CLA signature → PR cannot merge). 3. Documented in
> `CONTRIBUTING.md`.

> **Template choice (recommended, pending user confirmation U10)**: the
> **Apache Software Foundation Individual CLA** (ICLA) and **Corporate CLA**
> (CCLA) templates, lightly modified to substitute the project entity.

> **Alternative considered and rejected**: the lighter-weight DCO … The DCO
> does not grant sublicensing rights — only certifies origin — and counsel's
> P1 specifically calls for a "broad sublicensing grant". DCO would not
> satisfy P1.

**Settled:** the template family (ASF ICLA + CCLA), the DCO rejection, the
broad-sublicensing-grant requirement, the CI merge gate, and the
`CONTRIBUTING.md` documentation. Counsel's GPL-boundary verdict (U1) was
**RESOLVED** on 2026-05-18 and the protocol spec is **v1.0.0 stable**.

**Requirement 1 (the broad sublicensing grant) is already implemented** in
both templates. `CLA-ICLA.md` §2 carries it explicitly:

> **Broad sublicensing**: You expressly acknowledge that the Project Owner may
> sublicense Your Contribution under any license, including but not limited to
> GPL-3.0-only, Apache-2.0, MIT, or any later or different open-source or
> proprietary license … *(Adapted from ASF ICLA §2 with broader sublicensing
> language per project's binding architectural requirement P1.)*

**Requirement 2 (CI merge gate) is DONE** and enforced — see above.
**Requirement 3 (`CONTRIBUTING.md`) is DONE** — it carries a "Contributor
License Agreement (CLA)" section.

**So P1's three requirements are satisfied except for the substitution of the
entity, the jurisdiction, and the contact email.**

---

## 2. What counsel must decide — three items, all narrow

### 2.1 The governing-law jurisdiction

**Current text** (`CLA-ICLA.md` §9, and `CLA-CCLA.md` §10 which incorporates
it by reference):

> This Agreement is governed by the laws of **[JURISDICTION TO BE CHOSEN BY
> PROJECT OWNER]**, without regard to its conflict-of-laws provisions. Any
> disputes arising out of or relating to this Agreement shall be resolved in
> the courts of that jurisdiction. *(Placeholder — counsel input required
> before publication.)*

**Questions for counsel:**

1. Which jurisdiction is appropriate for an OSS project maintained by an
   individual (not an incorporated entity), publishing under Apache-2.0
   (Backend) and GPL-3.0-only (GUI fork)?
2. Is "the courts of that jurisdiction" the right dispute clause, or should it
   be arbitration, or should it name a specific court/venue?
3. Does the answer change because the project has **no corporate entity** (see
   §3.1)? A governing-law clause naming a jurisdiction is conventional for an
   individual maintainer, but the **entity** the clause grants rights to is
   currently unnamed.
4. Should the clause state explicitly that it does **not** affect the
   enforceability of the copyright and patent grants in §§2–3 (a common
   severability carve-out)?

### 2.2 The project entity (the "Project Owner" the rights are granted to)

**Current text** (`CLA-ICLA.md` L9; `CLA-CCLA.md` L7):

> Thank you for your interest in **CHESS COACH** (the "Project"), maintained by
> **[PROJECT ENTITY]** (the "Project Owner").

**Questions for counsel:**

1. What is the correct legal designation of the Project Owner, given that the
   maintainer is an **individual** and the repository has **no organisation**?
   Options, in rough order of formality:
   - the maintainer's personal name, acting as an individual;
   - a trade name or pseudonym, with the individual named as the contracting
     party;
   - a sole proprietorship / sole trader trading under a name;
   - a company or sole-trader-with-registered-name, if one is to be formed.
2. If the Project Owner is the individual personally, is the broad
   sublicensing grant in §2 effective as written, or does it need "and their
   successors and assigns" / "or any entity they later form or transfer the
   project to"?
3. **Reliance risk.** The repository already contains commits authored by
   identities with no GitHub account (`Hermes Agent <agent@localhost>`,
   `Agent Zero <agent-zero@localhost>`) — 11 commits on the Phase-8 branch.
   Under the exemption list they are treated as non-signable. Is there a
   *legal* counterpart to that: should the CLA name a class of non-human
   authors (automation, bots) that are covered by a different instrument, or is
   the position that such commits are simply not "Contributions" under the CLA
   because no legal person made them?
4. `pyproject.toml` currently declares `authors = [{ name = "CHESS COACH
   project" }]`. Is that a sufficient identification of the Project Owner for
   the CLA, or must the legal name appear there too?

### 2.3 The project contact email (wet-ink CCLA route)

**Current text** (`CLA-CCLA.md` L11 and L64):

> … please complete and sign, then scan and email a PDF file of this Agreement
> to **[PROJECT EMAIL — TO BE SET]**, or submit it via the CLA-bot procedure
> described in §11 below.

> - **Wet-ink (for organizations that require it)**: print, sign, scan, and
>   email to **[PROJECT EMAIL]**. The Project Owner countersigns and returns a
>   copy.

**Questions for counsel:**

1. Is a single mailbox the right instrument, or should the CCLA name a role
   (e.g. "the Project Owner's designated CLA contact") so the address can
   change without amending the instrument?
2. Should the electronic route (via the `cla-assistant` bot) be stated as the
   **primary** route with wet-ink as an exception, or the reverse? The current
   text calls electronic "preferred" for §11 but describes wet-ink first at L11.
3. Does the countersignature need to be executed for wet-ink submissions to
   be effective, and should the countersigned copy be retained and made
   available on request?

---

## 3. Facts counsel should have (all measured, not asserted)

| fact | value | where |
|---|---|---|
| The project has **no organisation** | `GET /orgs/sebko23` → 404; repo `owner.type` = `User` | GitHub API |
| No corporate entity is declared | `pyproject.toml`: `authors = [{ name = "CHESS COACH project" }]` | repo |
| Backend licence | **Apache-2.0** (original work) | `LICENSING.md` |
| GUI licence | **GPL-3.0-only** (fork of en-croissant) | `LICENSING.md` |
| Protocol spec licence | **CC-BY-4.0**; reference tests **MIT** | `LICENSING.md` |
| Legal boundary | GUI and Backend are **separate works in an aggregate** under GPL-3.0 §5 — counsel's verdict, R1 applied | `legal-protocol-assessment-received.md` |
| P2 (auto-updater) | Binding; **Option A chosen 2026-12-14** — no updater ships; updates are out of band | `docs/08_security/security-strategy.md` |
| The sublicensing need is **real**, not hypothetical | The Backend is Apache-2.0 but the GUI is GPL-3.0-only; the repo ships **both** in one MSI; and the project's licence posture is expected to evolve | `LICENSING.md`, `legal-opinion-integration.md` §C.1 |
| External contributors exist | `GET /contributors` → `sebko23` (304) and **`Rafa-Ross` (33)**; `GET /forks` → **0** (they commit directly) | GitHub API |
| **No contribution has yet been licensed by a CLA** | The gate was installed on 2026-12-15; the earlier 33 contributions predate it | this package |
| The gate is enforced | `main` requires `license/cla`; a PR without the status is `blocked` | GitHub API |

**One point worth flagging to counsel.** The 33 existing contributions from
`Rafa-Ross` predate the CLA gate and are therefore **not covered by any CLA**.
Their commits are authored as `Hermes Agent <hermes@nousresearch.com>`, which
is linked to their GitHub account. Counsel's view is needed on whether the
CLA's prospective operation (it says "in order to clarify the intellectual
property license granted with Contributions") is adequate for a first
contribution, or whether those contributions need a separate one-time
instrument — the opinion's §C.1 says *"Internal contributors (the user + Agent
Zero): signature one-time at project start. External contributors: signature on
first PR."* The "signature one-time at project start" step for the internal
contributor has not been performed.

---

## 4. The three placeholders, exactly

| file | line | placeholder |
|---|---:|---|
| `CLA-ICLA.md` | 9 | `[PROJECT ENTITY]` |
| `CLA-ICLA.md` | 51 | `[JURISDICTION TO BE CHOSEN BY PROJECT OWNER]` |
| `CLA-CCLA.md` | 7 | `[PROJECT ENTITY]` |
| `CLA-CCLA.md` | 11 | `[PROJECT EMAIL — TO BE SET]` |
| `CLA-CCLA.md` | 64 | `[PROJECT EMAIL]` |

**Not a placeholder:** `CLA-ICLA.md` L43 `[named here]` — that is the **ASF
template's own wording** (a form field for a contributor to fill in). It must
not be replaced.

**Also note the status banners** at `CLA-ICLA.md` L3 and `CLA-CCLA.md` L3:
each says the file is a **TEMPLATE** and must be replaced, have a governing-law
jurisdiction chosen, and be reviewed by counsel before publication. Those
banners must be rewritten to describe the reviewed document.

---

## 5. What is NOT in scope for this review

- The **template family** — decided (ASF ICLA + CCLA); U10 remains a *user*
  sign-off, and the user has already adopted these templates.
- The **broad sublicensing grant** — implemented and counsel-approved in
  principle.
- The **CI merge gate** — done and enforced.
- The **GPL boundary** — resolved 2026-05-18; the protocol spec is v1.0.0
  stable.
- The **DCO alternative** — rejected by counsel.
- The **corporate CLA's availability** — the `cla-assistant` App attaches the
  corporate variant to an *organisation* link, and this project has none, so
  the corporate instrument is executed by the wet-ink route (`CLA-CCLA.md`
  §11). That is a tooling limitation, not a legal question, and it is why
  §2.3 matters.

---

## 6. The one ADR the project still owes

`legal-opinion-integration.md` §C.1 lists the CLA policy's home as
*"ADR-to-be: `docs/14_adrs/ADR-0002-cla-policy.md`"*. **That ADR does not
exist**, and the number is taken: `ADR-0002` is `error-envelope.md`. The next
free number is **ADR-0010**. Creating the ADR is a documentation step that
should record the *reviewed* outcome — so it belongs after this review, not
before.

---

## 7. What happens after the review

1. Counsel answers §2.1–§2.3.
2. The project owner supplies the **entity** designation and the **contact
   email** (§2.2, §2.3) — these are owner decisions, not counsel's.
3. The placeholders are replaced in `CLA-ICLA.md` and `CLA-CCLA.md`; the
   TEMPLATE status banners are rewritten.
4. `ADR-0010-cla-policy.md` records the reviewed outcome.
5. The two **existing** gists are **updated** (not recreated) so their ids
   persist: `57d644249997ff6a4d53ebdb930a8a72` (individual) and
   `ec0e7082fa48edb3f191e052bd0782ce` (corporate). The App then re-asks every
   signer for the new version, which is the vendor's intended behaviour.
6. `main`'s required `license/cla` check is already live, so the updated text
   is enforced from the next PR.


### 2026-12-15: the review is DEFERRED by the project owner

The project owner directed that the CLA templates be **put aside for later**.
The templates therefore remain **TEMPLATE**, the five placeholders remain
unreplaced, and the two linked gists continue to carry the TEMPLATE text.

**What this means for the gate.** The gate is installed and enforced; the
instrument it enforces is the TEMPLATE. The signing flow works regardless of
the text content, and every signer is asked to agree to the template text as it
stands. **That is a known, accepted interim state** -- the owner has been told
that the text is unreviewed, and that the App re-asks every signer when the
gist changes.

**The file is retained, not deleted.** This package is the scoping record: when
the review happens, the three questions and the measured facts are already
assembled, and the work is one focused round rather than a re-derivation.

---

### 2026-12-16: the review is RESUMED -- a send-ready brief exists

The owner resumed the review. The three open questions are now a standalone legal
brief in the house format of `legal-questions-brief.md`:
`docs/13_review_response/cla-questions-2026-12-16.md` (12 questions: governing law,
the Project Owner designation, the contact route, and the pre-gate history).

The five placeholders remain unreplaced and both Gists still carry the TEMPLATE
text until counsel answers. The gate is enforced either way.

---

*Prepared from the repository at `2f12ecf` / `32b2d99` and the GitHub API on
2026-12-15. Every figure in §3 was measured, not recalled.*

---

### 2026-12-17: the OWNER'S ANSWERS are recorded -- designation and contact supplied; jurisdiction deferred to counsel

The project owner supplied the entity designation and contact-route decision that §7
step 2 asks for; jurisdiction remains deferred to counsel (`cla-owner-answers-2026-12-17.md`):

- **Project Owner designation** (`CLA-ICLA.md:9`, `CLA-CCLA.md:7`): **Sebastian
  Wasielewski, acting as an individual** -- no entity, trade name or sole
  proprietorship is to be formed.
- **The wet-ink contact route** (`CLA-CCLA.md:11`, `CLA-CCLA.md:64`): a **role
  phrase**, *"the Project Owner's designated CLA contact"*, not a fixed mailbox.
- **Jurisdiction** (`CLA-ICLA.md:51`): **deferred to counsel** -- the owner adopts
  counsel's recommendation for the governing-law questions (Q1-Q4).
- The root `LICENSE` / `LICENSING.md` inconsistency stays **disclosed and unchanged**.

The placeholders remain **unreplaced** in the templates and both Gists still carry
the TEMPLATE text until counsel answers. The gate is enforced either way.
