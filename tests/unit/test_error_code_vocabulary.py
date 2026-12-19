"""FU-64 — the published §10 error-code vocabulary and the registry must agree.

The protocol §10 table is the normative list of public error codes. The gateway
emits ``ErrorCode`` values, so the registry's public (dot-free, snake_case)
codes must be exactly the §10 table's codes, and the vector generator's
``ERROR_CODES`` list must name the same set.

The failure these tests exist to catch is the one FU-64 recorded: a §10 table
listing ``auth_required`` / ``not_found`` while ``codes.py`` emitted
``client.unauthorized`` / ``client.not_found``, so a client that switched on the
published code never received it. Each guard is paired with a negative control
proving the comparison bites.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SPEC = REPO_ROOT / "specs" / "v2.0" / "chess-coach-protocol-v2.md"
REGEN_VECTORS = REPO_ROOT / "tools" / "gen" / "regen_vectors.py"

sys.path.insert(0, str(REPO_ROOT / "libs"))

from chess_coach.errors import ErrorCode  # noqa: E402


def _spec_error_codes(spec_text: str) -> list[str]:
    """The codes named by the ``## 10. Error Code Table`` rows, in table order.

    Only the table's first column counts; prose before the next ``## `` heading
    is ignored, so a name mentioned in a sentence is not a table row.
    """
    heading = "## 10. Error Code Table"
    start = spec_text.index(heading)
    rest = spec_text[start:]
    end = rest.find("\n## ", len(heading))
    section = rest if end == -1 else rest[:end]
    return re.findall(r"^\|\s*`([a-z_]+)`\s*\|", section, re.M)


def _registry_public_codes() -> list[str]:
    """Registry values that are not namespaced (no dot): the public vocabulary."""
    return sorted(c.value for c in ErrorCode if "." not in c.value)


def _generator_error_codes() -> list[str]:
    """``ERROR_CODES`` from tools/gen/regen_vectors.py, loaded by path."""
    spec = importlib.util.spec_from_file_location("_fu64_regen_vectors", REGEN_VECTORS)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.ERROR_CODES)


class TestSection10Agreement:
    def test_the_spec_section_10_table_names_twelve_codes(self) -> None:
        """POSITIVE: the parse finds the §10 table and it is not empty."""
        codes = _spec_error_codes(SPEC.read_text(encoding="utf-8"))
        assert len(codes) == 12, codes
        assert len(set(codes)) == len(codes), "duplicate code in §10"

    def test_registry_public_codes_equal_the_spec_section_10_codes(self) -> None:
        """The registry's public codes are exactly the §10 table's codes."""
        spec_codes = set(_spec_error_codes(SPEC.read_text(encoding="utf-8")))
        registry = set(_registry_public_codes())
        assert registry == spec_codes, (
            "the §10 table and the registry disagree: "
            f"in spec only={sorted(spec_codes - registry)}, "
            f"in registry only={sorted(registry - spec_codes)}"
        )

    def test_generator_error_codes_equal_the_spec_section_10_codes(self) -> None:
        """The vector generator's ERROR_CODES names the same set as §10."""
        spec_codes = set(_spec_error_codes(SPEC.read_text(encoding="utf-8")))
        generator = set(_generator_error_codes())
        assert generator == spec_codes, (
            "regen_vectors.ERROR_CODES and the §10 table disagree: "
            f"in spec only={sorted(spec_codes - generator)}, "
            f"in generator only={sorted(generator - spec_codes)}"
        )

    def test_the_public_codes_are_snake_case_and_dot_free(self) -> None:
        """Every public (§10) code is flat snake_case, not a dotted name."""
        for code in _registry_public_codes():
            assert re.fullmatch(r"[a-z][a-z0-9_]*", code), code


class TestNegativeControls:
    def test_a_renamed_section_10_row_is_detected(self) -> None:
        """NEGATIVE CONTROL: renaming a §10 row breaks the registry agreement.

        The comparison above must fail on drift, not pass because both sides
        were read from the same place.
        """
        text = SPEC.read_text(encoding="utf-8")
        mutated = text.replace("| `auth_required` |", "| `auth_renamed` |")
        assert mutated != text
        spec_codes = set(_spec_error_codes(mutated))
        registry = set(_registry_public_codes())
        assert spec_codes != registry

    def test_a_dotted_registry_code_does_not_count_as_public(self) -> None:
        """A namespaced code is an internal extension, not a §10 public code."""
        dotted = {c.value for c in ErrorCode if "." in c.value}
        assert dotted, "expected some internal namespaced codes to exist"
        assert not (dotted & set(_registry_public_codes()))
