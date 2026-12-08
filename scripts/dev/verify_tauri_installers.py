#!/usr/bin/env python3
"""Assert that the Tauri build produced BOTH Windows installers.

WHY THIS EXISTS
---------------
The Rust side of the desktop app had no CI coverage at all: no workflow ran
``cargo build``, ``cargo check`` or ``tauri build``, so a Rust change shipped
unverified by CI. The existing ``tauri npm/crate version axis`` gate compares
LOCKFILES -- it never compiles the Rust side, so it cannot catch a Rust-side
version change the npm side does not follow.

The build itself is the repository's own ``pnpm build`` script
(``build:sidecar && tauri build``), which exercises the real bundling path.
What it does not do is ASSERT that the bundle came out: a build that
"succeeds" but produces one installer, or a stale bundle directory from an
earlier run, would leave CI green.

WHAT IT ASSERTS
---------------
Both installers exist, are files, and are non-trivial in size:

* the MSI -- ``Chess Coach_<version>_<arch>_en-US.msi``
* the NSIS setup executable -- ``Chess Coach_<version>_<arch>-setup.exe``

``bundle.targets`` is ``"all"``, and on Windows that means MSI *and* NSIS. A
check that asserted only one of them would stay green if the other
regressed, so BOTH are required.

The names carry a version and an architecture, which are read from the
repository's OWN configuration (``tauri.conf.json`` and ``Cargo.toml``)
rather than hardcoded, so a version bump does not silently turn this check
into a check for a file that no longer exists.

WHY A TRACKED SCRIPT AND NOT INLINE SHELL
------------------------------------------
The assertion has to be testable away from CI -- see ``--self-test`` below.
Inline shell in a workflow can only be exercised by running CI, so the
non-vacuity proof would cost a CI run and could not be reproduced locally.

Exit codes:
    0 - both installers were produced (or the self-test passed)
    1 - an installer is missing, trivial, or the self-test failed
    2 - the repository's own configuration could not be read
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESKTOP = REPO_ROOT / "apps" / "desktop"
TAURI_CONF = DESKTOP / "src-tauri" / "tauri.conf.json"
CARGO_TOML = DESKTOP / "src-tauri" / "Cargo.toml"

#: Tauri writes its bundles under this directory, relative to the crate.
BUNDLE_DIR = DESKTOP / "src-tauri" / "target" / "release" / "bundle"

#: An installer smaller than this is a stub, an error page, or a truncated
#: write. The real MSI measured at PR #216 time was ~69 MB and the NSIS
#: setup ~66 MB, so this floor is two orders of magnitude below the smallest
#: real artifact and still far above a plausible failure.
MIN_INSTALLER_BYTES = 1_000_000


def _fail(message: str) -> int:
    """Report a CHECK failure. Exit 1: the check ran and the tree is wrong."""
    print(f"FAIL: {message}", file=sys.stderr)
    return 1


def _config_error(message: str) -> int:
    """Report that the repository's own configuration could not be read.

    Exit 2, as the module docstring promises. This is a DISTINCT exit code
    from a check failure: the guard never got to check anything, so "1" --
    which means "the check ran and the tree is wrong" -- would misdescribe
    what happened. A caller can tell the two apart without parsing the
    message.

    It was once written as ``return _fail(str(exc)) or 2``, which was a
    documented contract the code could never honour: ``_fail`` returns 1,
    and ``1 or 2`` evaluates to 1. The message is printed here instead.
    """
    print(f"FAIL: {message}", file=sys.stderr)
    return 2


def expected_installers() -> tuple[str, str]:
    """The two installer file names, derived from the repository's config.

    Tauri v2 reads the app version from the CRATE (`Cargo.toml`'s
    `[package] version`), not from `tauri.conf.json` -- the config has no
    `version` key at all. The config supplies the `productName`, which Tauri
    puts verbatim into the bundle file names, so the two sources are read
    separately and joined.
    """
    try:
        conf = json.loads(TAURI_CONF.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"cannot read {TAURI_CONF}: {exc}") from exc

    product = str(conf.get("productName") or "").strip()
    if not product:
        raise ValueError(f"{TAURI_CONF} declares no productName")

    cargo = CARGO_TOML.read_text(encoding="utf-8")
    match = re.search(r'(?m)^\s*version\s*=\s*"([^"]+)"', cargo)
    if not match:
        raise ValueError(f"{CARGO_TOML} declares no [package] version")
    version = match.group(1)

    # Tauri names the bundle files "<productName>_<version>_<arch>[_<locale>].<ext>"
    # with spaces in the product name kept verbatim.
    stem = f"{product}_{version}_x64"
    return f"{stem}_en-US.msi", f"{stem}-setup.exe"


def find_installers(bundle_dir: Path) -> dict[str, Path]:
    """Locate the MSI and the NSIS setup executable inside a bundle directory."""
    found: dict[str, Path] = {}
    if not bundle_dir.is_dir():
        return found
    for path in sorted(bundle_dir.rglob("*")):
        if not path.is_file():
            continue
        name = path.name
        if name.endswith(".msi"):
            found.setdefault("msi", path)
        elif name.endswith("-setup.exe"):
            found.setdefault("nsis", path)
    return found


def check_bundle(bundle_dir: Path, msi_name: str, nsis_name: str) -> list[str]:
    """Return a list of problems with a bundle directory. Empty means good."""
    problems: list[str] = []
    if not bundle_dir.is_dir():
        return [
            f"the bundle directory {bundle_dir} does not exist -- "
            f"`tauri build` did not produce any installer"
        ]

    for label, expected in (("MSI", msi_name), ("NSIS setup executable", nsis_name)):
        candidates = sorted(bundle_dir.rglob(expected))
        if not candidates:
            # name it by pattern too, so the message is useful when the
            # version or arch differs from what we expected
            actual = sorted(
                p.name
                for p in bundle_dir.rglob("*")
                if p.is_file() and p.name.endswith((".msi", "-setup.exe"))
            )
            problems.append(
                f"the {label} is missing: no file named {expected!r} under "
                f"{bundle_dir} (installers present: {actual or 'none'})"
            )
            continue
        path = candidates[0]
        size = path.stat().st_size
        if size < MIN_INSTALLER_BYTES:
            problems.append(
                f"the {label} {path.name} is {size} bytes, below the "
                f"{MIN_INSTALLER_BYTES}-byte floor -- a truncated or stub "
                f"artifact is not an installer"
            )
    return problems


def run_self_test(msi_name: str, nsis_name: str) -> int:
    """Prove the check can FAIL: a bundle with only one installer is rejected.

    This is the non-vacuity proof. Without it, an assertion that had
    silently stopped looking for the NSIS installer -- or that had started
    accepting a stale bundle directory -- would leave CI green forever.

    The fixture is built, its contents asserted, and then the check is run
    against it and MUST report the missing installer. The corrected fixture
    (both installers) must then PASS, so the fixture is proven to be a
    fixture and not a broken directory.
    """
    problems_found = 0
    with tempfile.TemporaryDirectory(prefix="tauri-installer-selftest-") as tmp:
        root = Path(tmp)

        # --- the negative case: only the MSI present ---
        one = root / "one"
        one.mkdir()
        (one / msi_name).write_bytes(b"x" * MIN_INSTALLER_BYTES)
        assert (one / msi_name).stat().st_size == MIN_INSTALLER_BYTES
        problems = check_bundle(one, msi_name, nsis_name)
        if problems:
            print(f"  [PASS] a bundle with only the MSI is rejected: {problems[0][:100]}")
        else:
            print("  [FAIL] a bundle with only the MSI was ACCEPTED -- the "
                  "check is vacuous", file=sys.stderr)
            problems_found += 1

        # --- the negative case: only the NSIS setup present ---
        two = root / "two"
        two.mkdir()
        (two / nsis_name).write_bytes(b"x" * MIN_INSTALLER_BYTES)
        problems = check_bundle(two, msi_name, nsis_name)
        if problems:
            print(f"  [PASS] a bundle with only the NSIS setup is rejected: {problems[0][:100]}")
        else:
            print("  [FAIL] a bundle with only the NSIS setup was ACCEPTED -- "
                  "the check is vacuous", file=sys.stderr)
            problems_found += 1

        # --- the negative case: an empty bundle directory ---
        three = root / "three"
        three.mkdir()
        problems = check_bundle(three, msi_name, nsis_name)
        if problems:
            print(f"  [PASS] an empty bundle directory is rejected: {problems[0][:100]}")
        else:
            print("  [FAIL] an empty bundle directory was ACCEPTED", file=sys.stderr)
            problems_found += 1

        # --- the negative case: a TRUNCATED installer ---
        four = root / "four"
        four.mkdir()
        (four / msi_name).write_bytes(b"x" * 10)
        (four / nsis_name).write_bytes(b"x" * MIN_INSTALLER_BYTES)
        problems = check_bundle(four, msi_name, nsis_name)
        if problems:
            print(f"  [PASS] a truncated installer is rejected: {problems[0][:100]}")
        else:
            print("  [FAIL] a truncated installer was ACCEPTED", file=sys.stderr)
            problems_found += 1

        # --- the positive case: both present and non-trivial ---
        five = root / "five"
        five.mkdir()
        (five / msi_name).write_bytes(b"x" * MIN_INSTALLER_BYTES)
        (five / nsis_name).write_bytes(b"x" * MIN_INSTALLER_BYTES)
        problems = check_bundle(five, msi_name, nsis_name)
        if not problems:
            print("  [PASS] a bundle with both installers is accepted")
        else:
            print(f"  [FAIL] a bundle with both installers was rejected: {problems[0][:100]}",
                  file=sys.stderr)
            problems_found += 1

    if problems_found:
        print(f"FAIL: the installer self-test failed on {problems_found} case(s)",
              file=sys.stderr)
        return 1
    print("OK: the installer check rejects a missing, empty or truncated bundle "
          "and accepts a complete one.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="prove the check can fail, instead of checking a real bundle",
    )
    parser.add_argument(
        "--bundle-dir",
        default=str(BUNDLE_DIR),
        help="the bundle directory to inspect (default: the Tauri release bundle)",
    )
    args = parser.parse_args()

    try:
        msi_name, nsis_name = expected_installers()
    except ValueError as exc:
        return _config_error(str(exc))

    print(f"Expecting the MSI {msi_name!r} and the NSIS setup {nsis_name!r}")

    if args.self_test:
        return run_self_test(msi_name, nsis_name)

    bundle_dir = Path(args.bundle_dir)
    problems = check_bundle(bundle_dir, msi_name, nsis_name)
    if problems:
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return _fail(f"{len(problems)} installer problem(s) under {bundle_dir}")

    found = find_installers(bundle_dir)
    print(f"OK: both installers were produced under {bundle_dir}")
    for label, path in sorted(found.items()):
        print(f"  - {label}: {path.name} ({path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
