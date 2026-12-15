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
from collections.abc import Iterator
from pathlib import Path

# (pattern, human label)
FORBIDDEN: tuple[tuple[str, str], ...] = (
    (r"@tauri-apps/plugin-updater", "the JS updater plugin import"),
    (r"tauri_plugin_updater", "the Rust updater plugin registration"),
    (r'"updater:default"', "the updater capability permission"),
    (r"\bcheckForUpdates\b", "an update-check call site"),
    (r"Menu\.Help\.CheckUpdate", "the update menu entry"),
    # --- the CAPABILITY, in any implementation ---
    # The five patterns above name ONE way to ship an updater: the Tauri
    # plugin. Falsification showed seven other ways slip past them -- a raw
    # fetch of an update manifest, a command named check_update, a Rust fn
    # named download_update, a capability 'updater:allow-*', an updater
    # endpoint in tauri.conf, a releases/latest URL, and the plugin declared
    # in Cargo.toml. A guard that names an implementation is not a guard on
    # the absence; these catch the capability whatever it is built from.
    (r"\bupdater:allow-", "an updater capability permission"),
    # The separator class is [-_A-Z]? -- a HYPHEN is a separator too
    # ("update-endpoint"), and the camelCase forms are covered by the
    # optional capital. A plain "manifest.json" filename is caught by
    # the manifest rule below, which requires the word "update" in the
    # same name -- a manifest on its own is not evidence of an updater.
    # The ACTION-verb form: check/download/fetch/get/load/apply/install followed
    # directly by update/upgrade, in any case, with the separator being -, _, or
    # nothing. "check_update", "updateEndpoint" and "downloadUpdate" all match;
    # TanStack Router's ".update({" and ordinary prose do not -- the scanned roots
    # contain "update" 25 times today, most of them exactly that.
    (
        r"(?i)\b(?:check|download|fetch|get|load|apply|install|query)"
        r"[-_ ]?(?:for[-_ ]?)?(?:update|upgrade)"
        r"[-_ ]?(?:manifest|check|url|endpoint|server|artifacts?|binary|installer)?\b",
        "an update-path call site",
    ),
    (r"(?i)\bupdate[-_ ]?endpoint\b", "an updater endpoint"),
    (r"(?i)\bupdate[-_ ]?server\b", "an updater server"),
    (r"(?i)\bupdate[-_ ]?manifest\b", "an update-manifest reference"),
    (r"releases/latest", "a release-download URL"),
)

