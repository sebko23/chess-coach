# BBF-Tauri-sidecar — launch the bundled gateway from the desktop app

**Status:** SHIPPED 2026-11-30 (commit `ce9c9f9`, "feat(desktop): BBF-Tauri-sidecar - launch the bundled gateway from the desktop app")
**Date:** 2026-11-30

**Correction (2026-12-13, doc-drift fix-up):** this brief's status line read
`in progress`. Verified against the tree at `e90c6c14`: the BBF shipped on 2026-11-30
as commit `ce9c9f9`. The desktop app launches the bundled gateway --
`apps/desktop/src-tauri/src/sidecar.rs` spawns the sidecar (`Command::new(&exe)` at
line 315, `.spawn()` at line 328) and `apps/desktop/src-tauri/src/main.rs:73` imports
`sidecar::{backend_paths, read_backend_descriptor, sidecar_available, spawn_backend}`,
so the launch path is wired into the app, not merely present. The original status line
is preserved above as the historical statement of what was true when this file was
written.
**Base:** `bb1d515f6173a067e8fb5d2786dca5ca4e324c5f`
**Defers:** the `BBF-Tauri-sidecar` item in `docs/16_audit/BBF-PHASE-8-1.md` §"What this BBF does NOT do"

## Scope

Make the desktop app able to **launch** the Python gateway sidecar it already
knows how to **discover**, and fix the path mismatch that would otherwise make
a launched sidecar invisible to the GUI.

The app already had discovery: it reads the connection descriptor
(`backend.json`) the gateway writes on startup and derives the base URL and
bearer token from it. It had no way to *start* the backend. This BBF adds the
launch half, and fixes the two defects that made the discovery half wrong on
Windows.

### Why the scope is one PR

The path fix and the spawn are not separable: a spawn that cannot find its own
child on the target platform is not mergeable. The path resolution is computed
**once**, in Rust, and used by both the GUI's descriptor read and the spawned
child's environment — so the two sides agree by construction rather than by two
independent computations happening to match.

## What this BBF fixes

### 1. The descriptor path did not match on Windows (blocking)

Three divergent conventions existed:

| Source | Windows | Linux | macOS | `CHESS_COACH_DATA_DIR` |
|---|---|---|---|---|
| Spec §1.4 | `%APPDATA%\ChessCoach\data` | `~/.local/share/chess-coach/data` | `~/.local/share/chess-coach/data` | GUI **MUST** honour it |
| Gateway `gateway/config.py` | `~/AppData/Local/chess-coach` | `~/.local/share/chess-coach` | `~/Library/Application Support/chess-coach` | `CHESS_COACH_` env prefix |
| App `state/atoms/coach.ts` | — | Linux path hardcoded | Linux path hardcoded | **none** |

The app hardcoded the **Linux** path on every platform, so on Windows the
descriptor was never found — the app was broken on Windows today, with or
without a sidecar. It also ignored `CHESS_COACH_DATA_DIR`, which §1.4 requires
of a conforming GUI.

**Fixed by** a single resolver in Rust (`sidecar::data_dir`): the
`CHESS_COACH_DATA_DIR` override first, then the per-platform default matching
the gateway's. The GUI reads the descriptor from the resolved path; the spawn
passes the same path to the child.

### 2. The desktop app could not launch the backend

`externalBin` was absent from `tauri.conf.json`, there was no Rust spawn
command, and `apps/desktop/src` contained no sidecar spawn at all.

**Fixed by** the `externalBin` declaration, the `sidecar` Rust module, and a
"Start the bundled backend" action in the GUI's existing "Backend not found"
alert.

## What this BBF does NOT do

- **Does not** change the descriptor's **field shape**. The app and the gateway
  already agree on `{host, port, session_token, protocol_version,
  backend_version}`; the spec's sample shape is the odd one out. Reconciling
  the spec is a separate, normative-text change.
- **Does not** align the **gateway's** default data directories with the
  **spec's**. The spec says `%APPDATA%\ChessCoach\data` on Windows; the
  gateway uses `~/AppData/Local/chess-coach`; the spec says
  `~/.local/share/chess-coach/data` on Linux; the gateway uses
  `~/.local/share/chess-coach`. That is a separate defect with a separate
  blast radius, and folding it in would widen this PR's normative surface.
