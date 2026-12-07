#!/usr/bin/env python3
"""Verify that every CI `pnpm/action-setup` step pins the exact pnpm version
that `apps/desktop/package.json`'s `packageManager` field declares.

Why this exists
---------------
The pnpm version is declared in TWO places:

  * `apps/desktop/package.json` -> `"packageManager": "pnpm@11.21.0"`
  * each `pnpm/action-setup` step in `.github/workflows/*.yml` -> `version:`

Two copies of one fact can diverge, and nothing in CI caught it. A divergence
is silent: CI would install a pnpm that does not match the lockfile's
generator, and the override-precedence semantics could shift with it.

What this guard does and does NOT do
------------------------------------
It enforces **AGREEMENT**, not correctness. If someone changes `packageManager`
AND every workflow step to the same wrong version, this guard passes. What it
prevents is the silent, one-sided drift that is easy to make and easy to miss.

It also does not prevent both copies moving to a bare major (`11`), which is a
range pnpm's self-update expands to whatever is newest at run time. That risk
is out of scope here.

Implementation note -- why this parses the workflow itself
-----------------------------------------------------------
This script uses **only the Python standard library**: no PyYAML, no network,
no `gh` CLI. Two reasons:

  * `actions/setup-python@v6` installs CPython only; PyYAML is not stdlib and
    is not guaranteed to be present in the CI job. No tracked script in this
    repository imports `yaml` today, and `pyproject.toml` declares no
    `pyyaml` -- so a PyYAML-based script would introduce a NEW dependency into
    CI for a check that takes milliseconds.
  * the `pnpm/action-setup` steps carry a long COMMENT block between the
    `uses:` line and the `version:` value, and the `version:` key sits inside
    the step's `with:` mapping. A line-window scan therefore reads the wrong
    thing: it reported `version: 11` for steps that actually pin `11.21.0`,
    because the comment block pushed the real value past the window.

So the parse is done **by block structure**: a step's `with:` mapping is
collected by INDENT, and a `version:` key counts as part of that mapping only
if it is indented deeper than `with:` itself. A `version:` that is a SIBLING
of `with:` (not inside it) is NOT read as the step's version -- that is the
other real bug this cycle hit, and the check must not reintroduce it.

A NOTE ON THE ROOT MANIFEST
---------------------------
This guard reads `packageManager` from `apps/desktop/package.json`. The
`pnpm/action-setup` action itself reads `packageManager` from the **repo-root**
`package.json` by default, and this repository has no root manifest -- which
is why the workflows state the version explicitly at all. If a root
`package.json` is ever added, the action's own resolution changes and this
guard must be revisited.

Usage
-----
    python scripts/dev/verify_pnpm_pin.py

Exit codes:
    0 = every `pnpm/action-setup` step pins the declared `packageManager`
    1 = a step disagrees, or a step is missing its version, or the two
        declarations cannot be read
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_JSON = REPO_ROOT / "apps" / "desktop" / "package.json"
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"

# A step begins with "- <key>:" at some indent inside a job's "steps:" list.
# The key may be ANYTHING -- `name:`, `uses:`, `id:`, `if:`, `env:`,
# `continue-on-error:` -- and the step's FIRST key carries its value. A
# parser that only recognises "- name:" or "- uses:" would MISS a step whose
# first key is `id:` or `if:`, and a step that is missed is a pin that stops
# being checked. So the opening key is captured GENERICALLY.
_STEP_START = re.compile(r"^(\s*)-\s+([A-Za-z0-9_.\-]+)\s*:\s*(.*)$")
# A key at a given indent: "name:", "uses:", "with:"
_KEY = re.compile(r"^(\s*)(?:-\s+)?(name|uses|with)\s*:\s*(.*)$")
# A key inside a mapping: "version:", "package_json_file:", ...
_MAP_KEY = re.compile(r"^\s*([A-Za-z0-9_.\-]+)\s*:\s*(.*)$")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


# YAML's spellings of NULL. A `version: ~` is an ABSENT value to YAML, so the
# guard must read it as absent -- otherwise it would compare the string "~"
# against the declared version and report a disagreement that does not exist.
_YAML_NULLS = {"", "~", "null", "Null", "NULL"}


def _strip_comment(value: str) -> str:
    """Drop a trailing YAML comment from a scalar value.

    A value like `11.21.0  # the pin` is the string "11.21.0" to YAML, but a
    naive scan keeps the comment and would compare "11.21.0  # the pin" against
    the declared version -- a FALSE RED on a correct tree.
    """
    # A '#' only starts a comment when it is at the start of the value or
    # preceded by whitespace, and not inside quotes.
    out = []
    quote = None
    for index, char in enumerate(value):
        if quote:
            out.append(char)
            if char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
            out.append(char)
            continue
        if char == "#" and (index == 0 or value[index - 1].isspace()):
            break
        out.append(char)
    return "".join(out).strip()


def find_pnpm_steps(text: str) -> list[dict]:
    """Return every `pnpm/action-setup` step in a workflow, with its `with:` map.

    The `with:` mapping is collected by INDENT, so a `version:` that is a
    sibling of `with:` rather than inside it is not read as the step's
    version. A `version:` that appears inside the mapping IS read, however
    many comment lines sit between `uses:` and it.
    """
    lines = text.split("\n")
    steps: list[dict] = []
    i = 0
    while i < len(lines):
        match = _STEP_START.match(lines[i])
        if not match:
            i += 1
            continue
        step_indent = len(match.group(1))
        key_indent = step_indent + 2
        step: dict = {"line": i + 1, "uses": None, "name": None, "with": {}}
        # the opening line's own key and value
        opening_key = match.group(2)
        opening_val = _unquote(match.group(3))
        if opening_key in ("name", "uses"):
            step[opening_key] = opening_val
        else:
            # a step opening with any OTHER key (`id:`, `if:`, ...) still
            # needs its `uses:` read from the lines that follow.
            step["_opening_other"] = opening_key
        j = i + 1
        while j < len(lines):
            line = lines[j]
            if not line.strip():
                j += 1
                continue
            cur = _indent(line)
            if cur <= step_indent and re.match(r"^\s*-\s", line):
                break  # the next step begins here
            key_match = _KEY.match(line)
            if key_match and len(key_match.group(1)) == key_indent:
                key, raw = key_match.group(2), key_match.group(3)
                if key == "with":
                    k = j + 1
                    # The `with:` mapping's OWN indent is set by the FIRST key
                    # under it. A key at that indent is a DIRECT child; a key
                    # DEEPER than it belongs to a NESTED sub-mapping, and PyYAML
                    # would NOT see it as `with["version"]` -- so neither must
                    # this parser, or the guard would compare a value the
                    # action never reads.
                    map_indent = None
                    while k < len(lines):
                        inner = lines[k]
                        if not inner.strip():
                            k += 1
                            continue
                        if _indent(inner) <= key_indent:
                            break
                        stripped = inner.strip()
                        if not stripped.startswith("#"):
                            map_match = _MAP_KEY.match(inner)
                            if map_match:
                                inner_indent = _indent(inner)
                                if map_indent is None:
                                    map_indent = inner_indent
                                name = map_match.group(1)
                                value = _unquote(_strip_comment(map_match.group(2)))
                                # only a DIRECT child of `with:` counts, and a
                                # YAML null is an ABSENT value
                                if (
                                    inner_indent == map_indent
                                    and value
                                    and value not in _YAML_NULLS
                                ):
                                    step["with"][name] = value
                        k += 1
                    j = k
                    continue
                if key in ("name", "uses"):
                    step[key] = _unquote(raw)
            j += 1
        if step["uses"] and "pnpm/action-setup" in step["uses"]:
            steps.append(step)
        i = j if j > i else i + 1
    return steps


# --- SELF-TEST CORPUS --------------------------------------------------------
# The adversarial YAML shapes that a future edit could introduce, each with the
# value PyYAML reports for it. These were MEASURED against `yaml.safe_load`
# and are asserted here so the parser's behaviour is pinned IN THE REPOSITORY
# -- not only in a scratch harness that no CI run can see.
#
# A parser that silently stops recognising a shape is worse than no parser:
# the guard reports success while an input goes unchecked. Each case below
# names the shape AND the value that must be read, so a regression fails
# loudly and names itself.
#
# Each entry is (label, workflow-text, expected-version-or-None).
SELF_TEST_CASES: list[tuple[str, str, str | None]] = [
    (
        "a step opening with '- name:'",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a step opening with '- uses:'",
        "jobs:\n  j:\n    steps:\n      - uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a step opening with '- id:'",
        "jobs:\n  j:\n    steps:\n      - id: install-pnpm\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a step opening with '- if:'",
        "jobs:\n  j:\n    steps:\n      - if: github.event_name == 'push'\n"
        "        uses: pnpm/action-setup@v6\n        with:\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a step opening with '- continue-on-error:'",
        "jobs:\n  j:\n    steps:\n      - continue-on-error: true\n"
        "        uses: pnpm/action-setup@v6\n        with:\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a 'version:' inside a NESTED sub-mapping of 'with:'",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          inputs:\n            version: 9.9.9\n",
        None,
    ),
    (
        "a 'version:' that is a SIBLING of 'with:'",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          other: x\n        version: 9.9.9\n",
        None,
    ),
    (
        "a quoted version",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: \"9.9.9\"\n",
        "9.9.9",
    ),
    (
        "a version with a TRAILING COMMENT",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9  # the pin\n",
        "9.9.9",
    ),
    (
        "a step with no 'with:' block at all",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n",
        None,
    ),
    (
        "a four-space-indented direct child",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n            version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a comment inside the 'with:' block",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          # a comment\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a '#' inside a quoted value",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: \"9#9.9.9\"\n",
        "9#9.9.9",
    ),
    (
        "another key before 'version:'",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          run_install: false\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a 'package_json_file' alongside 'version:'",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9\n          package_json_file: package.json\n",
        "9.9.9",
    ),
    (
        "a block scalar in the same job",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9\n"
        "      - name: T\n        run: |\n          echo hi\n",
        "9.9.9",
    ),
    (
        "a non-pnpm action carrying its own 'version:'",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9\n"
        "      - name: Other\n        uses: some/other-action@v1\n"
        "        with:\n          version: 1.2.3\n",
        "9.9.9",
    ),
    (
        "a 'version :' with a space before the colon",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version : 9.9.9\n",
        "9.9.9",
    ),
    (
        "a workflow file starting with a UTF-8 BOM",
        "\ufeffjobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: 9.9.9\n",
        "9.9.9",
    ),
    (
        "a 'version:' that is a YAML null",
        "jobs:\n  j:\n    steps:\n      - name: S\n        uses: pnpm/action-setup@v6\n"
        "        with:\n          version: ~\n",
        None,
    ),
]


def run_self_test() -> list[str]:
    """Assert the parser still reads every shape in the corpus correctly.

    The expected values were MEASURED against `yaml.safe_load`. This runs on
    every CI invocation, so a parser that starts missing a shape -- or starts
    reading one it should not -- fails the guard's own CI step instead of
    silently under-checking.
    """
    failures: list[str] = []
    for label, text, expected in SELF_TEST_CASES:
        found = [s["with"].get("version") for s in find_pnpm_steps(text)]
        if found != [expected]:
            failures.append(f"{label}: expected {[expected]}, read {found}")
    return failures


def _package_json_file_problems(
    rel: str, step: dict, found: str | None, expected: str
) -> list[str]:
    """Check a step's `package_json_file` against its `version`.

    The `pnpm/action-setup` action rejects a step whose `package_json_file`
    declares a DIFFERENT version than the `version` it was given. It does
    NOT reject one whose manifest declares the SAME version -- so a blanket
    "package_json_file is set" failure would false-red a correct tree.

    So the referenced manifest is READ and its `packageManager` compared.
    When it cannot be read, the guard says so rather than asserting a
    disagreement it has not measured.
    """
    reference = step["with"]["package_json_file"]
    manifest = (REPO_ROOT / reference).resolve()
    try:
        manifest.relative_to(REPO_ROOT.resolve())
    except ValueError:
        return [
            f"{rel}:{step['line']}: package_json_file {reference!r} is outside "
            f"the repository, so its declared version cannot be checked against "
            f"the pinned {found!r}"
        ]
    if not manifest.is_file():
        return [
            f"{rel}:{step['line']}: package_json_file {reference!r} does not "
            f"exist, so its declared version cannot be checked against the "
            f"pinned {found!r}"
        ]
    try:
        data = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        return [
            f"{rel}:{step['line']}: package_json_file {reference!r} could not "
            f"be read as JSON ({exc}), so its declared version cannot be "
            f"checked against the pinned {found!r}"
        ]
    field = data.get("packageManager") or ""
    if not field.startswith("pnpm@"):
        return [
            f"{rel}:{step['line']}: package_json_file {reference!r} declares no "
            f"pnpm version (packageManager is {field!r}), so it cannot be "
            f"checked against the pinned {found!r}"
        ]
    declared = field[len("pnpm@"):]
    if declared != found:
        return [
            f"{rel}:{step['line']}: pnpm/action-setup sets "
            f"package_json_file {reference!r}, which declares pnpm {declared}, "
            f"but the step pins {found!r} -- the action rejects the two when "
            f"they disagree"
        ]
    return []


def declared_package_manager() -> str:
    """The pnpm version `apps/desktop/package.json`'s packageManager declares."""
    data = json.loads(PACKAGE_JSON.read_text(encoding="utf-8-sig"))
    field = data.get("packageManager") or ""
    if not field.startswith("pnpm@"):
        raise ValueError(
            f"{PACKAGE_JSON.relative_to(REPO_ROOT)}: packageManager is {field!r}, "
            "which does not name a pnpm version"
        )
    return field[len("pnpm@"):]


