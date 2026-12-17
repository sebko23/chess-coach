# CLA — project-owner answers to the counsel review (2026-12-17)

**For**: the CLA counsel review — `docs/13_review_response/cla-questions-2026-12-16.md`
**From**: CHESS COACH project lead (owner)
**Date**: 2026-12-17

The review package (`docs/16_audit/CLA-COUNSEL-REVIEW-PACKAGE-2026-12-15.md` §7 step 2)
splits the five placeholders into inputs that **only the project owner can supply** and
questions **for counsel**. This file records the owner's answers. It does not answer
counsel's questions and does not replace any placeholder.

---

## 1. The owner's answers

| # | placeholder | line | owner's answer |
|---|---|---|---|
| 1 | `[PROJECT ENTITY]` | `CLA-ICLA.md:9`, `CLA-CCLA.md:7` | **Sebastian Wasielewski, acting as an individual** |
| 2 | `[PROJECT EMAIL — TO BE SET]`, `[PROJECT EMAIL]` | `CLA-CCLA.md:11`, `CLA-CCLA.md:64` | **a role phrase, not a mailbox**: "the Project Owner's designated CLA contact" |
| 3 | `[JURISDICTION TO BE CHOSEN BY PROJECT OWNER]` | `CLA-ICLA.md:51` | **deferred to counsel** — adopt the recommendation counsel gives for Q1 |

### 1.1 Project Owner designation — the individual, no entity

The Project Owner is **Sebastian Wasielewski, acting as an individual**. There is no
company, trade name, pseudonym, sole proprietorship or other legal entity, and no
intention to form one. It matches the facts the brief records:

- the repository is a **personal** repository: `owner.type` is `User`, and
  `GET /orgs/sebko23` returns HTTP 404 (no organisation);
- the root `LICENSE` already names **Sebastian Wasielewski** as the copyright holder;
- the maintainer of record is `sebko23`.

### 1.2 Contact route — a role, not an address

The wet-ink route names a **role**, not a literal mailbox: *"the Project Owner's
designated CLA contact"*. A fixed mailbox would tie the CCLA to an address that may
change; the role phrase lets the address change without amending the instrument. This is
the option the brief puts to counsel as Q9; the owner selects it so that counsel's Q9
answer is bounded to confirming the wording rather than choosing the instrument.

### 1.3 Governing-law jurisdiction — deferred to counsel

The owner does **not** name a jurisdiction in advance. The answer to **Q1–Q4** is to be
adopted from counsel's recommendation. The placeholder stays until then.

### 1.4 The root `LICENSE` inconsistency — left as-is

The root `LICENSE` reads *"MIT License / Copyright (c) 2026 Sebastian Wasielewski"*
while `LICENSING.md` (declared authoritative) lists per-workspace licences and does not
list the root file. It is **disclosed in the brief §1.2 and left unchanged** in this
round: no edit to `LICENSE` or `LICENSING.md`.

---

## 2. What these answers do and do not settle

**Settled by the owner:**

| question | disposition |
|---|---|
| Q5 (correct legal designation) | **answered** — the individual's personal name (above) |
| Q9 (mailbox vs role) | **the owner selects the role phrase**; counsel still confirms the wording |
| the root `LICENSE` | disclosed, unchanged (brief §1.2) |

**Still for counsel (not answered here):**

| question | why it is still counsel's |
|---|---|
| Q1–Q4 (governing law) | the owner defers to counsel's recommendation |
| Q6 (successor wording in §2 if the owner is the individual) | a legal question about the grant |
| Q7 (non-human authors / reliance risk) | a legal question; the brief says it is the least sure framing |
| Q8 (`pyproject.toml` authors) | a legal question on whether the legal name must appear there |
| Q10–Q11 (electronic-first ordering; countersignature) | instrument wording for counsel |
| Q12 (the 33 pre-gate contributions) | a legal question about prospective operation |

---

## 3. What happens next (package §7, unchanged)

The five placeholders **remain unreplaced** and both gists still carry the TEMPLATE text
until counsel answers. When the answers land:

1. the placeholders are replaced in `CLA-ICLA.md` and `CLA-CCLA.md`, and the TEMPLATE
   status banners rewritten;
2. `docs/14_adrs/ADR-0010-cla-policy.md` records the reviewed outcome;
3. the two **existing** gists are **updated** (not recreated) so their ids persist —
   `57d644249997ff6a4d53ebdb930a8a72` (individual), `ec0e7082fa48edb3f191e052bd0782ce`
   (corporate) — and the App re-asks every signer;
4. `main`'s required `license/cla` check is already live, so the updated text is enforced
   from the next PR.
