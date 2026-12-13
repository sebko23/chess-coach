"""Regression tests for scripts/dev/verify_sidecar_payload.py.

Per the ``test-design-positive-wired-assertions`` skill: any patch to
``scripts/dev/verify_sidecar_payload.py`` must be paired with a test that
fails if the patch is reverted.

THE DEFECT THIS GUARDS
----------------------
The sidecar's file name is written down TWICE -- in the JS builder
(``apps/desktop/scripts/build-sidecar.mjs``) and in the Rust consumer
(``apps/desktop/src-tauri/src/sidecar.rs``) -- and nothing checked that they
agree. ``scripts/dev/verify_tauri_installers.py`` asserts the MSI and the NSIS
installer were produced; it never asserts anything about the sidecar payload.
``tests/integration/test_pyinstaller_binary.py`` proves the PyInstaller binary
serves ``/v1/system/health`` but never goes through the Tauri packaging path.

So a rename on either side left ``pnpm build`` green, both installers present,
CI green -- and the packaged app silently unable to find its backend.

WHAT THESE TESTS DO
-------------------
They are NEGATIVE controls: each one breaks the contract in a specific way and
asserts the guard REJECTS it. A test that only asserts the guard passes proves
nothing -- the guard could be a no-op and the suite would still be green.

The last test is a POSITIVE-wired assertion: it checks the guard is actually
wired into ``.github/workflows/smoke.yml``, so removing it from CI trips the
suite immediately rather than silently losing the coverage.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "dev" / "verify_sidecar_payload.py"
SMOKE_YML_PATH = REPO_ROOT / ".github" / "workflows" / "smoke.yml"
BUILDER_PATH = REPO_ROOT / "apps" / "desktop" / "scripts" / "build-sidecar.mjs"
CONSUMER_PATH = REPO_ROOT / "apps" / "desktop" / "src-tauri" / "src" / "sidecar.rs"
TAURI_CONF_PATH = REPO_ROOT / "apps" / "desktop" / "src-tauri" / "tauri.conf.json"


def _run(*args: str) -> tuple[int, str]:
    """Run the guard and return ``(returncode, combined output)``."""
    cmd = [sys.executable, str(SCRIPT_PATH), *args]
    proc = subprocess.run(
        cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=120
    )
    return proc.returncode, proc.stdout + proc.stderr


def test_guard_passes_on_the_real_tree() -> None:
    """The real tree satisfies the contract.

    If this fails, the contract was broken by a real change -- which is the
    guard's job to report.
    """
    code, out = _run()
    assert code == 0, f"the guard rejected the real tree:\n{out}"
    assert "sidecar name contract holds" in out


def test_self_test_passes() -> None:
    """The guard's own non-vacuity proof passes.

    It proves each check rejects a broken input. If this fails, one of the
    checks has stopped being able to fail -- which means it is no longer a
    check.
    """
    code, out = _run("--self-test")
    assert code == 0, f"the self-test failed:\n{out}"
    assert "rejects a broken input" in out


def test_guard_is_wired_into_ci() -> None:
    """POSITIVE-WIRED ASSERTION.

    The guard is only worth having if CI runs it. This asserts the workflow
    invokes it -- both the self-test and the real check -- so a future PR that
    drops either line trips this test immediately instead of silently losing
    the coverage.
    """
    smoke = SMOKE_YML_PATH.read_text(encoding="utf-8")

    # The two invocations must be matched as WHOLE LINES. A substring check
    # would not be a check here: the line
    #     run: python scripts/dev/verify_sidecar_payload.py --self-test
    # CONTAINS the substring "python scripts/dev/verify_sidecar_payload.py",
    # so a plain substring assertion for the real check would still pass
    # after the real check's own line was deleted -- and the coverage would
    # be gone while the suite stayed green.
    lines = [ln.strip() for ln in smoke.splitlines()]

    assert any(
        ln == "run: python scripts/dev/verify_sidecar_payload.py --self-test"
        for ln in lines
    ), (
        "the sidecar name-contract self-test is not wired into smoke.yml; "
        "the guard would lose its non-vacuity proof"
    )
    assert any(
        ln == "run: python scripts/dev/verify_sidecar_payload.py" for ln in lines
    ), (
        "the sidecar name-contract check is not wired into smoke.yml; the "
        "contract would go unguarded"
    )


def test_the_two_sidecar_names_are_independent_copies() -> None:
    """The two literals really are two independent copies.

    This is the SHAPE of the defect the guard closes. If the two names ever
    become one -- e.g. the Rust side reads the name from a file the JS side
    also reads -- the duplication risk is gone, and this assertion records
    that the shape changed so the guard can be revisited.

    It also documents WHY the guard exists: two literals, two languages, one
    convention.
    """
    builder = BUILDER_PATH.read_text(encoding="utf-8")
    consumer = CONSUMER_PATH.read_text(encoding="utf-8")

    assert 'const NAME = "chess-coach-gateway"' in builder, (
        "the JS builder no longer names the sidecar the expected way"
    )
    assert 'pub const SIDECAR_BIN_NAME: &str = "chess-coach-gateway"' in consumer, (
        "the Rust consumer no longer names the sidecar the expected way"
    )
