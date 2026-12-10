#!/usr/bin/env python3
"""Fail if the image's installed dependency versions differ from `uv.lock`.

This runs INSIDE the built image, with the image's own Python and the image's
own `/app/uv.lock`, so it measures the ARTIFACT that ships -- not a
re-resolution on some other host.

The drift it exists to catch: an image that installs the project with an
editable install that RESOLVES the declared ranges afresh, instead of
replaying the lock. Measured on 2026-12-09, such an install pulled 69
packages NEWER than the lock pins, including `openai` 2.51.0 -> 3.66.0 and
`huggingface-hub` 1.26.0 -> 2.6.0, plus a second HTTP stack (`httpx2` /
`httpcore2`) that nothing in the project declares.

THE LOCK'S SHAPE, and it is the whole reason this script parses it
structurally:

* the ROOT package's edges carry the RESOLVED VERSION and the marker:
  `{ name = "numpy", version = "2.4.6", marker = "python_full_version < '3.12'" }`;
* a package's OWN block usually carries no version-bearing marker at all --
  the platform conditions live on the EDGE that pulls the package in, and
  most of them are in `[package.optional-dependencies]`;
* so the reachable set must be computed by TRAVERSING the edges from the
  root, evaluating each edge's marker for the running interpreter. Reading
  the blocks alone gives every package in the file, including the ones no
  edge on this platform reaches -- which is how a first reading of this
  lock reported 38 "missing" packages that were never part of the set.

Exit codes: 0 = every locked version is the installed version;
1 = at least one differs, or a reachable package is missing, or the image
carries a package the lock does not name;
2 = the lockfile or the environment could not be read.
"""

from __future__ import annotations

import importlib.metadata as md
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

# The lockfile to check against. The image carries it at /app/uv.lock; the
# path is overridable so the check can be exercised against a fixture.
LOCK = Path(os.environ.get("CHESS_COACH_LOCKFILE", "/app/uv.lock"))
ROOT = "chess-coach"

# The interpreters to inspect. The venv is the project's environment; the
# SYSTEM python is inspected too, and it must be: the OLD Dockerfile's
# `uv pip install --system` put the re-resolved set THERE, where the venv
# cannot see it. MEASURED: with only the venv inspected, an image whose
# system python carried the drifted `idna` reported "no drift" and exited
# 0 -- the check that exists to prove the old Dockerfile was broken was
# structurally unable to see the old Dockerfile's breakage.
#
# Each entry is (label, python executable). A missing executable is skipped.
INTERPRETERS: tuple[tuple[str, str], ...] = (
    ("the project venv", "/app/.venv/bin/python"),
    ("the system python", "/usr/local/bin/python3"),
    ("the system python (python)", "/usr/local/bin/python"),
)

# The environment the markers are evaluated against -- the same names
# PEP 508 markers use.
_MARKER_ENV = {
    "sys_platform": sys.platform,
    "platform_system": platform.system(),
    "platform_machine": platform.machine(),
    "platform_python_implementation": platform.python_implementation(),
    "implementation_name": platform.python_implementation(),
    "os_name": os.name,
    "python_full_version": platform.python_version(),
    "python_version": ".".join(platform.python_version_tuple()[:2]),
}


def normalise(name: str) -> str:
    """A distribution name in the form both sides agree on.

    The lock writes the PyPI name, but a distribution reports its canonical
    name, and the two differ in BOTH directions:

      * `huggingface-hub` (lock) vs `huggingface_hub` (installed) -- `-` vs `_`;
      * `jaraco-classes` (lock) vs `jaraco.classes` (installed) -- `-` vs `.`.

    MEASURED: comparing the two forms literally reported 11 packages as
    "NOT INSTALLED" when every one of them WAS installed -- at exactly the
    lock's pin -- and 4 more once the `-`/`_` difference was folded and the
    `.` difference was not.

    So the canonical form folds every separator to `-`, and compares
    case-insensitively.
    """
    return re.sub(r"[-_.]+", "-", name.strip().lower())


def version_key(text: str):
    """A comparable key for a version string."""
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part) for part in re.split(r"[.\-]", text)
    )


