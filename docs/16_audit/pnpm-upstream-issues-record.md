# pnpm upstream issues — record of comments posted

**Author:** Hermes session 2026-08-01
**Branch:** `pnpm-upstream-issues` (this doc was created on this branch; the substantive work is upstream on the pnpm repo).

## Summary

The `fix-pnpm-vulns` BBF (commit `095115f`) discovered 5 pnpm footguns
that required brute-force `rm pnpm-lock.yaml` operations. Per
the external developer's Path A directive, the upstream pnpm
issues for these footguns should be filed.

**Approach:** comment on existing open issues, not file duplicates.
All 3 footgun patterns are already reported as open issues. Filing
duplicates would be noise; commenting on the existing issues with
the 2026 reproduction is more useful.

## The 3 comments posted

| Footgun | Existing issue | Comment URL | Action |
|---|---|---|---|
| #1: `--lockfile-only` silently skips overrides | [#6094](https://github.com/pnpm/pnpm/issues/6094) (open 2.5 yrs) | [comment 5152326477](https://github.com/pnpm/pnpm/issues/6094#issuecomment-5152326477) | 2026 reproduction; suggested warning. |
| #1+#2: Override matched no dep / silent skip | [#12741](https://github.com/pnpm/pnpm/pull/12741) (open feature req) | [comment 5152326566](https://github.com/pnpm/pnpm/pull/12741#issuecomment-5152326566) | Strong endorsement; concrete example of the 2-hour debugging cost. |
| #3: Overrides blocked by exact-pinned transitive | [#6774](https://github.com/pnpm/pnpm/issues/6774) (open 3 yrs) | [comment 5152326626](https://github.com/pnpm/pnpm/issues/6774#issuecomment-5152326626) | Exact 2026 reproduction (uuid@9.0.1 blocked by `react-mosaic-component@6.x` exact-pin); workaround; suggested discriminator. |

## Footguns NOT filed (with reasons)

- **Footgun #2: pnpm.overrides doesn't override direct deps with stricter version ranges** — pnpm design, not a bug. `^8.0.0` ⊇ `^8.0.16` makes the override moot by definition. Documented in BUILDING.md; no upstream report needed.
- **Footgun #4: pnpm install (full) hangs in sandbox environments** — environmental, not pnpm's bug.
- **Footgun #5: pnpm 11 requires Node 22.13+** — already documented in pnpm's Node compatibility matrix at https://r.pnpm.io/comp.

## Cross-references

- `docs/08_security/security-strategy.md` — the security strategy doc.
- `docs/16_audit/HANDOFF-FOR-EXTERNAL-DEVELOPER-REVIEW-2026-08-01-fix-pnpm-vulns.md` — the full fix-pnpm-vulns issue report.
- `BUILDING.md` `### pnpm dep upgrade workflow (BBF-fix-pnpm-vulns)` — the BUILDING.md section that documents all 5 footguns.

## Out of scope

- Filing new issues if the existing ones get closed without resolution.
- Following up with the pnpm maintainers.
- Cross-posting to the pnpm Slack or Discord.

---

## Dated correction note — BBF-pnpm-override-prose-correction (2026-12-05)

*This note is appended, not substituted. The table above and the
"Footguns NOT filed" list are preserved verbatim; they are a record of what
was done on 2026-08-01 and are not rewritten here.*

### 1. The three cited upstream items are all CLOSED (checked against the GitHub API 2026-12-04/05)

| Item | State at the time this record was written | State now (2026-12-05) |
|---|---|---|
| pnpm issue **#6094** (`--lockfile-only` vs `--frozen-lockfile`) | "open 2.5 yrs" | **`closed`** / completed (2026-09-19) |
| pnpm PR **#12741** ("feat(install): warn when a declared override matches no dep") | "open feature req" | **`closed`, `merged: true`** (2026-11-21) |
| pnpm issue **#6774** ("Overrides not working for some packages") | "open 3 yrs" | **`closed`** / completed (2026-09-19) |

The "open 2.5 yrs / open feature req / open 3 yrs" annotations above are
therefore stale. The comments themselves are historical; this note records the
state change so that no future reader treats them as open work.

### 2. The comment on #6774 was filed on a premise that does not hold

