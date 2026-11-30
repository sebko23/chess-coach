#!/usr/bin/env node
// Build the Python gateway sidecar into the Tauri `externalBin` layout.
//
// Tauri v2 resolves a `bundle.externalBin` pattern against the CARGO MANIFEST
// directory, so the payload belongs at:
//   apps/desktop/src-tauri/<name>-<target-triple>[.exe]
// The PyInstaller spec produces `chess-coach-gateway` (see
// services/chess_coach/gateway/chess-coach-gateway.spec), so this script
// builds it and copies it under the triple-suffixed name Tauri looks for.
//
// WHY A SEPARATE SCRIPT
// The desktop app's `build` script is `tauri build --no-bundle`. Tauri's
// `beforeBuildCommand` runs BEFORE the Rust build, and the sidecar must be
// present when the bundle is assembled — so the build order is
// sidecar-then-tauri, and this script owns the sidecar half.
//
// WHAT IT DOES NOT DO
// It does not fail when PyInstaller is unavailable: a developer without a
// Python toolchain still gets a working dev build, and the desktop app can
// still talk to a backend started by other means (protocol §1.5).
//
// Pass --strict to make a missing sidecar fatal. NOTE: no CI workflow
// currently invokes this script — the workflows in .github/workflows run
// Python and JS only, and none of them build Rust. The Rust side of this
// feature therefore ships unverified by CI.
//
// Usage:
//   node scripts/build-sidecar.mjs [--strict]

import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const DESKTOP = resolve(HERE, "..");
const REPO_ROOT = resolve(DESKTOP, "..", "..");

const SPEC = join(REPO_ROOT, "services", "chess_coach", "gateway", "chess-coach-gateway.spec");
// Tauri v2 resolves `bundle.externalBin` patterns against the CARGO MANIFEST
// directory (apps/desktop/src-tauri/), not a "binaries/" subdirectory — see
// tauri-build's `copy_binaries`, which reads the pattern relative to the
// manifest dir and copies it next to the app executable.
const BIN_DIR = join(DESKTOP, "src-tauri");
const NAME = "chess-coach-gateway";

const STRICT = process.argv.includes("--strict");

/**
 * The Rust target triple, as Tauri names the `externalBin` payload.
 *
 * Tauri resolves the target through cargo, so the authoritative value is
 * whatever cargo is actually building — not a guess from `process.platform`.
 * A hardcoded map gets a musl target wrong (`unknown-linux-gnu` vs
 * `unknown-linux-musl`), and the mismatch then surfaces as cargo's opaque
 * "resource path ... doesn't exist".
 *
 * Tauri's own build script emits the resolved triple as
 * `cargo:rustc-env=TAURI_ENV_TARGET_TRIPLE=<triple>`, which cargo records in
 * the build script's output file. Reading it back means the payload is named
 * exactly as the Rust side's `env!("TAURI_ENV_TARGET_TRIPLE")` sees it.
 */
function targetTriple() {
  // The build script output lives at target/<triple>/debug/build/<pkg>-<hash>/output
  // on a cross build, and at target/debug/build/<pkg>-<hash>/output on a native one.
  const roots = [join(DESKTOP, "src-tauri", "target")];
  for (const root of roots) {
    let entries;
    try {
      entries = readdirSync(root, { withFileTypes: true });
    } catch {
      continue;
    }
    const buildDirs = [];
    for (const entry of entries) {
      if (!entry.isDirectory()) continue;
      const nested = join(root, entry.name, "debug", "build");
      try {
        for (const pkg of readdirSync(nested, { withFileTypes: true })) {
          if (!pkg.isDirectory()) continue;
          const out = join(nested, pkg.name, "output");
          if (existsSync(out)) buildDirs.push(out);
        }
      } catch {
        // this directory is not a cross-target layout
      }
      const native = join(root, "debug", "build");
      try {
        for (const pkg of readdirSync(native, { withFileTypes: true })) {
          if (!pkg.isDirectory()) continue;
          const out = join(native, pkg.name, "output");
          if (existsSync(out)) buildDirs.push(out);
        }
      } catch {
        // no native build output yet
      }
    }
    for (const out of buildDirs) {
      try {
        const contents = readFileSync(out, "utf8");
        const match = contents.match(/TAURI_ENV_TARGET_TRIPLE=([^\r\n]+)/);
        if (match) return match[1].trim();
      } catch {
        // unreadable output file — try the next one
      }
    }
  }
  // Fallback: the host triple, which is correct for a native build.
  const arch = process.arch === "arm64" ? "aarch64" : "x86_64";
  if (process.platform === "win32") return `${arch}-pc-windows-msvc`;
  if (process.platform === "darwin") return `${arch}-apple-darwin`;
  return `${arch}-unknown-linux-gnu`;
}

