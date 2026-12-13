#!/usr/bin/env python3
"""Assert that the desktop app's sidecar NAME contract holds, and that the
Tauri bundle carries the sidecar payload it was told to carry.

WHY THIS EXISTS
---------------
The sidecar's file name is written down TWICE, in TWO different languages:

* ``apps/desktop/scripts/build-sidecar.mjs`` -- ``const NAME = "chess-coach-gateway";``
  (the BUILDER writes the payload under that name)
* ``apps/desktop/src-tauri/src/sidecar.rs`` -- ``pub const SIDECAR_BIN_NAME: &str =
  "chess-coach-gateway";`` (the CONSUMER looks the payload up under that name)

Tauri resolves ``bundle.externalBin`` against the Cargo manifest directory and
expects ``<name>-<target-triple>[.exe]``. So the builder and the consumer must
agree on BOTH the base name AND the placement, and nothing checked that.

The existing ``scripts/dev/verify_tauri_installers.py`` asserts that the MSI
and the NSIS installer were produced. It does NOT assert anything about the
sidecar: ``check_bundle()`` never mentions the sidecar, ``resources/`` or
``externalBin``. The PyInstaller smoke test
(``tests/integration/test_pyinstaller_binary.py``) proves the PyInstaller
binary serves ``/v1/system/health`` -- but it builds the binary directly and
never goes through the Tauri packaging path.

The consequence of that gap: if either literal changes, ``pnpm build`` still
succeeds, both installers still appear, CI stays green -- and the packaged app
silently cannot find its backend, because the name the bundler copied under
is not the name the runtime looks for.

WHAT IT ASSERTS
---------------
1. The base name in the JS builder and the base name in the Rust consumer are
   the SAME string.
2. ``bundle.externalBin`` in ``tauri.conf.json`` lists that same name.
3. The Rust consumer derives the ``<name>-<triple>`` form that Tauri expects
   from that same constant -- read from the source, not assumed.
4. When a bundle directory is available, the sidecar payload is actually
   present in it, under a name the consumer would find.

Checks 1-3 are STATIC and run everywhere. Check 4 needs a build, so it runs
only when a bundle directory is given or found.

WHY A TRACKED SCRIPT AND NOT INLINE SHELL
------------------------------------------
Same reason as ``verify_tauri_installers.py``: the assertion has to be
testable away from CI. See ``--self-test`` below.

Exit codes:
    0 - the contract holds (or the self-test passed)
    1 - the contract is broken, or the self-test failed
    2 - the repository's own sources could not be read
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

#: The sources the contract is derived from. Module-level so the self-test can
#: substitute a BROKEN source and prove the real check rejects it.
BUILDER = DESKTOP / "scripts" / "build-sidecar.mjs"
CONSUMER = DESKTOP / "src-tauri" / "src" / "sidecar.rs"
TAURI_CONF = DESKTOP / "src-tauri" / "tauri.conf.json"

#: Tauri writes its bundles under this directory, relative to the crate.
BUNDLE_DIR = DESKTOP / "src-tauri" / "target" / "release" / "bundle"


def _fail(message: str) -> int:
    print(f"FAIL: {message}", file=sys.stderr)
    return 1


def _config_error(message: str) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return 2


def builder_name(builder: Path = None) -> str:
    """The base name the JS builder writes the payload under."""
    path = builder if builder is not None else BUILDER
    text = path.read_text(encoding="utf-8")
    m = re.search(r"""const\s+NAME\s*=\s*["']([^"']+)["']""", text)
    if not m:
        raise ValueError(f'could not find `const NAME = "..."` in {path}')
    return m.group(1)


def consumer_name(consumer: Path = None) -> str:
    """The base name the Rust consumer looks the payload up under."""
    path = consumer if consumer is not None else CONSUMER
    text = path.read_text(encoding="utf-8")
    m = re.search(
        r"""pub\s+const\s+SIDECAR_BIN_NAME\s*:\s*&str\s*=\s*"([^"]+)\"""", text
    )
    if not m:
        raise ValueError(
            f'could not find `pub const SIDECAR_BIN_NAME: &str = "..."` in {path}'
        )
    return m.group(1)


def external_bin(conf_path: Path = None) -> list:
    """The `bundle.externalBin` entries from the repository's own config."""
    path = conf_path if conf_path is not None else TAURI_CONF
    conf = json.loads(path.read_text(encoding="utf-8"))
    entries = conf.get("bundle", {}).get("externalBin", [])
    if not isinstance(entries, list):
        raise ValueError("bundle.externalBin is not a list")
    return [str(e) for e in entries]


