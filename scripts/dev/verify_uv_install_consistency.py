#!/usr/bin/env python3
"""Fail if a CI job installs the project with an UNPINNED editable install.

The repository has ONE dependency-install contract, and it is the lockfile:

  * the project and its declared dependencies come from `uv.lock`, via
    `uv sync --extra dev`;
  * `pip install -e '.[dev]'` resolves `fastapi>=0.110` to the NEWEST matching
    release at run time and ignores the lockfile, so the dependency set a job
    tested against depended on WHEN it ran.

That drift was MEASURED in this repository: a passing run at 11:17 installed
fastapi 0.165.0 and a failing run at 13:44 installed 0.165.1 -- published 33
minutes earlier -- and the schema the codegen job exported differed, so the
committed `api.ts` no longer matched. The codegen job was fixed in PR #219;
the other SIX install sites -- `.github/workflows/smoke.yml` lines 238, 292,
350, 708, 771 and 1064 -- were left as a latent drift risk, and this gate is
what stops the class from returning.

What this gate forbids, and what it does NOT:

  * FORBIDDEN: `pip install -e ...` / `pip install --editable ...` in a tracked
    workflow or a tracked script under scripts/ -- an unpinned editable
    install of this project.
  * FORBIDDEN: `pip install <this project>` in any other form, e.g. `pip install .`,
    because that resolves the declared ranges to the newest matching releases.
  * FORBIDDEN: an editable install of the project by `uv pip install` --
    the same drift class by another name.
  * ALLOWED: `uv sync --locked --extra dev` (the lockfile path), `uv pip install
    <tool>` (a build-time tool that is not a lockfile member), and `pip install`
    of a NAMED third-party tool into a build environment.

THE SCOPE IS DISCOVERED, NOT LISTED: every tracked workflow under
`.github/workflows/` and every tracked executable file under `scripts/`. A
hard-coded list goes stale -- a NEW workflow, or a NEW script, would install
the project with an unpinned install and this gate would not see it. The
scope is read from `git ls-files` at run time, so it is what the repository
actually contains.

A tracked Dockerfile is deliberately NOT in the scope, although both tracked
Dockerfiles install the project with an editable `uv pip install` -- the
same drift class. The production image build is outside this change's authorised
scope, and a guard that failed on a pre-existing site nobody may fix would be
a guard that gets deleted. The finding, with its measurement, is recorded in
`docs/16_audit/OPEN-FOLLOWUPS.md`.

The gate is a REPORT, not a summary: it prints every site it found, with the
file and line, so a reader can re-derive the count.

Exit codes: 0 = every install site is lockfile-pinned; 1 = at least one is not;
2 = the repository's own layout could not be read (the guard never checked
anything).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

# ruff: noqa: S603, S607
#
# S603 (subprocess call with untrusted input): the only subprocess call below
# is a fixed `git ls-files` with no shell involved (`shell=False`), so no
# argument can be interpreted by a shell.
#
# S607 (partial executable path): `git` is resolved via PATH, matching the
# pattern already used by the repo's other policy scripts
# (`scripts/dev/verify_bbf_flip_rules.py`).

# The tracked files that can install the project are DISCOVERED, not listed.
#
# A hard-coded list is a list that goes stale: a NEW workflow file, or a NEW
# script under scripts/, would install the project with an unpinned install
# and the guard would not see it. So the scope is derived from what git
# tracks, at run time:
#
#   * every tracked workflow under .github/workflows/ (*.yml, *.yaml);
#   * every tracked EXECUTABLE file under scripts/ (a shell script by
#     extension or by shebang) -- the tracked scripts are where a CI helper
#     would install the project.
#
# The scope is WORKFLOWS AND SCRIPTS. A tracked Dockerfile is deliberately NOT
# in it: the two tracked Dockerfiles install the project with
# `uv pip install ... -e .`, which is the same drift class, but the production
# image build is outside this change's authorised scope, and a guard that
# failed on a pre-existing site nobody may fix would be a guard that gets
# deleted. The Dockerfile finding is recorded, with its measurement, in
# docs/16_audit/OPEN-FOLLOWUPS.md.
#
# The guard's own file is excluded BY PATH: it necessarily contains the
# forbidden strings in its own documentation, and the point of excluding it by
# path rather than by pattern is that the exclusion is explicit and
# auditable.
_SELF = "scripts/dev/verify_uv_install_consistency.py"

# Suffixes that make a tracked file an install site without needing to open
# it: a shell script or a PowerShell script.
_EXECUTABLE_SUFFIXES = (".sh", ".bash", ".zsh", ".ps1", ".psm1")

# The gate is stdlib-only, so it cannot parse YAML; it works on the TEXT of
# the tracked file. Every install site in a workflow or a script is a line.

# An unpinned install of THIS project, in any form and in any position.
#
# The match is anchored to a COMMAND POSITION -- the start of the line, the
# start of a YAML scalar (`run: ...`), or the start of a shell command after a
# separator (`&&`, `;`, `|`, `(`) -- NOT to the start of the line only. A
# contributor who writes the single-line form
#
#     - run: pip install -e '.[dev]'
#
# must be caught as surely as the block-scalar form. The command may be
# `pip install`, `pip3 install`, `python -m pip install`, or `uv pip install`;
# and the project may be given as `.`, `.[dev]`, `.[dev,foo]`, `'.'`, or
# `".[dev]"`, with or without `-e` / `--editable`.
#
# An editable install by `uv pip install` is caught too: it resolves the
# newest matching releases exactly like an editable `pip install`, so it is
# the same drift class and the same forbidden form.
_UNPINNED_CORE = r"""
    (?:
          pip3?\s+install
        | python3?\s+-m\s+pip\s+install
        | uv\s+pip\s+install
    )
    \s+(?:[-\w./=]*\s+)*?        # any flags, e.g. --upgrade --no-deps
    (?:
          (?:--editable|-e)\b
        | ['\"]?\.(?:\[[^\]]*\])?['\"]?(?=$|[\s,;:)\]}'])
    )
"""

# A QUOTED install command, where the quote is the command's own quoting. The
# quoted string is only a COMMAND if something EXECUTES it -- `sh -c '...'`,
# `bash -c '...'`, `subprocess.run(..., shell=True)`, `eval`, `exec`. A quoted
# ARGUMENT to something inert (`echo 'pip install -e .'`) prints the text and
# installs nothing, so it is not a command position.
_QUOTED_COMMAND = r"""
    (?:
          (?:sh|bash|zsh|dash|ksh)\s+-c
        | cmd\s+/c
        | (?:subprocess\.(?:run|call|check_call|check_output|Popen))\s*\(
        | (?:os\.)?system\s*\(
        | (?:eval|exec)\s*\(?\s*
    )
    \s*['\"]                      # the opening quote of the executed string
    (?=[^'\"]*?(?:pip3?\s+install|python3?\s+-m\s+pip\s+install|uv\s+pip\s+install))
"""

# A command position: start of line, after a YAML `run:`/`- ` scalar, after a
# shell separator, or inside a QUOTED command. The quote is a LOOK-AROUND,
# not a consumed character, so the core below can still match the project
# argument's own optional quote.
#
# A QUOTED command is a command: `subprocess.run('pip install .', shell=True)`
# really does install the project, because the shell parses the string.
#
# A BACKTICK is deliberately NOT a command position: the guard's own
# documentation quotes the forbidden forms in backticks, and a guard that
# flagged its own docstring would be a guard that had to be deleted.
# The position may be CONSUMED whitespace/syntax, or a quote that is NOT
# consumed -- in which case the core must still be allowed to match the
# project argument's own optional quote. So the quote is handled by the core's
# leading-optional-quote instead, and the position class only LOOKS for it.
#
# The two alternatives are tried in order:
#   1. a real position character (whitespace, a separator, a YAML scalar),
#      followed by the core;
#   2. a quote, followed by the core WITHOUT its own leading quote -- the
#      quote is the position, and the project argument's quote is separate.
_COMMAND_POS = (
    r"(?:^|\s|[\n;&|()]|\s&&|\s\|\s|\s;\s|(?:run|cmd|command)\s*:\s*|-\s+)"
)
UNPINNED = re.compile(
    _COMMAND_POS + _UNPINNED_CORE + "|" + _QUOTED_COMMAND + _UNPINNED_CORE,
    re.VERBOSE | re.IGNORECASE,
)

# `uv sync` is the lockfile path; `uv pip install` of a NAMED build tool is
# allowed -- but `uv pip install -e .` (the project) is not, and is matched by
# UNPINNED above because the project is `.` rather than a named tool.
LOCKFILE_PATH = re.compile(r"^\s*uv\s+sync\b", re.IGNORECASE)


class LayoutError(Exception):
    """The repository's own layout could not be read -- the guard checked nothing."""


def repo_root() -> Path:
    """The repository root, derived from this script's own location."""
    return Path(__file__).resolve().parents[2]


def _git_tracked(root: Path) -> list[str]:
    """The tracked files, relative to the root, as git sees them.

    `git ls-files` is the authority on what is tracked: it is what the
    repository actually contains, independent of what is on disk in this
    checkout, so an untracked scratch file cannot make the guard report a
    site that is not in the repository.
    """
    proc = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise LayoutError(
            "could not list the tracked files: "
            + (proc.stdout + proc.stderr).strip()
        )
    return [p for p in proc.stdout.split("\0") if p]


def _is_executable_script(root: Path, relative: str) -> bool:
    """Is this tracked file a script that can run an install command?

    By extension, or by shebang. Both are needed: the repository has `.sh`
    files without a shebang line and `.py` files with one.
    """
    if relative.endswith(_EXECUTABLE_SUFFIXES):
        return True
    if Path(relative).suffix in (".py", ".mjs", ".js", ".cjs", ".ts"):
        return True
    try:
        with (root / relative).open("rb") as handle:
            first = handle.read(2)
    except OSError:
        return False
    return first == b"#!"


def discover(root: Path) -> list[str]:
    """The tracked install sites, DISCOVERED rather than listed.

    Every tracked workflow, and every tracked executable script under scripts/.
    A tracked Dockerfile is deliberately not in the scope; the guard's own file
    is excluded by path.
    """
    found: list[str] = []
    for relative in _git_tracked(root):
        if relative == _SELF:
            continue
        name = Path(relative).name
        is_workflow = (
            relative.startswith(".github/workflows/")
            and name.endswith((".yml", ".yaml"))
        )
        is_script = relative.startswith("scripts/") and _is_executable_script(root, relative)
        if is_workflow or is_script:
            found.append(relative)
    return sorted(found)


def scan(path: Path) -> list[tuple[int, str]]:
    """Return the unpinned install sites in one file, as (line number, text)."""
    hits: list[tuple[int, str]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if LOCKFILE_PATH.match(stripped):
            continue
        match = UNPINNED.search(stripped)
        if match:
            hits.append((number, stripped))
    return hits


def main() -> int:
    root = repo_root()
    if not (root / ".github").is_dir():
        print(f"FAIL: cannot read the repository's own layout at {root}", file=sys.stderr)
        return 2

    try:
        scanned = discover(root)
    except LayoutError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    if not scanned:
        print("FAIL: discovered no tracked install sites at all", file=sys.stderr)
        return 2

    problems: list[tuple[str, int, str]] = []
    for relative in scanned:
        for number, text in scan(root / relative):
            problems.append((relative, number, text))

    if problems:
        for relative, number, text in problems:
            print(
                f"FAIL: {relative}:{number} installs the project with an UNPINNED "
                f"install: {text}",
                file=sys.stderr,
            )
        print(
            f"FAIL: {len(problems)} unpinned install site(s) in "
            f"{len(scanned)} scanned file(s); every site must use "
            f"`uv sync --locked --extra dev` so the versions come from uv.lock",
            file=sys.stderr,
        )
        return 1

    print(
        f"OK: every project install in the {len(scanned)} discovered tracked "
        f"file(s) is lockfile-pinned (uv sync); no unpinned `pip install -e` remains"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
