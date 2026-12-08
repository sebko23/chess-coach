# Windows installer build path

How to produce the CHESS COACH desktop installer on Windows, and what each
step needs.

This is the "documented build-on-Windows-only path" that
`BBF-Build-and-bundle` §4 step 3 asks for. The **installer** is the only
artifact that needs Windows; the sidecar smoke test does not (see the last
section).

## The command

```bash
cd apps/desktop
pnpm build          # = pnpm build:sidecar && tauri build
```

`bundle.active` is already `true` and `bundle.targets` is `"all"`, so on
Windows this produces **both** an MSI and an NSIS installer under
`apps/desktop/src-tauri/target/release/bundle/`.

## Prerequisites

| Requirement | Needed by | Notes |
|---|---|---|
| **MSVC** (the Rust linker) | the Rust build | The bundler cannot provision a linker. Install the "Desktop development with C++" workload. |
| The **Rust toolchain** | the Rust build | `cargo`/`rustc`, with the `x86_64-pc-windows-msvc` target. |
| **Node.js + pnpm** | the frontend build | `pnpm build:sidecar` runs first and is required — the bundle contains the gateway. |
| A **Python environment with PyInstaller** | `pnpm build:sidecar` | The script resolves a venv interpreter first, then `python`/`python3`/`py`; it SKIPs (exit 0, no payload) if PyInstaller is absent. |
| **WiX and NSIS** | the installer step | **Not required to be installed.** `tauri-bundler` downloads both into its own tools cache. |

### The bundler provisions its own toolchain

`tauri-bundler 2.8.0`'s `utils/http_utils.rs` fetches NSIS and WiX itself,
with the URLs and SHA-256 digests embedded in the CLI binary:

- `https://github.com/tauri-apps/binary-releases/releases/download/nsis-3.11/nsis-3.11.zip`
- `https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip`

Both can be redirected with `TAURI_BUNDLER_TOOLS_GITHUB_MIRROR` and
`TAURI_BUNDLER_TOOLS_GITHUB_MIRROR_TEMPLATE`. The WiX payload includes
`candle.exe` and `light.exe`, so the MSI path needs no local WiX install
either.

## Signing

`bundle.createUpdaterArtifacts` is `false`, so **no updater signing key is
required** to produce the installer. If that is ever set to `"v1Compatible"`,
the bundler needs `TAURI_SIGNING_PRIVATE_KEY` (or
`TAURI_SIGNING_PRIVATE_KEY_PATH` plus `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`).

## The sidecar payload

`bundle.externalBin` is `["chess-coach-gateway"]`. Tauri v2 resolves that
pattern against the **Cargo manifest directory**
(`apps/desktop/src-tauri/`), not a `binaries/` subdirectory, and expects the
file named `<name>-<target-triple>[.exe]`.

`pnpm build:sidecar` writes exactly that file — it reads the target triple
from cargo's own build-script output (`TAURI_ENV_TARGET_TRIPLE`) rather than
guessing it, so the name always matches what Tauri looks for. The bundler
then copies the payload into the bundle, **stripping the target triple** from
its name, which is why the runtime lookup in `sidecar::sidecar_path` searches
for both the triple-suffixed and the bare name.

## The smoke test is NOT Windows-only

`BBF-Sidecar-smoke` spawns the **built sidecar binary**, polls
`/v1/system/health`, and asserts the descriptor — none of which needs
Windows. The Phase 8 brief anticipates this: *"Runs on the same CI matrix that
smoke.yml uses (so Ubuntu-only is fine for smoke, but real end-user
validation is manual on Windows)."*

So the **path that produces the artifact** and the **path that tests it** are
different, on purpose: the installer is built on Windows; the sidecar smoke
test runs on the existing `ubuntu-latest` CI matrix.

## Known limitations

- **The Rust side has no CI coverage.** No workflow in `.github/workflows`
  runs `cargo build`, `cargo check` or `tauri build`, so the Rust half of a
  bundle change ships unverified by CI as the tree stands. A CI job belongs
  in a follow-up.
  **Correction (2026-12-08, doc-drift fix-up):** the follow-up this sentence names has
  landed. The `Rust installer build (both installers)` job in `.github/workflows/smoke.yml`
  runs on a `windows-latest` runner, builds with the repository's own `pnpm build` script
  (which runs `tauri build`), and asserts that BOTH installers -- the MSI and the NSIS
  setup executable -- were produced. The original text above is preserved as the historical
  statement of what was true when this file was written.
- **A release frontend build needs the `TAURI_ENV_*` variables.** Running
  `pnpm build-vite` by hand leaves `TAURI_ENV_PLATFORM` unset, which makes
  `vite.config.ts` target `safari13` — and esbuild's minifier cannot
  downlevel destructuring to that target, so the build fails with thousands
  of transform errors. `tauri build` sets the variable (so the target is
  `chrome105` on Windows) and the build succeeds. **Reproduce a build the way
  the build system invokes it.**
- **`esbuild` must be a declared dependency.** `vite.config.ts` sets
  `minify: "esbuild"` for release builds, and `esbuild` is an *optional* peer
  of vite — pnpm does not install optional peers, so it is declared
  explicitly in `devDependencies`.