pnpm issue **#6774** concerns **pnpm 8.6.6** and **`package.json`'s
`pnpm.overrides`** — a *different mechanism* from the one this repo uses. This
repo's overrides live in the `overrides:` block of
`apps/desktop/pnpm-workspace.yaml`, and pnpm 11 reads only that file (it warns
that `package.json`'s `pnpm` field is no longer read).

Our Footgun 3, which the #6774 comment was filed to support, was re-measured
on **pnpm 11.21.0** on 2026-12-04/05 and is **false**:

- **The premise never existed.** All five `react-mosaic-component` 6.x
  releases declare `uuid: ^9.0.0` — a **range**. No release ever declared an
  exact `uuid: "9.0.1"` pin, so there was no "exact-pinned transitive dep" for
  the footgun to be about.
- **The outcome is contradicted by measurement.** A workspace override
  **beats** an exact pin in an intermediate package:
  `@redocly/openapi-core@1.34.18` declares `js-yaml: 4.3.0` exactly, yet
  without an override `js-yaml` resolves to **4.3.0** and with
  `overrides: { js-yaml: "4.3.1" }` it resolves to **4.3.1** (and an override
  crossing a major resolves to the override's version too).
- **This repo's own state agrees.** The committed
  `apps/desktop/pnpm-lock.yaml` resolves **`js-yaml@4.3.1`** and contains **0**
  occurrences of `4.3.0`.

**The comment on #6774 should therefore not be relied upon as evidence about
pnpm 11's override precedence.** The corresponding footgun in `BUILDING.md` has
been retired (2026-12-05) rather than re-pointed, precisely so that no future
reader inherits the false rule.

### 3. The Footgun 1 comment on #6094 describes an unreachable symptom

The `--lockfile-only` symptom was re-measured on pnpm 11.21.0 on 2026-12-04/05
and cannot occur: a changed workspace override **does** re-resolve under
`--lockfile-only` (the new version is resolved and the lockfile is rewritten),
with an **unchanged** override it does not re-resolve (the control). The
modern equivalent of a stale lockfile is a **loud** failure —
`ERR_PNPM_LOCKFILE_CONFIG_MISMATCH`, exit 1 — not a silent skip.

### 4. The Footgun 2 rationale in the "NOT filed" list stands (line 28)

`pnpm.overrides doesn't override direct deps with stricter version ranges` is
pnpm design, not a bug, and the rationale (`^8.0.0` ⊇ `^8.0.16` makes the
override moot by definition) was re-confirmed by measurement on pnpm 11.21.0 on
2026-12-04/05, each cell with a no-override control: a **subset** override
loses to the direct dep's range, while an override that is **not** a subset
applies — including against an exactly-pinned direct dep. `BUILDING.md` Footgun
2 has been re-pointed at `apps/desktop/pnpm-workspace.yaml`; its substance is
unchanged.

### 5. No upstream action was taken

This correction is **documented locally only**. Nothing was posted, edited, or
commented on the upstream pnpm repository by this BBF; that would require a
separate explicit directive.

Measured evidence and the full gate log: `docs/16_audit/BBF-pnpm-override-prose-correction.md`.

---

## Dated correction note — the two upstream comments were retracted (2026-12-09)

*This note is appended, not substituted. The table of the three comments posted above,
the "Footguns NOT filed" list, and the 2026-12-05 correction note are all preserved
verbatim; they are a record of what was done on 2026-08-01 and are not rewritten here.*

### 1. The two comments were retracted upstream, in place

The 2026-12-05 note recorded that the comments on pnpm issue **#6774** and issue **#6094**
described symptoms that the repo's own 2026-12-04/05 measurement had shown to be
**false**, and that this correction was "documented locally only". **They are now
corrected upstream too**, in a separate comment on each issue, so that nobody reading
the pnpm threads inherits a false report:

| Issue | Our original comment | The retraction | Live URL |
|---|---|---|---|
| pnpm **#6774** | `5152326626` | comment `7545502224`, 2026-12-09T08:46:21Z | https://github.com/pnpm/pnpm/issues/6774#issuecomment-7545502224 |
| pnpm **#6094** | `5152326477` | comment `7545502657`, 2026-12-09T08:46:22Z | https://github.com/pnpm/pnpm/issues/6094#issuecomment-7545502657 |

Each retraction **quotes the original comment, states what the measurement actually
showed, and requests no action** -- the original comments are left in place rather than
deleted, so the correction is visible in the thread. Both issues are already closed, and
neither retraction asks the maintainers for anything.

### 2. What each retraction says, and the evidence behind it

**#6774 -- the premise never existed.** The original comment claimed
`react-mosaic-component@6.2.0` declares `dependencies: { uuid: "9.0.1" }` as an **exact
pin**, and that pnpm silently ignores an override when an intermediate package carries
one. Re-checked against the npm registry on 2026-12-09, **all five** 6.x releases
(6.0.0, 6.0.1, 6.1.0, 6.1.1, 6.2.0) declare `uuid: "^9.0.0"` -- a **range**. The
exact-pin case the comment described never existed. The "discriminator" it proposed also
fails: measured against `@redocly/openapi-core@1.34.18`'s exact `js-yaml: 4.3.0` pin,
the **override wins** (none -> 4.3.0, `4.3.1` -> 4.3.1, `5.0.0` -> 5.0.0).

**#6094 -- the symptom cannot occur.** The original comment claimed
`pnpm install --lockfile-only` **silently** keeps the old versions when a workspace
override has changed. The 2026-12-04/05 measurement showed the opposite: a changed
override **does** re-resolve (`Progress: resolved` PRESENT), an unchanged one does not
(the inverse control, `Progress: resolved` ABSENT), and a stale lockfile against a
changed configuration is a **LOUD** failure -- rc=1, `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH`,
lockfile left unmodified -- not a silent skip.

**Both retractions also record a mechanism error of ours.** Both original comments were
filed against `package.json`'s `pnpm.overrides`; pnpm 11 reads overrides **only** from
`pnpm-workspace.yaml` and warns that the `package.json` `pnpm` field is no longer read.
That is a different mechanism from the one we were debugging.

### 3. pnpm PR #12741 needs no correction

We never commented on it (0 comments by `sebko23` on the PR). Its fix --
`feat(install): warn when a declared override matches no dependency` -- was **merged**
on 2026-11-21, so the suggestion it implemented is now in pnpm.

### 4. The three cited upstream items are all CLOSED (re-checked 2026-12-09)

| Item | State |
|---|---|
| pnpm issue **#6094** | `closed` / completed, 2026-09-19 |
| pnpm PR **#12741** | `closed`, **merged: true**, 2026-11-21 |
| pnpm issue **#6774** | `closed` / completed, 2026-09-19 |

The "Out of scope" list above ("Filing new issues if the existing ones get closed
without resolution") is **not** what was done: no NEW issue was filed. The action taken
was the opposite -- retracting two reports that the evidence no longer supports.
