"""Tests for the protocol's reference test vectors (FU-53).

Each test is paired with the failure it exists to catch, and the suite includes
the POSITIVE direction -- a guard that rejected everything would pass a suite
with no negative controls.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GEN = REPO / "tools" / "gen"
VECTORS = REPO / "specs" / "v2.0" / "tests" / "vectors.json"
CASES = REPO / "specs" / "v2.0" / "tests" / "cases"
SCHEMAS = REPO / "specs" / "v2.0" / "schemas"

sys.path.insert(0, str(GEN))


def _run(args: list[str], cwd: Path = REPO) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


# ---------------------------------------------------------------- the suite


def test_the_committed_vectors_match_the_regenerated_set() -> None:
    """POSITIVE: the committed suite is what the generator produces."""
    result = _run(["tools/gen/regen_vectors.py", "--check"])
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_missing_case_file_is_rejected() -> None:
    """A case file deleted from disk must fail the check, not pass silently."""
    victim = sorted(CASES.glob("*.json"))[0]
    original = victim.read_bytes()
    try:
        victim.unlink()
        result = _run(["tools/gen/regen_vectors.py", "--check"])
        assert result.returncode == 1, "the check passed with a case file missing"
        assert "does not match" in result.stdout or "missing" in result.stdout
    finally:
        victim.write_bytes(original)


def test_a_stale_case_file_is_rejected() -> None:
    """A case file left over from an older generation must be caught."""
    stale = CASES / "stale-case-that-should-not-exist.json"
    stale.write_text("{}\n", encoding="utf-8")
    try:
        result = _run(["tools/gen/regen_vectors.py", "--check"])
        assert result.returncode == 1, "the check passed with a stale case file present"
        assert "stale" in result.stdout.lower()
    finally:
        stale.unlink()


def test_a_changed_schema_makes_the_vectors_stale() -> None:
    """The vectors are DERIVED from the schemas, so a schema change must fail.

    This is the property that makes the suite worth having: it cannot drift
    from the contract it describes.
    """
    # v2.0: `job` is a reserved schema no case binds, so mutating it would not
    # change the regenerated suite. `game` is bound by three cases.
    victim = SCHEMAS / "game.schema.json"
    original = victim.read_bytes()
    try:
        doc = json.loads(original.decode("utf-8"))
        doc.setdefault("properties", {})["pgn"] = {
            **doc.get("properties", {}).get("pgn", {}),
            "description": "MUTATED FOR THE TEST",
        }
        victim.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result = _run(["tools/gen/regen_vectors.py", "--check"])
        assert result.returncode == 1, "the check passed with a mutated schema"
    finally:
        victim.write_bytes(original)


def test_an_edited_vector_payload_is_rejected() -> None:
    """A hand-edited payload must fail the check -- hand-edits are not accepted."""
    victim = sorted(CASES.glob("*.json"))[0]
    original = victim.read_bytes()
    try:
        doc = json.loads(original.decode("utf-8"))
        doc["payload"] = {"hand": "edited"}
        victim.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result = _run(["tools/gen/regen_vectors.py", "--check"])
        assert result.returncode == 1, "the check passed with a hand-edited payload"
    finally:
        victim.write_bytes(original)


# ------------------------------------------------------- the coverage check


def test_the_coverage_check_passes_on_this_tree() -> None:
    """POSITIVE: the coverage check agrees with the tree it is looking at."""
    result = _run(["tools/gen/check_vector_coverage.py"])
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_coverage_check_reports_the_named_but_unserved_gap() -> None:
    """The gap must be REPORTED, with a count -- not silently absent.

    The report is the whole point of the check: a coverage number that
    described only the written vectors would be readable as "the protocol is
    implemented", which it is not.
    """
    result = _run(["tools/gen/check_vector_coverage.py"])
    assert result.returncode == 0
    assert "NOT served by the backend" in result.stdout
    # FU-57 (2026-12-16): the gap is now split into the part that HAS a vector
    # (derived from a §15 schema) and the part that has NO published schema.
    assert "SCHEMA gap" in result.stdout
    assert "have NO published payload schema" in result.stdout


def test_the_coverage_check_fails_when_a_covered_endpoint_is_dropped() -> None:
    """Removing a covered endpoint from the index must fail the check."""
    original = VECTORS.read_bytes()
    try:
        doc = json.loads(original.decode("utf-8"))
        doc["coverage"]["http_endpoints_covered"] = [
            e for e in doc["coverage"]["http_endpoints_covered"] if e != "GET /engines"
        ]
        VECTORS.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result = _run(["tools/gen/check_vector_coverage.py"])
        assert result.returncode == 1, "the check passed with a covered endpoint dropped"
        assert "no vector" in result.stdout
    finally:
        VECTORS.write_bytes(original)


def test_the_coverage_check_fails_when_a_topic_is_dropped() -> None:
    """Removing a topic from the index must fail the check."""
    original = VECTORS.read_bytes()
    try:
        doc = json.loads(original.decode("utf-8"))
        doc["coverage"]["ws_topics_covered"] = [
            t for t in doc["coverage"]["ws_topics_covered"] if t != "system.health"
        ]
        VECTORS.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result = _run(["tools/gen/check_vector_coverage.py"])
        assert result.returncode == 1, "the check passed with a topic dropped"
        assert "no vector" in result.stdout
    finally:
        VECTORS.write_bytes(original)


# ------------------------------------------------------- the suite's content


def test_the_suite_covers_what_it_claims() -> None:
    """The coverage map and the case list must agree with each other."""
    suite = json.loads(VECTORS.read_text(encoding="utf-8"))
    cases = suite["cases"]
    coverage = suite["coverage"]
    assert len(cases) == len({c["id"] for c in cases}), "duplicate case ids"
    http = [c for c in cases if c["category"] == "http"]
    ws = [c for c in cases if c["category"] == "ws"]
    err = [c for c in cases if c["category"] == "error"]
    assert len(http) == len(coverage["http_endpoints_covered"])
    assert len(ws) == len(coverage["ws_topics_covered"])
    assert len(err) == len(coverage["error_codes_covered"])
    # No auth category: §2 defines one authentication mechanism, and a static
    # payload vector cannot establish it (it is a live-request property).
    assert {c["category"] for c in cases} == {"http", "ws", "error"}


def test_the_suite_has_no_schema_less_case() -> None:
    """Every committed case must declare a schema, or it proves nothing.

    The v1.0 suite carried two schema-less "auth mode" cases that the linter
    could only SKIP; a skipped case is not a conformance case.
    """
    suite = json.loads(VECTORS.read_text(encoding="utf-8"))
    for case in suite["cases"]:
        assert case.get("schema"), f"{case['id']} declares no schema"
        assert case.get("category") != "auth", f"{case['id']} is an auth case"


def test_every_case_names_a_schema_that_exists() -> None:
    """A case that names a schema which is not published would be unverifiable."""
    suite = json.loads(VECTORS.read_text(encoding="utf-8"))
    for case in suite["cases"]:
        for key in ("schema", "payload_schema"):
            name = case.get(key)
            if name:
                path = SCHEMAS / f"{name}.schema.json"
                assert path.is_file(), f"{case['id']} names a missing schema: {name}"


def test_every_case_carries_its_schema_digest() -> None:
    """Provenance: a consumer must be able to tell which contract it tests."""
    suite = json.loads(VECTORS.read_text(encoding="utf-8"))
    for case in suite["cases"]:
        pairs = (("schema_sha256", "schema"), ("payload_schema_sha256", "payload_schema"))
        for key, name_key in pairs:
            name = case.get(name_key)
            if name:
                digest = case.get(key)
                assert digest, f"{case['id']} has no digest for {name}"
                import hashlib

                actual = hashlib.sha256((SCHEMAS / f"{name}.schema.json").read_bytes()).hexdigest()
                assert digest == actual, (
                    f"{case['id']} carries a stale digest for {name}"
                )


def test_the_index_and_the_case_files_agree() -> None:
    """Each case file must be byte-equal in CONTENT to its index entry."""
    suite = json.loads(VECTORS.read_text(encoding="utf-8"))
    for case in suite["cases"]:
        path = CASES / f"{case['id']}.json"
        assert path.is_file(), f"missing case file: {path.name}"
        assert json.loads(path.read_text(encoding="utf-8")) == case, (
            f"{path.name} disagrees with the index"
        )


def test_every_ws_case_carries_the_session_trio() -> None:
    """Each WS vector must describe a full session: subscribe / event / unsubscribe.

    §14 names the trio explicitly; the suite had the two control frames and no
    event frame. The event frame is the one that carries the topic payload
    where §15 publishes a schema.
    """
    suite = json.loads(VECTORS.read_text(encoding="utf-8"))
    ws = [c for c in suite["cases"] if c["category"] == "ws"]
    assert ws, "no WS cases in the suite"
    for case in ws:
        assert {"subscribe_frame", "event_frame", "unsubscribe_frame"} <= set(case), (
            f"{case['id']} is missing a session frame"
        )
        assert case["event_frame"]["type"] == "event"
        if "payload_schema" in case:
            assert case["event_frame"].get("payload") == case["payload_example"], (
                f"{case['id']} event payload disagrees with its payload_example"
            )


# ------------------------------------------------------------- the CI wiring


def test_the_vector_gates_are_wired_into_ci() -> None:
    """The gates must be CI-WIRED -- an unwired tool is not a gate."""
    workflow = (REPO / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
    assert "tools/gen/regen_vectors.py" in workflow, (
        "the vector generator is not wired into CI"
    )
    assert "tools/gen/check_vector_coverage.py" in workflow, (
        "the coverage check is not wired into CI"
    )