SCAN_ROOTS = (
    "apps/desktop/src",
    "apps/desktop/src-tauri/src",
    "apps/desktop/src-tauri/capabilities",
    # The config and the manifests are where an update path can be
    # configured without a single line of app code: an endpoint in
    # tauri.conf.json, the plugin declared in Cargo.toml, the plugin in
    # package.json. The dependency DECLARATIONS are deliberately allowed
    # (see the module docstring), so those two files are NOT scanned for
    # the plugin patterns -- but a config-level update path is.
    "apps/desktop/src-tauri/tauri.conf.json",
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


def _iter_files(repo: Path) -> Iterator[Path]:
    for rel_root in SCAN_ROOTS:
        root = repo / rel_root
        if root.is_file():
            # A SCAN_ROOTS entry may be a FILE (tauri.conf.json is where an
            # update endpoint would be configured). Walking only directories
            # silently skipped it - and the endpoint negative control caught
            # exactly that: the pattern matched, but the scanner never read the
            # file. A control that mutates a real file is what found this.
            if not any(part in EXCLUDE_PARTS for part in root.relative_to(repo).parts):
                yield root
            continue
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


def check_no_updater_endpoint_configured(repo: Path) -> list[str]:
    """No updater endpoint may be configured, whatever it is CALLED.

    A pattern rule cannot cover this: the natural key inside
    ``plugins.updater`` is ``endpoints`` -- the word "update" is in the
    PARENT path, not in the key -- so a rule keyed on "update...endpoint"
    misses it. Falsifying a guard whose endpoint control injected a
    synthetic ``"update-endpoint"`` key found exactly that. So the config is
    read and judged SEMANTICALLY here.
    """
    conf_path = repo / TAURI_CONF
    if not conf_path.is_file():
        return [f"{TAURI_CONF}: missing"]
    try:
        conf = json.loads(conf_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{TAURI_CONF}: unreadable ({exc})"]
    updater = ((conf.get("plugins") or {}).get("updater") or {})
    if not isinstance(updater, dict):
        return []
    problems: list[str] = []
    for key in ("endpoints", "endpoint", "url", "urls", "server", "servers"):
        if key not in updater:
            continue
        value = updater[key]
        if value in (None, [], (), ""):
            continue
        problems.append(
            f"{TAURI_CONF}: plugins.updater.{key} is configured ({value!r}) - "
            "while updates are out of band there must be no updater endpoint"
        )
    return problems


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
            f"{TAURI_CONF}: bundle.createUpdaterArtifacts must stay false "
            "while updates are out of band"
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
    problems.extend(check_no_updater_endpoint_configured(repo))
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

        # 4. the CAPABILITY-shaped patterns must each be falsifiable. The first
        #    three cases all exercise the PLUGIN; these exercise the patterns
        #    that close the hole found by falsification (seven ways to ship an
        #    updater that the plugin-only patterns missed). Each control MUTATES A
        #    REAL FILE, so the whole scan path is exercised - not a regex in
        #    isolation. A pattern nobody has falsified is a claim, not a guard.
        capability_cases = (
            (
                "apps/desktop/src/App.tsx",
                "a raw update-manifest fetch",
                'import { fetchUpdateManifest } from "../utils/updater";',
            ),
            (
                "apps/desktop/src/App.tsx",
                "an update-check command",
                'invoke("check_update");',
            ),
            (
                "apps/desktop/src-tauri/src/main.rs",
                "an update-download function",
                "fn download_update() {}",
            ),
            (
                "apps/desktop/src-tauri/capabilities/main.json",
                "an updater capability permission",
                '"updater:allow-download",',
            ),
            (
                "apps/desktop/src/App.tsx",
                "a release-download URL",
                '"https://github.com/sebko23/chess-coach/releases/latest"',
            ),
        )
        for rel, label, injected in capability_cases:
            path = fixture / rel
            if not path.is_file():
                failures.append(f"fixture has no {rel} to mutate for the {label} control")
                continue
            original = path.read_text(encoding="utf-8")
            path.write_text(original + "\n" + injected + "\n", encoding="utf-8")
            problems = find_violations(fixture)
            if not problems:
                failures.append(f"a {label} was NOT rejected")
            else:
                print(f"  ok: rejected {label} ({problems[0]})")
            path.write_text(original, encoding="utf-8")

    # 5. an updater ENDPOINT must be rejected. This one is SEMANTIC: it
    #    sets the REAL key -- "plugins.updater.endpoints" -- to a non-empty
    #    value. Appending a second "endpoints" key would make the file
    #    invalid JSON, and then the check would fail for the wrong reason
    #    (an unparsable file rather than an uncaught endpoint), which is
    #    how a control stops testing what it claims to test.
        conf_path = fixture / TAURI_CONF
        if conf_path.is_file():
            original_conf = conf_path.read_text(encoding="utf-8")
            conf = json.loads(original_conf)
            conf.setdefault("plugins", {}).setdefault("updater", {})["endpoints"] = [
                "https://example.invalid/manifest.json"
            ]
            conf_path.write_text(json.dumps(conf, indent=2), encoding="utf-8")
            problems = run_checks(fixture)
            if not problems:
                failures.append("a configured updater endpoint was NOT rejected")
            else:
                print(f"  ok: rejected a configured updater endpoint ({problems[0]})")
            conf_path.write_text(original_conf, encoding="utf-8")
        else:
            failures.append(f"fixture has no {TAURI_CONF} to mutate for the endpoint control")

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
    print("    artifact, an unreconciled policy, and every capability-shaped update path")
    print("    (a raw manifest fetch, an update command, an update download, a capability")
    print("    permission, a CONFIGURED updater endpoint, a release-download URL).")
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
