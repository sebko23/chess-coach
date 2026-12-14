#!/usr/bin/env python3
"""Verify that the desktop app ships NO auto-updater surface (FU-55).

FU-55's decision (2026-12-14, the owner's "go") is Option A: updates are
**out of band**. The GUI does not check for updates, does not offer an update
menu entry, does not register the updater plugin, and does not hold the updater
capability. This script asserts that, so the surface cannot silently come back.

A gate that has only ever said OK is not evidence that it can fail. The
``--self-test`` below points the SAME check functions at broken fixtures and
asserts they are rejected - not a restatement of them.

DELIBERATELY NOT CHECKED

* The dependency *declarations* (``@tauri-apps/plugin-updater`` in
  ``apps/desktop/package.json`` and ``tauri-plugin-updater`` in
  ``apps/desktop/src-tauri/Cargo.toml``) stay. Removing them requires
  regenerating ``pnpm-lock.yaml`` and ``Cargo.lock`` with the PINNED toolchain
  (pnpm 11.21.0 per ``packageManager``), which is not usable in this container;
  regenerating with a different resolver would churn the locks and break the
  frozen-lockfile install. An unused declaration is dead weight, not a surface:
  nothing can call it once the plugin is not registered and the capability is
  gone.

* The minisign public key stays in ``tauri.conf.json``. The keypair exists and
  its public half was committed deliberately (7a1d535) with a custody
  procedure; the keypair's existence is not the decision - the decision is
  whether the app SHIPS an updater. What must stay true is
  ``bundle.createUpdaterArtifacts: false``, so no signed artifact is claimed.

* The locale files under ``apps/desktop/src/translation/translation/`` are not
  touched: that nested tree is governance-protected (FU-27), and an unused
  translation key is a harmless dead entry (the same precedent as the unused
  ``Error.ReportIssue`` keys).

Exit codes: 0 = clean, 1 = the surface is present (or a required invariant is
missing), 2 = usage/environment error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# (pattern, human label)
FORBIDDEN: tuple[tuple[str, str], ...] = (
    (r"@tauri-apps/plugin-updater", "the JS updater plugin import"),
    (r"tauri_plugin_updater", "the Rust updater plugin registration"),
    (r'"updater:default"', "the updater capability permission"),
    (r"\bcheckForUpdates\b", "an update-check call site"),
    (r"Menu\.Help\.CheckUpdate", "the update menu entry"),
)

SCAN_ROOTS = (
    "apps/desktop/src",
    "apps/desktop/src-tauri/src",
    "apps/desktop/src-tauri/capabilities",
)

# The protected nested duplicate locale tree (FU-27) and generated trees are
# never scanned: a translation key is a harmless dead entry, and a vendored
# fixture is not the app's surface.
EXCLUDE_PARTS = {
    "node_modules",
    "translation",
    "target",
    "dist",
    "__pycache__",
}

POLICY_DOC = "docs/08_security/security-strategy.md"
POLICY_MARKER = "FU-55 (2026-12-14)"
TAURI_CONF = "apps/desktop/src-tauri/tauri.conf.json"


def _iter_files(repo: Path):
    for rel_root in SCAN_ROOTS:
        root = repo / rel_root
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            if any(part in EXCLUDE_PARTS for part in path.relative_to(repo).parts):
                continue
            yield path


def find_violations(repo: Path) -> list[str]:
    """The real check: every updater surface still present."""
    violations: list[str] = []
    for path in _iter_files(repo):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(repo)
        for pattern, label in FORBIDDEN:
            if re.search(pattern, text):
                violations.append(f"{rel}: {label}")
    return violations


def check_no_signed_artifacts_claimed(repo: Path) -> list[str]:
    """While updates are out of band, no signed artifact may be claimed."""
    conf_path = repo / TAURI_CONF
    if not conf_path.is_file():
        return [f"{TAURI_CONF}: missing"]
    try:
        conf = json.loads(conf_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{TAURI_CONF}: unreadable ({exc})"]
    bundle = conf.get("bundle") or {}
    if bundle.get("createUpdaterArtifacts") is not False:
        problems = [
            f"{TAURI_CONF}: bundle.createUpdaterArtifacts must stay false while updates are out of band"
        ]
        return problems
    return []


def check_policy_reconciled(repo: Path) -> list[str]:
    """The security-strategy must say, in dated words, that no updater ships."""
    doc = repo / POLICY_DOC
    if not doc.is_file():
        return [f"{POLICY_DOC}: missing"]
    text = doc.read_text(encoding="utf-8")
    if POLICY_MARKER not in text:
        return [
            f"{POLICY_DOC}: no dated '{POLICY_MARKER}' reconciliation - the P2 rules 2 and 3 "
            "would be silently unmet"
        ]
    return []


def run_checks(repo: Path) -> list[str]:
    problems: list[str] = []
    problems.extend(find_violations(repo))
    problems.extend(check_no_signed_artifacts_claimed(repo))
    problems.extend(check_policy_reconciled(repo))
    return problems


def self_test(repo: Path) -> int:
    """Prove the check can FAIL: point the same functions at broken fixtures."""
    import shutil
    import tempfile

    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        fixture = Path(tmp) / "repo"
        shutil.copytree(
            repo,
            fixture,
            ignore=shutil.ignore_patterns("node_modules", "target", "dist", ".venv", ".git"),
        )

        # 1. a reintroduced JS import must be rejected
        target = fixture / "apps" / "desktop" / "src" / "App.tsx"
        if target.is_file():
            original_app = target.read_text(encoding="utf-8")
            target.write_text(
                original_app + '\nimport { check } from "@tauri-apps/plugin-updater";\n',
                encoding="utf-8",
            )
            problems = find_violations(fixture)
            if not problems:
                failures.append("a reintroduced @tauri-apps/plugin-updater import was NOT rejected")
            else:
                print(f"  ok: rejected a reintroduced import ({problems[0]})")
            target.write_text(original_app, encoding="utf-8")
        else:
            failures.append("fixture has no apps/desktop/src/App.tsx to mutate")

        # 2. a claimed signed artifact must be rejected
        conf_path = fixture / TAURI_CONF
        if conf_path.is_file():
            original_conf = conf_path.read_text(encoding="utf-8")
            conf = json.loads(original_conf)
            conf.setdefault("bundle", {})["createUpdaterArtifacts"] = True
            conf_path.write_text(json.dumps(conf, indent=2), encoding="utf-8")
            problems = check_no_signed_artifacts_claimed(fixture)
            if not problems:
                failures.append("createUpdaterArtifacts=true was NOT rejected")
            else:
                print(f"  ok: rejected a claimed signed artifact ({problems[0]})")
            conf_path.write_text(original_conf, encoding="utf-8")
        else:
            failures.append(f"fixture has no {TAURI_CONF} to mutate")

        # 3. an unreconciled policy must be rejected
        doc = fixture / POLICY_DOC
        if doc.is_file():
            original_doc = doc.read_text(encoding="utf-8")
            doc.write_text(original_doc.replace(POLICY_MARKER, "removed-marker"), encoding="utf-8")
            problems = check_policy_reconciled(fixture)
            if not problems:
                failures.append("a missing policy reconciliation was NOT rejected")
            else:
                print("  ok: rejected a missing policy reconciliation")
            doc.write_text(original_doc, encoding="utf-8")
        else:
            failures.append(f"fixture has no {POLICY_DOC} to mutate")

    # the real tree must be clean, or the check is not measuring it
    clean = run_checks(repo)
    if clean:
        failures.append(f"the real tree reports problems: {clean[:3]}")
    else:
        print("  ok: the real tree is clean")

    if failures:
        print("SELF-TEST FAILED:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("OK: self-test passed - the check rejects a reintroduced surface, a claimed signed")
    print("    artifact, and an unreconciled policy.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="prove the check rejects a reintroduced updater surface",
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="the repository to check (default: this script's repo)",
    )
    args = parser.parse_args()

    repo = Path(args.repo_root).resolve()
    if not (repo / "apps" / "desktop").is_dir():
        print(f"ERROR: {repo} does not look like the chess-coach repository", file=sys.stderr)
        return 2

    if args.self_test:
        return self_test(repo)

    problems = run_checks(repo)
    if problems:
        print("ERROR: the desktop app still ships an auto-updater surface:")
        for problem in problems:
            print(f"  - {problem}")
        print("")
        print("FU-55's decision (2026-12-14) is Option A: updates are OUT OF BAND.")
        print("The GUI must not check for updates, offer an update menu entry, register")
        print("the updater plugin, or hold the updater capability.")
        return 1

    print("OK: the desktop app ships no auto-updater surface (FU-55, updates are out of band).")
    print("    No update check, no update menu entry, no plugin registration, no capability;")
    print("    createUpdaterArtifacts stays false; the security strategy records the decision.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