- **Does not** drop `--no-bundle` from the Tauri build. That is
  `BBF-Build-and-bundle`.
- **Does not** add an end-to-end smoke test that includes the Tauri shell.
  That is `BBF-Sidecar-smoke`.
- **Does not** require the GUI to launch the backend. Protocol §1.5 ("No
  Co-process Coupling") states the protocol *"does not require either side to
  spawn or supervise the other"*. Launching is a convenience: the GUI keeps
  working against a backend started by any other means, and the existing 30 s
  descriptor re-read handles the "backend started elsewhere" case.

## Files shipped

| File | Change |
|---|---|
| `apps/desktop/src-tauri/src/sidecar.rs` | **new** — the data-dir resolver, the spawn command, the availability probe, and unit tests |
| `apps/desktop/src-tauri/src/main.rs` | register the module, the commands, and the specta bindings |
| `apps/desktop/src-tauri/src/engine/mod.rs` | re-export `CREATE_NO_WINDOW` so the sidecar spawn uses the existing constant rather than a second literal |
| `apps/desktop/src-tauri/tauri.conf.json` | declare `bundle.externalBin` |
| `apps/desktop/src/state/atoms/coach.ts` | read the descriptor through the Rust resolver instead of a hardcoded Linux path |
| `apps/desktop/src/components/panels/coach/CoachPanel.tsx` | a "Start the bundled backend" action in the not-found alert |
| `apps/desktop/src/bindings/generated.ts` | regenerated by `tauri-specta` (the four new commands + the `BackendPaths` type) |
| `apps/desktop/scripts/build-sidecar.mjs` | **new** — build the sidecar into Tauri's `externalBin` layout |
| `apps/desktop/package.json` | the `build:sidecar` script, wired into `build` |
| `docs/16_audit/BBF-Tauri-sidecar.md` | **new** — this brief |
| `docs/16_audit/BBF-PHASE-8-1.md` | point the deferred `BBF-Tauri-sidecar` item at this brief, and correct the binary's name |

## Design notes

### One resolver, not two path computations

`sidecar::data_dir()` is the single source of truth. The GUI asks Rust for the
descriptor path (`backend_paths`); the spawn sets `CHESS_COACH_DATA_DIR` on the
child to the same directory. The gateway honours that variable through its
`SettingsConfigDict(env_prefix="CHESS_COACH_")`, so all three agree.

### Why a Rust-side spawn, not `tauri-plugin-shell`

The spec names `tauri-plugin-shell` as the reference implementation's default,
but **that plugin is not a dependency** of this repository — it appears only in
documentation. Adding it would mean a new dependency *plus* capability
permissions. A Rust-side `std::process::Command` is the zero-new-dependency
route, and `src/engine/process.rs` is the existing precedent (it spawns the
engine with `CREATE_NO_WINDOW` on Windows).

### The descriptor is read in Rust, not through the `fs` plugin

The GUI reads the connection descriptor with `readTextFile` from
`@tauri-apps/plugin-fs`. That command is gated by the **Tauri capability
scope**: the path is matched against the granted scope with
`Scope::is_allowed`, in both debug and release builds.

The descriptor is read in Rust (`read_backend_descriptor`) and its contents
are handed to the JS layer, for two reasons:

1. **One resolution.** The path and the read both come from the same
   resolver (`sidecar::data_dir`), which is also what the spawn tells the
   child to write to. The JS layer never computes a path of its own.
2. **The read does not depend on a wildcard grant.** The capability file
   grants `fs:scope-appdata-recursive` with `allow: [{ "path": "**" }]`, so
   the descriptor would be readable through the fs plugin — but only because
   a bare `**` reaches the glob matcher as a wildcard that matches every
   path. A capability scope path is expanded only when its **first** component
   is a `$VAR` base (`Path::parse`).

   Whether that wildcard matches the gateway's directory depends on the
   plugin's `requireLiteralLeadingDot` setting, which this repository sets to
   `false` (`tauri.conf.json`, `plugins.fs`). The fs plugin reads that value
   from its own configuration and passes it to the scope it builds for each
   command (`tauri-plugin-fs/src/commands.rs`, `resolve_path`:
   `require_literal_leading_dot: fs_scope.require_literal_leading_dot`), so
   with the repository's setting the wildcard matches the gateway's
   directory on every platform.

   The read is in Rust regardless: it is one resolution feeding both the
   read and the spawn, and it does not rely on a wildcard grant to reach a
   directory outside the app's own. That is the property being claimed — not
   that the fs plugin would refuse the path.

**The capability file is not changed by this BBF.** The `**` grant and the
`plugins.fs` setting are both pre-existing; this BBF neither widens nor
narrows either.

A missing descriptor returns `Ok(None)` — the normal state when no backend is
running — rather than an error.


### The Windows home lookup mirrors `ntpath.expanduser`

CPython's `ntpath.expanduser` — which `pathlib.Path.home()` uses — resolves
`~` as `USERPROFILE`, else `HOMEDRIVE` + `HOMEPATH`, else leaves it
unexpanded. **`HOME` is never consulted on Windows.** The resolver mirrors
that exactly: an earlier version fell back to `HOME`, which would have
pointed the GUI at `<HOME>\AppData\Local\chess-coach` while the gateway
resolved `HOMEDRIVE`+`HOMEPATH` — the exact divergence the single resolver
exists to prevent.

The lookup is split into a pure function (`windows_home_dir`) so the Windows
branch is testable on any host: a `cfg!(target_os)` branch is never
exercised by a test running on another platform. The test's cases were
measured against CPython's `ntpath.expanduser`.

### The resolver fails rather than guessing when the home directory is unknown

`pathlib.Path.home()` raises when the home directory cannot be resolved, so
the gateway would fail to start rather than silently use the current
directory. `sidecar::home_dir()` returns `Option<PathBuf>` for the same
reason: resolving to `"."` would point the GUI at a relative path under
whatever the app's working directory happens to be, while the gateway uses
the real home. The commands surface that as an explicit error telling the
user to set `CHESS_COACH_DATA_DIR`.

### The resolver matches the gateway's override semantics exactly

`CHESS_COACH_DATA_DIR` is applied **verbatim**: any value present in the
environment is used as-is, including an empty string and surrounding
whitespace.

`pydantic-settings` does not ignore empty values (`env_ignore_empty` defaults
to false) and does not trim, so an empty override makes the gateway resolve to
the current directory and a padded override keeps its padding. The Rust
resolver was measured against the real `GatewaySettings` on this host and
matches both cases; two unit tests pin the behaviour.

Treating an empty override as "unset" would point the GUI at a different
directory than the gateway writes to — the exact divergence this resolver
exists to prevent.

### The sidecar's output is captured, not discarded

`spawn_backend` redirects the child's stdout and stderr to
`<data_dir>/runtime/sidecar.log` instead of `Stdio::null`. Discarding it
makes a sidecar that dies during startup completely invisible: the GUI sees
the process was created, waits, and finds no descriptor, with nothing to
explain why. The GUI polls for the descriptor for up to 15 s and, if it
never appears, reports that the backend did not start and points at the log
file.

### The "Start the bundled backend" button is conditional

The button is shown only when a bundled sidecar is actually present
(`sidecar_available`). When it is not, the button would fail with "sidecar
not found", and the manual `chess-coach-gateway` instruction is the only
thing that can help.

### The `externalBin` naming convention

Tauri expects the payload at `src-tauri/binaries/<name>-<target-triple>`, e.g.
`chess-coach-gateway-x86_64-pc-windows-msvc.exe`. The PyInstaller spec
produces the bare name `chess-coach-gateway`, so `build-sidecar.mjs` copies it
under the triple-suffixed name.

**Correction to the older scoping brief:** `docs/16_audit/PHASE-8-MINIMUM-VIABLE-SCOPING-2026-08-20.md`
expects `externalBin: ["chess-coach-backend"]`, but the artifact the PyInstaller
spec actually produces is **`chess-coach-gateway`**. The brief's name is wrong;
this BBF uses the real artifact name.

## Verification

| Gate | Result |
|---|---|
| `cargo check` (the `chess-coach` crate) | exit 0 |
| `cargo build` (debug) | exit 0 — produces the binary that emits the specta bindings |
| `cargo test --offline sidecar` | exit 0 — 9 tests (the env override, the empty and untrimmed overrides, the platform default, the Windows home lookup, the descriptor path, the target triple, and the descriptor read present/absent) |
| `pnpm lint:ci` | exit 0 (81 pre-existing warnings, 0 errors; the i18n keygate reports 548 keys OK) |
| `pnpm test` | exit 0 — 7 files, 44 tests |
| `pnpm build:sidecar` | builds the PyInstaller sidecar into `src-tauri/<name>-<triple>.exe` |
| The built sidecar, run | wrote `backend.json` in the shape the GUI reads, and served `/v1/system/health` with HTTP 200 |

The full `cargo test` run has **8 pre-existing failures** (`chess::tests::eval_*`
and `db::search::tests::get_move_after_exact_match_test`). They were measured
on the base commit as well and are **not** caused by this BBF: the base run
reports the same 8 failing test names. This BBF adds 9 tests, all passing.

The tests that mutate the process-global `CHESS_COACH_DATA_DIR` override run
under a mutex, because the override is process-global. The previous value is
always restored, so no test can leak the variable into another, and the
temporary directories those tests use are created inside the lock, so a
concurrent run cannot observe them.

### The `externalBin` layout is not what the convention says

Tauri v2 resolves a `bundle.externalBin` pattern against the **Cargo manifest
directory** (`apps/desktop/src-tauri/`), not a `binaries/` subdirectory. The
error is opaque — `cargo check` reports

```text
resource path `chess-coach-gateway-x86_64-pc-windows-msvc.exe` doesn't exist
```

even when a file with exactly that name sits in `src-tauri/binaries/`. The
truth is in `tauri-utils`' `external_binaries()` (it builds the *file name*
with no directory) and `tauri-build`'s `copy_binaries()` (it resolves that bare
pattern against the manifest dir).

