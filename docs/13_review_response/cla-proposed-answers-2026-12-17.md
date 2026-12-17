# CLA — the project's proposed answers for counsel (DRAFT, 2026-12-17)

> **Status: DRAFT — a proposal for counsel to confirm or correct, NOT a legal opinion and
> not counsel's answer.** This file does not replace the five placeholders, does not
> rewrite the TEMPLATE banners, and does not settle anything. It records, question by
> question, the position the project is inclined to take so that counsel can review one
> concrete proposal instead of an open question.

**For**: external counsel specializing in open-source software licensing
**From**: CHESS COACH project lead
**Date**: 2026-12-17
**Answers to**: `docs/13_review_response/cla-questions-2026-12-16.md` (Q1–Q12)
**Owner inputs recorded in**: `docs/13_review_response/cla-owner-answers-2026-12-17.md`
**Owner-confirmed country of residence**: Poland (2026-12-17)

---

## 0. How to read this document

Each answer below has three parts:

- **Our proposal** — the wording or position the project would adopt if counsel agrees;
- **Why** — the reasoning the project used (not legal advice);
- **Counsel to confirm** — the specific point on which we ask for a clear yes/no.

The **owner inputs** are already fixed (owner answers, 2026-12-17): the Project Owner is
**Sebastian Wasielewski, acting as an individual**; the wet-ink contact route is the
role phrase *"the Project Owner's designated CLA contact"*; the governing-law
jurisdiction is **left to counsel's recommendation (Q1–Q4)**. Where an answer below is a
consequence of those inputs, it says so.

Facts cited are measured against `origin/main` at `5e3e1db`; file:line citations are to
that tree.

---

## 1. Governing law (Q1–Q4)

### Q1 — which jurisdiction

**Our proposal.** The law of **Poland**, with disputes in the Polish common courts,
unless counsel finds a reason to prefer another forum.

**Why.** The Project Owner is an individual, not an entity, and the owner has confirmed
his country of residence is **Poland** (2026-12-17; see §5). The natural anchor for an
individual maintainer's agreement is the maintainer's home jurisdiction; the repository
points the same way: of the owner's 313 commits on `origin/main`, 238 carry a
`+0100` / `+0200` author offset (the rest `+0000`, UTC) and the owner's commits carry
`lesson@o2.pl`. The licences the project publishes under (Apache-2.0, GPL-3.0-only) do
not choose a governing law and do not require a particular one.

**Counsel to confirm:** Poland is acceptable as the governing law for an unincorporated
individual maintainer; if counsel considers another jurisdiction more appropriate (for
enforceability of the CLA against a worldwide contributor base), name it.

### Q2 — dispute clause: courts, arbitration, or a named venue

**Our proposal.** Keep the judicial route but name the courts: *"Any disputes arising out
of or relating to this Agreement shall be resolved in the courts of Poland."* Do not
introduce arbitration.

**Why.** The contributors are volunteers; arbitration adds cost and a clause most
contributors will never read. Naming the country is enough for a small OSS project;
naming a specific local court is optional and can be left to counsel.

**Counsel to confirm:** judicial route vs arbitration, and whether naming "the courts of
Poland" suffices or a specific court should be named.

### Q3 — does the absence of a corporate entity change the answer

**Our proposal.** No change to the governing-law clause itself; the answer changes only
the **identity of the contracting party**, which the owner has already supplied
(Sebastian Wasielewski, acting as an individual — see Q5).

**Why.** Governing law attaches to the agreement, not to the corporate form of a party.
An individual maintainer is a conventional contracting party for an OSS CLA.

**Counsel to confirm:** the absence of an entity does not require a different governing
law, and the individual's home jurisdiction is the right anchor.

### Q4 — severability / grants carve-out

**Our proposal.** Add one sentence to `CLA-ICLA.md` §9 (line 51), incorporated by
`CLA-CCLA.md` §10 (line 57): *"Nothing in this section limits or affects the
enforceability of the copyright and patent grants in Sections 2 and 3."*

