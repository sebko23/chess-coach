#!/usr/bin/env python3
"""Assert that the Tauri npm packages and the Rust crates share a minor version.

The Tauri CLI refuses to build when an installed ``@tauri-apps/*`` npm
package's minor version differs from the corresponding Rust crate's minor
version ("Found version mismatched Tauri packages"). That check lives in the
CLI, i.e. it runs only on a developer's machine, and it fires BEFORE the
bundling step -- so ``--no-bundle`` does not skip it and a caret range
(``^2.10.1`` admits any ``2.x``) can drift the lockfile a minor ahead of the
crates without anything in the repository noticing.

This script is the repo-local half of that invariant. It compares the
RESOLVED versions -- the lockfile's ``version:`` entries and the
``Cargo.lock`` ``[[package]] version`` entries -- because those are the
facts, while the declared ranges are only the intent.

Two things it checks that the CLI's own check cannot:

1.  It checks EVERY ``@tauri-apps/plugin-*`` package present in the lockfile,
    not a hand-maintained list, so a newly added plugin cannot be silently
    skipped.

2.  It checks the TRANSITIVE resolution of ``@tauri-apps/api``. The CLI
    resolves versions with ``pnpm list --json --depth 0``, i.e. DIRECT
    dependencies only, so it cannot see that the plugins resolve their own
    copy of ``@tauri-apps/api``. A direct pin alone does not fix that: every
    plugin declares ``@tauri-apps/api: ^2.8.0``, so pnpm resolves a SECOND
    copy at a newer minor and the plugins are the ones bundled with it. That
    is what the ``"@tauri-apps/api"`` override in ``pnpm-workspace.yaml``
    prevents, and what this check enforces.

Exit codes:
    0 - every comparable pair is on the same minor version
    1 - at least one pair is on a different minor version
    2 - the check could not run (a file is missing or unparseable)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PNPM_LOCK = REPO_ROOT / "apps" / "desktop" / "pnpm-lock.yaml"
CARGO_LOCK = REPO_ROOT / "apps" / "desktop" / "src-tauri" / "Cargo.lock"

#: The npm package that fronts each Rust crate.
#:
#: ``@tauri-apps/api`` is the JS counterpart of the ``tauri`` CRATE, and
#: ``@tauri-apps/cli`` is the build TOOL rather than an API surface -- the
#: CLI's own check excludes it, and so does this one. A naive 1:1 mapping
#: over the whole ``@tauri-apps/*`` set produces false mismatches.
NPM_TO_CRATE = {
    "@tauri-apps/api": "tauri",
    "@tauri-apps/plugin-cli": "tauri-plugin-cli",
    "@tauri-apps/plugin-dialog": "tauri-plugin-dialog",
    "@tauri-apps/plugin-fs": "tauri-plugin-fs",
    "@tauri-apps/plugin-http": "tauri-plugin-http",
    "@tauri-apps/plugin-log": "tauri-plugin-log",
    "@tauri-apps/plugin-opener": "tauri-plugin-opener",
    "@tauri-apps/plugin-os": "tauri-plugin-os",
    "@tauri-apps/plugin-process": "tauri-plugin-process",
    "@tauri-apps/plugin-updater": "tauri-plugin-updater",
    "@tauri-apps/plugin-window-state": "tauri-plugin-window-state",
}


def minor(version: str) -> str:
    """Return the ``major.minor`` prefix of a version string."""
    parts = version.split(".")
    if len(parts) < 2:
        return version
    return f"{parts[0]}.{parts[1]}"


def _importer_block(text: str) -> str:
    """Return the ``importers:`` section of a pnpm lockfile.

    The importer entries carry both the declared range (``specifier:``) and
    the version that actually resolved (``version:``); only the latter is a
    fact about the tree. The section is bounded so that a ``version:`` line
    belonging to some other part of the file can never be read as an
    importer's resolved version.
    """
    start = text.find("\nimporters:")
    if start < 0:
        return ""
    end = text.find("\npackages:", start)
    if end < 0:
        end = len(text)
    return text[start:end]


def pnpm_resolved_versions(text: str) -> dict[str, str]:
    """Read the resolved DIRECT npm versions from ``pnpm-lock.yaml``."""
    versions: dict[str, str] = {}
    pattern = re.compile(
        r"'(@tauri-apps/[a-z-]+)':\s*\n\s+specifier:[^\n]*\n\s+version:\s*([0-9][^\s]*)"
    )
    for match in pattern.finditer(_importer_block(text)):
        versions[match.group(1)] = match.group(2)
    return versions


def pnpm_plugin_api_versions(text: str) -> dict[str, str]:
    """Read the ``@tauri-apps/api`` version each PLUGIN resolves.

    A pnpm lockfile's ``snapshots:`` section records what each resolved
    package actually depends on. This is the transitive resolution the
    CLI's ``pnpm list --depth 0`` cannot see.
    """
    versions: dict[str, str] = {}
    start = text.find("\nsnapshots:")
    if start < 0:
        return versions
    section = text[start:]
    pattern = re.compile(
        r"^  '(@tauri-apps/plugin-[a-z-]+)@[^']*':\n(?:.*?\n)*?"
        r"\s+'@tauri-apps/api':\s*([0-9][^\s]*)",
        re.MULTILINE,
    )
    for match in pattern.finditer(section):
        versions[match.group(1)] = match.group(2)
    return versions


def cargo_resolved_versions(text: str) -> dict[str, str]:
    """Read the resolved crate versions from ``Cargo.lock``."""
    versions: dict[str, str] = {}
    pattern = re.compile(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"')
    for match in pattern.finditer(text):
        versions[match.group(1)] = match.group(2)
    return versions


def main() -> int:
    for path in (PNPM_LOCK, CARGO_LOCK):
        if not path.is_file():
            print(f"FAIL: {path} does not exist", file=sys.stderr)
            return 2

    lock_text = PNPM_LOCK.read_text(encoding="utf-8")
    npm = pnpm_resolved_versions(lock_text)
    crates = cargo_resolved_versions(CARGO_LOCK.read_text(encoding="utf-8"))
    if not npm or not crates:
        print("FAIL: could not parse the lockfiles", file=sys.stderr)
        return 2

    mismatched: list[str] = []
    checked = 0

    # 1. Every @tauri-apps/plugin-* in the lockfile must have a Rust crate
    #    counterpart, and the two must share a minor. Deriving the set from
    #    the lockfile (rather than a fixed list) means a newly added plugin
    #    is covered the moment it lands.
    for npm_name in sorted(n for n in npm if n.startswith("@tauri-apps/plugin-")):
        crate = NPM_TO_CRATE.get(npm_name)
        if crate is None:
            # A plugin with no mapping: the mapping is the thing that needs
            # updating, so surface it rather than skipping it silently.
            mismatched.append(
                f"  {npm_name} has no Rust-crate mapping in NPM_TO_CRATE "
                f"(add it to scripts/dev/check_tauri_version_axis.py)"
            )
            continue
        crate_version = crates.get(crate)
        if crate_version is None:
            mismatched.append(
                f"  {npm_name} (npm) has no crate {crate} in Cargo.lock"
            )
            continue
        checked += 1
        if minor(npm[npm_name]) != minor(crate_version):
            mismatched.append(
                f"  {npm_name} {npm[npm_name]} (npm) != {crate} "
                f"{crate_version} (crate)"
            )

    # 2. The @tauri-apps/api that the PLUGINS resolve must also match the
    #    `tauri` crate's minor. The CLI's own check cannot see this.
    api_crate = crates.get("tauri")
    plugin_api = pnpm_plugin_api_versions(lock_text)
    if api_crate is not None:
        for plugin, api_version in sorted(plugin_api.items()):
            checked += 1
            if minor(api_version) != minor(api_crate):
                mismatched.append(
                    f"  {plugin} resolves @tauri-apps/api {api_version} "
                    f"!= tauri {api_crate} (crate) -- pin it tree-wide with a "
                    f"pnpm override"
                )

    if mismatched:
        print(
            "FAIL: the Tauri npm packages and the Rust crates are on different "
            "minor versions:",
            file=sys.stderr,
        )
        for line in mismatched:
            print(line, file=sys.stderr)
        print(
            "\nThe Tauri CLI refuses to build on a minor mismatch, and the "
            "check runs before bundling. Pin the npm package to the crate's "
            "minor and regenerate the lockfile. If the mismatch is a "
            "transitive @tauri-apps/api, add a pnpm override.",
            file=sys.stderr,
        )
        return 1

    print(f"OK: {checked} Tauri npm/crate pairs share a minor version.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
