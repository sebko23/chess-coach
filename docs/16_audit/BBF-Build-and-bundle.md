# BBF-Build-and-bundle — produce a real installer from `tauri build`

**Status:** shipped (PR #216, landed `562fda6a67089dd2e134fdea9cbbc4b136e5e684`); the updater's public key was committed in `7a1d53533ded38de83fede054b2ba34a2a8af3eb`
**Date:** 2026-12-02
**Base:** `ce9c9f903705bafa11d83b2312f1082bc95fabfc`
**Defers:** the `BBF-Build-and-bundle` item in `docs/16_audit/BBF-PHASE-8-1.md` §"What this BBF does NOT do"

## Scope

Make `tauri build` produce a real installer, and fix the pre-existing
defects that currently stop it from getting that far.

The brief this BBF implements is the repository's own:
`docs/16_audit/PHASE-8-MINIMUM-VIABLE-SCOPING-2026-08-20.md` §4 step 3 —
*"change `package.json` to drop `--no-bundle`, ensure the icon set is
complete, ensure the Rust toolchain is available on the build machine (GitHub
Actions Windows runner if available, or documented build-on-Windows-only
path)"* — with §3.2's *"the `tauri build` script change (drop `--no-bundle`),
a single-line change once the above two are in"*. The "above two" are the
PyInstaller item and the `externalBin` + Rust launcher item; the latter
landed as PR #215.

**The change is not a single-line change.** Running the build shows why:
`pnpm build` was blocked by several independent pre-existing defects stacked
in front of the same command, and each only became visible after the
previous one was fixed. Part 1 is the version axis; parts 4 and 5 cover the
other two.

## Part 1 — unblock the build: the npm ↔ crate version axis

### The measured failure

`tauri build` refuses to run, with **or without** `--no-bundle`:

```
Error Found version mismatched Tauri packages. Make sure the NPM package and
Rust crate versions are on the same major/minor releases:
  tauri (v2.10.2)             : @tauri-apps/api (v2.11.1)
  tauri-plugin-dialog (v2.6.0): @tauri-apps/plugin-dialog (v2.7.2)
  tauri-plugin-fs (v2.4.5)    : @tauri-apps/plugin-fs (v2.5.1)
  tauri-plugin-log (v2.8.0)   : @tauri-apps/plugin-log (v2.9.0)
```

The check runs **before** bundling, so `--no-bundle` does not skip it. The
consequence: **`pnpm build` has been broken on `main` since 2026-08-05**,
independently of this BBF and independently of PR #215.

### Why

The declared npm ranges are carets, and a caret admits any `2.x`:

| npm package | declared | resolved in `pnpm-lock.yaml` | rust crate | `Cargo.lock` |
|---|---|---|---|---|
| `@tauri-apps/api` | `^2.10.1` | `2.11.1` | `tauri` | `2.10.2` |
| `@tauri-apps/plugin-dialog` | `^2.6.0` | `2.7.2` | `tauri-plugin-dialog` | `2.6.0` |
| `@tauri-apps/plugin-fs` | `^2.2.0` | `2.5.1` | `tauri-plugin-fs` | `2.4.5` |
| `@tauri-apps/plugin-log` | `^2.8.0` | `2.9.0` | `tauri-plugin-log` | `2.8.0` |

Every caret resolved **upward** into a newer minor than its crate. The
declared `@tauri-apps/api: ^2.10.1` and the crate `tauri 2.10.2` are the
SAME minor — the mismatch is the lockfile's resolved `2.11.1` against the
crate's `2.10.2`.

Measured history: the last lockfile whose minors matched was `095115f2`
(2026-08-01); the drift entered at `d6a9e1eb` (2026-08-05).

### The fix: pin npm down, and pin the two loose crates

The mismatch is a **JS ↔ Rust** constraint, so it is cheapest to fix on the
JS side. Both directions are viable on availability (registry-verified); the
choice is cost:

| | pin npm down | bump the crates up |
|---|---|---|
| diff | 4 `package.json` versions + the regenerated lockfile | `Cargo.toml` + `Cargo.lock` + a framework-wide recompile |
| transitive cost | none | `tauri-utils` 2.8.2→2.9.0, `muda` 0.17→0.19, `tray-icon` 0.21→0.23, `tauri-macros` 2.5.4→2.6.0 |
| risk surface | JS-side only | the Rust side that ships in the installer — and **the Rust side has no CI coverage** |

**Correction (2026-12-08, doc-drift fix-up):** the risk-surface row above is preserved
verbatim as the historical statement of what was true when this document was written. The
follow-up it names has landed: the `Rust installer build (both installers)` job in
`.github/workflows/smoke.yml` runs on a `windows-latest` runner, builds with the
repository's own `pnpm build` script (which runs `tauri build`), and asserts that BOTH
installers — the MSI and the NSIS setup executable — were produced. So the Rust side that
ships in the installer now has CI coverage, and the risk surface named in that row no
longer applies to it.

**Part 1 ships three things:**

1. **Eleven exact npm pins, no carets** — one for every package the Tauri
   CLI's own version check covers, at the crate's minor:

   | npm package | pin | Rust crate | crate version |
   |---|---|---|---|
   | `@tauri-apps/api` | `2.10.1` | `tauri` | 2.10.2 |
   | `@tauri-apps/plugin-cli` | `2.4.1` | `tauri-plugin-cli` | 2.4.1 |
   | `@tauri-apps/plugin-dialog` | `2.6.0` | `tauri-plugin-dialog` | 2.6.0 |
   | `@tauri-apps/plugin-fs` | `2.4.5` | `tauri-plugin-fs` | 2.4.5 |
   | `@tauri-apps/plugin-http` | `2.5.9` | `tauri-plugin-http` | 2.5.7 |
   | `@tauri-apps/plugin-log` | `2.8.0` | `tauri-plugin-log` | 2.8.0 |
   | `@tauri-apps/plugin-opener` | `2.5.4` | `tauri-plugin-opener` | 2.5.3 |
   | `@tauri-apps/plugin-os` | `2.3.2` | `tauri-plugin-os` | 2.3.2 |
   | `@tauri-apps/plugin-process` | `2.3.1` | `tauri-plugin-process` | 2.3.1 |
   | `@tauri-apps/plugin-updater` | `2.10.1` | `tauri-plugin-updater` | 2.10.0 |
   | `@tauri-apps/plugin-window-state` | `2.4.1` | `tauri-plugin-window-state` | 2.4.1 |

   All eleven minors match. The seven that were not already pinned resolve
   to exactly these versions today, so pinning them changes **no**
   resolution — it removes the drift risk that would otherwise recreate
   this defect on the next lockfile regeneration.

   Plus the regenerated `apps/desktop/pnpm-lock.yaml`.
2. **The two loosely-declared Rust dependencies pinned to a minor**, so the
   comparison is well-defined: `tauri-plugin-opener = "2"` (resolves to
   `2.5.3`) and `tauri-build = { version = "2" }` (resolves to `2.5.5`).
3. **A pnpm override forcing `@tauri-apps/api` tree-wide.** The four direct
   pins are **not sufficient on their own** — see "Why a direct pin is not
   enough" below.
4. **A repo-local gate** — `scripts/dev/check_tauri_version_axis.py` — that
   compares each `@tauri-apps/*` package's **resolved** version in
   `pnpm-lock.yaml` against its Rust crate's **resolved** version in
   `Cargo.lock`, and exits non-zero on a minor mismatch. It runs in CI as the
   `tauri npm/crate version axis` job in `.github/workflows/smoke.yml`.

### Why a direct pin is not enough

An independent review of this PR measured a defect in the first attempt: the
four direct pins left **`@tauri-apps/api@2.11.1` installed anyway**.

Every `@tauri-apps/plugin-*` package declares `@tauri-apps/api: ^2.8.0` (or
`^2.10.1`), so pinning the *direct* dependency does not change what the
*plugins* resolve. pnpm installed a second copy of the API package at
2.11.1 — the very minor that mismatches crate `tauri 2.10.2` — and the
plugins were the ones bundled with it:

```
$ pnpm why @tauri-apps/api
@tauri-apps/api@2.10.1
└── chess-coach@0.1.0 (dependencies)
@tauri-apps/api@2.11.1
├─┬ @tauri-apps/plugin-cli@2.4.1
├─┬ @tauri-apps/plugin-dialog@2.6.0
... (all ten plugins)
Found 2 versions of @tauri-apps/api
```

The CLI's own check cannot see this: it resolves versions with
`pnpm list --json --depth 0`, i.e. **direct dependencies only**.

The fix is an entry in the `overrides:` block of
`apps/desktop/pnpm-workspace.yaml` — the mechanism this repository already
uses for exactly this class of fix (FU-12 / FU-14 / FU-17 / FU-34):

```yaml
  "@tauri-apps/api": "2.10.1"
```

After regenerating the lockfile: `Found 1 version of @tauri-apps/api`.

### Why the gate is part of the fix, not a nicety

`git grep` over `apps/desktop`, `scripts` and `.github` finds **no**
version-mismatch check in the repository. The check that caught this is
host-side, inside the TAURI CLI. Without a repo-local gate, the next
lockfile regeneration recreates the same mismatch and **nothing in the
repository notices** — a constraint that lives in a tool's error path rather
than in an artifact.

Two rules the gate must follow, both learned from the failure:

- **Compare RESOLVED versions, not declared ranges.** `pnpm-lock.yaml`'s
  importer entries carry both (`specifier: ^2.10.1` and `version: 2.11.1`);
  the specifier is the intent, the resolved version is the fact.
  `Cargo.lock`'s `[[package]] version` entries are the resolved facts.
- **Map the npm package to its crate correctly.** `@tauri-apps/api` is the
  counterpart of the `tauri` **crate**; the CLI's own check named exactly
  four packages and excluded `@tauri-apps/cli`, which is the build TOOL
  rather than an API surface. A naive 1:1 name mapping over the whole
  `@tauri-apps/*` set produces false mismatches.

  (`@tauri-apps/cli` was already an exact pin — `2.10.0` — in the base tree,
  and this BBF leaves it alone: it has no Rust crate, so there is no minor
  to compare it against, and the CLI's own check excludes it. The **eleven**
  pins this BBF adds are the eleven packages that DO have a crate.)
- **Derive the package set from the lockfile, not from a fixed list.** A
  hardcoded mapping silently ignores a newly added plugin — and still
  reports "OK". The gate now reads the importer entries, so a plugin that
  lands without a crate mapping is a FAILURE rather than a silence.
- **Check the TRANSITIVE resolution too.** The importer entry is not the
  whole truth: what the plugins resolve is what gets bundled. The gate
  reads the lockfile's `snapshots:` section for exactly this.

The gate reports **20 pairs** (10 direct plugins, plus the 10 transitive
`@tauri-apps/api` resolutions the plugins carry). On the pre-fix tree it
fails with the four direct mismatches **and** the ten transitive ones.

## Part 2 — the script change

`apps/desktop/package.json`:

```diff
-    "build": "pnpm build:sidecar && tauri build --no-bundle",
+    "build": "pnpm build:sidecar && tauri build",
```

`bundle.active` is already `true` and `bundle.targets` is `"all"` — only the
flag suppresses bundling. An optional `build:bundle` script may be added for
CI ergonomics; it is not required.

On Windows, `targets: "all"` attempts **both** MSI and NSIS.

## Part 3 — the icon set: verify, do not rebuild

`bundle.icon` declares five paths; all five exist and are valid:

| path | magic bytes |
|---|---|
| `icons/32x32.png` | `89504e47` (PNG) |
| `icons/128x128.png` | `89504e47` (PNG) |
| `icons/128x128@2x.png` | `89504e47` (PNG) |
| `icons/icon.icns` | `69636e73` (ICNS) |
| `icons/icon.ico` | `00000100` (ICO) |

**This part is zero work.** The brief's *"ensure the icon set is complete"*
is already satisfied; the BBF verifies it and records the verification.

## Part 4 — the build machine, and the signing decision

### The bundler provisions its own toolchain

`tauri-bundler 2.8.0`'s `utils/http_utils.rs` downloads NSIS and WiX into
its own tools cache, with the URLs and SHA-256 digests embedded in the CLI
binary:

- `https://github.com/tauri-apps/binary-releases/releases/download/nsis-3.11/nsis-3.11.zip`
- `https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip`

overridable via `TAURI_BUNDLER_TOOLS_GITHUB_MIRROR` /
`..._MIRROR_TEMPLATE`. Verified on this host: an NSIS tree appeared in the
bundler's tools cache during a build run. The WiX payload includes
`candle.exe` and `light.exe`, so the MSI path is covered too.

**So an absent local WiX/NSIS install is NOT a blocker.** What the bundler
cannot provision is the **Rust toolchain and a linker** — MSVC — which is
present on the Windows build host.

### `esbuild` must be a declared dependency

`vite.config.ts` sets `minify: isDebug ? false : "esbuild"` for release
builds. `esbuild` was **not** a declared dependency: it is an **optional
peer** of `vite@8.3.5` (`peerDependenciesMeta: esbuild: { optional: true }`),
so pnpm's `autoInstallPeers: true` does not install it, and the lockfile's
`packages:` section had no `esbuild@...` entry at all. A release build
failed with `ERR_MODULE_NOT_FOUND: Cannot find package 'esbuild'`.

This BBF declares `esbuild` in `devDependencies` with the range vite asks
for (`^0.27.0 || ^0.28.0`).

### The signing decision

`bundle.createUpdaterArtifacts` is currently `"v1Compatible"`, which is what
introduces the `TAURI_SIGNING_PRIVATE_KEY` requirement. The schema default
is `false` (`tauri-utils`' `impl Default for Updater → Self::Bool(false)`).

**Set it to `false`.** There is no updater endpoint and nothing to sign
today; `"v1Compatible"` belongs with a release pipeline that produces signed
artifacts *and* an endpoint that serves them.

### The documented path

`infra/installer/windows/` already exists as a placeholder. This BBF records
the build-on-Windows-only path there: the prerequisites (MSVC; the
bundler-provisioned WiX/NSIS; `pnpm build:sidecar` before `tauri build`), and
the fact that the **installer** is the only artifact that needs Windows.

`BBF-Sidecar-smoke` stays **cross-platform** — the Phase 8 brief already
anticipates this (§4 step 4: *"Runs on the same CI matrix that smoke.yml
uses (so Ubuntu-only is fine for smoke, but real end-user validation is
manual on Windows)"*): spawn the built sidecar binary, poll
`/v1/system/health`, assert the descriptor.

## Part 5 — the updater startup fix

### The defect

`apps/desktop/src-tauri/src/main.rs` registers the updater plugin with `?`
inside `setup()`:

```rust
.plugin(tauri_plugin_updater::Builder::new().build())?;
```

`tauri-plugin-updater 2.10.0`'s `Config.pubkey: String` is **required** (no
`#[serde(default)]`). With no `plugins.updater` block in
`tauri.conf.json`, the config cannot be deserialised, the plugin's setup
fails, and the `?` propagates the error — **the app aborts at startup**.
This is a setup error propagated by `?`, not a Rust `panic!`.

It is pre-existing and independent of this BBF, but the BBF's deliverable is
a *working* installer, and an installer for an app that cannot start is not
a deliverable — so it is fixed here.

**This part cannot be a separate commit.** The `plugins.updater` block is a
**build prerequisite**, not an independent feature: the bundler reads the
Tauri config to assemble its settings, and with no `plugins.updater` block
it fails with

```
failed to build bundler settings: failed to get updater configuration: plugins > updater doesn't exist
```

So an earlier commit carrying only the part-1 version-axis fix would build
the frontend and the Rust release binary and then **fail at the bundling
step** — an intermediate commit whose `pnpm build` does not work, which is
worse than one commit that does. (An independent review flagged the
original brief's promise of "a separate commit in this PR" as
unfulfilled; the promise was wrong, not the code.)

### The fix: keep the updater (A1), do not remove it

The frontend **uses** the updater: `@tauri-apps/plugin-updater: ^2.10.0` is
a dependency, `routes/__root.tsx` imports `check` behind a live *"Check for
updates"* menu item whose action calls `check()` → `downloadAndInstall()` →
`relaunch()`, and `App.tsx` imports it too. Deleting it would be a **feature
removal from an upstream-derived shell** — the Phase 8 brief treats
en-croissant's *"interaction patterns and utilities"* as preservation-sensitive
(§3.1), so it would land under the licensing blocker rather than under build
system.

Two mechanics make A1 work today, both from the plugin's own source:

- `endpoints` is `#[serde(default)]`, so an empty list is accepted at
  startup — the app starts. But `UpdaterBuilder::build()` returns
  `Err(Error::EmptyEndpoints)` **before** `check()` is ever reached, so with
  no endpoint the check call *rejects* and the menu's "No updates available"
  branch is unreachable. The menu therefore shows an explicit **"Update
  checking is not available yet"** message rather than silently failing.
- The pubkey is parsed **lazily**: the only parse site is
  `verify_signature(&buffer, &self.signature, &self.config.pubkey)`
  (`updater.rs:712`), at update-download time. `build()`'s setup only clones
  the config. So a `plugins.updater` block carrying the public key
  initialises cleanly and the app starts.

**The change:**

1. A `plugins.updater` block in `tauri.conf.json` carrying the project's
   real public key. **The key was committed in
   `7a1d53533ded38de83fede054b2ba34a2a8af3eb`** — see the custody procedure below.
2. The try/catch that `routes/__root.tsx` lacks. `App.tsx` already wraps its
   `check()` in try/catch → `error("Failed to check for updates: …")`;
   `__root.tsx:117-128` has none, so a failing check is an **unhandled
   rejection from the menu today**.

### The key custody procedure

The updater's private half is **never produced, transported, transcribed, or
stored by the agent**. "The agent generates it and promises not to paste it"
is not the rule — a scoping run that ran `tauri signer generate --ci`
printed the private key to stdout, and that key is now in a chat transcript
and an on-disk session history. It is burned and must never be the
project's key.

The human generates the pair, on their own host, **outside the repository
tree**:

```
tauri signer generate --password <password> --write-keys <path>
```

- `--write-keys <path>` writes the **secret** to `<path>` and the **public
  key** to `<path>.pub`, and prints only the two **paths**.
- **Without `--write-keys` the CLI prints the private key to stdout.** Never
  use the bare form.
- `save_keypair` refuses to overwrite an existing secret unless `--force`.
  Do not pass it.
- `--ci` / `CI=1` makes the password optional **with a warning**. Prefer an
  explicit password.
- **The CLI does not harden the secret's permissions** — `create_file` is a
  plain `File::create` with no `set_permissions`, so the secret lands with
  the process umask. On POSIX: `chmod 600 <path>`, then confirm with `ls -l`.
- Generate outside the tree: the repo ignores `*.key`, `data/secrets/*` and
  `secrets.env`, but **not** a suffix-less `tauri-updater-key`. Confirm with
  `git check-ignore -v <path>`.
- **Only the contents of `<path>.pub` come to the agent.**

## Verification

| Gate | Result |
|---|---|
| `pnpm install --no-frozen-lockfile` | the four pins resolve; the lockfile's resolved minors equal the crates' |
| `scripts/dev/check_tauri_version_axis.py` | **exit 0** — 20 pairs share a minor; **exit 1** on the pre-fix lockfile, naming the four direct mismatches AND the ten transitive `@tauri-apps/api` resolutions |
| `pnpm why @tauri-apps/api` | **Found 1 version** — the tree-wide override holds |
| `tauri build` (no `--no-bundle`) | **exit 0** — `Finished 2 bundles`: `Chess Coach_0.1.0_x64_en-US.msi` (69,468,160 B) and `Chess Coach_0.1.0_x64-setup.exe` (65,884,989 B) — both measured from the **committed head** by the real `pnpm build` script (`build:sidecar && tauri build`), with the bundle directory deleted first so nothing was stale |

**The artifact hashes.** A *size* cannot evidence that different bytes were
embedded — the MSI is the same size as the placeholder-keyed build (cab
padding absorbs the difference). These digests can:

| Artifact | Bytes | sha256 |
|---|---|---|
| `Chess Coach_0.1.0_x64_en-US.msi` | 69,468,160 | `7d3b765337d019635cc36964a6ca966a083b4b1986d75c17ca7e985ba7e135a0` |
| `Chess Coach_0.1.0_x64-setup.exe` | 65,884,989 | `04b464bbb190a7935afff244424c07fe67d7e52dfb46d1648becbbe6278d6eda` |
| `chess-coach.exe` (the app binary) | 36,039,680 | `902a412053cd2f68879749188c311e73790ccfb0cfeb30c1178592b935a61d5b` |

The app binary is the one that carries the key. Checked directly against it:
the **real** public key's base64 is present, and the **placeholder** string
is **absent**.

The MSI's own copy of `chess-coach.exe` was extracted with `msiexec /a` and
checked the same way: the real key is present and the placeholder is absent.
Its sha256 differs from the app binary's above
(`a32383460dc046e88918834012be24f7122957f9d1572f20bb9158c77446334e`) — the
MSI's copy is cab-recompressed, so the bytes differ while the *content*
carries the same key. That is why the MSI's **size** is unchanged from the
placeholder-keyed build while its **bytes** are not.
| the Rust release compile | exit 0 — `Finished release profile in 5m 34s`, `Built application at .../target/release/chess-coach.exe` |
| the frontend release build | `✓ built in 25.78s` — 9708 modules, 4,876.48 kB |
| `cargo check --offline` | exit 0 |
| `cargo test --offline sidecar` | exit 0 — 9 tests |
| `pnpm lint:ci` | exit 0 (81 pre-existing warnings, 0 errors; the i18n keygate reports 548 keys) |
| `pnpm test` | exit 0 — 7 files, 44 tests |
| `pnpm build:sidecar` | exit 0 — the payload written to the manifest dir |
| `verify_commit_refs.py` | exit 0 |
| `verify_bbf_flip_rules.py` | exit 0 |
| `git diff --check` | exit 0 |

### The three pre-existing blockers this BBF had to clear first

The brief's "single-line change" turned out to be four findings, because
`pnpm build` was blocked by several independent defects stacked in front of
the same command. Each was found by RUNNING the build after fixing the
previous one.

1. **The npm ↔ crate version axis** (part 1) — pre-existing since
   2026-08-05.
2. **`esbuild` was never declared.** `vite.config.ts` sets
   `minify: "esbuild"` for release builds, but esbuild is an **optional
   peer** of vite — pnpm does not install optional peers, and the lockfile
   had no `esbuild` entry. In a release build `pnpm build-vite` failed with
   `ERR_MODULE_NOT_FOUND: Cannot find package 'esbuild'`. Fixed by declaring
   it in `devDependencies`.
   **Why it was never caught:** CI runs `pnpm lint:ci` and `pnpm test` but
   never a release-mode frontend build, and `pnpm build` was already blocked
   by (1) — so nobody reached it.
3. **The updater plugin was registered with no config** (part 5) — the
   bundler failed with `failed to get updater configuration: plugins >
   updater doesn't exist`.

### A trap for anyone reproducing the build

`vite.config.ts` picks its target from the environment:

```ts
target: process.env.TAURI_ENV_PLATFORM == "windows" ? "chrome105" : "safari13"
```

Run `pnpm build-vite` **by hand** and `TAURI_ENV_PLATFORM` is unset, so the
target falls back to `safari13` — and esbuild's minifier cannot downlevel
destructuring to that target, so the build fails with 3181 transform errors
(`Transforming destructuring to the configured target environment ("safari13"
+ 2 overrides) is not supported yet`). Inside a real `tauri build` the
variable IS set, the target is `chrome105`, and the build succeeds in ~25s.

**Reproduce a build the way the build system invokes it.**

## Known limitations

- **The Rust side still has no CI coverage.** No workflow runs `cargo build`,
  `cargo check` or `tauri build`. A Rust change therefore ships unverified by
  CI as the tree stands. Part 1 deliberately fixes the JS side for this
  reason. A CI job belongs in a follow-up.
  **Correction (2026-12-08, doc-drift fix-up):** the follow-up landed — the
  `Rust installer build (both installers)` job in `.github/workflows/smoke.yml`
  runs the repository's own `pnpm build` on a `windows-latest` runner and
  asserts that BOTH installers (the MSI and the NSIS setup executable) were
  produced. The original text is preserved above as the historical
  statement of what was true when this BBF shipped.
- **The version-axis gate covers the JS side only.** It is wired into CI
  (`tauri npm/crate version axis`), but it compares lockfiles — it does not
  compile the Rust side, so it cannot catch a Rust-side version change the
  npm side does not follow.
  **Correction (2026-12-08, doc-drift fix-up):** the two statements are now
  split. The `tauri npm/crate version axis` gate STILL compares lockfiles
  only — it is unchanged and still cannot catch a Rust-side version change
  the npm side does not follow. What now covers the Rust side is the
  separate `Rust installer build (both installers)` job, which compiles and
  bundles. Both are needed: the first is cheap and catches a version
  divergence; the second proves the Rust side builds at all.
- **The installer build is Windows-only.** Verified on the Windows build
  host; the bundler provisions WiX/NSIS itself, so the prerequisites are
  MSVC and the sidecar build.
- **The updater has no endpoint.** With `endpoints` empty the check call
  rejects with `EmptyEndpoints`, and the menu says so explicitly. That is
  the correct state until a release pipeline and an endpoint exist.
- **The updater's public key is now committed.** The keypair was generated by
  the human, on their own host, outside the repository tree; only the
  **public** half reached the repository (minisign key id `8174BDF9C506`).
  The **private** half never entered the repository, the agent's transcript,
  or any commit. The tracked tree was scanned for the secret's own bytes and
  for the header markers such a key carries; **no secret key material is
  present in the tree**.
- **The installers built with the placeholder must not be distributed.** The
  code is fine — the placeholder cannot abort startup, since the pubkey is
  parsed lazily — but a binary built with it *embeds* the placeholder.
  **The re-run has been done** (see the hashes below): the artifacts now on
  disk carry the real key. The placeholder-keyed pair was deleted before
  that rebuild, so only the keyed artifacts exist.

## Provenance

Every figure in this brief was measured against a named tree, the npm and
crates.io registries, and the crate sources named in `Cargo.lock`
(`tauri-utils 2.8.2`, `tauri-plugin-updater 2.10.0`, `tauri-plugin-fs 2.4.5`,
`tauri-build 2.5.5`) — not against a summary. There are **two** measurement
trees, and each figure comes from the one named beside it:

| Figures | Measured against |
|---|---|
| the version-axis analysis, the pin targets, the crate versions | the pre-change base `ce9c9f903705bafa11d83b2312f1082bc95fabfc` |
| the installer sizes and hashes, the embed check | the **keyed** tree, after the real public key was committed (PR #218) |