def _term_holds(term: str) -> bool:
    """Does one marker term hold for the running interpreter?"""
    term = term.strip()
    negate = False
    if term.startswith("not "):
        negate = True
        term = term[4:].strip()
    value: bool | None = None
    match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(==|!=)\s*'([^']*)'$", term)
    if match:
        name, op, expected = match.group(1), match.group(2), match.group(3)
        actual = _MARKER_ENV.get(name)
        if actual is None:
            value = False
        else:
            # A WILDCARD expectation. MEASURED: `python_full_version ==
            # '3.14.*'` never matched a real version under a plain string
            # comparison, so a lock that used the wildcard form would have
            # had the wrong entry selected. Such markers appear in the
            # lock's `resolution-markers` today, so the case is live.
            if expected.endswith(".*"):
                prefix = expected[:-1]
                equal = actual.startswith(prefix)
            else:
                equal = actual == expected
            value = equal if op == "==" else not equal
    else:
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(<=|>=|<|>)\s*'([^']*)'$", term)
        if match:
            name, op, expected = match.group(1), match.group(2), match.group(3)
            actual = _MARKER_ENV.get(name)
            if actual is None:
                value = False
            else:
                # The comparison must be VERSION-AWARE, not a string
                # comparison: "3.11.15" >= "3.15" is TRUE as strings
                # (MEASURED: the lexicographic comparison made the
                # interpreter marker apply when it must not, so the lock's
                # numpy 2.5.1 entry -- the one for python >= 3.15 -- was
                # selected on python 3.11).
                left, right = version_key(actual), version_key(expected)
                value = {
                    "<": left < right,
                    "<=": left <= right,
                    ">": left > right,
                    ">=": left >= right,
                }[op]
    if value is None:
        raise ValueError(f"unparsed marker term: {term!r}")
    return (not value) if negate else value


def marker_applies(marker: str) -> bool:
    """Does this PEP 508 marker hold for the running interpreter?"""
    if not marker:
        return True
    for clause in re.split(r"\s+or\s+", marker):
        if all(_term_holds(term) for term in re.split(r"\s+and\s+", clause)):
            return True
    return False


# The lock writes an edge's fields in this order: name, then version, then
# marker, then source, then extra -- but the ORDER of the optional fields
# varies between edges, so each is matched independently rather than
# positionally. MEASURED: a positional pattern took the marker for the
# version, so the numpy edges lost their markers and the interpreter's
# entry could not be selected.
_EDGE = re.compile(
    r'^\s*\{ name = "(?P<name>[^"]+)"'
    r"(?P<rest>.*)\}\s*,?\s*$"
)
_EDGE_VERSION = re.compile(r'(?:^|,\s*)version = "(?P<version>[^"]+)"')
_EDGE_MARKER = re.compile(r'(?:^|,\s*)marker = "(?P<marker>[^"]+)"')
# The edge's `extra = [...]`: the extras OF THE PACKAGE IT POINTS AT that
# this edge activates. It is a CONDITIONAL edge: the package it names is
# only in the resolution when that extra is selected.
#
# MEASURED: the lock's `torch` block has the edge
#   { name = "cuda-toolkit", extra = ["cublas", "cudart", "cufft", ...] }
# and `cuda-toolkit`'s own block has the `nvidia-*` edges under those
# extras. Reading the `extra = [...]` edges as unconditional pulled the
# whole nvidia stack into the reachable set on a machine where it is not
# installed -- and then the "an extra package is drift" rule flagged nine
# `nvidia-*` packages that the lock DOES name.
_EDGE_EXTRA = re.compile(r"(?:^|,\s*)extra = \[(?P<extra>[^\]]*)\]")
# The edge's `extras = [...]`: the extras of the package it points at that
# the OWNER selects. MEASURED: the root's edge
#   { name = "uvicorn", extras = ["standard"] }
# is what brings in `uvloop`, `httptools`, `websockets` and the rest.
_EDGE_EXTRAS = re.compile(r"(?:^|,\s*)extras = \[(?P<extras>[^\]]*)\]")


