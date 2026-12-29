#!/usr/bin/env python3
"""Check that SELF-HOSTING.md's claims still match the tree.

A user-facing document is a set of factual claims about the code. If the code
moves and the document does not, the document becomes a lie that nobody checks.
This guard re-derives each claim from the tree and fails when the two disagree.

The claims are ANCHORED: each entry names the file, the line pattern, and the
value the document asserts. A drifted document is caught because the anchor no
longer matches.

``--self-test`` points the same check functions at broken fixtures and asserts
they are rejected -- a guard that has only ever said OK is not evidence that it
can fail.

Exit codes: 0 = the document matches the tree, 1 = a claim drifted,
2 = usage/environment error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

#: The document under test.
DOC = "SELF-HOSTING.md"

#: Where the backend's CORS policy lives, and the origins it allows.
CORS_FILE = "services/chess_coach/gateway/app.py"

#: The Rust side's data-dir resolution.
SIDECAR_FILE = "apps/desktop/src-tauri/src/sidecar.rs"

#: The gateway's settings.
CONFIG_FILE = "services/chess_coach/gateway/config.py"

#: The descriptor's shape.
DESCRIPTOR_FILE = "services/chess_coach/gateway/descriptor.py"

#: The frontend's discovery atoms.
COACH_FILE = "apps/desktop/src/state/atoms/coach.ts"

#: The updater decision.
SECURITY_FILE = "docs/08_security/security-strategy.md"

#: The installer contents.
INSTALLER_FILE = "infra/installer/COMPONENTS.md"


def _read(repo: Path, rel: str) -> str | None:
    path = repo / rel
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def check_document_exists(repo: Path) -> list[str]:
    """The document must exist and must not be empty."""
    doc = repo / DOC
    if not doc.is_file():
        return [f"{DOC}: missing"]
    text = doc.read_text(encoding="utf-8")
    if len(text.strip()) < 500:
        return [f"{DOC}: suspiciously short ({len(text.strip())} chars)"]
    return []


def check_cors_origins(repo: Path) -> list[str]:
    """The document must state the CORS origins the code actually allows.

    The document makes a checkable claim: the backend allows the dev origin,
    ``tauri://localhost`` on macOS/Linux, and the two ``tauri.localhost``
    origins on Windows. If the code's list changes, the document must change
    with it.
    """
    src = _read(repo, CORS_FILE)
    if src is None:
        return [f"{CORS_FILE}: missing"]
    doc = (repo / DOC).read_text(encoding="utf-8")

    m = re.search(r"allow_origins\s*=\s*\[(.*?)\]", src, re.S)
    if not m:
        return [f"{CORS_FILE}: no allow_origins list found"]
    origins = re.findall(r'"([^"]+)"', m.group(1))

    problems: list[str] = []
    for origin in origins:
        if origin not in doc:
            problems.append(
                f"{DOC}: does not mention the CORS origin {origin!r} that {CORS_FILE} allows"
            )
    if len(origins) != 4:
        problems.append(
            f"{CORS_FILE}: allows {len(origins)} origin(s) ({origins}); "
            f"the document's CORS section may need rewriting"
        )
    return problems


def check_descriptor_shape(repo: Path) -> list[str]:
    """The document's example descriptor must name the fields the code writes."""
    src = _read(repo, DESCRIPTOR_FILE)
    if src is None:
        return [f"{DESCRIPTOR_FILE}: missing"]
    doc = (repo / DOC).read_text(encoding="utf-8")

    problems: list[str] = []
    for field in ("host", "port", "session_token", "protocol_version", "backend_version"):
        if not re.search(rf"^\s*{field}\s*:\s*\w+", src, re.M):
            problems.append(f"{DESCRIPTOR_FILE}: no {field!r} field")
        elif field not in doc:
            problems.append(f"{DOC}: does not mention the descriptor field {field!r}")
    return problems


