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

A tracked Dockerfile is now IN the scope. It was deliberately excluded before,
because both tracked Dockerfiles installed the project with an editable
`uv pip install` -- the same drift class -- while the production image build
was outside that change's authorised scope, and a guard that failed on a
pre-existing site nobody may fix would be a guard that gets deleted. FU-45
fixed those two sites, so the reason is gone and the scope widens.

The widening is only safe because the MATCHER was extended FIRST: a
Dockerfile's exec form writes its command as a JSON array, which the
pattern over the raw text could not match (MEASURED: the greedy form
matched only `["uv", "pip", "install",` and then failed on every form).
The JSON-array form is now matched structurally -- the array's tokens are
read out and the LIST is matched. The shell form was already matched by
the pattern, because the command-position class includes whitespace.

So the gate is shown failing on a synthetic `RUN uv pip install -e .` line
BEFORE this scope is trusted -- a scope widened without a matching matcher
would be a gate that reports nothing and looks green.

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
# The scope is WORKFLOWS, SCRIPTS AND DOCKERFILES. A tracked Dockerfile
# was deliberately NOT in it before FU-45: the two tracked Dockerfiles
# installed the project with `uv pip install ... -e .`, which is the same
# drift class, but the production image build was outside that change's
# authorised scope, and a guard that failed on a pre-existing site nobody
# may fix would be a guard that gets deleted. FU-45 fixed those two
# sites, so the scope widens -- and the MATCHER was extended FIRST, in the
# same change, because a Dockerfile's exec form (a JSON array) is a shape
# the pattern over the raw text cannot match.
#
# A Dockerfile is recognised by its NAME, not by its directory: the root
# `Dockerfile` is neither under scripts/ nor a shebang script, and
# `scripts/dev/Dockerfile.fu20-test` is under scripts/ but is not a
# script by extension or shebang. So the rule is: the file's name is
# `Dockerfile`, or `Dockerfile.<suffix>`.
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
    # The `--no-deps` EXEMPTION. An editable install that carries
    # `--no-deps` does NOT resolve the project's declared ranges: MEASURED,
    # `uv pip install --no-deps -e .` reports "Resolved 1 package" -- the
    # project itself, and nothing else. So it cannot be drift, because
    # drift IS the re-resolution of the ranges.
    #
    # The exemption is a property of THE INSTALL COMMAND, not of the line,
    # so the lookahead is BOUNDED to the command: a command ends at a
    # newline, a shell separator (`;`, `&`, `|`) or a comment. MEASURED: an
    # unbounded lookahead let `... -e .  # --no-deps` and
    # `... -e . && pip install --no-deps otherpkg` through unflagged -- a
    # comment and another command's flag both granting the exemption.
    (?![^\n;&|#]*--no-deps\b)
    \s+(?:[-\w./=]*\s+)*?        # any flags, e.g. --upgrade --no-cache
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

# A QUOTED SCALAR whose content is a command. A YAML scalar is not inert
# text: the workflow runner EXECUTES it. So
#
#     run: "pip install -e ."
#
# is a command position, and the quoted string is the command -- there is no
# executor to look for, because the runner is the executor.
#
# MEASURED: without this form the quoted scalar was missed.
#
# The rule is a FUNCTION, not a pattern: the guard has to tell a command
# from a sentence that quotes one, and "the closing quote ends the value" is
# clearer and more testable written out than expressed as a regular
# expression.
_SCALAR_KEY = re.compile(
    r"^(?:run|cmd|command)\s*:\s*|-\s*(?:run|cmd|command)\s*[:=]\s*",
    re.IGNORECASE,
)


def _quoted_scalar_body(line: str) -> str | None:
    """The command inside a quoted scalar, or None if the line is not one.

    A line is a quoted scalar when it starts with a command KEY
    (`run:`, `cmd:`, `command:`), the value is quoted, and the closing quote
    ENDS the value -- only whitespace or a comment may follow.

    MEASURED: without the last condition, a prose line that begins
    `run: "pip install -e ." is what the old image did.` was flagged. The
    guard cannot tell a command from a sentence that quotes one, except by
    requiring that the value IS the quoted text.
    """
    key = _SCALAR_KEY.match(line)
    if not key:
        return None
    rest = line[key.end() :].lstrip()
    if len(rest) < 2 or rest[0] not in "\"'":
        return None
    quote = rest[0]
    end = rest.find(quote, 1)
    if end < 0:
        return None
    body = rest[1:end]
    trailing = rest[end + 1 :].strip()
    if trailing and not trailing.startswith("#") and trailing[0] not in ";&|":
        # Something follows the closing quote, and it is not a shell
        # separator -- so the quoted text is part of a SENTENCE rather than
        # the whole value. MEASURED: `run: "pip install -e ." && echo done`
        # IS a command (the separator runs the quoted text first), while
        # `run: "pip install -e ." is what the old image did.` is prose.
        return None
    return body


# A JSON-ARRAY install command, as a Dockerfile's exec form writes it:
#
#     RUN ["uv", "pip", "install", "-e", "."]
#
# The SHELL form is already caught by the core below, because the
# command-position class includes whitespace, so `pip install` matches
# after the space that follows `uv` -- the `RUN` keyword is not needed.
# The JSON form is a different shape: every token is QUOTED and the
# tokens are COMMA-separated, so the core cannot match it (it expects
# whitespace between the tool and the verb, and the project argument
# after whitespace).
#
# This is matched STRUCTURALLY, not by a pattern over the raw text. A
# pattern over the text cannot work: the token unit `"x",` is also a
# valid TOOL token, so a greedy "any number of leading tokens" group
# eats the tool token itself and the pattern can never match -- MEASURED,
# the greedy form matched only `["uv", "pip", "install",` and then
# failed on every form. Splitting the array into its tokens and
# matching the LIST is the only shape that works, and it is the shape
# the reader can check.
#
# The rule, on the token list:
#   * the tool is `pip`/`pip3`, `python`/`python3` (then `-m pip`), or
#     `uv` (then `pip`);
#   * the verb is `install`;
#   * and then EITHER an editable flag (`-e`/`--editable`) OR the
#     project argument (`.`, `.[dev]`, `.[dev,foo]`).
#
# It must NOT match a JSON array that is not an install of THIS project:
# `RUN ["python", "-m", "pytest", "tests/"]`, `RUN ["apt-get", "install",
# "-y", "curl"]`, `RUN ["uv", "pip", "install", "requests"]` -- a named
# third-party tool, not the project -- and `CMD ["chess-coach-gateway"]`.
_ARRAY = re.compile(r"\[(?P<body>[^\]]*)\]")
_ARRAY_TOOLS = frozenset({"pip", "pip3", "python", "python3", "uv"})


def _json_tokens(text: str) -> list[str] | None:
    """The tokens of a JSON-array command, or None if the line has no array.

    A Dockerfile's exec form writes the command as a JSON array: every
    token is quoted and the tokens are comma-separated. The tokens are
    read out of the array rather than matched in place, because the
    token unit `"x",` is ALSO a valid tool token -- so a pattern that
    skips "any number of leading tokens" cannot know where the tool is.
    """
    match = _ARRAY.search(text)
    if match is None:
        return None
    body = match.group("body")
    if '"' not in body and "'" not in body:
        return None
    return [tok.strip().strip("\"'") for tok in body.split(",") if tok.strip()]


def _json_installs_project(tokens: list[str] | None) -> bool:
    """Does this JSON-array command install THIS project with an unpinned install?

    The `--no-deps` exemption applies here too, and for the same measured
    reason: an install that carries `--no-deps` does not resolve the
    project's declared ranges (MEASURED: "Resolved 1 package"), so it is
    not drift.
    """
    if not tokens:
        return False
    for index, token in enumerate(tokens):
        lowered = token.lower()
        if lowered not in _ARRAY_TOOLS:
            continue
        rest = tokens[index + 1 :]
        if lowered in ("pip", "pip3"):
            if rest[:1] != ["install"]:
                continue
            args = rest[1:]
        elif lowered in ("python", "python3"):
            if rest[:3] != ["-m", "pip", "install"]:
                continue
            args = rest[3:]
        else:  # uv
            if rest[:2] != ["pip", "install"]:
                continue
            args = rest[2:]
        if any(arg.lower() == "--no-deps" for arg in args):
            continue
        if any(arg.lower() in ("-e", "--editable") for arg in args):
            return True
        if any(arg == "." or arg.startswith(".[") for arg in args):
            return True
    return False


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


def _is_dockerfile(name: str) -> bool:
    """Is this tracked file a Dockerfile?

    By name: `Dockerfile`, or `Dockerfile.<suffix>`. The name is the
    rule because the directory is not one: the root `Dockerfile` is
    neither under `scripts/` nor a shebang script, and
    `scripts/dev/Dockerfile.fu20-test` is under `scripts/` but is not a
    script by extension or shebang.
    """
    return name == "Dockerfile" or name.startswith("Dockerfile.")


def discover(root: Path) -> list[str]:
    """The tracked install sites, DISCOVERED rather than listed.

    Every tracked workflow, every tracked executable script under scripts/,
    and every tracked Dockerfile. The guard's own file is excluded by path.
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
        is_dockerfile = _is_dockerfile(name)
        if is_workflow or is_script or is_dockerfile:
            found.append(relative)
    return sorted(found)


def _logical_lines(text: str) -> list[tuple[int, str]]:
    """The file's lines, with a backslash continuation JOINED to its next line.

    A command may be written across lines with a trailing backslash:

        RUN uv pip install \
          -e .

    Scanned line by line, the install verb's line carries no target and the
    continuation carries no verb, so neither matches. MEASURED: the
    continuation form was missed by the line-by-line scan. The joined line is
    reported under the NUMBER OF THE FIRST line, so the report points at the
    start of the command.
    """
    lines = text.split("\n")
    joined: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        current = lines[index]
        number = index + 1
        # A backslash at the end continues the command on the next line.
        while current.rstrip().endswith("\\") and index + 1 < len(lines):
            head = current.rstrip()[:-1].rstrip()
            index += 1
            current = head + " " + lines[index].strip()
        joined.append((number, current))
        index += 1
    return joined


def scan(path: Path) -> list[tuple[int, str]]:
    """Return the unpinned install sites in one file, as (line number, text)."""
    hits: list[tuple[int, str]] = []
    for number, line in _logical_lines(path.read_text(encoding="utf-8")):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if LOCKFILE_PATH.match(stripped):
            continue
        if UNPINNED.search(stripped):
            hits.append((number, stripped))
            continue
        # A Dockerfile's exec form: the command is a JSON array, so it is
        # matched structurally rather than by the pattern above.
        if _json_installs_project(_json_tokens(stripped)):
            hits.append((number, stripped))
            continue
        # A QUOTED SCALAR that the runner executes: `run: "pip install -e ."`.
        # The scalar's content is the command, so the install pattern is
        # matched against the BODY of the scalar, not against the line.
        body = _quoted_scalar_body(stripped)
        if body is not None and (
            UNPINNED.search(body) or _json_installs_project(_json_tokens(body))
        ):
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