def consumer_forms(name: str, consumer: Path = None) -> list:
    """The two name forms the Rust consumer builds.

    Read from the SOURCE rather than assumed, so a change to the consumer is
    visible here instead of being silently assumed away.
    """
    path = consumer if consumer is not None else CONSUMER
    text = path.read_text(encoding="utf-8")
    forms = []
    if re.search(r'format!\("\{SIDECAR_BIN_NAME\}\{exe_suffix\}"\)', text):
        forms.append(name)
    if re.search(
        r'format!\("\{SIDECAR_BIN_NAME\}-\{\}\{exe_suffix\}",\s*target_triple\(\)\)', text
    ):
        forms.append(f"{name}-<triple>")
    return forms


def check_contract(
    builder: Path = None,
    consumer: Path = None,
    conf_path: Path = None,
) -> list:
    """Return a list of problems with the name contract. Empty means good.

    The three source paths are parameters so the self-test can point this
    function at BROKEN sources and prove it rejects them -- the self-test
    calls THIS function, not a restatement of it.
    """
    problems = []

    try:
        built = builder_name(builder)
    except (OSError, ValueError) as exc:
        return [str(exc)]
    try:
        looked_up = consumer_name(consumer)
    except (OSError, ValueError) as exc:
        return [str(exc)]
    try:
        external = external_bin(conf_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [str(exc)]

    if built != looked_up:
        problems.append(
            f"the sidecar base name differs between the builder and the consumer: "
            f"the builder writes {built!r}, the consumer looks up {looked_up!r}. "
            f"The bundler copies the payload under the builder's name, so the "
            f"packaged app would not find it."
        )

    if built not in external:
        problems.append(
            f"bundle.externalBin does not list {built!r} (it lists {external!r}); "
            f"the bundler would not copy the sidecar payload at all."
        )

    forms = consumer_forms(built, consumer)
    if f"{built}-<triple>" not in forms:
        problems.append(
            f"the consumer does not derive the <name>-<triple> form that Tauri "
            f"expects from {built!r} (it derives {forms!r}); the payload the "
            f"bundler copies would not be found at runtime."
        )

    return problems


def check_bundle(bundle_dir: Path, name: str) -> list:
    """Return a list of problems with a bundle directory's sidecar payload."""
    if not bundle_dir.is_dir():
        return [
            f"the bundle directory {bundle_dir} does not exist -- "
            f"`tauri build` did not produce anything to check"
        ]

    problems = []
    # The bundler strips the target triple from the copied payload's name, so
    # the payload in the bundle is the BARE name. Accept either form: a
    # payload under the triple-suffixed name is also findable by the
    # consumer's bare-name branch.
    found = [
        p
        for p in bundle_dir.rglob("*")
        if p.is_file()
        and (p.name == name or p.name.startswith(name + "-"))
        and p.name != name + ".txt"
    ]

    if not found:
        actual = sorted(
            p.name for p in bundle_dir.rglob("*") if p.is_file() and p.stat().st_size > 0
        )
        problems.append(
            f"the sidecar payload {name!r} is not in the bundle: no file under "
            f"{bundle_dir} carries that name (files present: {actual[:8] or 'none'})"
        )
        return problems

    for path in found:
        if path.stat().st_size == 0:
            problems.append(
                f"the sidecar payload {path.name} is 0 bytes -- a truncated or "
                f"stub payload is not a sidecar"
            )
    return problems


def run_self_test(name: str) -> int:
    """Prove the checks can FAIL. Without this, a check that has never been
    seen failing is not yet a check.

    Each fixture is pointed at the REAL ``check_contract()`` and the REAL
    ``check_bundle()`` -- not at a restatement of them -- so a defect in
    those functions is caught here rather than in CI.

    Fixtures, each asserted to be REJECTED:

    * a consumer whose SIDECAR_BIN_NAME differs from the builder's;
    * a config whose ``externalBin`` omits the name;
    * a consumer that does not derive the ``<name>-<triple>`` form;
    * a bundle directory with no sidecar payload.
    """
    problems = []

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. the name-agreement check, against a consumer that disagrees
        mismatched = root / "sidecar.rs"
        mismatched.write_text(
            'pub const SIDECAR_BIN_NAME: &str = "a-different-name";\n', encoding="utf-8"
        )
        if not check_contract(consumer=mismatched):
            problems.append(
                "self-test: check_contract() accepted a consumer whose sidecar "
                "name differs from the builder's"
            )

        # 2. the externalBin check, against a config that omits the name
        conf = json.loads(TAURI_CONF.read_text(encoding="utf-8"))
        real_external = conf.get("bundle", {}).get("externalBin", [])
        if not real_external:
            problems.append(
                "self-test: the real tauri.conf.json has no externalBin, so the "
                "fixture would not exercise the check"
            )
        omits = root / "tauri.conf.json"
        omits.write_text(
            json.dumps({"bundle": {"externalBin": []}}), encoding="utf-8"
        )
        if not check_contract(conf_path=omits):
            problems.append(
                "self-test: check_contract() accepted a config whose "
                "bundle.externalBin omits the sidecar name"
            )

        # 3. the triple-form check, against a consumer that does not derive it
        no_triple = root / "sidecar_no_triple.rs"
        no_triple.write_text(
            'pub const SIDECAR_BIN_NAME: &str = "chess-coach-gateway";\n'
            'fn x() { let _ = format!("{SIDECAR_BIN_NAME}{exe_suffix}"); }\n',
            encoding="utf-8",
        )
        if not check_contract(consumer=no_triple):
            problems.append(
                "self-test: check_contract() accepted a consumer that does not "
                "derive the <name>-<triple> form"
            )

        # 4. the bundle check, against a bundle with no payload
        empty_bundle = root / "bundle"
        empty_bundle.mkdir()
        (empty_bundle / "unrelated.txt").write_text("not a sidecar", encoding="utf-8")
        if not check_bundle(empty_bundle, name):
            problems.append(
                "self-test: check_bundle() accepted a bundle with no sidecar payload"
            )

        # 5. the bundle check, against a ZERO-BYTE payload
        stub_bundle = root / "stub-bundle"
        stub_bundle.mkdir()
        (stub_bundle / name).write_bytes(b"")
        if not check_bundle(stub_bundle, name):
            problems.append(
                "self-test: check_bundle() accepted a 0-byte sidecar payload"
            )

    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1

    print("OK: the self-test proves each check rejects a broken input")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="prove the checks can fail, without needing a build",
    )
    parser.add_argument(
        "--bundle-dir",
        type=Path,
        default=None,
        help=f"the bundle directory to check (default: {BUNDLE_DIR} if it exists)",
    )
    args = parser.parse_args()

    try:
        name = builder_name()
    except (OSError, ValueError) as exc:
        return _config_error(str(exc))

    if args.self_test:
        return run_self_test(name)

    problems = check_contract()
    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1

    bundle_dir = args.bundle_dir
    if bundle_dir is None:
        if not BUNDLE_DIR.is_dir():
            # The static contract is what CI can check without a build; the
            # payload check needs a bundle, which only a build produces.
            print(
                "OK: the sidecar name contract holds "
                f"(builder, consumer and bundle.externalBin all use {name!r}); "
                f"no bundle directory at {BUNDLE_DIR}, so the payload check was skipped"
            )
            return 0
        bundle_dir = BUNDLE_DIR

    problems = check_bundle(bundle_dir, name)
    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1

    print(
        f"OK: the sidecar name contract holds and the bundle carries the "
        f"{name!r} payload"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