def main() -> int:
    # The self-test runs FIRST: if the parser itself has regressed, nothing
    # below it can be trusted, and the guard must say so rather than report a
    # check it did not actually perform.
    self_test_failures = run_self_test()
    if self_test_failures:
        print(
            f"FAIL: the parser self-test failed on {len(self_test_failures)} "
            f"shape(s) -- the guard cannot be trusted:",
            file=sys.stderr,
        )
        for failure in self_test_failures:
            print(f"  - {failure}", file=sys.stderr)
        return 1

    try:
        expected = declared_package_manager()
    except Exception as exc:  # noqa: BLE001 - a guard must report, not crash
        print(f"FAIL: cannot read the declared packageManager: {exc}", file=sys.stderr)
        return 1

    workflows = sorted(WORKFLOW_DIR.glob("*.yml")) + sorted(WORKFLOW_DIR.glob("*.yaml"))
    if not workflows:
        print(f"FAIL: no workflow files found under {WORKFLOW_DIR}", file=sys.stderr)
        return 1

    problems: list[str] = []
    checked = 0
    # Report every site found, not just a count. A checker that prints "3
    # steps checked" is a SUMMARY; printing each site with its file, line and
    # value is a REPORT -- a reader can see what was actually compared, and a
    # site that silently went missing would be visible.
    sites: list[str] = []

    for wf in workflows:
        text = wf.read_text(encoding="utf-8-sig")
        for step in find_pnpm_steps(text):
            checked += 1
            rel = wf.relative_to(REPO_ROOT).as_posix()
            found = step["with"].get("version")
            sites.append(
                f"{rel}:{step['line']}: pnpm/action-setup pins "
                f"{found if found is not None else 'nothing'}"
            )
            if found is None:
                problems.append(
                    f"{rel}:{step['line']}: pnpm/action-setup sets no `with.version`; "
                    f"expected {expected!r}"
                )
                continue
            if found != expected:
                problems.append(
                    f"{rel}:{step['line']}: pnpm/action-setup pins {found!r} but "
                    f"apps/desktop/package.json declares {expected!r}"
                )
            if step["with"].get("package_json_file"):
                problems.extend(
                    _package_json_file_problems(rel, step, found, expected)
                )

    if problems:
        print(f"FAIL: {len(problems)} pnpm pin problem(s):", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    if checked == 0:
        # A guard that finds nothing to check is a vacuous pass: it would report
        # OK while enforcing nothing. This is the same defect class as a
        # positional checker that reports a count instead of resolving every
        # reference -- a summary that hides the absence of the thing checked.
        print(
            "FAIL: no pnpm/action-setup step found in any workflow -- the guard "
            "would check nothing.",
            file=sys.stderr,
        )
        return 1

    print(
        f"OK: {checked} pnpm/action-setup step(s) across {len(workflows)} workflow(s) "
        f"all pin pnpm {expected}, matching apps/desktop/package.json's packageManager."
    )
    for site in sites:
        print(f"  - {site}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
