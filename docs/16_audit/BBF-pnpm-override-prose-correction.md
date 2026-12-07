# BBF-B — pnpm/override-precedence prose correction: classification table, measurements, gate log

**Branch:** `bbf-pnpm-override-prose-correction`
**Base:** `867ce562138a662388e8543a9fde2f465be867c2` (= `origin/main` = PR #221's landing; BBF-A's pin)
**Date of this artifact:** 2026-12-05
**Scope:** tracked-file prose only. No code, no dependency, no resolution change.

This artifact is the BBF's tracked evidence record. It is written **before** the prose
edits (§1 sweep, §2 classification, §3 measurements) and the verification gates are
appended as they are run (§4).

---

## 1. The sweep — run for real, output as produced

The brief's §2 sweep command, run at the base commit **before any edit**. The
revision is **explicit** in the command, because the count describes the tree
BEFORE the edits: re-running it without the rev against the working tree
returns a different number (92 at this head, since this artifact now quotes
the base sweep output verbatim).

```
$ git grep -n -E 'pnpm\.overrides|dual-location|pnpm v10|pnpm 10\.34\.5' \
    867ce562138a662388e8543a9fde2f465be867c2 -- \
    '*.yml' '*.yaml' '*.md' '*.json'
```

**Exit code: 0. 24 hits.** Verbatim output:

```
.github/workflows/security-audit.yml:270:          #   - pnpm 9 reads overrides ONLY from the legacy "pnpm.overrides"
.github/workflows/security-audit.yml:278:          # 11.21.0 ignores package.json's "overrides" and "pnpm.overrides"
.github/workflows/smoke.yml:129:          #   - pnpm 9 reads overrides ONLY from the legacy "pnpm.overrides"
.github/workflows/smoke.yml:136:          # package.json's "overrides" and "pnpm.overrides" blocks (resolved
BUILDING.md:84:**Symptom:** When `apps/desktop/package.json` has a `pnpm.overrides`
BUILDING.md:106:#### Footgun 2: `pnpm.overrides` doesn't override direct deps with stricter version ranges
BUILDING.md:119:#### Footgun 3: `pnpm.overrides` doesn't propagate to deeply-pinned transitive deps
apps/desktop/pnpm-workspace.yaml:35:# pin, the legacy `pnpm.overrides` block in package.json is dead
docs/08_security/security-strategy.md:98:- JS deps: `pnpm` with `lockfileVersion: '9.0'` (the doc's historical `lockfileVersion: 6` was drift; current is v9). **`pnpm audit` is in CI as of BBF-pnpm-audit-to-ci** (commit `20b33fe`, PR #56) and was tightened from `--audit-level high` to `--audit-level moderate` by BBF-fix-pnpm-vulns (commit `12c523c`, PR #57). Current threshold: `--audit-level moderate --prod`; the 16 high/critical + 31 moderate + 5 low prod vulns that the previous threshold caught have all been remediated (vite ^8.0.16 + react-mosaic-component ^7.0.0 + pnpm.overrides for lodash/linkify-it/protobufjs/seroval). `pnpm audit --audit-level moderate --prod` returns "No known vulnerabilities found".
docs/16_audit/BBF-cla-bot-wire.md:148:- The `pnpm-workspace.yaml` / `pnpm.overrides` block (FU-34 +
docs/16_audit/OPEN-FOLLOWUPS.md:1154:2. **pnpm v10 (CI's version)** reads overrides from the legacy
docs/16_audit/OPEN-FOLLOWUPS.md:1155:   `pnpm.overrides` block in `package.json`. The pnpm-workspace.yaml
docs/16_audit/OPEN-FOLLOWUPS.md:1157:   legacy `pnpm.overrides` block in `package.json` for pnpm 10
docs/16_audit/OPEN-FOLLOWUPS.md:1160:3. **Lockfile regeneration** under pnpm 10.34.5 (CI's version) so
docs/16_audit/OPEN-FOLLOWUPS.md:1188:  as the lockfile-regeneration requirement under CI's pnpm 10.34.5.
docs/16_audit/OPEN-FOLLOWUPS.md:1388:legacy `pnpm.overrides` block was removed (per the
docs/16_audit/OPEN-FOLLOWUPS.md:1400:overrides block produces a lockfile that CI's pnpm 10.34.5 rejects
docs/16_audit/OPEN-FOLLOWUPS.md:1451:As side effects: legacy `pnpm.overrides` block in `package.json`
docs/16_audit/OPEN-FOLLOWUPS.md:2568:Resolution shape (b) was used: a `pnpm.overrides` entry in `apps/desktop/pnpm-workspace.yaml`
docs/16_audit/OPEN-FOLLOWUPS.md:2573:`apps/desktop/package.json`, because the latter's `pnpm.overrides` block is dead code
docs/16_audit/OPEN-FOLLOWUPS.md:4040:**Resolution:** Addressed by PR #117 (`fix(pnpm): FU-34 GHSA-cp6q-959q-f8rh @tiptap/core override`), squash-merged as `2c92fda4` (2026-09-04). One-line `pnpm.overrides` entry in `apps/desktop/pnpm-workspace.yaml` (the canonical pnpm v11 override location per FU-17, NOT `apps/desktop/package.json` whose `pnpm.overrides` block is dead code under pnpm v11+):
docs/16_audit/PROGRESS_REPORT_2026-09-03.md:152:1. **FU-34** — `@tiptap/core` GHSA-cp6q-959q-f8rh moderate (PR #113/114/115 merge commits all trip `pnpm audit`). Fix: bump `@mantine/tiptap` to a version that pulls `@tiptap/core >=3.30.4` transitively, **or** add a `pnpm.overrides` entry forcing `@tiptap/core` to `^3.30.4`. 1-line PR.
docs/16_audit/PROGRESS_REPORT_2026-09-03.md:276:**~56% of the v1+v2 plan is in shipped code on `main` today; the product does not yet ship to end-users because Phase 8 packaging has not begun, and Phase 6 OCR ML is external-API-only; the most valuable next PR is FU-34 (1-line `pnpm.overrides` for `@tiptap/core`) which unblocks every future PR's CI, and the most strategically valuable next workstream is the Phase 8 minimum-viable-installer PR-cycle (3–5 BBFs, ~1–2 weeks).**
docs/16_audit/pnpm-upstream-issues-record.md:28:- **Footgun #2: pnpm.overrides doesn't override direct deps with stricter version ranges** — pnpm design, not a bug. `^8.0.0` ⊇ `^8.0.16` makes the override moot by definition. Documented in BUILDING.md; no upstream report needed.
```


**Two supplementary sweeps were also run**, because the first sweep's pattern does not
cover every phrasing of the class. **Each command is pinned to the base commit**
(`867ce562138a662388e8543a9fde2f465be867c2`), because these counts describe the tree
BEFORE any edit — re-running them without the rev against the working tree returns
different numbers:

```
$ git grep -n -E 'pnpm\.overrides' 867ce562138a662388e8543a9fde2f465be867c2 --   # no path filter → 20 hits
$ git grep -n -E 'defense-in-depth' 867ce562138a662388e8543a9fde2f465be867c2 -- '*.yml' '*.yaml' '*.md' '*.json'
$ git grep -n -E 'aligned to version' 867ce562138a662388e8543a9fde2f465be867c2 --  # 1 hit: apps/desktop/pnpm-workspace.yaml:34
$ git grep -n -E 'uuid: "9\.0\.1"' 867ce562138a662388e8543a9fde2f465be867c2 --        # 1 hit: BUILDING.md:121 (the false footgun itself)
```

`defense-in-depth` returned 10 hits: 9 are unrelated (Windows isolation prose) and
the tenth is `docs/16_audit/PROGRESS_REPORT_2026-09-03.md:154` — the FU-14 entry
that carries the "defense-in-depth per smoke.yml comments" claim (S13).

---

## 2. Classification table — re-derived from the tree at the base commit

Every row below was confirmed against the tree by reading the site, not by trusting the
brief's table. "Class" is the disposition class; "Disposition" is what this BBF does.

| # | Site | What it says | Class | Disposition |
|---|---|---|---|---|
| ~~S1~~ | `.github/workflows/smoke.yml:129-137` | "pnpm 9 reads overrides ONLY from the legacy `pnpm.overrides` block in package.json, which this repository no longer has" | Deleted mechanism, but **TRUE** as written (it names pnpm 9 explicitly) | **MOVED TO BBF-A — DO NOT TOUCH.** BBF-A landed (PR #221) and wrote these comments. They are now accurate: pnpm 9 does read only the legacy block, and the repo no longer has it. Confirmed accurate by the matrix in §3.1. |
| ~~S2~~ | `.github/workflows/security-audit.yml:270-279` | Same wording as S1, plus the measured 2026-12-04 figures | Deleted mechanism, but **TRUE** as written | **MOVED TO BBF-A — DO NOT TOUCH.** Confirmed accurate by the matrix in §3.1. |
| S3 | `docs/16_audit/OPEN-FOLLOWUPS.md:1154-1160` | "**pnpm v10 (CI's version)** reads overrides from the legacy `pnpm.overrides` block in `package.json`" / "Lockfile regeneration under pnpm 10.34.5 (CI's version)" | Deleted mechanism + false version claim | **PRESERVE + DATE.** Historical ledger entry; CI is `pnpm@11.21.0`, and the legacy block was removed in FU-17. Dated correction note appended; original text untouched. |
| S4 | `docs/16_audit/pnpm-upstream-issues-record.md:18-30` (the 5-footgun record and the "Footguns NOT filed" list) | The footguns as discovered 2026-08-01, incl. the Footgun #2 rationale | Historical record | **PRESERVE + DATE.** Dated note appended: the footguns were re-measured 2026-12-04/05; Footguns 1 and 3 are retired as false; the Footgun #2 rationale is confirmed. |
| S5 | `BUILDING.md:97-127` — Footgun 1 | "`pnpm install --lockfile-only` silently skips re-resolution when overrides change"; symptom keyed on `apps/desktop/package.json` having a `pnpm.overrides` section; workaround = delete the lockfile | **Substance MEASURED FALSE** — symptom unreachable (§3.2) | **RETIRE.** The symptom cannot occur: a changed workspace override re-resolves, and the modern equivalent is a **loud** failure (`ERR_PNPM_LOCKFILE_CONFIG_MISMATCH`, exit 1), not a silent skip. Replaced by a tombstone carrying the measured behaviour. **Not re-pointed into a different false sentence.** |
| S6 | `BUILDING.md:129-155` — Footgun 2 | "`pnpm.overrides` doesn't override direct deps with stricter version ranges"; rationale: the override is a subset of the direct range, so the direct dep is already satisfied | **Substance CONFIRMED** (§3.3); title names a dead location | **KEEP + RE-POINT + RETITLE.** Mechanism re-pointed at `apps/desktop/pnpm-workspace.yaml`'s `overrides:` block; the title no longer names `pnpm.overrides`; the subset rationale is kept and now carries the three measured cells. |
| S7 | `BUILDING.md:157-188` — Footgun 3 | "`pnpm.overrides` doesn't propagate to deeply-pinned transitive deps"; symptom `dependencies: { uuid: "9.0.1" }`; workaround = bump the intermediate package; a "Discriminator" line | **Substance MEASURED FALSE and the premise NEVER EXISTED** (§3.4) | **RETIRE.** No `react-mosaic-component` 6.x release ever declared an exact `uuid` 9.0.1 pin (all declare a range), and the outcome is contradicted by measurement: a workspace override **beats** an exact parent pin. The "Discriminator" line would actively mislead a future BBF. Replaced by a tombstone carrying the measured truth. |
| S8 | `BUILDING.md:190-202` — Footgun 4 | "`pnpm install` (full) may hang in sandbox environments" | Environmental, not pnpm-semantics | **LEAVE AS-IS** (out of scope). |
| S9 | `BUILDING.md:19-32` | "**pnpm** ≥ 11.0 … The `.github/workflows/security-audit.yml` pnpm-audit job pins pnpm 11 explicitly; using pnpm 9 or 10 will work for local dev but the audit gate may produce different results" | True-but-imprecise + **"pnpm 9 or 10 will work" is wrong as written** (§3.1) | **TIGHTEN.** State the exact `pnpm@11.21.0` that CI installs, and state where each pnpm major reads overrides from, so the reader learns why the version matters. |
| S10 | `docs/08_security/security-strategy.md:98` | "… have all been remediated (vite ^8.0.16 + react-mosaic-component ^7.0.0 + pnpm.overrides for lodash/linkify-it/protobufjs/seroval)" | **TRACKED, instructing-now**; the four named packages are **not** all in the lockfile's `overrides:` block | **RE-POINT PRECISELY.** Measured: only `seroval` is in the block; `linkify-it` is present at 5.0.2 but **not** overridden; `lodash` (plain) and `protobufjs` are **absent from the lockfile entirely**. No claim is made about all four. |
| S11 | `docs/16_audit/BBF-cla-bot-wire.md:148` | "The `pnpm-workspace.yaml` / `pnpm.overrides` block (FU-34 + FU-37). Out of scope…" | Historical audit brief; the claim was a **scope exclusion**, and was correct as written | **PRESERVE + DATE.** Dated note appended; the original bullet is untouched. |
| S12 | `docs/16_audit/OPEN-FOLLOWUPS.md:1188, 1388, 1400, 1451, 2568, 2573, 4040` | Further `pnpm.overrides` / `pnpm 10.34.5` mentions, in FU-13 / FU-17 / FU-34 entries | Historical ledger | **PRESERVE + DATE** (the same dated note as S3 covers the class; the original entries are not rewritten). |
| S13 | `docs/16_audit/PROGRESS_REPORT_2026-09-03.md:152, 154, 276` | FU-34 "1-line `pnpm.overrides`"; FU-14 "Has `pnpm-workspace.yaml` overrides + `package.json` overrides (defense-in-depth per smoke.yml comments)" | Historical report | **PRESERVE + DATE.** Dated note appended: the legacy block was removed in FU-17 and the `smoke.yml` comments it referred to were corrected by BBF-A (PR #221). |
| S14 | `docs/16_audit/pnpm-upstream-issues-record.md:22-24` | The upstream-issue table: Footgun 1 → pnpm #6094 and PR #12741; **Footgun 3 → pnpm #6774** | Historical record whose **upstream-state claims are now stale** | **PRESERVE THE TABLE + APPEND A DATED CORRECTION.** All three cited upstream items are now **CLOSED** (§3.5). #6774 concerned **pnpm 8.6.6 with `package.json`'s `pnpm.overrides`** — a different mechanism, filed on a premise that does not hold. **DOCUMENT LOCALLY ONLY: nothing is posted, edited or commented on the upstream pnpm repository by this BBF.** |
| S15 | `apps/desktop/pnpm-workspace.yaml:31-36` | "…pins the pnpm version durably for both local dev (via Corepack) and CI (smoke + security-audit workflows are aligned to version: 11)" | **Live inconsistency introduced by BBF-A** — the workflows now say `version: 11.21.0` | **COMMENT-ONLY EDIT.** Say the exact `pnpm@11.21.0`. The `overrides:` **values must not move** (G5 is value-scoped). |
| S16 | Any prose implying a tracked CI gate compares the two override sources | The BBF-A pin check was an **ad-hoc local probe — not committed and not wired into CI** | Claim gap | **DISCLOSE.** Measured: `git grep -l 'safe_load' -- '*.py' '*.js' '*.ts'` → **0 hits**; `scripts/dev/` contains **no** pnpm gate. No prose in this BBF implies a CI-enforced comparison; this artifact says plainly that the checks below are **one-off local probes, not CI gates**. Adding a tracked CI gate is a separate BBF (BBF-C). |

**Line-range convention for this table (corrected 2026-12-05 after the second
independent review):** every `BUILDING.md` range in the table above is a
**post-edit** range, measured against this head. The first draft of this table
carried the **base-commit** ranges (`82-104`, `106-117`, `119-137`, `139-150`) —
correct for the base tree, but after this BBF's own edits they no longer bracket
the footguns they name, so the table and the commit body disagreed about the
same sites. The ranges now agree with §3.1, §3.5 and the commit body.

### 2.1 Sites found that the brief's table did not list

These were found by the sweep and by reading the tree. They are **reported, not silently
absorbed**: each is either out of this BBF's file scope, or is recorded here and handled
inside the artifact itself.

| # | Site | What it says | Handling |
|---|---|---|---|
| X1 | `CONTRIBUTING.md:25` | "**Frontend**: Node 20+, **pnpm 9+**, Rust (for Tauri shell)" | **OUT OF SCOPE for this BBF** — `CONTRIBUTING.md` is not in the contract's §5 file list. **But this is the most consequential site left, and it is a real onboarding trap, not a cosmetic one.** Measured 2026-12-05 (see §3.1): pnpm 9 **cannot load `apps/desktop/pnpm-workspace.yaml` at all** — the file has no `packages:` field, so pnpm 9 exits 1 with "packages field missing or empty"; and even with that field added it ignores the file's `overrides:` block. So "pnpm 9+" is not merely imprecise, it names a version that **fails** on this repo. Worse, `CONTRIBUTING.md:26` points the reader at `BUILDING.md` § "Building the desktop GUI" — and this BBF's edit to `BUILDING.md:22-32` now says in those words that pnpm 9 "is **not** usable with this repo". A new contributor following the documented onboarding path would install pnpm 9 and hit the failure, having been sent there by a file that contradicts itself. **Recommended follow-up BBF:** change `CONTRIBUTING.md:25` to require `pnpm 11.21.0` (or "pnpm 10+"), matching `BUILDING.md` and `apps/desktop/package.json`'s `packageManager`. **Not edited here** — out of scope, and editing it would exceed the contract's file list. **RESOLVED 2026-12-07 by a follow-up BBF (BBF-F, PR #225).** `CONTRIBUTING.md:25` was out of scope for BBF-B, as stated above; BBF-F reconciled it with `BUILDING.md:18` and raised **both** floors — `Node 22.13+` and `pnpm 11.21.0` — in one change. The row's original disposition is preserved because it was accurate when written. |
| X2 | `apps/desktop/pnpm-workspace.yaml:43` | "load-bearing for the **v ulp** fix" | A pre-existing typo in a comment, unrelated to the override-precedence class (introduced by FU-17, commit `356f532b`). Not a site in the contract's table. **Not edited** — out of the S15 disposition's scope, and the S15 edit is comment-only and line-bounded. Reported. |
| X3 | `docs/16_audit/PROGRESS_REPORT_2026-09-03.md:154` | "Has `pnpm-workspace.yaml` overrides + `package.json` overrides (defense-in-depth per smoke.yml comments)" | Historical record → covered by the S13 dated note. Noted there. |
| X4 | `docs/16_audit/pnpm-upstream-issues-record.md:28` | Footgun #2 rationale, `pnpm design, not a bug` | Historical record → covered by the S4/S14 dated note. The **substance is confirmed** by §3.3, so the record stands. |
| X5 | `apps/desktop/pnpm-workspace.yaml:35` | "the legacy `pnpm.overrides` block in package.json is dead code and was removed in FU-17" | **TRUE** — verified by the matrix in §3.1 (pnpm 11 ignores `package.json`'s `pnpm` field; the block is gone from the file). Left as-is apart from the S15 edit. |

---

## 3. The measured evidence

Everything in this section is measured, with a control, on the **pinned** pnpm
(`pnpm@11.21.0`, the version `apps/desktop/package.json`'s `packageManager` field
declares and both CI workflows now install). Values are reproduced verbatim from the
orchestrator-verified measurement record (`.bbf_b_facts.md`, 2026-12-05); the
footgun probes were **re-run** for this BBF and are logged in §4.

### 3.1 The override-precedence matrix — the decisive fact

**Method (with attribution controls):** the direct dep is pinned EXACTLY to
`semver@7.0.0` — a pin that **excludes** both override targets (`7.3.2`, `7.1.3`), so
a resolution change is attributable to the override and not to the direct dep's own
range. Each version asserts the pnpm version actually used. Baseline = **no override
source at all** → resolves `7.0.0` on every version.

| pnpm | baseline (no override) | workspace only | pkgjson only | both present | WARN `"pnpm" field … no longer read` |
|---|---|---|---|---|---|
| **9.15.9** | 7.0.0 | **7.0.0 — IGNORED** | 7.1.3 — honoured | **7.1.3** (pkgjson wins) | no |
| **10.34.9** | 7.0.0 | **7.3.2 — honoured** | 7.1.3 — honoured | **7.1.3** (pkgjson wins) | no |
| **11.21.0** | 7.0.0 | **7.3.2 — honoured** | **7.0.0 — IGNORED** | **7.3.2** (workspace wins) | **yes** (pnpm 11 only) |

Read off:

- **pnpm 9 does NOT read `pnpm-workspace.yaml`'s `overrides:` block at all.** It reads
  only the legacy `package.json` `pnpm.overrides`. (pnpm 9 also requires a `packages:`
  field in `pnpm-workspace.yaml` — `ERROR packages field missing or empty`, rc=1 — and
  this repo's file has no `packages:` field.)
- **pnpm 10 reads BOTH**, but prefers `package.json`'s `pnpm.overrides` when both are
  present.
- **pnpm 11 reads ONLY `pnpm-workspace.yaml`** and emits the WARN when `package.json`
  carries a `pnpm` key. `package.json`'s `pnpm.overrides` is **dead** under pnpm 11.

This is what makes S9's "using pnpm 9 or 10 will work for local dev" wrong as written,
and it is what S1/S2 (BBF-A) already state correctly.

**Correction (2026-12-05, after independent review):** the matrix above is
correct, but the conclusion drawn from it about pnpm 10 was WRONG, and so was
the first wording of the S9 correction. Re-measured against this repo's **real**
`apps/desktop/pnpm-workspace.yaml` (one test-only override added; direct dep
pinned exactly to `7.0.0`, which excludes the target `7.3.2`; throwaway dirs
with no `packageManager` field):

| pnpm | the repo's file **as-is** (no `packages:` field) | with a `packages:` field added |
|---|---|---|
| 9.15.9 | **cannot load it** — rc=1, `ERROR packages field missing or empty` | **ignores** the `overrides:` block (resolved 7.0.0) |
| 10.34.9 | **honours** it (resolved 7.3.2) | honours it (resolved 7.3.2) |
| 11.21.0 | **honours** it (resolved 7.3.2) | honours it (resolved 7.3.2) |

So **pnpm 10 DOES apply this repo's overrides**, and the earlier claim that
"under pnpm 9 or 10 this repo's overrides are not applied as written" was
false. The reason pnpm 10's preference for `package.json`'s `pnpm.overrides`
does not bite here: `apps/desktop/package.json` has **no `pnpm` key at all**
(top-level keys: `name`, `version`, `private`, `type`, `scripts`,
`dependencies`, `devDependencies`, `packageManager`), so there is no
competing source for pnpm 10 to prefer. The "when both are present" condition
never holds for this repo.

The corrected S9 statement: **pnpm 9 is not usable with this repo** (it
cannot load the workspace file, and even with `packages:` added it ignores the
`overrides:` block); **pnpm 10 and pnpm 11 both honour it**; use
**`pnpm@11.21.0`** because that is the version the lockfile was generated
under and the version CI installs. The first draft of `BUILDING.md` said
"`pnpm 11.21.0` is the only version that reads this repo's override block" —
**false**, and it was corrected.

### 3.2 Footgun 1 — the symptom is unreachable → RETIRE

| Step | Result |
|---|---|
| install #1, workspace override `semver: 7.6.0` | rc=0, resolved **7.6.0** |
| **inverse control**, override UNCHANGED → install | rc=0, resolved **7.6.0**, `Progress: resolved` **ABSENT** (no re-resolution) |
| override changed to `7.3.2` (injection asserted file-changed) → install | rc=0, resolved **7.3.2**, `Progress: resolved` **PRESENT** |
| frozen-lockfile control, override unchanged | rc=0 |
| frozen-lockfile after the lockfile is left STALE | **rc=1, `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH`** — and the lockfile was left unmodified by the failed run |

**So the symptom is unreachable.** The modern equivalent is a **LOUD** failure, not a
silent skip. PR #220's atomicity relied on exactly this.

### 3.3 Footgun 2 — an override cannot widen a direct dep's own range → STANDS, keep

| Cell | Direct dep | Override | With override | Control (no override) |
|---|---|---|---|---|
| A (subset) | `^7.0.0` | `^7.2.0` | **7.8.6** — the DIRECT's range wins | 7.8.6 |
| B (exact) | `7.5.0` | `7.3.2` | **7.3.2** — the OVERRIDE applies | 7.5.0 |
| C (exact) | `7.0.0` | `7.3.2` | **7.3.2** — the OVERRIDE applies | 7.0.0 |

Its stated rationale predicts exactly this. **Re-point it at `pnpm-workspace.yaml`**; the
title naming `pnpm.overrides` is the stale part, not the substance.

### 3.4 Footgun 3 — the premise never existed → RETIRE

- **The premise never existed.** All five `react-mosaic-component` 6.x releases declare
  `uuid: ^9.0.0` — a **RANGE**. (7.x declares `^11.1.0` / `^11.1.1`.) The only repo-wide
  hit for an exact 9.0.1 `uuid` pin was **`BUILDING.md:121` at the base commit** —
  the false footgun's own text. (At this head that line number has moved, and the
  string now also appears in this artifact and in the dated note in
  `docs/16_audit/pnpm-upstream-issues-record.md`; the claim is about the BASE tree.)
- **The outcome is contradicted by measurement.** `@redocly/openapi-core@1.34.18`
  declares `js-yaml: 4.3.0` (**exact** pin, registry-confirmed):
  - without an override → **4.3.0**
  - with `overrides: { js-yaml: "4.3.1" }` → **4.3.1**
  - with a major-crossing override (`5.0.0`) → **5.0.0**
- **The repo's own state agrees:** the committed lockfile resolves **`js-yaml@4.3.1`**
  (`apps/desktop/pnpm-lock.yaml:10, 2481, 4352, 5643`) and contains **0** occurrences of
  `4.3.0`.

**The override BEATS an exact parent pin.** That is what `apps/desktop/pnpm-workspace.yaml:41-43`
means when it calls that override "load-bearing".

### 3.5 Fact-corrections for the prose sites

**S10 — `docs/08_security/security-strategy.md:98`.** The site names four packages as
cleared by "pnpm.overrides". Measured against the committed lockfile's `overrides:`
block (`apps/desktop/pnpm-lock.yaml:7-17`):

| package | measured state in the committed lockfile |
|---|---|
| `seroval` | **IS in the `overrides:` block** (`seroval: 1.6.11`) ✓ |
| `linkify-it` | present at **5.0.2** (`apps/desktop/pnpm-lock.yaml:2588`), **NOT overridden** ✗ |
| `lodash` (plain) | **ABSENT** — only `lodash-es@4.18.1` and `@types/lodash@4.17.25` appear ✗ |
| `protobufjs` | **ABSENT** — 0 case-insensitive hits ✗ |

**S9 — `BUILDING.md:19-20`.** The CI claim ("the pnpm-audit job pins pnpm 11
explicitly") is now **literally true**: `.github/workflows/security-audit.yml:291` and
`.github/workflows/smoke.yml:144, 179` all carry `version: 11.21.0`. The "pnpm 9 or 10
will work for local dev" wording is wrong as written — see the correction in §3.1:
**pnpm 10 does honour this repo's overrides** (it has no competing source to prefer),
and **pnpm 9 cannot use the repo's workspace file at all**. The site now says pnpm 9
is not usable here, that pnpm 10 and 11 both honour the block, and that
`pnpm@11.21.0` is the version to use because it is the lockfile's and CI's version.

**S14 — upstream issue states** (GitHub API, measured 2026-12-04/05):

| item | state | note |
|---|---|---|
| pnpm issue **#6094** | `closed` / completed (2026-09-19) | `--lockfile-only` vs `--frozen-lockfile` |
| pnpm issue **#6774** | `closed` / completed (2026-09-19) | its body concerns **pnpm 8.6.6** and `package.json`'s `pnpm.overrides` — a **different mechanism**, filed on a premise that does not hold |
| pnpm PR **#12741** | `closed`, **`merged: true`** (2026-11-21) | "feat(install): warn when a declared override matches no dep" |

All three are CLOSED; the record's "open 2.5 yrs / open feature req / open 3 yrs" is
stale. **This BBF documents the correction locally only — nothing is posted, edited or
commented on the upstream pnpm repository.**

**S16 — the CI-gate claim gap.** `git grep -l 'safe_load' -- '*.py' '*.js' '*.ts'` → **0
hits** (no tracked YAML-parsing gate); `scripts/dev/` has **no** pnpm gate. The checks
in §4 are **one-off local probes, not CI gates**.

### 3.6 G5 baselines (pre-edit, measured at the base commit)

| Check | Result |
|---|---|
| `pnpm install --frozen-lockfile --ignore-scripts` | **exit 0**, "Already up to date" |
| `pnpm audit --audit-level moderate --prod` | **exit 0**, "No known vulnerabilities found" |
| `git diff --check` | exit 0 |
| lockfile vs base | byte-identical |

A **comment-only** edit to `pnpm-workspace.yaml` was measured to leave
`--frozen-lockfile` at **exit 0** ("Already up to date") — a YAML comment carries no
resolution semantics. That is the measurement that permits S15.

---

---

## 4. Gate log — every gate, its command, its exit code, its output

All five gates were run on the **final** tree (after the one-word
directional fix in `BUILDING.md` noted in §4.6). Each gate carries a
**non-vacuity proof**: it was observed FAILING on an injected condition.
A gate that cannot fail, or that fires for the wrong reason, is not a gate.

The G2/G3/G4 transcripts are reproduced from the implementer's own probe
runs (`C:/Users/i3/AppData/Local/Temp/bbf-b-probes/probe_output.txt`,
exit 0); the G1 and G5 transcripts and the non-vacuity proofs below were
run by the orchestrator against this tree and are reproduced verbatim.

### 4.1 G1 — retired-phrase grep gate (instructing files only)

**Command** (a tracked-files-only sweep, so untracked host scratch cannot
fail it):

```
python g1.py <repo>
```

| Check | Exit | Result |
|---|---|---|
| G1a — banned phrases in `BUILDING.md` + `docs/08_security/security-strategy.md` | **0** | **0 hits** |
| G1b — `docs/16_audit/` tracked files: every banned-phrase hit is covered by a dated note | **0** | **2 files carry a BANNED-SET hit, 0 uncovered** (of 102 tracked files in `docs/16_audit/`; the broader SWEEP pattern matches 5 files) |

Banned phrases: `dual-location`, `pnpm v10 (CI's version)`, `pnpm 10.34.5`,
`pnpm.overrides resolution`.

**Gate-definition note (corrected 2026-12-05 after independent review):** the
sweep pattern used to FIND candidate sites is broader than the set G1
BANS — the sweep pattern is
`pnpm\.overrides|dual-location|pnpm v10|pnpm 10\.34\.5` (it also matches bare
`pnpm.overrides` and bare `pnpm v10`), while G1 bans the literal strings
listed above. That difference is deliberate: the sweep finds every mention to
CLASSIFY; G1 bans only the specific phrasings that are actively misleading in
instructing-now prose. `pnpm.overrides` as a bare noun is legitimate in a
historical record and even in the retired-footgun titles, which quote the old
wording they are retiring.

**Which pattern does the G1b figure count?** It counts the **banned set**
(`dual-location`, `pnpm v10 (CI's version)`, `pnpm 10.34.5`,
`pnpm.overrides resolution`), which matches **2** tracked files under
`docs/16_audit/`: this artifact and `docs/16_audit/OPEN-FOLLOWUPS.md`. The
broader **sweep** pattern (`pnpm\.overrides|dual-location|pnpm v10|pnpm 10\.34\.5`)
matches **5** files — those two plus `BBF-cla-bot-wire.md`,
`pnpm-upstream-issues-record.md` and `PROGRESS_REPORT_2026-09-03.md`. Both
numbers are stated because the two patterns give different answers, and three
sibling figures in this same block had already been miscounted.

The headline figure is about the files that actually contain a hit, not about
all 102 tracked files in `docs/16_audit/` — stated explicitly here because the
earlier phrasing ("4 files scanned") understated the real surface. The
artifact itself is one of the matching files: it quotes the base sweep output
verbatim, so its hits are quoted historical text, not live claims.

**Non-vacuity:** the gate was run against a temp copy with a banned phrase
injected:

```
python g1.py <repo> --inject <tmp>
```

| | |
|---|---|
| exit | **1 (FAIL, as required)** |
| injection sha256 | `d50be16a…` -> `9a1864fc…` (**changed = True**) |
| outcome | **3 banned hits caught**, reported at line 417 |

The injection was asserted to have modified the file before the gate ran —
a control that fires on the pre-existing failure rather than on the
injection proves nothing.

`docs/16_audit/` is EXEMPT from G1a because those are historical records
that legitimately retain the old phrasing beside a dated note; **G1b** is
the check that makes the exemption a proved fact rather than a blind spot.

### 4.2 G2 — Footgun 1's replacement is TRUE

**Command:** `python probe.py g2` (pnpm 11.21.0) — exit **0**

| Step | Result |
|---|---|
| install #1, workspace override `semver: 7.6.0` | rc=0, resolved **7.6.0** |
| **inverse control**, override UNCHANGED | rc=0, resolved **7.6.0**, `Progress: resolved` **ABSENT** (no re-resolution) |
| override changed to `7.3.2` (injection asserted `changed=True`) | rc=0, resolved **7.3.2**, `Progress: resolved` **PRESENT** |
| frozen-lockfile control, override unchanged | rc=0 |
| frozen-lockfile with the lockfile left STALE | **rc=1**, `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH` — lockfile unmodified by the failed run |

**Non-vacuity:** the inverse control is what distinguishes the two cases. A
probe that always re-resolves would pass a bare "it re-resolves" claim; the
unchanged-override control shows the re-resolution is *caused by the
override change*, and both injections were asserted to have changed the
file before the install ran.

### 4.3 G3 — Footgun 2's replacement is TRUE

**Command:** `python probe.py g3` — exit **0**

| Cell | Direct dep | Override | With override | Control (no override) | Reading |
|---|---|---|---|---|---|
| A | `^7.0.0` | `^7.2.0` (subset) | **7.8.6** | 7.8.6 | the DIRECT's range wins — the override is moot |
| B | `7.5.0` (exact) | `7.3.2` (not a subset) | **7.3.2** | 7.5.0 | the OVERRIDE applies |
| C | `7.0.0` (exact) | `7.3.2` (not a subset) | **7.3.2** | 7.0.0 | the OVERRIDE applies |

**Non-vacuity:** every cell carries a no-override control. The control is
what makes the attribution possible: the direct dep is pinned to a range
or an exact version that **excludes** the override's target, so a change in
resolution is attributable to the override and not to the dep's own range.

### 4.4 G4 — Footgun 3 is absent AND the repo's own state is asserted

**Command:** `python probe.py g4` — exit **0**

| Cell | Result |
|---|---|
| control: no override | `js-yaml` resolved **4.3.0** |
| with override `js-yaml: 4.3.1` | `js-yaml` resolved **4.3.1** |
| registry: `@redocly/openapi-core@1.34.18` | declares `js-yaml: 4.3.0` — an **exact** pin |
| repo lockfile | resolves **`js-yaml@4.3.1`**, **0** occurrences of `4.3.0` |
| registry: `react-mosaic-component` 6.x/7.x | declares a uuid **range** (`^9.0.0`, `^11.1.0`, `^11.1.1`) — never an exact `9.0.1` |

**Non-vacuity:** the CONTRAST is the proof — 4.3.0 without the override,
4.3.1 with it. A bare "the lockfile says 4.3.1" is not evidence; the
override is shown *beating* an exact parent pin. The premise is shown never
to have existed: at the BASE commit the only repo-wide `uuid: "9.0.1"`
occurrence was `BUILDING.md:121` — the false footgun's own text. (At this
head that line number has moved and the string also appears in this
artifact and in the dated note in `docs/16_audit/pnpm-upstream-issues-record.md`,
so the claim is scoped to the base tree.)

### 4.5 G5 — no behavioural change (VALUE-scoped, not byte-scoped)

**Command:** `python tmp_bbfb_g5.py` — exit **0**

G5 is scoped to **values**, not bytes: the override values carry the
resolution and must not move; the comments carry prose and may.

```
G5 -- no behavioural change (VALUE-scoped), with non-vacuity
==============================================================================
  [PASS] G5.1: lockfile unchanged vs base  -- ''
  [PASS] G5.1: lockfile blob identical (base == index == worktree)  -- d3482dc0fb / d3482dc0fb / d3482dc0fb
  workspace changed lines: 8 | non-comment: 0
  [PASS] G5.2: every changed workspace line is a comment
  [PASS] G5.3: the comment-only filter FIRES on a synthetic value move
  [PASS] G5.4: pnpm audit exit 0
  [PASS] G5.4: 'No known vulnerabilities found'
  [PASS] G5.4: pnpm install --frozen-lockfile exit 0  -- Done in 804ms using pnpm v11.21.0
  [PASS] G5.4: git diff --check base..head exit 0
  [PASS] G5.4: git diff --check (worktree vs index) exit 0
  [PASS] G5.4: no changed file ends with a trailing blank line  -- []
```

**Non-vacuity (the part that makes it a gate):** the comment-only filter
was run against a **synthetic diff that moves a value**
(`dompurify: "^3.5.0"` -> `"^3.4.16"`) and **detected both changed
lines**. A filter that silently matches nothing is not a gate. On the real
diff it reported **0 non-comment changed lines**.

The lockfile is byte-identical to the base commit — verified three ways:
`git diff <base> -- apps/desktop/pnpm-lock.yaml` empty, base blob == index
blob, and base blob == **worktree** blob (`d3482dc0fbf5f8f6…`).

### 4.6 A defect the gates did NOT catch

The gates were green while `BUILDING.md:93` still said the retired
footguns' tombstones were "**above**" the note — they are **below**
(the two tombstone headings are at `BUILDING.md:97` and `BUILDING.md:157`).
A directional reference is not a banned phrase and no gate tests it. It was
found by reading the changed prose against the tree, and fixed to "below"
before the commit.

**Recorded here because the lesson is the point:** green gates are not
sufficient evidence that a prose change is correct. G5 was re-run against
the final tree after that fix (exit 0, above), and the fix touches only
`BUILDING.md` — a file none of G5's assertions read.

---

### 4.7 Three findings from the independent review — and what each one caught

The mandatory independent review of PR #222 returned **DO NOT SHIP** with 2 MAJOR
and 1 MINOR finding. All three were re-derived independently before being fixed.

**MAJOR 1 — a false claim in the prose.** `BUILDING.md` said "`pnpm 11.21.0` is the
only version that reads this repo's override block the way the repo intends",
and that "under pnpm 9 or 10 this repo's overrides are not applied as written".
**Both false.** Re-measured against this repo's **real**
`apps/desktop/pnpm-workspace.yaml`: pnpm **10 DOES** honour the `overrides:`
block (resolved 7.3.2), and pnpm **9 cannot load the file at all** (rc=1,
`packages field missing or empty`; even with a `packages:` field added it
resolves 7.0.0 and ignores the block). The reason pnpm 10's preference for
`package.json`'s `pnpm.overrides` does not bite: `apps/desktop/package.json` has
**no `pnpm` key**, so there is no competing source to prefer. The matrix itself
was reproduced cell-for-cell and is sound — **only the conclusion drawn from it
was wrong.** The lesson: a correct measurement does not license an incorrect
conclusion, and "when both are present" was a caveat that never applied here.

**MAJOR 2 — a gate that passed in the wrong direction.** The G5 transcript claimed
`git diff --check` exits 0. It does — **in the worktree-vs-index direction**. The
CI-relevant direction is **base -> head**, and that returns **rc=2**:
`new blank line at EOF` in this artifact. The implementer's local gate had
checked the wrong direction, so it passed on a tree that CI would reject.
The trailing blank line has been removed and the check re-run in the
base -> head direction.

**MINOR 3 — a gate definition that understated its own surface.** G1's banned set
is narrower than the sweep pattern that finds candidate sites (deliberate — see
the note in §4.1), and the "4 files scanned" figure described only the files
that carry a hit, not the 102 tracked files in `docs/16_audit/`. Both are now
stated explicitly.

**Two earlier defects, both found by reading rather than by a gate**, are recorded
in §4.6 and in the commit body: a directional reference ("tombstones **above**"
when they are below) and the commit body's own stale line references after the
edits shifted `BUILDING.md`. A third — the bare-hex-token failure of the
`bbf flip rules verify` CI job — was found only by CI and is recorded in the
commit body.

### 4.8 The second review — four findings, all in this record and the descriptions

The independent review was re-run against the amended head and confirmed all
three of the earlier findings **genuinely fixed** (the false "only version" claim
is dead everywhere except as a quoted retraction; `git diff --check` now exits 0
in the CI direction against the new head; the G1 gate definition is stated
accurately). It then found **one new MAJOR and three MINOR**, all of which were
re-derived independently before being fixed:

**MAJOR — the §2 table still carried BASE-commit line ranges.** This artifact's
own §2 table, §3.1, §3.5 and the commit body all describe the same
`BUILDING.md` sites — and the table disagreed with the other three, because the
table still had the base-commit ranges. The defect class is the one recorded in
the commit body's Footnote 8, in a place the Footnote had not reached: **a fix
applied to one copy of a fact is not a fix.** The table now uses the post-edit
ranges, and a note above it states the convention.

**MINOR — `BUILDING.md:121` did not resolve at this head.** The claim it carried
was true of the **base** tree (the only `uuid: "9.0.1"` occurrence there was the
false footgun's own text), but presented as a present-tense repo-wide fact it was
false at the head — the string now also appears in this artifact and in the dated
note in `docs/16_audit/pnpm-upstream-issues-record.md`. The citations now name
the base commit explicitly.

**MINOR — the PR description was not updated with the content fixes.** It still
carried the old G1 figure ("4 tracked files"), the pre-shift `BUILDING.md`
ranges, and a sentence claiming the amend left the tree id unchanged — false for
this amend, because the fixes required content changes. The description now
matches the artifact.

**MINOR — two supplementary-sweep figures were miscounted.** The block quoted
`22 hits` for the no-path-filter `pnpm.overrides` sweep (**measured: 20**) and
`9 hits` for the `defense-in-depth` sweep (**measured: 10**, of which 9 are
unrelated). Both figures are the count of a command's real output, and both were
wrong — the same "the printed command's output was miscounted" defect this
section exists to record.

**The lesson worth keeping:** of the **sixteen** defects in this PR across **five**
review rounds, **the gates caught none of them**. Counting them where they are
recorded: three in §4.7 (the first review), four in §4.8 (the second), six in
§4.9 (the third), one in §4.6 (the directional reference — a single narrated
defect, not an enumerated list), and the three found by the fifth review
(two MINOR and one NIT, recorded in §4.10) — 3 + 4 + 6 + 1 + 3 = **16**.

(The figure "fourteen across four rounds" was the tally **as of the fourth
review**; it is stated that way wherever it appears below, because a total
that keeps moving must be dated like any other historical statement.) Two were found by an
independent reviewer re-deriving the claims, one by a reviewer checking a gate's
*direction*, one by a fix applied to one copy of a fact instead of all four,
and the rest by reading the changed prose against the tree or by a reviewer
checking the record's own bookkeeping. Green gates are necessary and nowhere
near sufficient.

(The earlier figure "nine" was itself a miscount — it predated §4.9's six
findings. It is corrected here, in the commit body and in the PR description.)

---

### 4.9 The third review — six bookkeeping defects, all fixed

The independent review was run a third time, against the head that carried the
§4.8 fixes. It **confirmed all four of the round-2 fixes genuinely correct**
(every §2 range brackets its heading; the `uuid: "9.0.1"` citations are true
of the base tree with no present-tense claim surviving; the PR description
carries the corrected figures, ranges and tree-id statement; the
supplementary-sweep counts are 20 and 10 as stated), reproduced the
precedence matrix **12/12** and all three footgun verdicts with controls, and
verified scope, the historical records, the CI verifiers and the fresh sweep
clean. Verdict: **SHIP WITH NITS**.

It then found **four MINOR and two NIT** findings, all of them bookkeeping
defects in this record and the commit body rather than in any measured fact or
shipped behaviour:

1. **MINOR — §4.8's heading said "three findings"** while the section body
   enumerated **four**. The same multi-occurrence miscount the section exists
   to record.
2. **MINOR — the artifact said "five defects"** where the commit body and the
   PR description said "nine". The artifact is the evidence record the commit
   body points at, so a stale count in it is the identical defect class this
   PR was amended twice to fix.
3. **MINOR — §4.8's "one of them introduced by the fix"** was not supported by
   what it cited: the MAJOR (base-commit ranges in the §2 table) was present in
   the **first** head, so no round-1 fix introduced it.
4. **MINOR — §4.6's tombstone line numbers did not resolve.** The pair
   `(lines 95 and 155)` was stale; the two tombstone headings are at
   `BUILDING.md:97` and `BUILDING.md:157`.
5. **MINOR — the G1 figure did not say WHICH pattern it counted.** The banned
   set matches **2** files under `docs/16_audit/`; the broader sweep pattern
   matches **5**. Both are now stated, because three sibling figures in that
   same block had already been miscounted.
6. **NIT — the supplementary-sweep commands were not pinned to a rev.** The
   counts (20, 10) describe the tree *before any edit*, but the printed
   commands carried no revision argument, so re-running them against the
   working tree returned different numbers. They are now pinned to the base
   commit, and re-running them reproduces every stated count.

**The pattern across all three rounds is the same one, and it is the lesson:**
every defect was in the *bookkeeping of facts*, not in the facts. The
measurements were sound from the first round — the precedence matrix, the three
footgun verdicts and the scope checks were reproduced exactly by three
independent reviewers. What kept failing was the **transcription** of those
facts into four separate places, and the **counting** of command output. A
prose-heavy BBF needs the same rigour applied to its own record as to the
behaviour it measures.

### 4.10 The fifth review — three bookkeeping defects, all fixed

The review was run a **fifth** time, scoped to **bookkeeping and transcription
only**: the substantive measurements had reproduced exactly across four rounds,
so a fifth re-derivation would have cost without adding signal. Verdict **SHIP
WITH NITS**, with two MINOR and one NIT — all transcription defects in this
record rather than in any measured fact or shipped behaviour.

**MINOR 1 — this artifact's §4.5 G5 transcript was a STALE copy of a
superseded run.** It showed the single `[PASS] git diff --check exit 0` line,
while the corrected gate asserts **three** directions (worktree vs index,
base -> head = the CI direction, base -> worktree). §4.7 below records that
the single line *was* the defect, so the transcript contradicted the fix it
claimed to record — the prose was right, the evidence was stale. The
transcript is now regenerated from an actual gate run.

**MINOR 2 — a present-tense "the only repo-wide occurrence" claim survived in
a fourth location.** §4.4 above and both body copies carried it unscoped, and
it is false at this head: the string `uuid: "9.0.1"` now also appears in this
artifact and in the dated note in `docs/16_audit/pnpm-upstream-issues-record.md`.
All three copies now scope the claim to the base commit.

**NIT — a dangling cross-reference in the commit body.** "Footnote 2 below
carries the attribution rule" — the body defines Footnotes 1 and 3-13 but not
2; the rule is delivered by **Footnote 6**. The reference now says so.

**The check nobody ran in four rounds:** the record's own **TRANSCRIPT**
against the gate that produced it. Every previous review verified the PROSE
and re-derived the MEASUREMENTS; none compared an embedded transcript with the
gate that actually ran. A record can describe a corrected gate while still
quoting the superseded gate's output — the description is right, the evidence
is stale. **When you correct a gate, re-embed its NEW output; the old output
is not history, it is a false statement about the current gate.**

**The tally, as of this review:** 3 (§4.7) + 4 (§4.8) + 6 (§4.9) + 1 (§4.6) +
3 (this section) = **16** defects across **five** review rounds. The gates
caught none of them.

---

## 5. What this BBF does NOT do

- **No upstream posting.** All three cited upstream items (#6094, #6774,
  PR #12741) are CLOSED; the correction is recorded **locally only**.
  Nothing was posted, edited or commented on the upstream pnpm repository,
  and no upstream contact is authorised.
- **No CI gate.** The checks above are **one-off local probes, not tracked
  CI gates** (`git grep -l 'safe_load'` over tracked sources -> 0 hits;
  `scripts/dev/` has no pnpm gate). Adding one is a separate BBF with its
  own blast radius.
- **No behaviour change.** `apps/desktop/pnpm-lock.yaml`,
  `apps/desktop/package.json` and `.github/workflows/**` are untouched.
- **No historical rewriting.** Every `docs/16_audit/` file that received a
  note retains its original text verbatim (verified: 0 original lines
  missing in each of the four files).
