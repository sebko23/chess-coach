"""Tests for the protocol schema generator (FU-54).

The generator is the mechanism that keeps the PUBLISHED contract
(specs/v2.0/schemas/*.schema.json) in step with the models it is generated
from. A gate that cannot fail on the defect it exists to catch is not evidence
of anything, so every property below is paired with the failure it detects --
and the POSITIVE direction is asserted too, so a test that rejected everything
could not pass.

Mirrors the shape of tests/unit/test_verify_sidecar_payload.py: the positive
case plus one case per failure the guard must catch.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GENERATOR = REPO_ROOT / "tools" / "gen" / "regen_schemas.py"
SCHEMA_DIR = REPO_ROOT / "specs" / "v2.0" / "schemas"

# The nine schemas the protocol's Schema Index (spec §15) names. If the
# protocol's list changes, this test must change with it -- which is the
# point: a new required schema with no model, or with a stale committed file,
# fails HERE rather than silently shipping.
REQUIRED_SCHEMAS = [
    "analyze-request",
    "analyze-result",
    "engine",
    "error",
    "game",
    "job",
    "narration-result",
    "position",
    "ws-envelope",
]


def _run_generator(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(GENERATOR), *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=300,
    )


class TestCommittedSchemas:
    """The committed set must exist and be well-formed."""

    def test_all_nine_protocol_schemas_are_committed(self) -> None:
        """POSITIVE: the protocol names nine schemas and all nine are present.

        This is the assertion that makes the other tests meaningful -- a
        generator that only ever sees one file would pass them.
        """
        for name in REQUIRED_SCHEMAS:
            path = SCHEMA_DIR / f"{name}.schema.json"
            assert path.is_file(), f"{path.name} is not committed"

    def test_no_schema_beyond_the_protocols_nine_is_committed(self) -> None:
        """A committed schema the protocol does not name is a leftover."""
        committed = sorted(p.stem.replace(".schema", "") for p in SCHEMA_DIR.glob("*.schema.json"))
        assert committed == sorted(REQUIRED_SCHEMAS)

    def test_every_committed_schema_is_valid_json(self) -> None:
        for name in REQUIRED_SCHEMAS:
            path = SCHEMA_DIR / f"{name}.schema.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            assert doc.get("$schema"), f"{path.name} has no $schema"
            assert doc.get("$id"), f"{path.name} has no $id"
            assert doc.get("type") == "object", f"{path.name} is not an object schema"
            assert "properties" in doc, f"{path.name} has no properties"


class TestGeneratorGate:
    """The --check gate is the CI assertion; it must bite."""

    def test_check_passes_on_the_committed_set(self) -> None:
        """POSITIVE: the committed set matches the models right now."""
        result = _run_generator("--check")
        assert result.returncode == 0, (
            f"the committed schemas do not match the models:\n{result.stdout}\n{result.stderr}"
        )
        assert "match the regenerated set" in result.stdout

    def test_check_rejects_a_drifted_committed_schema(self) -> None:
        """A committed schema that no longer matches its model must FAIL."""
        target = SCHEMA_DIR / "job.schema.json"
        original_bytes = target.read_bytes()
        original = original_bytes.decode("utf-8")
        try:
            target.write_text(original + "\n", encoding="utf-8")
            result = _run_generator("--check")
            assert result.returncode == 1, (
                "a drifted committed schema was ACCEPTED -- the gate cannot fail "
                f"on the defect it exists to catch.\n{result.stdout}"
            )
            assert "STALE" in result.stdout
        finally:
            target.write_bytes(original_bytes)

    def test_check_rejects_a_missing_committed_schema(self) -> None:
        """A schema the protocol names but that is not committed must FAIL."""
        target = SCHEMA_DIR / "ws-envelope.schema.json"
        original_bytes = target.read_bytes()
        try:
            target.unlink()
            result = _run_generator("--check")
            assert result.returncode == 1, "a missing committed schema was ACCEPTED"
            assert "MISSING" in result.stdout
        finally:
            target.write_bytes(original_bytes)

    def test_self_test_passes(self) -> None:
        """The generator's own self-test proves it detects drift and absence."""
        result = _run_generator("--self-test")
        assert result.returncode == 0, (
            f"the self-test failed -- the gate cannot be trusted:\n{result.stdout}\n{result.stderr}"
        )
        assert "self-test passed" in result.stdout


class TestGeneratorIsWired:
    """The FU-23 defect class: a tool that exists but is never RUN."""

    def test_generator_is_wired_into_ci(self) -> None:
        """CI must RUN the check, or it is not a gate."""
        ci = (REPO_ROOT / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
        assert "tools/gen/regen_schemas.py --check" in ci, (
            "the schema check is not wired into CI -- an unwired tool protects "
            "nothing"
        )

    def test_ci_also_runs_the_self_test(self) -> None:
        """CI must also prove the check can fail, before trusting its green."""
        ci = (REPO_ROOT / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
        assert "tools/gen/regen_schemas.py --self-test" in ci


class TestModelsCoverEverySchema:
    """Each schema needs a model; the schemas README forbids hand-edits."""

    def test_every_schema_has_a_generating_model(self) -> None:
        """A schema with no model could only be hand-written -- which is banned."""
        sys.path.insert(0, str(REPO_ROOT / "libs"))
        try:
            generator = _load_generator_module()
            models = generator._load_models()
        finally:
            sys.path.remove(str(REPO_ROOT / "libs"))
        assert set(models) == set(REQUIRED_SCHEMAS)

    def test_the_four_protocol_shapes_without_models_now_have_them(self) -> None:
        """job, game, position and ws-envelope had NO model before FU-54."""
        sys.path.insert(0, str(REPO_ROOT / "libs"))
        try:
            generator = _load_generator_module()
            models = generator._load_models()
        finally:
            sys.path.remove(str(REPO_ROOT / "libs"))
        for name in ("job", "game", "position", "ws-envelope"):
            assert name in models, f"{name} still has no generating model"


def _load_generator_module():
    """Import the generator by path, the way CI runs it."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("regen_schemas", str(GENERATOR))
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module