def check_data_dir_env(repo: Path) -> list[str]:
    """The env var the document names must be the one the code reads."""
    src = _read(repo, SIDECAR_FILE)
    if src is None:
        return [f"{SIDECAR_FILE}: missing"]
    doc = (repo / DOC).read_text(encoding="utf-8")

    m = re.search(r'pub const DATA_DIR_ENV\s*:\s*&str\s*=\s*"([^"]+)"', src)
    if not m:
        return [f"{SIDECAR_FILE}: no DATA_DIR_ENV constant"]
    env = m.group(1)
    problems: list[str] = []
    if env not in doc:
        problems.append(f"{DOC}: does not mention {env}, which {SIDECAR_FILE} reads")
    return problems


def check_announce_host_setting(repo: Path) -> list[str]:
    """The announce-host setting must exist and be named in the document."""
    src = _read(repo, CONFIG_FILE)
    if src is None:
        return [f"{CONFIG_FILE}: missing"]
    doc = (repo / DOC).read_text(encoding="utf-8")

    problems: list[str] = []
    if "announce_host" not in src:
        problems.append(f"{CONFIG_FILE}: no announce_host setting")
    elif "ANNOUNCE_HOST" not in doc:
        problems.append(
            f"{DOC}: does not mention ANNOUNCE_HOST, which {CONFIG_FILE} exposes"
        )
    return problems


def check_default_port(repo: Path) -> list[str]:
    """The port the document names must be the gateway's default."""
    src = _read(repo, CONFIG_FILE)
    if src is None:
        return [f"{CONFIG_FILE}: missing"]
    doc = (repo / DOC).read_text(encoding="utf-8")

    m = re.search(r"port\s*:\s*int\s*=\s*Field\((?:[^)]*?)default\s*=\s*(\d+)", src, re.S)
    if not m:
        return [f"{CONFIG_FILE}: no default port found"]
    port = m.group(1)
    if port not in doc:
        return [f"{DOC}: does not mention the default gateway port {port}"]
    return []


def check_descriptor_poll(repo: Path) -> list[str]:
    """The re-read interval the document states must be the code's.

    The document claims the desktop re-reads the descriptor every 30 seconds.
    If the interval changes, that claim becomes false.
    """
    src = _read(repo, COACH_FILE)
    if src is None:
        return [f"{COACH_FILE}: missing"]
    doc = (repo / DOC).read_text(encoding="utf-8")

    # The DELAY is the setInterval's SECOND argument; the first argument is the
    # callback. Matching the first number in the window caught the "30_" of
    # "30_000" and read it as 0 -- a number from the wrong field.
    m = re.search(
        r"setInterval\(\s*\(\)\s*=>\s*\{[^}]*loadDescriptor[^}]*\}\s*,\s*([\d_]+)\s*\)",
        src,
        re.S,
    )
    if not m:
        return [f"{COACH_FILE}: no descriptor re-read interval found"]
    millis = int(m.group(1).replace("_", ""))
    seconds = millis // 1000
    problems: list[str] = []
    if f"{seconds} second" not in doc and f"{seconds}s" not in doc:
        problems.append(
            f"{DOC}: does not state the {seconds}-second descriptor re-read "
            f"interval that {COACH_FILE} uses"
        )
    return problems


