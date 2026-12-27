# Bundled components and source availability

What the CHESS COACH Windows installer actually ships, and where the corresponding source for
every GPL component comes from.

This file is the `infra/installer/COMPONENTS.md` referenced by the source-availability table in
`BUILDING.md` (the "Other bundled engines" row). It exists so that the Phase-8 exit criterion
*"Source-availability obligations for bundled engine binaries (Stockfish) documented and linked
in installer notes"* (`docs/10_roadmap/phase-plan-v2.md`) has a document to point at.

## What the installer ships

The Windows installer is produced by `pnpm build` in `apps/desktop/`, which runs
`build:sidecar` (PyInstaller) and then `tauri build` (the Tauri bundler). The bundle contains:

| Component | What it is | Licence |
|---|---|---|
| CHESS COACH GUI | The Tauri desktop shell, a fork of `en-croissant` | GPL-3.0-only |
| `chess-coach-gateway` | The backend sidecar, a PyInstaller one-file build of `services/chess_coach/gateway/` | Apache-2.0 (see LICENSING.md and pyproject.toml) |
| Third-party Python packages | Installed into the sidecar by PyInstaller from `uv.lock` | Per package (see `uv.lock`) |
| Rust crates | Linked into the GUI binary; versions pinned by `apps/desktop/src-tauri/Cargo.lock` | Per crate (see `Cargo.lock`) |

## Engine binaries are NOT bundled

**No engine binary ships in the installer.** The backend locates Stockfish at runtime:

- `services/chess_coach/gateway/app.py:136-140` reads `CHESS_COACH_STOCKFISH_PATH`, defaulting to
  `/usr/local/bin/stockfish`; if that path does not exist it falls back to a `PATH` lookup of
  `stockfish`.
- `services/chess_coach/gateway/chess-coach-gateway.spec` documents the same exclusion: the
  "Engine binaries" note records that the Stockfish and Maia paths are absolute and
  agent-specific, so the PyInstaller bundle does **not** carry them.

`data/engines/` is tracked with a `.gitkeep` only — no engine binary is committed to this
repository.

**Consequence for the user.** An installed CHESS COACH needs a Stockfish binary on the machine
to perform engine analysis. Install Stockfish separately (for example `apt-get install stockfish`
on Linux, or a Windows build placed on `PATH`), or point `CHESS_COACH_STOCKFISH_PATH` at an
existing binary. Without one, the gateway still starts and serves `/v1/system/health`; the
engine-backed routes report the engine as unavailable.

## Source availability for GPL components

| Component | Licence | How to obtain the corresponding source |
|---|---|---|
| CHESS COACH GUI | GPL-3.0-only (fork of `en-croissant`) | This repository, at the tag matching the binary version. The upstream commit forked from is recorded in `apps/desktop/README.md`. |
| Stockfish *(not bundled — installed by the user)* | GPL-3.0-only | <https://github.com/official-stockfish/Stockfish>. The gateway does not pin a Stockfish version, so any version the user installs is the one in use; obtain the source for that version from the same repository. |

**Correction (2026-12-13, doc-drift fix-up):** the source-availability table in `BUILDING.md`
previously listed a Stockfish row pointing at `data/engines/stockfish/VERSION` for "the version
we bundle", and pointed the "Other bundled engines" row at *this* file. Verified against the
tree at `e90c6c14`: `data/engines/` contains only `.gitkeep`, `data/engines/stockfish/VERSION`
does not exist, and the PyInstaller spec states that engine binaries are not bundled. No engine
binary ships in the installer, and the gateway resolves Stockfish from `PATH` or
`CHESS_COACH_STOCKFISH_PATH` at runtime. The original text is preserved above in the
`BUILDING.md` table's own history; this file is the authoritative statement of what the
installer contains.

If a bundled-engine release is ever produced — that is, if a Stockfish binary is added to the
PyInstaller bundle or the Tauri `resources/` — this file MUST be updated in the same change, and
the version it bundles must be pinned in a file that is committed (a `VERSION` file under
`data/engines/<engine>/`), so the corresponding source can be named exactly.

## Verifying what you received

To see what an installed CHESS COACH actually contains:

- **Windows**: the installer payload is under the install directory; the GUI executable and the
  `chess-coach-gateway` sidecar sit beside it.
- **From source**: `pnpm build` in `apps/desktop/` produces the bundle under
  `apps/desktop/src-tauri/target/release/bundle/`; `python scripts/dev/verify_tauri_installers.py`
  asserts that both the MSI and the NSIS setup executable were produced, and
  `scripts/dev/verify_sidecar_payload.py` asserts that the sidecar payload the bundler consumed
  is the one the sidecar build produced.

If the corresponding source for any GPL component is not where this document points, please file
an issue or contact the maintainers. We treat source-availability gaps as bugs.
