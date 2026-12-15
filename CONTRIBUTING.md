# Contributing to CHESS COACH

CHESS COACH is a Python FastAPI backend plus a Tauri/React desktop GUI
forked from [en-croissant](https://github.com/franciscoBSalgueiro/en-croissant).
Backend and frontend are independent licensing units (see `LICENSING.md`),
and contributions to one do not affect the other.

## Where to start

- **Issues**: see the GitHub issues page. The maintainers tag work by
  sprint ID (BBF-N). BBF-18 through BBF-26 are the recent perf-scaling
  and GUI work; BBF-27 onwards is the repo-readiness push.
- **Discord**: there's a chess-coach channel linked from the repo's
  social page.
- **Sprint history**: `docs/CHANGELOG.md` lists every BBF with its
  scope, commit, and what was verified.

## Development workflow

The repo has two runtimes. You'll need both set up:

- **Backend**: Python 3.11+, `uv` recommended. See `BUILDING.md` §
  "Building the backend" for the full setup, including the
  `CHESS_COACH_DATA_DIR` and `CHESS_COACH_BACKEND_TOKEN` env vars.
- **Frontend**: Node 22.13+, pnpm 11.21.0, Rust (for Tauri shell). See
  `BUILDING.md` § "Building the desktop GUI".

If you're new to the project, the first thing to do is `BUILDING.md`
end-to-end. Run the smoke test in `tests/integration/smoke_test.py` to
confirm the full lazy path works on your machine.

## Contributor License Agreement (CLA)

Before your pull request can be merged, you must sign the
CHESS COACH CLA. We use the [cla-assistant](https://cla-assistant.io)
bot to track signatures:

- The bot comments on every opened PR with a one-click link to
  sign the CLA.
- Once you sign, the bot updates the PR's CLA status check to
  "success" and your PR is eligible to merge.
- The status check is named `license/cla`, and it is a **required
  status check on `main`** -- a PR without it cannot be merged.
- The check fires on **every** PR. The App has no path filter:
  it cannot be told to ignore frontend-only or docs-only PRs.
  The only knobs are numeric thresholds (`Minimum File Number
  Changes` / `Minimum Line Number Changes`), which are
  configured to `0` here, so every PR is gated.
- Contributors whose commits are authored by an identity with no
  GitHub account cannot sign, and are listed in the App's
  exemption list instead.

The CLA text is at [`CLA-ICLA.md`](./CLA-ICLA.md) (individual)
and [`CLA-CCLA.md`](./CLA-CCLA.md) (corporate). Both are derived
from the Apache Software Foundation CLA template, adapted for the
chess-coach project's binding architectural requirements (see
`docs/13_review_response/legal-opinion-integration.md` §C.1).

**Install and configuration instructions** (for the repo owner) are in
`docs/16_audit/BBF-cla-bot-wire.md`.

**Status (2026-12-15): the gate is LIVE.** Measured, not assumed:

| Fact | Value |
|---|---|
| App | `cla-assistant` (id `128106`), installed on `sebko23/chess-coach`, *only that repository* |
| Webhook | id `725334849`, active, events `pull_request` + `merge_group` |
| Required check | `license/cla`, bound to app_id `128106`, on `main` |
| CLA text | the individual gist, `57d644249997ff6a4d53ebdb930a8a72` |
| Exempt identities | `sebko23`, `dependabot[bot]`, `github-actions[bot]`, `*copilot*`, `Hermes Agent`, `Agent Zero` |
| Proof the gate bites | a PR whose head had no `license/cla` status was `blocked`; it was released once the status arrived |

The CLA text linked by the gists is still the **TEMPLATE** -- it is
replaced when counsel review ships, at which point the App re-asks
every signer for the new version.

## Submitting a Pull Request

1. Fork the repo
2. Clone your fork: `git clone git@github.com:{you}/chess-coach.git`
3. Create a branch off `main`: `git checkout -b bbf-N-short-slug`
4. Make your changes
5. Run the verification:
   - Backend: `python tests/integration/smoke_test.py` (with the
     backend running)
   - Frontend: `cd apps/desktop && pnpm exec tsgo --noEmit`
6. Commit with a message that follows the existing `BBF-N:` prefix
   style
7. Open a PR

The maintainers review PRs sprint-by-sprint. A PR that touches a
large file (1000+ lines) without an explicit brief is likely to
be closed and redirected to a planning thread.

## Frontend fork: pulling upstream en-croissant

`apps/desktop/` is a fork of [en-croissant](https://github.com/franciscoBSalgueiro/en-croissant)
(commit SHA stored in `.upstream-ref`). When upstream en-croissant
makes a change you want to pull in:

```bash
# Add en-croissant as a remote (once)
git remote add encroissant https://github.com/franciscoBSalgueiro/en-croissant.git

# Fetch the upstream tip
git fetch encroissant

# Merge upstream's main into our apps/desktop subtree.
# The apps/desktop directory is the only place we touch en-croissant code;
# other directories are original chess-coach work.
git merge encroissant/main --allow-unrelated-histories \
    -X subtree --into=apps/desktop
# Resolve conflicts in apps/desktop/. Prefer our chess-coach-specific
# changes (GamesPage.tsx, GameDetailPage.tsx, bindings, etc.) over upstream.
```

The current upstream commit we forked from is recorded in
`.upstream-ref` at the repo root. This is the SHA we last merged or
diverged from. If you want to know what changes happened in
en-croissant since our last merge, compare
`en-croissant/main` to the SHA in `.upstream-ref`:

```bash
git log --oneline $(cat .upstream-ref)..encroissant/main -- apps/desktop
```

When you do pull upstream, update `.upstream-ref` to the new SHA:

```bash
ENCROISSANT_SHA=$(git rev-parse encroissant/main)
echo "$ENCROISSANT_SHA" > .upstream-ref
git add .upstream-ref
git commit -m "chore: update .upstream-ref after en-croissant merge"
```

## Backend sprint workflow

Sprints are BBF-N, planned in a brief (1-2 pages) and approved before
coding starts. A good brief has:

1. **Sprint intent** — one paragraph, no rationale, just what's being built.
2. **Root cause / context** — for closing-bug sprints, the verified file
   paths and line numbers. For new-feature sprints, the verified
   ground truth.
3. **Scope** — required files, out-of-scope files, decisions baked in.
4. **Precise edits** — exact hunks to apply, with surrounding context
   lines for uniqueness.
5. **Verification protocol** — numbered V1..VN bash commands.
6. **Out of scope** (optional) — explicit list of what NOT to touch.
7. **Final report format** — exact template the subagent fills in.
8. **Hermes verification** — what the supervising agent will re-derive.

Briefs that tell the implementer to "investigate and decide" lead to
scope drift. Bake decisions in the brief; expect implementers to
apply them literally.

## Conventions

- **Commit messages**: `<type>(<scope>): BBF-N <one-line summary>` where
  type is one of `feat`, `fix`, `refactor`, `docs`, `test`, `chore`,
  and scope is the affected module (`gui`, `import`, `gateway`, etc.).
  Body explains the why and the verification.
- **UTF-8 lint in CI**: `pnpm lint:ci` runs
  `apps/desktop/scripts/lint-utf8.mjs` to catch mojibake in
  `apps/desktop/src/`. It fails the `frontend lint + test` CI job.
- **No `--force` push to `main`**. If you need to rewrite history,
  coordinate in the PR.
- **No secrets in commits**. The `secrets-handling` skill and the
  `.gitignore` cover this. If you accidentally committed a secret,
  rotate it BEFORE merging.

## Testing

The repo currently has no automated test suite. BBF-30 (in progress)
will add GitHub Actions CI running the smoke test. Until then, manual
verification via `tests/integration/smoke_test.py` is the gate.

## Support

Open an issue or contact the maintainers via the channels listed on
the repo's social page.

## Pytest markers

### `@pytest.mark.slow`

Tests marked `@pytest.mark.slow` are excluded from the default PR CI run
because they take a long time (typically > 30 seconds, often > 2 minutes).
They run on nightly CI instead.

**When to use it:**
- Tests that hit a real database with many games (the profile integration
  tests run 6 upstream metric computations against the real DB per route
  invocation; this can take 2-3 minutes per test).
- Tests that exercise real engine calls with multipv > 1 or depth > 20.
- Tests that load large fixtures or run end-to-end pipelines.

**How to apply:**
```python
import pytest

# At module level (all tests in the file inherit):
pytestmark = pytest.mark.slow

# Or per-test:
@pytest.mark.slow
def test_expensive_thing():
    ...
```

**Local development:** to run slow tests locally:
```bash
pytest tests/integration/ -m slow
```

**Why this matters:** Per the user's Q3 strategic decision (2026-07-17),
the 3-minute archetype route integration test was a CI feedback-loop
liability. Marking it `@pytest.mark.slow` keeps PR CI under 1 minute
while still exercising the route nightly.

## Static-import scanner

A Python-based scanner at `scripts/dev/check_frontend_imports.py` greps
`apps/desktop/src/` for usage patterns of frontend-library APIs and
verifies the corresponding npm package is declared in
`apps/desktop/package.json`.

**When to run it:**
- After adding a new dependency to `apps/desktop/src/` (e.g. a new
  `import { useForm } from "@mantine/form"`).
- Before submitting a PR that touches frontend code.

**How to run it:**
```bash
python3 scripts/dev/check_frontend_imports.py
```

**Output:**
- `OK: all N pattern usages match declared packages (M distinct).` -- no
  warnings, scanner passed.
- `WARNING: K npm package(s) used in apps/desktop/src but NOT declared
  in apps/desktop/package.json:` followed by a list of package names.

**Why this exists:**
Per the user's 2026-07-17 Q3 strategic decision, the static-import
scanner is dev-loop polish. Runtime CI catches missing dependencies in
production; this catches them at write-time and now fails the dedicated
CI job when a detected package declaration is missing.

**Pattern table:**
The script's `PATTERN_TABLE` maps frontend-library API identifiers
(e.g. `useForm`, `UploadFile`, `useEditor`) to the npm package(s) that
export them. To extend coverage: add a new entry to `PATTERN_TABLE`
in `scripts/dev/check_frontend_imports.py` with the pattern and the
expected npm package(s). Then add a unit test in
`tests/unit/test_check_frontend_imports.py`.

**Current status (BBF-83):**
- 21 patterns in the table covering Mantine + Tauri + Tiptap APIs.
- Real codebase scan returns: "OK: all 253 pattern usages match
  declared packages (12 distinct)."
- The scanner is enforced by the `frontend static imports` job in
  `.github/workflows/smoke.yml`; a detected undeclared package exits 1.