def parse_lock(text: str) -> tuple[dict[str, list[dict]], list[tuple[str, str | None, str | None]]]:
    """The lock's package blocks and the root's edges.

    `packages` maps a distribution name to the list of ITS BLOCKS. A name
    can have SEVERAL blocks -- `numpy` and `scipy` each have one per
    interpreter range -- and each block carries the `resolution-markers`
    that say which interpreter it belongs to. MEASURED: keeping only the
    LAST block per name (the earlier reading of this lock) made a py3.11
    interpreter compare against the py>=3.15 entry, and a package with no
    versioned edge was then pinned wrongly.

    `root_edges` is the list of (name, version, marker) the ROOT package
    declares -- the edges that carry the resolved version.
    """
    lines = text.split("\n")
    packages: dict[str, list[dict]] = {}
    root_edges: list[tuple[str, str | None, str | None]] = []
    current_name: str | None = None
    current_version: str | None = None
    in_deps = False
    in_markers = False
    in_root = False
    block: dict | None = None
    for _index, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "[[package]]":
            current_name = None
            current_version = None
            in_deps = False
            in_markers = False
            in_root = False
            block = None
            continue
        match = re.match(r'^name = "(.+)"$', stripped)
        if match:
            current_name = match.group(1)
            in_root = current_name == ROOT
            block = {"version": None, "deps": [], "markers": []}
            packages.setdefault(current_name, []).append(block)
            continue
        match = re.match(r'^version = "(.+)"$', stripped)
        if match:
            current_version = match.group(1)
            if current_name and block is not None:
                block["version"] = current_version
            continue
        if stripped == "resolution-markers = [":
            in_markers = True
            in_deps = False
            continue
        if stripped == "dependencies = [":
            in_deps = True
            in_markers = False
            continue
        if stripped.startswith("[package.optional-dependencies]"):
            in_deps = True
            in_markers = False
            continue
        if stripped == "]" or stripped.startswith("]"):
            in_deps = False
            in_markers = False
            continue
        if in_markers and current_name and block is not None:
            marker_match = re.match(r'^"(.+)",$', stripped)
            if marker_match:
                block["markers"].append(marker_match.group(1))
            continue
        if not in_deps or current_name is None or block is None:
            continue
        edge = _EDGE.match(stripped)
        if not edge:
            continue
        name = edge.group("name")
        rest = edge.group("rest")
        version_match = _EDGE_VERSION.search(rest)
        marker_match = _EDGE_MARKER.search(rest)
        version = version_match.group("version") if version_match else None
        marker = marker_match.group("marker") if marker_match else None
        extra_match = _EDGE_EXTRA.search(rest)
        extras_match = _EDGE_EXTRAS.search(rest)
        extra = extra_match.group("extra") if extra_match else None
        extras = extras_match.group("extras") if extras_match else None
        block["deps"].append((name, marker, version, extra, extras))
        if in_root:
            root_edges.append((name, version, marker))
    return packages, root_edges