/** The built sidecar's file name, including the platform executable suffix. */
function sidecarFileName() {
  return process.platform === "win32" ? `${NAME}.exe` : NAME;
}

/** The name Tauri expects for the `externalBin` payload. */
function tauriFileName() {
  const ext = process.platform === "win32" ? ".exe" : "";
  return `${NAME}-${targetTriple()}${ext}`;
}

function log(message) {
  console.log(`[build-sidecar] ${message}`);
}

/**
 * A Python interpreter with PyInstaller, or null if there is none.
 *
 * The repo's own virtualenv is tried FIRST: a developer who installed
 * PyInstaller into it (or a CI job that did) should get that interpreter, not
 * whatever `python` happens to resolve to on PATH — which on many machines is
 * a system or toolchain-managed Python without PyInstaller.
 */
function pyinstallerAvailable() {
  const candidates = [
    join(REPO_ROOT, ".venv", "Scripts", "python.exe"),
    join(REPO_ROOT, ".venv", "bin", "python"),
    join(REPO_ROOT, ".venv", "bin", "python3"),
    "python",
    "python3",
    "py",
  ];
  for (const candidate of candidates) {
    try {
      execFileSync(candidate, ["-c", "import PyInstaller"], { stdio: "ignore" });
      return candidate;
    } catch {
      // try the next candidate
    }
  }
  return null;
}

function main() {
  const tauriName = tauriFileName();
  const dest = join(BIN_DIR, tauriName);

  if (!existsSync(SPEC)) {
    throw new Error(`the PyInstaller spec is missing: ${SPEC}`);
  }

  const python = pyinstallerAvailable();
  if (!python) {
    const message =
      "PyInstaller is not available in this interpreter — the sidecar was not built. " +
      "Install it with 'pip install pyinstaller', or run the build on a machine with the Python toolchain.";
    if (STRICT) throw new Error(message);
    log(`SKIPPED: ${message}`);
    return;
  }

  // Build into a scratch directory so the repo tree stays clean.
  //
  // The previous run's output is cleared, but a failure to clear it must not
  // abort the build: on Windows a freshly-built executable can still be
  // transiently locked, and the build below writes into the same directory
  // anyway (PyInstaller replaces what it finds).
  const outDir = join(DESKTOP, "node_modules", ".cache", "sidecar-build");
  try {
    rmSync(outDir, { recursive: true, force: true });
  } catch {
    log("could not clear the previous build directory; continuing");
  }
  mkdirSync(outDir, { recursive: true });

  log(`building the sidecar with ${python} (this takes a minute)...`);
  // PyInstaller's output is CAPTURED rather than inherited.
  //
  // PyInstaller runs its hook analysis in an isolated subprocess that writes
  // back to the parent over a pipe. When the parent's stdio is inherited from
  // a non-tty context (a CI runner's redirected output, a build harness), that
  // inherited handle is not a valid pipe for the child, and the isolated
  // child dies with `OSError: [Errno 22] Invalid argument` while flushing —
  // which aborts the whole build with an opaque traceback. Giving the child
  // its own pipe avoids the problem, and the captured output is forwarded so
  // the build log still shows what happened.
  const result = spawnSync(
    python,
    [
      "-m",
      "PyInstaller",
      "--clean",
      "--noconfirm",
      "--distpath",
      join(outDir, "dist"),
      "--workpath",
      join(outDir, "build"),
      SPEC,
    ],
    { cwd: REPO_ROOT, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 },
  );
  if (result.stdout) process.stdout.write(result.stdout);
  if (result.stderr) process.stderr.write(result.stderr);
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`the PyInstaller build failed with exit code ${result.status}`);
  }

  const built = join(outDir, "dist", sidecarFileName());
  if (!existsSync(built)) {
    throw new Error(`the PyInstaller build did not produce ${built}`);
  }

  mkdirSync(BIN_DIR, { recursive: true });
  copyFileSync(built, dest);
  log(`wrote ${dest}`);
}

try {
  main();
} catch (error) {
  console.error(`[build-sidecar] FAILED: ${error instanceof Error ? error.message : error}`);
  process.exit(1);
}