**Why.** The grants are the operative licences; a governing-law clause should not be
read to narrow them. The sentence is a common carve-out and is cheap to add while the
placeholders are being replaced.

**Counsel to confirm:** include the carve-out, and the exact wording.

---

## 2. Project Owner designation (Q5–Q8)

### Q5 — the correct legal designation

**Answered by the owner (2026-12-17).** **Sebastian Wasielewski, acting as an
individual** — no company, trade name, pseudonym, sole proprietorship or other legal
entity. The designation goes into `CLA-ICLA.md` line 9 and `CLA-CCLA.md` line 7 when the
placeholders are replaced.

**Counsel to confirm:** the wording "acting as an individual" is appropriate as the
project entity string (or whether a shorter "Sebastian Wasielewski" is preferred).

### Q6 — successor wording in §2 if the owner is the individual

**Our proposal.** In `CLA-ICLA.md` §2 (line 21) and `CLA-CCLA.md` §2 (line 23), add
*"and their successors and assigns"* after "Project Owner", and add the phrase *"or any
entity to which the Project Owner later transfers the Project"* to the sublicensing
sentence (§2 broad-sublicensing paragraph, `CLA-ICLA.md` line 23).

**Why.** The Project Owner is an individual; the broad sublicensing right in P1 is meant
to survive a future transfer of the project to an entity. Successor wording keeps that
intent without a new instrument.

**Counsel to confirm:** whether the grant as written is already effective for an
individual, or whether the successor phrasing is needed; and the exact wording.

### Q7 — reliance risk: non-human authors

**Our proposal.** The CLA covers **legal persons** only. Commits produced by automated
agents or tooling are treated as **contributions of the natural person who operated the
tool** and who is named on the commit or the PR, not as a separate class of author. The
project therefore does **not** add a class of non-human authors to the CLA.

**Why.** The machine identities on `origin/main` at `5e3e1db` carry no GitHub account:
143 `agent-zero@chess-coach.local` and 1 `agent-zero@example.com` (author name
`Agent Zero`), 13 `hermes-agent@nous.local` (author name `hermes-agent`), 2
`i3@chess-coach.local` (author name `BBF-68 Spike Session`); 33 `hermes@nousresearch.com`
commits authored `Hermes Agent` are linked by GitHub to the human contributor
`Rafa-Ross` (the Q12 pre-gate population). The gate matches on the GitHub login when
the commit is linked and on the author **name** when it is not
(`docs/16_audit/BBF-cla-bot-wire.md` § "The exemption list"). Its exemption list
(`CONTRIBUTING.md` line 70) names `Agent Zero` and `Hermes Agent`, so the 144 `Agent Zero`
commits are exempt; `hermes-agent` (13) and `BBF-68 Spike Session` (2) are **not** on
the list. The position we would like counsel to confirm is: a Contribution needs a
legal person to make it, and where automation was used the operating person is that
person.

**Counsel to confirm:** whether that position is adequate, or whether a sentence in the
CLA recording it (e.g. in §1 Definitions) is needed. We flag that we may not have framed
this question correctly.

### Q8 — `pyproject.toml` authors

**Our proposal.** Align `pyproject.toml` line 25 with the root `LICENSE` (line 3) and the
owner's answer by naming the individual: `authors = [{ name = "Sebastian Wasielewski" }]`
(or keep the current project-name string if counsel prefers).

**Why.** Two different identifications of the same project exist in the tree: the root
`LICENSE` names Sebastian Wasielewski, while `pyproject.toml` names "CHESS COACH
project". Since the owner's answer names the individual, consistency argues for the
individual's name; `pyproject.toml` is metadata, not an instrument, and changing it is a
small later step.

**Counsel to confirm:** whether the CLA requires the legal name in `pyproject.toml`, or
whether the current string is sufficient; we would align it when the placeholders are
replaced.

---

## 3. Contact route and wet-ink ordering (Q9–Q11)

### Q9 — mailbox vs role