def check_no_updater_claim(repo: Path) -> list[str]:
    """The document's updates section must match the updater decision.

    The document says CHESS COACH ships no automatic updater and that updates
    are out of band. That is a claim about the TREE, and the tree must agree:
    no updater plugin registered, no updater capability, no updater endpoint.
    """
    doc = (repo / DOC).read_text(encoding="utf-8")
    problems: list[str] = []

    if "out of band" not in doc.lower():
        problems.append(f"{DOC}: the updates section does not say updates are out of band")

    main_rs = _read(repo, "apps/desktop/src-tauri/src/main.rs")
    if main_rs is None:
        problems.append("apps/desktop/src-tauri/src/main.rs: missing")
    elif "tauri_plugin_updater" in main_rs:
        problems.append(
            "apps/desktop/src-tauri/src/main.rs: registers the updater plugin -- "
            f"{DOC} claims no auto-updater ships"
        )

    caps = _read(repo, "apps/desktop/src-tauri/capabilities/main.json")
    if caps is None:
        problems.append("apps/desktop/src-tauri/capabilities/main.json: missing")
    elif "updater:default" in caps:
        problems.append(
            "apps/desktop/src-tauri/capabilities/main.json: holds the updater capability -- "
            f"{DOC} claims no auto-updater ships"
        )

    conf = _read(repo, "apps/desktop/src-tauri/tauri.conf.json")
    if conf is None:
        problems.append("apps/desktop/src-tauri/tauri.conf.json: missing")
    else:
        try:
            data = json.loads(conf)
        except json.JSONDecodeError as exc:
            problems.append(f"apps/desktop/src-tauri/tauri.conf.json: unreadable ({exc})")
        else:
            if (data.get("bundle") or {}).get("createUpdaterArtifacts") is not False:
                problems.append(
                    "apps/desktop/src-tauri/tauri.conf.json: "
                    "createUpdaterArtifacts is not false -- "
                    f"{DOC} claims no signed artifact is produced"
                )
            endpoints = ((data.get("plugins") or {}).get("updater") or {}).get("endpoints")
            if endpoints:
                problems.append(
                    f"apps/desktop/src-tauri/tauri.conf.json: an updater endpoint is configured "
                    f"({endpoints!r}) -- {DOC} claims no update server is contacted"
                )

    # the policy must record the decision
    security = _read(repo, SECURITY_FILE)
    if security is None:
        problems.append(f"{SECURITY_FILE}: missing")
    elif "FU-55" not in security:
        problems.append(
            f"{SECURITY_FILE}: does not record the FU-55 updater decision that {DOC} cites"
        )
    return problems


def check_referenced_files_exist(repo: Path) -> list[str]:
    """Every path the document points a reader at must exist."""
    doc = (repo / DOC).read_text(encoding="utf-8")
    problems: list[str] = []
    referenced = set(re.findall(r"`([A-Za-z0-9_./-]+\.(?:md|py|rs|ts|tsx|json))`", doc))
    for rel in sorted(referenced):
        # Only check REPOSITORY paths. A reference like `backend.json` or
        # `runtime/backend.json` names a file under the RUNTIME data directory,
        # not in the repo -- those are produced at run time and do not belong
        # in this check. The test: the path must contain a directory separator
        # AND its first segment must be a real top-level entry of the repo.
        if rel.startswith("/") or ":" in rel:
            continue
        if "/" not in rel:
            continue
        head = rel.split("/", 1)[0]
        if not (repo / head).exists():
            continue
        if not (repo / rel).exists():
            problems.append(f"{DOC}: references {rel}, which does not exist in the tree")
    return problems


