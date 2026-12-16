# Legal Brief — CLA: governing law, Project Owner designation, and contact route

**For**: external counsel specializing in open-source software licensing
**From**: CHESS COACH project lead
**Date**: 2026-12-16
**Estimated time to answer**: 1–2 hours of professional analysis
**Attachments**: `CLA-ICLA.md` (individual), `CLA-CCLA.md` (corporate), `LICENSING.md`,
`CONTRIBUTING.md` — all at the repository root of `sebko23/chess-coach` at `e6d6307`

---

## 0. How to read this document

This is a follow-up to the engagement of 2026-05-18 (`legal-questions-brief.md`,
27 questions; answer integrated in `legal-opinion-integration.md`). That opinion is
**settled and is not re-opened here**: the GPL-3.0 boundary verdict (U1), the three
binding priorities P1/P2/P3, and the CLA template family were resolved then.

What is open is narrow: **five bracketed placeholders** in the two CLA templates that
the project has adopted (Apache Software Foundation ICLA v2.2 and CCLA v2.0, adapted).
Three of the five are substitutions only you can advise on; the other two the project
owner supplies. Six further questions are the direct consequence of naming those
substitutions.

The numbered **Questions** are pointed and intended to be answered individually, with
brief reasoning. Where a confidence level matters, please state it explicitly
("likely", "plausible but contested", "clear").

---

## 1. Factual context

### 1.1 What CHESS COACH is

A single-user desktop chess coaching application. Two distribution units:

- **GUI** — `apps/desktop/`, a fork of en-croissant (Rust + TypeScript/React, Tauri 2.x).
  en-croissant is GPL-3.0-only; the fork inherits that licence.
- **Backend** — `services/`, `libs/`, `apps/cli/`, Python written from scratch. It runs as
  a separate OS process and communicates with the GUI only over HTTP/WebSocket on
  loopback, through a public, versioned protocol (`specs/v1.0/`, CC-BY-4.0).

The two run as separate processes: no shared address space, no FFI, no dynamic linking.
Counsel's 2026-05-18 verdict accepted them as **separate works in an aggregate** under
GPL-3.0-only §5.

### 1.2 Licence posture, as recorded in the repository

