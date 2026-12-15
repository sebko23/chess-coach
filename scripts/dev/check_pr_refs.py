#!/usr/bin/env python3
"""Check EVERY `file:line` reference in a PR body, including the ones the
repo's own verifier cannot see.

WHY THIS EXISTS
---------------
`scripts/dev/verify_commit_refs.py` strips inline code spans (backticks)
BEFORE matching, so a reference written inside backticks is INVISIBLE to it.
On the PR #231 body that reduced **8** references to **1**, and the verifier's
"All 1 reference(s) verified" was reported as evidence the body's references
were verified. It was evidence for one eighth of them.

This script is the other half: it finds the references the verifier CANNOT see
and checks each one against the tree, by hand-equivalent means.

WHAT IT DOES
------------
1. Extract every `path:NNN` reference from the body, INDEPENDENTLY of the
   verifier's preprocessor -- so the count is the count in the body.
2. Report how many of them the repo's own verifier can see. If the two counts
   differ, the verifier's green is a PARTIAL pass and must not be quoted as
   covering the whole set.
3. Check EVERY reference -- the visible ones and the hidden ones -- against the
   committed tree: the file must exist, and the line must exist.
4. For a reference whose line is a bare name inside a list or a block, report
   the line's CONTENT so a human can judge whether it carries the claim.

Exit codes:
    0 - every reference exists and points at an existing line
    1 - a reference names a missing file or a missing line
    2 - the body could not be read
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# `path:NNN`, a path with at least one directory separator or a known extension,
# not inside a URL.
_REF = re.compile(
    r"(?<![\w/.-])"
    r"((?:[\w.-]+/)+[\w.-]+|[\w-]+\.(?:md|py|json|yml|yaml|toml|mjs|rs|ts|tsx|sh|cfg|txt))"
    r":(\d+)"
)

# the repo's own matcher, imported so the visibility count is the verifier's
_VERIFIER_PATH = Path(__file__).resolve().parent / "verify_commit_refs.py"


def all_references(text: str) -> list:
    """Every `path:NNN` in the text, with no preprocessor at all."""
    seen = []
    for m in _REF.finditer(text):
        pair = (m.group(1), int(m.group(2)))
        if pair not in seen:
            seen.append(pair)
    return seen


def verifier_visible(text: str) -> list:
    """The references the repo's own verifier can see."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("vcr", _VERIFIER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = []
    for path, _section, line in mod._parse_references(text):
        if line is not None:
            pair = (path, line)
            if pair not in out:
                out.append(pair)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--body", required=True, help="path to the PR body file")
    ap.add_argument("--repo-root", default=".", help="the tree the references resolve against")
    args = ap.parse_args()

    body_path = Path(args.body)
    if not body_path.is_file():
        print(f"ERROR: the body file {body_path} does not exist", file=sys.stderr)
        return 2
    text = body_path.read_text(encoding="utf-8")
    root = Path(args.repo_root).resolve()

    everything = all_references(text)
    visible = verifier_visible(text)

    print(f"references in the body            : {len(everything)}")
    print(f"the repo verifier can SEE          : {len(visible)}")
    if len(visible) < len(everything):
        print(
            f"  -> the verifier's green covers {len(visible)} of {len(everything)}; "
            f"the other {len(everything) - len(visible)} are INVISIBLE to it "
            f"(they sit inside backticks, which it strips)."
        )
        print("  -> do NOT quote the verifier as evidence for the hidden ones.")

    hidden = [r for r in everything if r not in visible]
    if hidden:
        print("\nreferences the verifier CANNOT see (checked here instead):")
        for path, line in hidden:
            print(f"  - {path}:{line}")

    problems = []
    print("\nevery reference, checked against the tree:")
    for path, line in everything:
        target = root / path
        if not target.is_file():
            problems.append(f"{path}:{line} - the file does not exist")
            print(f"  FAIL {path}:{line}  (the file does not exist)")
            continue
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        if line < 1 or line > len(lines):
            problems.append(f"{path}:{line} - the file has only {len(lines)} lines")
            print(f"  FAIL {path}:{line}  (the file has only {len(lines)} lines)")
            continue
        content = lines[line - 1].strip()
        tag = "hidden" if (path, line) in hidden else "seen  "
        print(f"  ok   {path}:{line}  [{tag}] {content[:64]}")

    print()
    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1
    print(
        f"OK: all {len(everything)} reference(s) resolve to an existing line "
        f"({len(visible)} visible to the repo verifier, {len(hidden)} checked here)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
