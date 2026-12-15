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
4. When a build has run, the sidecar payload is actually present in the
   directory Tauri consumes it from, under a name the consumer would find.

Checks 1-3 are STATIC and run everywhere. Check 4 needs a build, so it runs
only when the build output directory is given or found.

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

#: The Cargo manifest directory. The sidecar builder writes its payload HERE
#: (`build-sidecar.mjs`: `BIN_DIR` + the target-triple-suffixed name), and
#: Tauri resolves `bundle.externalBin` against this directory -- so this is
#: where the payload the bundler CONSUMES lives.
BIN_DIR = DESKTOP / "src-tauri"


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


#: Where the sidecar builder writes its payload. The builder's `BIN_DIR` is
#: `apps/desktop/src-tauri`, and the file it writes is the one TAURI CONSUMES.
BIN_DIR = DESKTOP / "src-tauri"

#: A payload smaller than this is a stub or a truncated write. The real
#: PyInstaller one-file gateway is tens of megabytes.
MIN_PAYLOAD_BYTES = 1_000_000


def check_payload(bin_dir: Path, name: str) -> list:
    """Return a list of problems with the sidecar payload the builder produced.

    This is the file TAURI CONSUMES: `build-sidecar.mjs` writes
    ``<name>-<target-triple>[.exe]`` into ``apps/desktop/src-tauri``, and
    Tauri resolves ``bundle.externalBin`` against that directory. If the
    payload is not there under that name, the bundler has nothing to copy and
    the packaged app ships without a backend.

    The bundler STRIPS the target triple when it copies the payload into the
    bundle, so the payload inside the installed app carries the BARE name. The
    consumer tries both forms (see `sidecar.rs` `sidecar_path`).
    """
    if not bin_dir.is_dir():
        return [
            f"the Tauri binary directory {bin_dir} does not exist -- "
            f"`pnpm build:sidecar` did not run, so there is no payload for "
            f"the bundler to consume"
        ]
    # a directory with no payload AT ALL is the static-only case, not a
    # defect: the caller asserts a build ran, so report it there

    problems = []
    # the triple-suffixed form is what the build produces and what Tauri wants
    triple_form = sorted(
        p
        for p in bin_dir.glob(f"{name}-*")
        if p.is_file() and p.name != name + ".txt"
    )
    bare_form = [p for p in bin_dir.glob(name) if p.is_file()]

    if not triple_form and not bare_form:
        actual = sorted(
            p.name for p in bin_dir.glob("*") if p.is_file() and p.stat().st_size > 0
        )
        problems.append(
            f"the sidecar payload is not in {bin_dir}: no file carries the name "
            f"{name!r} or {name!r}-<target-triple> (files present: "
            f"{actual[:8] or 'none'}). The bundler would have nothing to copy, "
            f"so the packaged app would ship without a backend."
        )
        return problems

    for path in triple_form + bare_form:
        size = path.stat().st_size
        if size == 0:
            problems.append(
                f"the sidecar payload {path.name} is 0 bytes -- a truncated or "
                f"stub payload is not a sidecar"
            )
        elif size < MIN_PAYLOAD_BYTES:
            problems.append(
                f"the sidecar payload {path.name} is {size} bytes, below the "
                f"{MIN_PAYLOAD_BYTES}-byte floor -- a stub is not a sidecar"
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

        # 4. the payload check, against a directory with no payload
        empty_dir = root / "empty-bin"
        empty_dir.mkdir()
        (empty_dir / "unrelated.txt").write_text("not a sidecar", encoding="utf-8")
        if not check_payload(empty_dir, name):
            problems.append(
                "self-test: check_payload() accepted a directory with no sidecar payload"
            )

        # 5. the payload check, against a ZERO-BYTE payload
        stub_dir = root / "stub-bin"
        stub_dir.mkdir()
        (stub_dir / (name + "-x86_64-pc-windows-msvc.exe")).write_bytes(b"")
        if not check_payload(stub_dir, name):
            problems.append(
                "self-test: check_payload() accepted a 0-byte sidecar payload"
            )

        # 6. the payload check, against a payload that is too small
        small_dir = root / "small-bin"
        small_dir.mkdir()
        (small_dir / (name + "-x86_64-pc-windows-msvc.exe")).write_bytes(b"x" * 16)
        if not check_payload(small_dir, name):
            problems.append(
                "self-test: check_payload() accepted a stub-sized sidecar payload"
            )

        # 7. the payload check, against a REAL payload (must be ACCEPTED)
        good_dir = root / "good-bin"
        good_dir.mkdir()
        (good_dir / (name + "-x86_64-pc-windows-msvc.exe")).write_bytes(
            b"x" * (MIN_PAYLOAD_BYTES + 1)
        )
        if check_payload(good_dir, name):
            problems.append(
                "self-test: check_payload() REJECTED a well-formed sidecar payload"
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
        "--bin-dir",
        type=Path,
        default=None,
        help=(
            "the directory the sidecar payload was built into "
            f"(default: {BIN_DIR} if it exists)"
        ),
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

    if args.bin_dir is None:
        # The DEFAULT invocation is STATIC: it checks the name contract only.
        # `apps/desktop/src-tauri/` exists in every checkout (it holds
        # Cargo.toml, build.rs and src/), so its presence is NOT evidence that
        # a build ran. Asserting the payload there would fail on any tree
        # where nothing was built.
        print(
            "OK: the sidecar name contract holds "
            f"(builder, consumer and bundle.externalBin all use {name!r}); "
            f"the payload check runs only against a built tree "
            f"(pass --bin-dir)"
        )
        return 0

    problems = check_payload(args.bin_dir, name)
    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1

    print(
        f"OK: the sidecar name contract holds and the build produced the "
        f"{name!r} payload the bundler consumes"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