`LICENSING.md` is declared authoritative in its own first lines ("If any other file in
this repository disagrees, this file wins until updated"). Its table:

| Workspace | Licence |
|---|---|
| `apps/desktop/` | **GPL-3.0-only** |
| `services/`, `libs/`, `apps/cli/` | **Apache-2.0** |
| `specs/` (protocol specification and JSON Schemas) | **CC-BY-4.0** |
| `specs/v1.0/tests/` (reference test code) | **MIT** |
| `docs/` | **CC-BY-4.0** |
| `tests/`, `tools/`, `scripts/`, `infra/` | **Apache-2.0** |

Two facts counsel should have because they bear on the "Project Owner" question:

- `pyproject.toml` declares `license = "Apache-2.0"` and
  `authors = [{ name = "CHESS COACH project" }]` — **no legal person named**.
- A **root `LICENSE` file exists and reads "MIT License / Copyright (c) 2026 Sebastian
  Wasielewski"**. It is unchanged since the repository's initial commit, predates the
  per-workspace posture in `LICENSING.md`, and `LICENSING.md` does **not** list it (nor
  any repository-wide licence). It is named in `.gitattributes` only. This inconsistency
  is **known and is not one of the questions below**; it is disclosed because any
  "Project Owner" designation would be read alongside it.

### 1.3 Who the Project Owner is, today

- The maintainer is an **individual**: Sebastian Wasielewski (GitHub `sebko23`).
- The repository has **no organisation**: `GET /orgs/sebko23` → HTTP 404, and the repo
  `owner.type` is `User`.
- 309 of the 501 commits on `main` at `e6d6307` are authored by `Sebastian Wasielewski <lesson@o2.pl>`.
- There is no declared company, sole trader, or trade-name instrument.

### 1.4 The CLA gate is installed and enforced — separately from this brief

The `cla-assistant` App (App ID 128106) is installed on `sebko23/chess-coach`. The commit
status context it publishes, `license/cla`, is a **required status check on `main`**. A PR
whose head carries no `license/cla` status is `mergeable_state: blocked`, and is released
once the status arrives — measured in both directions on 2026-12-15.

The two CLA texts it serves are public GitHub Gists, byte-identical to the two repository
files today (ICLA 9,082 bytes, sha256 `19eef4c66f72b5e7…`; CCLA 5,580 bytes, sha256
`34feb1bbd8a20a20…`). The App re-asks every signer when the Gist is updated, so
replacing the text after your review does not require a re-rollout.

**The gate enforces the TEMPLATE text as it stands.** This has been an accepted interim
state; your answers are what ends it.

### 1.5 The state of the two templates

Both carry a status banner reading **TEMPLATE** ("the project owner must replace
placeholders, choose a governing-law jurisdiction, and have the resulting document
reviewed by counsel before publication"). The five open placeholders:

| file | line | placeholder |
|---|---:|---|
| `CLA-ICLA.md` | 9 | `[PROJECT ENTITY]` |
| `CLA-ICLA.md` | 51 | `[JURISDICTION TO BE CHOSEN BY PROJECT OWNER]` |
| `CLA-CCLA.md` | 7 | `[PROJECT ENTITY]` |
| `CLA-CCLA.md` | 11 | `[PROJECT EMAIL — TO BE SET]` |
| `CLA-CCLA.md` | 64 | `[PROJECT EMAIL]` |

Not a placeholder: `CLA-ICLA.md` line 43 contains `[named here]` — that is the ASF
template's own form field for a contributor to complete.

Both templates already implement the broad sublicensing grant that P1 requires
(`CLA-ICLA.md` §2, `CLA-CCLA.md` §2), so that clause is **not** re-opened.

---

## 2. Questions

### 2.1 Governing law (`CLA-ICLA.md` §9; `CLA-CCLA.md` §10 incorporates it by reference)

Current text:

> This Agreement is governed by the laws of **[JURISDICTION TO BE CHOSEN BY PROJECT
> OWNER]**, without regard to its conflict-of-laws provisions. Any disputes arising out
> of or relating to this Agreement shall be resolved in the courts of that jurisdiction.

**Q1.** Which jurisdiction is appropriate for an OSS project maintained by an individual
(not an incorporated entity), publishing under Apache-2.0 (Backend) and GPL-3.0-only (GUI
fork)?

**Q2.** Is "the courts of that jurisdiction" the right dispute clause, or should it be
arbitration, or should it name a specific court or venue?

**Q3.** Does the answer change because the project has **no corporate entity**? A
governing-law clause naming a jurisdiction is conventional for an individual maintainer,
but the entity the clause grants rights to is currently unnamed (see Q5–Q6).

**Q4.** Should the clause state explicitly that it does **not** affect the enforceability
of the copyright and patent grants in §§2–3 (a common severability carve-out)?

### 2.2 The Project Owner designation (`CLA-ICLA.md` line 9; `CLA-CCLA.md` line 7)

Current text:

> Thank you for your interest in **CHESS COACH** (the "Project"), maintained by
> **[PROJECT ENTITY]** (the "Project Owner").

**Q5.** What is the correct legal designation of the Project Owner, given that the
maintainer is an **individual** and the repository has **no organisation**? Options, in
rough order of formality:

- the maintainer's personal name, acting as an individual;
- a trade name or pseudonym, with the individual named as the contracting party;
- a sole proprietorship / sole trader trading under a name;
- a company or sole-trader-with-registered-name, if one is to be formed.

**Q6.** If the Project Owner is the individual personally, is the broad sublicensing
grant in §2 effective as written, or does it need "and their successors and assigns" /
"or any entity they later form or transfer the project to"?

**Q7.** **Reliance risk — non-human authors.** The repository contains commits authored
by identities with no GitHub account. On `main` at `e6d6307`, of 501 commits, 143 are authored
`Agent Zero <agent-zero@chess-coach.local>`, 33 `Hermes Agent <hermes@nousresearch.com>`
(GitHub links these to a human contributor's account), 13 `hermes-agent
<hermes-agent@nous.local>`, 2 `BBF-68 Spike Session <i3@chess-coach.local>`. The CLA gate
treats the unlinked identities as non-signable and exempts them **by name**. Is there a
*legal* counterpart: should the CLA name a class of non-human authors covered by a
different instrument, or is the position that such commits are simply not
"Contributions" under the CLA because no legal person made them?

**Q8.** `pyproject.toml` declares `authors = [{ name = "CHESS COACH project" }]`. Is that
a sufficient identification of the Project Owner for the CLA, or must the legal name
appear there too? (The root `LICENSE` file names `Sebastian Wasielewski`; the two
disagree — see §1.2.)

### 2.3 The contact email and the wet-ink route (`CLA-CCLA.md` lines 11 and 64)

Current text:

> … please complete and sign, then scan and email a PDF file of this Agreement to
> **[PROJECT EMAIL — TO BE SET]**, or submit it via the CLA-bot procedure described in
> §11 below.

> - **Wet-ink (for organizations that require it)**: print, sign, scan, and email to
>   **[PROJECT EMAIL]**. The Project Owner countersigns and returns a copy.

**Q9.** Is a single mailbox the right instrument, or should the CCLA name a role (e.g.
"the Project Owner's designated CLA contact") so the address can change without amending
the instrument?

**Q10.** Should the electronic route (via the `cla-assistant` bot) be stated as the
**primary** route with wet-ink as an exception, or the reverse? The current text calls
electronic "preferred" for §11 but describes wet-ink first at line 11 — the two sentences
should not disagree.

**Q11.** Does the countersignature need to be executed for wet-ink submissions to be
effective, and should the countersigned copy be retained and made available on request?

### 2.4 The pre-gate history

**Q12.** The gate was installed on 2026-12-15. Before that date the repository already
carried 33 commits attributed to a human contributor (`Rafa-Ross`), authored under the
`Hermes Agent <hermes@nousresearch.com>` identity, and **no** CLA has ever been signed.
Is the CLA's prospective operation (it speaks of Contributions "submitted to the
Project") adequate for those contributions, or do they need a separate one-time
instrument? The 2026-05-18 opinion's §C.1 anticipated "signature one-time at project
start" for internal contributors; that has not been performed.

---

## 3. What has already been decided — do not re-litigate

- The **template family** — ASF ICLA v2.2 + CCLA v2.0, adapted. Decided.
- The **broad sublicensing grant** — implemented in both templates (§2), required by P1.
- The **CI merge gate** — installed and enforced (`license/cla` required on `main`).
- The **GPL boundary** — resolved 2026-05-18; the protocol spec is v1.0.0 stable.
- The **DCO alternative** — rejected by counsel in 2026-05-18 (it grants no sublicensing
  rights; P1 requires a broad sublicensing grant).
- The **corporate CLA's delivery route** — the `cla-assistant` App attaches the corporate
  variant only to an *organisation* link, and this project has no organisation, so the
  corporate instrument is executed by the wet-ink route in `CLA-CCLA.md` §11. That is a
  tooling limitation, not a legal question, and is why Q9–Q11 matter.

---

## 4. Measured facts counsel can rely on

| fact | value | measured how |
|---|---|---|
| maintainer | Sebastian Wasielewski, GitHub `sebko23`, `owner.type: User` | GitHub API |
| organisation | none — `GET /orgs/sebko23` → 404 | GitHub API |
| commits on `main` at `e6d6307` | **501** | `git rev-list --count origin/main` |
| authors on `main` | 309 `Sebastian Wasielewski`, 143 `Agent Zero <agent-zero@chess-coach.local>`, 33 `Hermes Agent <hermes@nousresearch.com>`, 13 `hermes-agent <hermes-agent@nous.local>`, 2 `BBF-68 Spike Session <i3@chess-coach.local>`, 1 `Agent Zero <agent-zero@example.com>` | `git log --format='%an <%ae>'` |
| commits GitHub links to `Rafa-Ross` | 33 (all authored `Hermes Agent <hermes@nousresearch.com>`) | GitHub API `commits?author=Rafa-Ross` |
| forks | 0 | GitHub API |
| Backend licence | Apache-2.0 | `LICENSING.md`, `pyproject.toml` |
| GUI licence | GPL-3.0-only | `LICENSING.md`, `apps/desktop/LICENSE` |
| protocol / docs | CC-BY-4.0; reference tests MIT | `LICENSING.md` |
| root `LICENSE` | **MIT**, "Copyright (c) 2026 Sebastian Wasielewski", unchanged since the initial commit | `LICENSE` line 1–3 |
| `pyproject.toml` authors | `[{ name = "CHESS COACH project" }]` | `pyproject.toml` line 25 |
| CLA gate | `cla-assistant`, App ID 128106; required context `license/cla` on `main` | GitHub API, branch protection |
| CLA texts served by the gate | the two Gists, byte-identical to the repo files (ICLA 9,082 B, CCLA 5,580 B) | GitHub API gist content vs file bytes |
| CLA signatures on file | **none** — the gate was installed 2026-12-15; all 33 pre-gate contributions predate it | — |

---

## 5. Materials available on request

- The full text of both CLA templates (attached).
- `LICENSING.md`, `CONTRIBUTING.md`, `docs/13_review_response/legal-opinion-integration.md`
  (counsel's 2026-05-18 answer and the P1/P2/P3 requirements).
- `docs/16_audit/CLA-COUNSEL-REVIEW-PACKAGE-2026-12-15.md` — the project's own scoping
  record for this review (the measured facts behind §1 and §4).
- Any commit-level history: `git log --format='%H %an <%ae> %s'` over the repository.

---

## 6. What we are asking you to do

In order of importance:

1. **Answer Q1–Q4** — the governing-law clause (one jurisdiction is needed before the
   templates can be published).
2. **Answer Q5–Q8** — the Project Owner designation, and whether the sublicensing grant
   needs successor wording; the non-human-author question (Q7) is the one we are least
   sure we have even framed correctly.
3. **Answer Q9–Q11** — the contact route and the wet-ink ordering.
4. **Answer Q12** — whether the 33 pre-gate contributions need a separate instrument.
5. **Flag any factual gap** in §1 that would change your analysis.

Thank you. Please bill us your standard hourly rate; we expect 1–2 hours.