**Corollary:** `copy_binaries` **strips the target triple** from the name when
placing the payload next to the app executable. So the *build* layout has the
triple (`chess-coach-gateway-x86_64-pc-windows-msvc.exe`) and the *runtime*
layout does not (`chess-coach-gateway.exe`).

The spawn searches the **app executable's own directory first** — that is
where `copy_binaries` puts the payload, in the bundle and in development
alike — and the resource dir second. Both names (triple-suffixed and bare)
are tried in each root.

### Known limitations

- **The Rust side has no CI coverage.** No workflow in `.github/workflows` runs
  `cargo build`, `cargo check`, or `tauri build`. A Rust change therefore ships
  unverified by CI as the tree stands. This BBF was verified locally
  (`cargo check`, `cargo build`, and `cargo test` were all run).
  **Correction (2026-12-08, doc-drift fix-up):** the follow-up landed. The
  `Rust installer build (both installers)` job in `.github/workflows/smoke.yml` runs
  on a `windows-latest` runner, builds with the repository's own `pnpm build` script
  (which runs `tauri build`), and asserts that BOTH installers -- the MSI and the NSIS
  setup executable -- were produced. The original text above is preserved as the
  historical statement of what was true when this document was written.
- **A Windows `tauri build` (installer) is not verified here.** That requires
  MSVC on a runner and is `BBF-Build-and-bundle`'s gate, not this BBF's.
- **The GUI's HTTP traffic is unaffected by the Tauri `http:default`
  capability scope.** The backend client is `openapi-fetch` over plain browser
  `fetch`, and `app.security.csp` is `null`; a Rust-side spawn is outside
  capability scopes entirely. A localhost sidecar is already reachable today —
  the app already fetches `http://127.0.0.1:…`.
- **The `updater` plugin fails to initialise** in a bare `cargo build` +
  run on this host (`plugins.updater` is `null` in `tauri.conf.json`). That is
  pre-existing and unrelated to this BBF.

## Provenance

- Scoped against `origin/main` at `bb1d515f6173`, tree
  `950bca452cd618db3a59a36c30fd9b968fa9e0b5`.
- The scoping was independently verified against git objects before
  implementation; the verification confirmed the framing and corrected three
  points (the path defect involves three conventions, not two; the CSP concern
  is not a blocker; `tauri-plugin-shell` is not a dependency).