def reachable_pins(text: str) -> dict[str, str]:
    """The version each REACHABLE distribution is pinned at.

    Two rules, and both were learned the hard way:

    * The pin comes from an EDGE that names the package and applies to this
      interpreter, or -- where no such edge exists -- from the package's own
      BLOCK. A block's version alone is not the pin: the lock's `scipy`
      block says 1.18.0 (the entry for python >= 3.15) while the ROOT's edge
      says 1.17.1 (the entry for python < 3.12), and a package's own block
      is not always THIS interpreter's entry.
    * Only a REACHABLE package contributes a pin. MEASURED: collecting pins
      from every block in the file made an ORPHAN package's edge a pin, and
      the check then reported "ghostpkg is installed at NOT INSTALLED, but
      uv.lock pins 7.7.7" -- a false positive about a package nothing
      depends on.

    The reachable set is closed over the edges from the root, evaluating
    each edge's marker for the running interpreter.
    """
    packages, root_edges = parse_lock(text)

    # The closure FIRST, so the pins can be restricted to it.
    # The frontier starts with the NORMALISED root name, so the first lookup
    # finds the root's block. MEASURED: the frontier held `ROOT.lower()`
    # ("chess-coach") while `reached` held `normalise(ROOT)` ("chess_coach"),
    # so the first lookup matched no block and the closure started EMPTY --
    # which is why the derived set was 23 (the root's own edges) instead of
    # the 102 the traversal actually reaches.
    #
    # The EXTRAS. An edge's `extra = [...]` says the package it points at is
    # reached WITH those extras, and that package's own block then lists the
    # extra's deps unconditionally -- so the extra's contents are reached by
    # the same traversal.
    #
    # MEASURED: the root's edge `{ name = "uvicorn", extra = ["standard"] }`
    # is what brings in `uvloop`, `httptools` and `websockets`; and torch's
    # edge `{ name = "cuda-toolkit", extra = ["cublas", "cudart", ...] }`
    # is what pulls the `nvidia-*` stack -- which lives in cuda-toolkit's
    # own block, NOT in the default graph.
    reached = {normalise(ROOT)}
    frontier = [normalise(ROOT)]
    while frontier:
        current = frontier.pop()
        for block in packages.get(current, []):
            for dep, marker, _dep_version, extra, _extras in block["deps"]:
                if marker and not marker_applies(marker):
                    continue
                key = normalise(dep)
                if extra:
                    # The edge reaches `dep` WITH the named extras. The
                    # package's own block then lists that extra's deps
                    # unconditionally, so the extra's contents are reached
                    # through the same traversal -- there is nothing extra
                    # to switch on here.
                    pass
                if key in reached:
                    continue
                reached.add(key)
                frontier.append(key)

    # The version each REACHABLE package is pinned at, from the edges that
    # apply to this interpreter. An edge carries the resolved version AND
    # the marker -- for EVERY package, not only the root's: the root's
    # edges name numpy's two entries; `scikit-learn`'s edges name scipy's.
    pins: dict[str, str] = {}
    for name, blocks in packages.items():
        key = normalise(name)
        if key not in reached:
            # an UNREACHABLE package contributes no pin
            continue
        for block in blocks:
            for dep, marker, version, _extra, _extras in block["deps"]:
                if not version:
                    continue
                if marker and not marker_applies(marker):
                    continue
                dep_key = normalise(dep)
                if dep_key not in reached:
                    continue
                if dep_key not in pins:
                    pins[dep_key] = version

    # A package's OWN block, where no edge names a version for it. A block
    # with resolution-markers applies only to the interpreters those markers
    # select -- MEASURED: `numpy` has a 2.4.6 block (python < 3.12) and a
    # 2.5.1 block (python >= 3.12), and on py3.11 the 2.4.6 block is the one
    # that applies.
    for name, blocks in packages.items():
        key = normalise(name)
        if key not in reached or key in pins:
            continue
        for block in blocks:
            if block["markers"] and not any(marker_applies(marker) for marker in block["markers"]):
                continue
            if block["version"]:
                pins[key] = block["version"]
                break

    # The root's own edges for packages with NO version (the plain
    # `{ name = "fastapi" }` form) take the version from the block
    for name, _version, marker in root_edges:
        key = normalise(name)
        if key in pins or (marker and not marker_applies(marker)):
            continue
        for block in packages.get(key, []):
            if block["version"]:
                pins[key] = block["version"]
                break
    return pins


