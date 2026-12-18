# Building CHESS COACH from Source

**Audience**: anyone who wants to build CHESS COACH from this repository on their own machine, including users exercising their **GPL-3.0 §6 right** to install a modified version of the GUI on the same hardware that received our signed build.

**Guarantee**: a user-built GUI binary, produced by following these instructions on commodity hardware with free tools, will run **identically** to our signed build against any conforming Backend. The auto-updater performs no binary-identity check at launch.

This is binding architectural requirement **P2** (see `docs/08_security/security-strategy.md` post-legal addendum and `LICENSING.md` § "GPL-3.0 §6 (Installation Information) compliance").

## Prerequisites

### Common

- **git** ≥ 2.30
- ~10 GB free disk space (build artifacts, dependencies)

### For the desktop GUI (`apps/desktop/`)

- **Node.js** ≥ 22.13 (LTS) — pnpm 11.21.0 declares `engines.node >=22.13`
  and uses `node:sqlite`, which needs Node 22.13+; Node 20.x fails with
  `ERR_UNKNOWN_BUILTIN_MODULE` (see "Footgun 5" below).
- **pnpm** `11.21.0` — the exact version `apps/desktop/package.json`'s
  `packageManager` field declares and both CI workflows install. Use
  `pnpm@11.21.0` locally (`corepack use pnpm@11.21.0`, or
  `npm install -g pnpm@11.21.0`) to reproduce CI exactly. `pnpm 9` is
  **not** usable with this repo: it cannot load
  `apps/desktop/pnpm-workspace.yaml` at all (that file has no
  `packages:` field, so pnpm 9 exits with "packages field missing or
  empty"), and even with that field added it **ignores** the file's
  `overrides:` block. `pnpm 10` and `pnpm 11` both **honour** it; this
  repo's `apps/desktop/package.json` has no `pnpm` key, so there is no
  competing `pnpm.overrides` source for pnpm 10 to prefer. Use
  `pnpm@11.21.0` anyway — it is the version the lockfile was generated
  under and the version CI installs. See the "pnpm dep upgrade workflow"
  section below.
- **Rust** ≥ 1.77 (`rustup` recommended)
- **Tauri 2.x system dependencies** (varies by platform — see [tauri.app/start/prerequisites](https://tauri.app/start/prerequisites/))
  - **Windows**: WebView2 (preinstalled on Windows 10 1803+) and the MSVC toolchain (Visual Studio Build Tools 2022 with the "Desktop development with C++" workload)
  - **Linux**: `webkit2gtk-4.1-dev`, `libssl-dev`, `librsvg2-dev` (Debian/Ubuntu names; adapt for your distro)
  - **macOS**: Xcode Command Line Tools

### For the backend (`services/`, `libs/`, `apps/cli/`)

- **Python** ≥ 3.11
- **uv** or **pip-tools** for dependency management (uv recommended: `pipx install uv`)
- **SQLite** ≥ 3.40 (usually preinstalled or available via OS package manager)
- **Stockfish 18** binary on PATH or at a known location. The gateway defaults to `/usr/local/bin/stockfish`; you can override with the `CHESS_COACH_STOCKFISH_PATH` env var if needed.

### Reproducible installs (BBF-sec-03)

`uv.lock` is the source of truth for transitive dependencies and is
tracked in the repo alongside `pyproject.toml`. To install deterministically:

```bash
# In a venv (recommended):
uv venv && source .venv/bin/activate          # Windows: .venv\Scripts\activate
uv sync --frozen --extra dev
```

`uv sync --frozen` reads the locked dep graph and refuses to
re-resolve if `uv.lock` is out of sync with `pyproject.toml`.
If `uv lock --check` shows a diff, run `uv lock` to refresh the lock
and commit the updated `uv.lock` alongside your `pyproject.toml`
changes. The Dockerfile uses `uv sync --frozen --no-install-project
--extra dev`, then installs the project editable into that same
environment with `uv pip install --no-cache --no-deps --python
/app/.venv/bin/python -e .`, and puts `/app/.venv/bin` first on `PATH`,
for the same reason.

### Reproducible installs for the desktop GUI (BBF-fix-pnpm-vulns)

`apps/desktop/pnpm-lock.yaml` is the source of truth for transitive
dependencies (lockfileVersion: '9.0'). The `.github/workflows/security-audit.yml`
`pnpm audit` job runs `pnpm audit --audit-level moderate --prod`
against this lockfile on every push+PR to `main`.

To install deterministically:

```bash
cd apps/desktop
pnpm install --frozen-lockfile
```

`--frozen-lockfile` refuses to re-resolve if `pnpm-lock.yaml` is
out of sync with `package.json`. If the lockfile is stale, run
`pnpm install --no-frozen-lockfile` to refresh it locally, then
commit the updated `pnpm-lock.yaml` alongside your `package.json`
changes.

### pnpm dep upgrade workflow (BBF-fix-pnpm-vulns)

This section documents the 5 pnpm-overrides footguns discovered
during the BBF that cleared the 16 high/critical prod vulns in
the apps/desktop dep graph. These footguns are pnpm v11 behavior
gaps that future BBFs attempting dep upgrades will re-encounter.

Two of them have since been **retired** (2026-12-05,
BBF-pnpm-override-prose-correction) because measurement showed their
symptoms to be unreachable or their premises never to have existed; their
tombstones below carry the measured truth. The remaining three are live.

#### Retired footgun 1 (was: "`pnpm install --lockfile-only` silently skips re-resolution when overrides change")

**Retired 2026-12-05 (BBF-pnpm-override-prose-correction).** This footgun
described a symptom that is **unreachable**, so it is retired rather than
re-pointed. The original text is preserved in the git history.

**What was measured (pnpm 11.21.0, the version this repo pins):** changing
an override in `apps/desktop/pnpm-workspace.yaml` and re-running
`pnpm install --lockfile-only` **does** re-resolve — the new version is
resolved and the lockfile is rewritten. The "resolution step is skipped"
message is **not** emitted. With an **unchanged** override the install does
**not** re-resolve, and the lockfile is left byte-identical (that is the
control that distinguishes the two cases).

**What replaces it:** the modern failure mode is **loud**, not silent. A
frozen install whose lockfile no longer matches the override configuration
**fails**:

```
[ERR_PNPM_LOCKFILE_CONFIG_MISMATCH] Cannot proceed with the frozen installation.
The current "overrides" configuration doesn't match the value found in the lockfile
```

(exit code 1; the failed run leaves the lockfile unmodified). So a stale
lockfile is reported, not silently kept — and the "delete the lockfile and
node_modules first" workaround is unnecessary.

**Where the overrides live:** this repo's overrides are in
`apps/desktop/pnpm-workspace.yaml` (`overrides:` block). The legacy
`package.json` `pnpm.overrides` block was removed in FU-17 and is dead code
under pnpm 11.

#### Footgun 2: a workspace override doesn't override direct deps with stricter version ranges

**Symptom:** When a direct dep has `"vite": "^8.0.0"` and the
`overrides:` block in `apps/desktop/pnpm-workspace.yaml` says
`"vite": "^8.0.16"`, the override doesn't bump vite.

**Why:** `^8.0.0` already allows `8.0.16+`. The override `^8.0.16`
is a subset of the direct dep range, so the direct dep is already
satisfied and the override is moot.

**Workaround:** Bump the direct dep's range to `^8.0.16` (which
still allows `8.0.16+` but excludes `8.0.0-8.0.15`). The direct
dep must move past the override's lower bound.

**Measured 2026-12-05 on pnpm 11.21.0** (each cell with a
no-override control, so the override's effect is distinguishable from
the dep's own range):

| Direct dep | Override | Resolved | Control (no override) | Reading |
|---|---|---|---|---|
| `^7.0.0` | `^7.2.0` (subset) | **7.8.6** | 7.8.6 | the DIRECT's range wins — the override is moot |
| `7.5.0` (exact) | `7.3.2` (not a subset) | **7.3.2** | 7.5.0 | the OVERRIDE applies |
| `7.0.0` (exact) | `7.3.2` (not a subset) | **7.3.2** | 7.0.0 | the OVERRIDE applies |

An override that is **not** a subset of the direct dep's range does
apply — including when the direct dep is pinned exactly. The
subset case is the only one where the override loses.

#### Retired footgun 3 (was: "`pnpm.overrides` doesn't propagate to deeply-pinned transitive deps")

**Retired 2026-12-05 (BBF-pnpm-override-prose-correction).** This footgun
is retired rather than re-pointed: its **premise never existed** and its
**outcome is contradicted by measurement**. The original text is preserved in
the git history.

**The premise never existed.** Every `react-mosaic-component` 6.x release
declares `uuid: ^9.0.0` — a **range**; the 7.x releases declare
`^11.1.0` / `^11.1.1`. No release ever declared an exact `uuid: "9.0.1"`
pin. The only exact-`9.0.1` occurrence in this repository was this footgun's
own text.

**The outcome is the opposite of what the footgun claimed.** A workspace
override **beats** an exact pin in an intermediate package:

| Cell | Baseline (no override) | With override | Reading |
|---|---|---|---|
| `js-yaml` via `@redocly/openapi-core@1.34.18` (exact-pins `js-yaml: 4.3.0`) | **4.3.0** | **4.3.1** | the OVERRIDE wins |
| `js-yaml`, override crossing a major (`5.0.0`) | 4.3.0 | **5.0.0** | the OVERRIDE wins |

**This repo's own state agrees.** `@redocly/openapi-core@1.34.18` declares
`js-yaml: 4.3.0` exactly, yet the committed `apps/desktop/pnpm-lock.yaml`
resolves **`js-yaml@4.3.1`** via the `overrides:` block in
`apps/desktop/pnpm-workspace.yaml`, and the lockfile contains **0**
occurrences of `4.3.0`. That is what the "load-bearing" comment on that
override means.

**Consequence for future BBFs:** do **not** bump an intermediate package
in the hope that a transitive dep will then honour an override. The
override already wins. If `pnpm audit` reports a dep, check the
`overrides:` block in `apps/desktop/pnpm-workspace.yaml` first.

#### Footgun 4: `pnpm install` (full) may hang in sandbox environments

**Symptom:** Running `pnpm install` (without `--lockfile-only`)
hangs for 3+ minutes with no output. No error, just no progress.

**Why:** The sandbox may have limited network, restricted DNS,
or other environmental factors. The full install requires
downloading all packages; the lockfile-only path skips downloads.

**Workaround:** Use `pnpm install --lockfile-only` for verification
steps. The CI workflow uses this pattern; the lockfile is the
source of truth, not the local node_modules.

#### Footgun 5: pnpm 11 requires Node 22.13+

**Symptom:** Running `pnpm audit` (or any pnpm 11 command) on
Node 20.x fails with `ERR_UNKNOWN_BUILTIN_MODULE: No such built-in
module: node:sqlite`.

**Why:** pnpm v11 uses `node:sqlite` which requires Node 22.13+.

**Workaround:** Use Node 22+ for the apps/desktop dev workflow.
The `.github/workflows/security-audit.yml` pins Node 22 (LTS) in
the `actions/setup-node@v4` step.

#### Footgun summary table

| Footgun | Symptom | Workaround |
|---------|---------|------------|
| 1. **Retired 2026-12-05** — a changed override is NOT skipped; `--lockfile-only` re-resolves, and a stale lockfile fails loudly | (none — the symptom was unreachable) | (none needed) |
| 2. Override subset of direct dep range | Override doesn't bump direct dep | Bump direct dep past override's lower bound |
| 3. **Retired 2026-12-05** — an override DOES beat an exact pin in an intermediate package | (none — the premise never existed) | (none needed) |
| 4. pnpm install hangs in sandbox | 3+ minutes, no output | Use --lockfile-only |
| 5. pnpm 11 requires Node 22.13+ | ERR_UNKNOWN_BUILTIN_MODULE: node:sqlite | Use Node 22+ |

## Building the desktop GUI

```bash
cd apps/desktop
pnpm install
pnpm tauri build              # produces a native installer in src-tauri/target/release/bundle/
```

For a development run that hot-reloads:

```bash
pnpm tauri dev
```

### Anti-tivoization guarantees during build

- No code-signing certificate is required to build a working GUI. The build succeeds and the resulting binary runs without signing.
- The auto-updater public key embedded in the build is **only** used to verify update manifests we publish; the running binary is not verified against any key at launch.
- A user-built binary connects to any conforming Backend identically to our signed build.

If you wish to **sign** your build (so other users can install your updates with the same signature-verification trust as our updates), generate your own Tauri updater key pair (`pnpm tauri signer generate`) and configure it per [Tauri docs](https://v2.tauri.app/plugin/updater/). This is optional.

## Building the backend

### Environment variables (read these first)

The backend reads the following env vars that the next dev should understand:

| Variable | Default | Purpose |
|---|---|---|
| `CHESS_COACH_DATA_DIR` | `~/.local/share/chess-coach` (Linux/macOS), `%LOCALAPPDATA%\chess-coach` (Windows) | Where the SQLite DB, runtime descriptor, and engine binaries live. The desktop reads `${CHESS_COACH_DATA_DIR}/runtime/backend.json` to find the gateway. Set this to a shared directory if backend and desktop run on different machines. |
| `CHESS_COACH_BACKEND_TOKEN` | random per-startup | Bearer token the gateway requires on every request. Read from `backend.json` after first startup. **For dev, set this to `devtoken123`** so you can curl without re-reading the descriptor. |
| `CHESS_COACH_MAX_WORKERS` | `1` | How many Stockfish subprocesses to spawn. Each process is single-coroutine, so `1` is correct for a single-user setup. Set to your CPU core count (4 on the dev machine) for max parallelism, but be aware: each Stockfish process spawns its own OS thread, and running many processes + the gateway itself can hit the per-process thread limit on the host. See "cgroup / thread limit caveat" below. |
| `CHESS_COACH_NARRATIVE_GOLD_VERSION` | `v2` | Which narrative-gold corpus the gateway grounds FEN narration on. `v2` = the auto-derived production corpus (default). Set to `hand-curated-v0` to ground on the BBF-89 hand-curated seed (the maintainer's curated coach narratives) instead. An unknown value degrades to ungrounded narration with a startup WARNING. |
| `CHESS_COACH_ARCHETYPE_GOLD_VERSION` | `v0` | Which archetype-gold corpus the profile kNN classifier uses. In a Docker image, this must match the `ARCHETYPE_VERSION` used to build the image unless that image also packages the selected corpus. In a local checkout, the selected `tests/gold/archetypes/<version>/corpus.json` must exist. |

### Dev mode (recommended for contributors)

```bash
# In a venv:
uv venv && source .venv/bin/activate          # Windows: .venv\Scripts\activate
uv sync --frozen --extra dev   # reproducible from uv.lock

# Set the dev token so you can curl without re-reading backend.json
export CHESS_COACH_BACKEND_TOKEN=devtoken123
export CHESS_COACH_MAX_WORKERS=2

# Run the gateway:
python -m chess_coach.gateway
# Listens on 0.0.0.0:18080. Writes the connection descriptor to
# ${CHESS_COACH_DATA_DIR}/runtime/backend.json on startup.
```

The first run creates `${CHESS_COACH_DATA_DIR}/sqlite/chess_coach.db` and
runs the migrations. Subsequent runs use the existing DB.

### Smoke test

```bash
# Health check (the bearer token must match CHESS_COACH_BACKEND_TOKEN):
curl -sS http://127.0.0.1:18080/v1/system/health \
  -H "Authorization: Bearer devtoken123"
# {"data":{"status":"ok",...}}

# Lazy eval-graph end-to-end (proves the full import + analyses path):
python tests/integration/smoke_test.py
```

### Lazy eval-graph behavior (post-BBF-22)

`POST /v1/import/pgn` is a **pure-insert** operation. It parses the PGN
and inserts `games` and `positions` rows. **No Stockfish analysis
happens at import time.** Analyses are computed lazily by
`GET /v1/games/{id}/eval-graph` on first call and cached in the
`analyses` table. This makes import time independent of corpus size:
a 6000-game PGN imports in ~45 s (BBF-25 stress test result).

If you want explicit pre-compute (for offline use, training data,
etc.), call `POST /v1/import/backfill-analyses` with `game_ids=[id1, id2, ...]`
or `game_ids=[]` for the full corpus. The backfill button on the games
list page in the GUI calls this route.

### cgroup / thread limit caveat

The `engine_orch.pool.EnginePool` opens one `aiosqlite` connection
per `analyze_one_position` call inside a single request. With many
concurrent analyses (a 19-ply PGN = 19 analyses per request), the
total per-process thread count can exceed the host's limit and you'll
see `can't start new thread` errors. The lazy eval-graph mitigates
this by using ONE shared connection across the gather. If you see
partial results (e.g. 7/19 positions with `score_cp`), the most
likely cause is the host killed the gateway for cgroup exhaustion,
not a code bug. Recovery: `docker restart <container>` (if running
in agentZero) or just restart the gateway. The smoke test
`tests/integration/smoke_test.py` does NOT exercise this — for that
see `docs/17_lazy_eval_graph/RESULTS.md`.

### Production sidecar (Phase 8 packaging path)

The Phase-8 plan bundles the backend as a single self-contained binary via PyInstaller. Until Phase 8, run the development mode above.

## Building everything together (developer workflow)

From the repo root, in two terminals:

```bash
# Terminal 1: backend
uv venv && source .venv/bin/activate
uv sync --frozen --extra dev   # reproducible from uv.lock
export CHESS_COACH_BACKEND_TOKEN=devtoken123
export CHESS_COACH_MAX_WORKERS=2
python -m chess_coach.gateway

# Terminal 2: desktop
cd apps/desktop
pnpm install
pnpm tauri dev
```

The desktop auto-discovers the backend via `backend.json` if both
processes share `CHESS_COACH_DATA_DIR`. If you want to point the
desktop at a backend on a different host or port, set
`CHESS_COACH_DATA_DIR` in the desktop's shell to a directory the
backend has written `backend.json` to (mounted via NFS or similar).

## Running the backend in Docker (recommended for new devs)

If you'd rather not manage a Python venv, the backend can be run in a container. From the repo root:

```bash
# 1. Build the image (one-time, ~30s on a fast connection)
docker compose build

# 2. Start the gateway
docker compose up -d
docker compose logs -f backend   # follow the logs

# 3. Smoke test
curl -sS http://127.0.0.1:18080/v1/system/health \
  -H "Authorization: Bearer devtoken123"
# {"data":{"status":"ok",...}}

# 4. Stop
docker compose down
# 4b. Stop and wipe the data volume
docker compose down -v
```

What's in the image:

- Base: `python:3.11-slim-bookworm` (Debian 12)
- Stockfish: installed via `apt-get install stockfish`, symlinked to `/usr/local/bin/stockfish` so the gateway's default path works
- Python deps: installed via `uv sync --frozen` from `uv.lock` (BBF-sec-03)
- Non-root user (`chesscoach`, uid 1000)
- Entrypoint: `tini` (PID 1) then `chess-coach-gateway` (installed entry point)
- Port: 18080 published to `127.0.0.1` on the host
- Data: bind-mounted to `./data` on the host, so the SQLite DB and `runtime/backend.json` survive container restarts. The desktop can auto-discover the backend by mounting the same directory.

What the container is NOT:

- The desktop (apps/desktop) is not in the container. Run it locally with `pnpm tauri dev`; the auto-discovery via `backend.json` works as long as both processes share `./data`.
- The `agentZero` container is not required. The chess-coach backend is fully self-contained.

Env vars the compose file sets (you can override in a `.env` file or in the compose file itself):

- `CHESS_COACH_BACKEND_TOKEN=devtoken123` — pins the bearer token so curl works without re-reading `backend.json`.
- `CHESS_COACH_MAX_WORKERS=1` — single stockfish subprocess. Raise to 2-4 for max parallelism on a beefier host.
- `CHESS_COACH_DATA_DIR=/data` — the data directory inside the container, bind-mounted to `./data` on the host.
- `CHESS_COACH_HOST=0.0.0.0` — accept connections from outside the container (the bind mount + port publishing require this).

## Bundled GPL-3.0 source-availability

When we (the CHESS COACH project) distribute a release, we honor GPL-3.0 §6 source-availability for every GPL component:

| Component | License | How to obtain corresponding source |
|---|---|---|
| CHESS COACH GUI | GPL-3.0-only (fork of en-croissant) | This repository at the tag matching the binary version. See `apps/desktop/README.md` for the upstream commit we forked from. |
| Stockfish | GPL-3.0-only | https://github.com/official-stockfish/Stockfish at the version we bundle (see `data/engines/stockfish/VERSION`). |
| Other bundled engines (if any) | per upstream | listed in `infra/installer/COMPONENTS.md` (to be authored at Phase 8 packaging) |

If you received a binary distribution of CHESS COACH and the corresponding source for any GPL component is not where this document points, please file an issue or email the maintainers; we treat source-availability gaps as bugs.

## Verifying a build

A conformance test suite (`specs/v1.0/tests/`) exists to verify that any backend or GUI build complies with the published protocol. Run it after building:

**Correction (2026-12-13, doc-drift fix-up):** the previous text stated, as
present fact, that a conformance test suite exists at `specs/v1.0/tests/` and
that it verifies protocol compliance. Verified against the tree at `e90c6c14`:
`specs/v1.0/tests/` contains only a `README.md` -- there are NO reference test
vectors, and the protocol itself marks the section as a sketch
(`specs/v1.0/chess-coach-protocol-v1.md` §14: "Reference Test Vectors (sketch
-- full vectors at v1.0 final)"). There is therefore no suite to run, and the
command below has nothing to execute. The original text is preserved above as
the historical statement of what was true when it was written. Authoring the
vectors is tracked as FU-53.

```bash
python -m chess_coach.testkit.run_conformance --target backend --base-url http://127.0.0.1:8765
```

(This command will be available from Phase 1 onward, once the conformance harness is implemented.)

**Update (2026-12-18, protocol v2.0):** the generated conformance vectors now live in
two directories: `specs/v1.0/tests/` (the published v1.0 suite, unchanged) and
`specs/v2.0/tests/` (the current draft contract — 25 generated cases, guarded by the
`protocol vectors codegen` CI job). The `run_conformance` runner is still not
implemented; the vectors are data.

A more practical smoke test that exercises the lazy eval-graph path is at `tests/integration/smoke_test.py` — it imports a 5-ply PGN, fetches the eval-graph, and verifies all positions have `score_cp` populated.