**Answered by the owner (2026-12-17).** A **role phrase**, not a fixed mailbox:
*"the Project Owner's designated CLA contact"* — for `CLA-CCLA.md` lines 11 and 64.

**Counsel to confirm:** the wording is legally sufficient as the contact route in the
CCLA, and "(to be set)" can be dropped from the placeholder wording at replacement time.

### Q10 — electronic route primary or wet-ink

**Our proposal.** State the **electronic route via the `cla-assistant` bot as the primary
and default route**, and wet-ink as an exception for organisations that require it. The
current texts disagree with themselves: `CLA-CCLA.md` line 11 describes the wet-ink
route first, while §11 line 63 calls electronic "(preferred)". Reword line 11 to point to
the electronic route first and the wet-ink route as the exception.

**Why.** The order should state the preferred route first, as a drafting matter, even
though operationally the corporate instrument is wet-ink today: the brief records as
decided (do not re-litigate) that the App attaches the corporate variant only to an
*organisation* link and this project has no organisation, so the CCLA is executed via
the wet-ink route in `CLA-CCLA.md` §11. The gate is enforced on every PR through the
App for the **individual** route only. Making the text order the routes consistently
removes the internal contradiction without changing the corporate delivery route.

**Counsel to confirm:** electronic-first ordering is acceptable, and the wording of the
CCLA §11 and intro line 11.

### Q11 — countersignature for wet-ink submissions

**Our proposal.** Keep the Project Owner's countersignature: for wet-ink submissions the
Project Owner countersigns and returns a copy; the countersigned copy is retained and
made available on request. No countersignature is needed for the electronic route.

**Why.** The current text already says "The Project Owner countersigns and returns a
copy" (`CLA-CCLA.md` line 64). Making the retention explicit closes the loop.

**Counsel to confirm:** whether the countersignature is legally necessary for wet-ink
effectiveness, and the retention wording.

---

## 4. Pre-gate history (Q12)

### Q12 — the 33 pre-gate contributions

**Our proposal.** Treat the 33 pre-gate commits (all authored under
`Hermes Agent <hermes@nousresearch.com>` and linked by GitHub to the human contributor
`Rafa-Ross`, as the brief records) as needing **one-time confirmation from that
contributor** rather than a re-executed CLA: a short written confirmation that those
Contributions are licensed under the same terms as the CLA, or (if counsel prefers) a
CLA signed now covering past and future Contributions.

**Why.** The 2026-05-18 opinion's §C.1 anticipated "signature one-time at project
start" for internal contributors, and that step was never performed. The CLA's text
speaks of Contributions "submitted to the Project"; whether it reaches the earlier
contributions is the question we ask counsel to decide.

**Counsel to confirm:** whether the prospective wording is adequate for the 33
pre-gate contributions, and if not, which one-time instrument is appropriate.

---

## 5. Owner confirmation for the record

The governing-law proposal in Q1 rests on the owner's **country of residence**. The
owner confirmed **Poland** on 2026-12-17, for the record. The tree points the same way:
238 of the owner's 313 commits carry a `+0100`/`+0200` author offset (75 `+0000`), and
the owner's commits carry the `lesson@o2.pl` address.

---

## 6. What this document does NOT do

- It does **not** replace any of the five placeholders in `CLA-ICLA.md` / `CLA-CCLA.md`.
- It does **not** rewrite the TEMPLATE status banners (`CLA-ICLA.md` line 3,
  `CLA-CCLA.md` line 3).
- It does **not** write `ADR-0010-cla-policy.md` (that records the *reviewed* outcome).
- It does **not** touch either gist (`57d644249997ff6a4d53ebdb930a8a72`,
  `ec0e7082fa48edb3f191e052bd0782ce`) or the gate configuration.
- It does **not** change `LICENSE`, `LICENSING.md`, or `CONTRIBUTING.md`; the root
  `LICENSE` / `LICENSING.md` inconsistency stays disclosed and unchanged, as the owner
  recorded.
- It is **not** a legal opinion; the answers are the project's proposal for counsel to
  confirm or correct.