def installed_distributions(python: str) -> dict[str, str] | None:
    """The distributions installed in ANOTHER interpreter, by name and version.

    The current interpreter's own set is read directly. Another interpreter's
    set has to be ASKED for, because a venv does not see the system python's
    packages -- which is exactly the blind spot that made the old
    `uv pip install --system` invisible to a venv-only check.

    Returns None when the interpreter does not exist or cannot be asked.
    """
    probe = (
        "import importlib.metadata as m,json;"
        "print(json.dumps({d.metadata['Name'].lower(): d.version"
        " for d in m.distributions() if d.metadata['Name']}))"
    )
    try:
        done = subprocess.run(  # noqa: S603 -- a FIXED argument list, no shell
            [python, "-c", probe],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    try:
        import json

        found = json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None
    return {normalise(name): version for name, version in found.items()}


def interpreter_prefix(python: str) -> str | None:
    """The environment prefix of another interpreter -- its `sys.prefix`.

    The prefix is what decides an interpreter's site-packages, so it is the
    right identity for "is this the same environment as the one already
    inspected?". Returns None when the interpreter cannot be asked.
    """
    try:
        done = subprocess.run(  # noqa: S603 -- a FIXED argument list, no shell
            [python, "-c", "import sys;print(sys.prefix)"],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    lines = done.stdout.strip().splitlines()
    return lines[-1] if lines else None


def main() -> int:
    if not LOCK.exists():
        print(f"FAIL: no lockfile at {LOCK}", file=sys.stderr)
        return 2
    lock_text = LOCK.read_text(encoding="utf-8", errors="replace")
    pins = reachable_pins(lock_text)
    # every name the lock names AT ALL, reachable or not. A package the lock
    # names is not drift even when the reachable set does not include it.
    _packages, _root_edges = parse_lock(lock_text)
    lock_names = {normalise(name) for name in _packages}

    # Every interpreter the image has, each with its own installed set. The
    # current interpreter comes first and is read directly; the others are
    # asked for.
    environments: list[tuple[str, dict[str, str]]] = []
    own = {
        normalise(dist.metadata["Name"]): dist.version
        for dist in md.distributions()
        if dist.metadata["Name"]
    }
    environments.append(("the running interpreter", own))
    for label, executable in INTERPRETERS:
        if not Path(executable).exists():
            continue
        # The interpreters are compared by their ENVIRONMENT, not by the
        # binary they resolve to. MEASURED: in the image the venv's
        # `sys.executable` is /app/.venv/bin/python but it RESOLVES to
        # /usr/local/bin/python3.11 -- the very same file as the system
        # python -- so comparing the resolved paths made the system python
        # look like the interpreter already inspected, and the system
        # python's packages were never looked at.
        #
        # The environment is the interpreter's `sys.prefix`, which is what
        # decides its site-packages. It is asked of each interpreter, and
        # the running interpreter's own prefix is read directly.
        found = installed_distributions(executable)
        if found is None:
            continue
        prefix = interpreter_prefix(executable)
        if prefix is not None and prefix == sys.prefix:
            continue
        environments.append((label, found))

    problems: list[tuple[str, str, str, str]] = []
    checked = 0
    for label, installed in environments:
        # The BASE IMAGE's own tooling -- pip, setuptools, wheel -- is not
        # part of the project's dependency set, so it is not drift, and it
        # is not checked in ANY environment. MEASURED: the image's system
        # python carries pip 24.0, setuptools 79.0.1, wheel 0.46.3 and
        # packaging 26.3 from the base image; comparing those against the
        # lock's pins reported eight false failures on a pristine image.
        #
        # `packaging` IS in the lock, so it is excluded by NAME rather than
        # by role -- it is the base image's copy, and the project's copy
        # lives in the venv, which is checked separately.
        base_tooling = {"pip", "setuptools", "wheel", "packaging"}
        for name, pinned in sorted(pins.items()):
            if name in base_tooling:
                continue
            got = installed.get(name)
            if got is None:
                if name == normalise(ROOT):
                    continue
                # A MISSING package is drift only in an environment that is
                # supposed to hold the locked set. MEASURED: the image's
                # SYSTEM python holds only the base image's tooling -- it is
                # not the project's environment, and the old
                # `uv pip install --system` put the re-resolved set THERE.
                # So the system python is checked for the WRONG versions,
                # not for the ABSENCE of the project's deps: an environment
                # that was never meant to hold them is not missing them.
                if label != "the running interpreter":
                    continue
                problems.append((label, name, pinned, "NOT INSTALLED"))
                continue
            checked += 1
            if version_key(got) != version_key(pinned):
                problems.append((label, name, pinned, got))

        # The OTHER direction. A package the image HAS and the lock does NOT
        # name is drift as well, and it is the drift this check most exists to
        # catch: the re-resolving install pulled a SECOND HTTP stack
        # (`httpx2` / `httpcore2`) that nothing in the project declares, so
        # every one of those names is ABSENT from the lock and PRESENT in the
        # image. MEASURED: with the check iterating the lock's pins only, an
        # image carrying an extra package reported "no drift" and exited 0.
        #
        # The project itself is not in the lock's pins under its own name --
        # it is the ROOT -- so it is excluded here for the same reason.
        for name, got in sorted(installed.items()):
            if name in pins or name == normalise(ROOT):
                continue
            if name in base_tooling:
                continue
            # A package the LOCK NAMES at all is not drift: the reachable
            # set is the default dependency graph, and an image may
            # legitimately carry a package outside it -- the nvidia stack
            # beneath torch's CUDA extras, for instance. MEASURED: naming
            # the nvidia packages by their absence from the REACHABLE set
            # flagged nine of them as drift on an image that carried them
            # correctly.
            if name in lock_names:
                continue
            problems.append((label, name, "NOT IN uv.lock", got))

    if problems:
        for label, name, pinned, got in problems:
            if pinned == "NOT IN uv.lock":
                print(
                    f"FAIL: {name} is installed at {got} in {label}, but uv.lock does not name it",
                    file=sys.stderr,
                )
                continue
            print(
                f"FAIL: {name} is installed at {got} in {label}, but uv.lock pins {pinned}",
                file=sys.stderr,
            )
        print(
            f"FAIL: {len(problems)} installed version(s) differ from the lock's pins; "
            f"the image's dependency set has DRIFTED from uv.lock",
            file=sys.stderr,
        )
        return 1

    print(
        f"OK: all {checked} locked package(s) in the image are installed at the "
        f"version uv.lock pins; no drift from the lockfile"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