def run_checks(repo: Path) -> list[str]:
    problems: list[str] = []
    problems.extend(check_document_exists(repo))
    if problems:
        return problems
    problems.extend(check_cors_origins(repo))
    problems.extend(check_descriptor_shape(repo))
    problems.extend(check_data_dir_env(repo))
    problems.extend(check_announce_host_setting(repo))
    problems.extend(check_default_port(repo))
    problems.extend(check_descriptor_poll(repo))
    problems.extend(check_no_updater_claim(repo))
    problems.extend(check_referenced_files_exist(repo))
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

        # 1. a document that is missing must be rejected
        doc_path = fixture / DOC
        original_doc = doc_path.read_text(encoding="utf-8")
        doc_path.unlink()
        problems = check_document_exists(fixture)
        if not problems:
            failures.append("a missing document was NOT rejected")
        else:
            print(f"  ok: rejected a missing document ({problems[0]})")
        doc_path.write_text(original_doc, encoding="utf-8")

        # 2. a document that drops a CORS origin must be rejected
        doc_path.write_text(
            original_doc.replace("http://localhost:1420", "http://localhost:9999"), encoding="utf-8"
        )
        problems = check_cors_origins(fixture)
        if not problems:
            failures.append("a document missing a CORS origin was NOT rejected")
        else:
            print(f"  ok: rejected a dropped CORS origin ({problems[0]})")
        doc_path.write_text(original_doc, encoding="utf-8")

        # 3. a document that drops the data-dir env var must be rejected
        doc_path.write_text(
            original_doc.replace("CHESS_COACH_DATA_DIR", "SOME_OTHER_VAR"), encoding="utf-8"
        )
        problems = check_data_dir_env(fixture)
        if not problems:
            failures.append("a document naming the wrong data-dir variable was NOT rejected")
        else:
            print(f"  ok: rejected a wrong data-dir variable ({problems[0]})")
        doc_path.write_text(original_doc, encoding="utf-8")

        # 4. a document that drops the announce-host setting must be rejected
        doc_path.write_text(
            original_doc.replace("ANNOUNCE_HOST", "SOME_OTHER_SETTING"), encoding="utf-8"
        )
        problems = check_announce_host_setting(fixture)
        if not problems:
            failures.append("a document missing the announce-host setting was NOT rejected")
        else:
            print(f"  ok: rejected a missing announce-host setting ({problems[0]})")
        doc_path.write_text(original_doc, encoding="utf-8")

        # 5. a document that drops the default port must be rejected
        doc_path.write_text(original_doc.replace("18080", "9999"), encoding="utf-8")
        problems = check_default_port(fixture)
        if not problems:
            failures.append("a document naming the wrong default port was NOT rejected")
        else:
            print(f"  ok: rejected a wrong default port ({problems[0]})")
        doc_path.write_text(original_doc, encoding="utf-8")

        # 6. a document that drops the re-read interval must be rejected
        doc_path.write_text(original_doc.replace("30 seconds", "5 minutes"), encoding="utf-8")
        problems = check_descriptor_poll(fixture)
        if not problems:
            failures.append("a document stating the wrong re-read interval was NOT rejected")
        else:
            print(f"  ok: rejected a wrong re-read interval ({problems[0]})")
        doc_path.write_text(original_doc, encoding="utf-8")

        # 7. a document that claims an updater when the tree has one must be rejected
        main_rs = fixture / "apps" / "desktop" / "src-tauri" / "src" / "main.rs"
        original_main = main_rs.read_text(encoding="utf-8")
        main_rs.write_text(
            original_main.replace(
                ".plugin(tauri_plugin_dialog::init())",
                ".plugin(tauri_plugin_dialog::init())\n"
                "        .plugin(tauri_plugin_updater::Builder::new().build())?;",
            ),
            encoding="utf-8",
        )
        problems = check_no_updater_claim(fixture)
        if not problems:
            failures.append("an updater in the tree was NOT rejected")
        else:
            print(f"  ok: rejected a tree that ships an updater ({problems[0]})")
        main_rs.write_text(original_main, encoding="utf-8")

        # 8. a document that points at a file that does not exist must be rejected
        doc_path.write_text(
            original_doc + "\n\nSee `docs/99_not_a_real_file.md` for more.\n", encoding="utf-8"
        )
        problems = check_referenced_files_exist(fixture)
        if not problems:
            failures.append("a document referencing a missing file was NOT rejected")
        else:
            print(f"  ok: rejected a reference to a missing file ({problems[0]})")
        doc_path.write_text(original_doc, encoding="utf-8")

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
    print("OK: self-test passed - the check rejects a missing document, a dropped CORS")
    print("    origin, a wrong data-dir variable, a missing announce-host setting, a wrong")
    print("    default port, a wrong re-read interval, a tree that ships an updater, and")
    print("    a reference to a file that does not exist.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repo-root", default=".", help="Repository root.")
    parser.add_argument("--self-test", action="store_true", help="Prove the check can fail.")
    args = parser.parse_args()

    repo = Path(args.repo_root).resolve()
    if not repo.is_dir():
        print(f"ERROR: {repo} is not a directory", file=sys.stderr)
        return 2

    if args.self_test:
        return self_test(repo)

    problems = run_checks(repo)
    if problems:
        print(f"ERROR: {DOC} does not match the tree ({len(problems)} problem(s)):")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print(f"OK: {DOC} matches the tree (the CORS origins, the descriptor fields, the")
    print("    data-dir variable, the announce-host setting, the default port, the")
    print("    descriptor re-read interval, the no-updater claim, and every referenced")
    print("    file).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
