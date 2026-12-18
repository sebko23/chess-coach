"""Tests for the captured-trace linter (FU-56).

Protocol §14 asks for *a linter that consumes the JSON Schemas (§15) and
validates any captured trace*. This suite pairs each test with the failure it
exists to catch, and includes the POSITIVE direction: a guard that rejected
everything would pass a suite with no negative controls.

The linter's own ``--self-test`` proves the same thing from inside the tool;
this suite proves it from OUTSIDE, against the committed tree and the CI
wiring.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GEN = REPO / "tools" / "gen"
LINTER = GEN / "validate_trace.py"
CASES = REPO / "specs" / "v2.0" / "tests" / "cases"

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


# ------------------------------------------------- the committed vectors pass


def test_the_committed_vectors_validate_against_the_schemas() -> None:
    """POSITIVE: every committed vector satisfies the schema it names.

    This is the assertion that would have caught the FU-56 generator defect:
    the vectors used to ship ``{"error": {}}`` -- an instance that violates the
    error schema's own ``required`` list -- and the drift gate could not see
    it, because the gate compares the committed vectors against the broken
    generator's output and a broken generator is self-consistent.
    """
    result = _run(["tools/gen/validate_trace.py", "--trace-dir", str(CASES)])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK:" in result.stdout, result.stdout


def test_the_linter_reports_its_denominator() -> None:
    """The summary must name how many traces it validated AND how many it skipped.

    A summary that only names the passing count can hide a linter that skipped
    most of the input. Every v2.0 case declares a schema, so the denominator
    is 23 of 23 with 0 skipped (9 HTTP, 2 WS, 12 error; the v1.0 job vectors
    and the two schema-less auth cases withdrew).
    """
    result = _run(["tools/gen/validate_trace.py", "--trace-dir", str(CASES)])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "23 of 23" in result.stdout, result.stdout
    assert "0 skipped" in result.stdout, result.stdout


def test_the_linters_own_self_test_passes() -> None:
    """The tool proves it can fail before anyone trusts a green result."""
    result = _run(["tools/gen/validate_trace.py", "--self-test"])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "attacks rejected for the right reason" in result.stdout, result.stdout


def test_a_ws_cases_frames_are_validated_against_the_envelope_schema() -> None:
    """A WS case's subscribe/unsubscribe frames MUST be validated.

    The frames are not the case's payload, so the payload-binding path never
    sees them -- but they are exactly the shape a consumer parses, and §3.3
    requires every frame to carry id, ts, type and topic.

    This is not hypothetical: the frames the suite carried omitted ``id`` and
    ``ts``, so they were never schema-valid, and nothing noticed because the
    drift gate compares the vectors against the generator rather than against
    the schema.
    """
    case = CASES / "ws-system-health.json"
    original = case.read_text(encoding="utf-8")
    try:
        doc = json.loads(original)
        for key in ("subscribe_frame", "unsubscribe_frame"):
            frame = doc.get(key)
            assert frame is not None, f"the case must carry a {key}"
            assert "ts" in frame, f"{key} must carry the timestamp the schema requires"
            assert "id" in frame, f"{key} must carry the id the schema requires"
        result = _run(["tools/gen/validate_trace.py", "--trace", str(case)])
        assert result.returncode == 0, result.stdout + result.stderr
    finally:
        case.write_text(original, encoding="utf-8")


def test_every_ws_case_carries_the_full_session_trio() -> None:
    """Each WS case must carry subscribe / event / unsubscribe -- §14's trio.

    §14 asks for WS sessions "including subscribe / event / unsubscribe". The
    suite carried subscribe and unsubscribe and NO event frame, so the one
    frame a consumer parses for CONTENT was the one frame the vectors did not
    describe. It is a property of the topic protocol (§3.3/§5) exactly as the
    other two frames are.
    """
    cases = sorted(CASES.glob("ws-*.json"))
    assert cases, "no WS cases found"
    for path in cases:
        doc = json.loads(path.read_text(encoding="utf-8"))
        for key in ("subscribe_frame", "event_frame", "unsubscribe_frame"):
            assert key in doc, f"{path.name} carries no {key}"
        types = [doc[k]["type"] for k in
                 ("subscribe_frame", "event_frame", "unsubscribe_frame")]
        assert types == ["subscribe", "event", "unsubscribe"], (
            f"{path.name} frame types are {types}"
        )
        ids = [doc[k]["id"] for k in
               ("subscribe_frame", "event_frame", "unsubscribe_frame")]
        assert len(set(ids)) == 3, f"{path.name} frames share an id: {ids}"


def test_a_broken_event_frame_is_rejected() -> None:
    """A frame of the trio missing a REQUIRED field must FAIL, not be skipped.

    Negative control for the trio test: without it, a linter that silently
    ignored `event_frame` would look identical to one that checks it.
    """
    case = CASES / "ws-system-health.json"
    original = case.read_text(encoding="utf-8")
    try:
        doc = json.loads(original)
        del doc["event_frame"]["ts"]
        case.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        result = _run(["tools/gen/validate_trace.py", "--trace", str(case)])
        assert result.returncode == 1, result.stdout + result.stderr
        assert "ts" in result.stdout, result.stdout
    finally:
        case.write_text(original, encoding="utf-8")


def test_an_event_frames_payload_is_validated_against_its_schema(tmp_path: Path) -> None:
    """The event frame's payload must be validated against the payload schema.

    The frame is the envelope; its `payload` is the topic body. In v2.0 both
    surviving topics (`system.health`, `system.log.<level>`) are envelope-only,
    so no COMMITTED case carries a `payload_schema` -- the path is exercised
    with a SYNTHETIC trace in a temp dir, bound to `narration-result`.
    """
    trace = tmp_path / "zz-synthetic-ws-payload.json"
    trace.write_text(
        json.dumps(
            {
                "id": "zz-synthetic-ws-payload",
                "schema": "ws-envelope",
                "payload_schema": "narration-result",
                "payload": {
                    "id": "00000000-0000-7000-8000-000000000002",
                    "ts": "2026-01-01T00:00:01Z",
                    "type": "event",
                    "topic": "system.health",
                },
                "payload_example": {
                    "fen": "x",
                    "narration": "y",
                    "score_display": "z",
                    "pv_moves": [],
                },
                "event_frame": {
                    "id": "00000000-0000-7000-8000-000000000002",
                    "ts": "2026-01-01T00:00:01Z",
                    "type": "event",
                    "topic": "system.health",
                    "correlation_id": "corr-0001",
                    "payload": {"fen": "x"},
                },
            }
        ),
        encoding="utf-8",
    )
    result = _run(["tools/gen/validate_trace.py", "--trace", str(trace)])
    assert result.returncode == 1, result.stdout + result.stderr
    assert "missing required property" in result.stdout, result.stdout


def test_an_event_frame_without_a_published_payload_schema_stays_valid() -> None:
    """A topic with no §15 payload schema gets an envelope-only event frame.

    `system.health` and `system.log.<level>` have no published payload
    schema, so their event frame carries no `payload` -- the envelope is still
    valid because `payload` is optional in ws-envelope.
    """
    case = CASES / "ws-system-health.json"
    doc = json.loads(case.read_text(encoding="utf-8"))
    assert "event_frame" in doc
    assert "payload" not in doc["event_frame"], "no §15 schema names this payload"
    result = _run(["tools/gen/validate_trace.py", "--trace", str(case)])
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_broken_ws_frame_is_rejected() -> None:
    """A frame missing a REQUIRED field must FAIL, not be skipped.

    This is the negative control for the assertion above: without it, a
    linter that silently ignored the frames would look identical to one that
    checks them.
    """
    case = CASES / "ws-system-health.json"
    original = case.read_text(encoding="utf-8")
    try:
        doc = json.loads(original)
        del doc["unsubscribe_frame"]["ts"]
        case.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        result = _run(["tools/gen/validate_trace.py", "--trace", str(case)])
        assert result.returncode == 1, result.stdout + result.stderr
        assert "ts" in result.stdout, result.stdout
    finally:
        case.write_text(original, encoding="utf-8")


def test_the_self_test_count_matches_the_rejections_it_printed() -> None:
    """The reported count must EQUAL the number of rejections printed.

    A verdict that names a number different from the evidence it printed is
    worse than no number at all: the reader has no way to tell which is
    right, and the green result becomes unearned.

    This assertion exists because the count WAS wrong. The summary reported
    ``len(attacks)`` -- the number of entries in the attack LIST -- while the
    unsupported-keyword check sat outside that list and was rejected by a
    DIFFERENT code path (``_check_keywords``, not ``validate_trace``). So the
    tool printed 8 rejections and reported 7.

    The count is now derived from a counter every rejection path increments,
    and this test pins the two against each other so they cannot drift again.
    """
    result = _run(["tools/gen/validate_trace.py", "--self-test"])
    assert result.returncode == 0, result.stdout + result.stderr

    printed = result.stdout.count("  rejected:")
    reported = 0
    for line in result.stdout.splitlines():
        if "distinct attacks rejected" in line:
            reported = int(line.split()[1])
            break

    assert reported > 0, result.stdout
    assert reported == printed, (
        f"the self-test reported {reported} attack(s) but printed {printed} "
        f"rejection(s): the count must be derived from the rejections\n"
        f"{result.stdout}"
    )


# ------------------------------------------------------- the linter bites


def test_a_broken_trace_is_rejected() -> None:
    """A trace that violates its schema must FAIL, not be skipped."""
    broken = REPO / "specs" / "v2.0" / "tests" / "cases" / "zz-fu56-negative-control.json"
    payload = {"error": {}}
    broken.write_text(
        json.dumps({"id": "zz-fu56-negative-control", "schema": "error", "payload": payload}),
        encoding="utf-8",
    )
    try:
        result = _run(["tools/gen/validate_trace.py", "--trace", str(broken)])
        assert result.returncode == 1, result.stdout + result.stderr
        assert "missing required property" in result.stdout, result.stdout
    finally:
        broken.unlink(missing_ok=True)


def test_the_committed_vectors_are_not_hand_edited() -> None:
    """A hand-edited vector must be rejected by the linter, not accepted.

    The vectors are GENERATED. This is the negative control for the positive
    assertion above: it proves the linter reads the committed files and
    validates their contents, rather than returning a constant.
    """
    case = CASES / "error-auth-required.json"
    original = case.read_text(encoding="utf-8")
    try:
        doc = json.loads(original)
        doc["payload"] = {"error": {}}
        case.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        result = _run(["tools/gen/validate_trace.py", "--trace-dir", str(CASES)])
        assert result.returncode == 1, result.stdout + result.stderr
        assert "error-auth-required.json" in result.stdout, result.stdout
    finally:
        case.write_text(original, encoding="utf-8")


def test_a_trace_declaring_no_schema_is_skipped_not_counted_as_a_pass(tmp_path: Path) -> None:
    """A schema-less trace must be SKIPPED -- never counted as a validated pass.

    This is the vacuous-pass trap: a linter that silently ignores what it
    cannot check would report "N of N validate" while having checked fewer.
    The case is SYNTHETIC (the committed v2.0 suite carries none: the two
    auth vectors were withdrawn, so every committed case declares a schema).
    """
    trace = tmp_path / "zz-no-schema.json"
    trace.write_text(
        json.dumps({"id": "zz-no-schema", "payload": {"anything": 1}}),
        encoding="utf-8",
    )
    result = _run(["tools/gen/validate_trace.py", "--trace", str(trace)])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 of 1" in result.stdout, result.stdout
    assert "skipped" in result.stdout, result.stdout
    assert "zz-no-schema.json" in result.stdout, result.stdout


def test_a_schema_using_an_unsupported_keyword_is_rejected() -> None:
    """A schema the validator cannot fully implement must be REFUSED.

    A linter that silently ignores a constraint it does not understand is worse
    than one that refuses to run, because its green result is unearned.
    """
    probe = REPO / "specs" / "v2.0" / "tests" / "cases" / "zz-fu56-unsupported.json"
    probe.write_text(
        json.dumps({"id": "zz-fu56-unsupported", "schema": "error", "payload": {}}),
        encoding="utf-8",
    )
    try:
        # The real schemas are all within the supported subset, so this is
        # proven through the tool's own --self-test, which feeds a schema using
        # an unimplemented keyword ("pattern") and asserts it is refused.
        result = _run(["tools/gen/validate_trace.py", "--self-test"])
        assert result.returncode == 0, result.stdout + result.stderr
        assert "a schema using an unsupported keyword" in result.stdout, result.stdout
    finally:
        probe.unlink(missing_ok=True)



# ------------------------------------------------- the error_code assertion


def test_the_protocols_error_example_validates_against_the_error_schema() -> None:
    """POSITIVE: the §3.2 example the protocol prints must satisfy the schema.

    The protocol says "the schemas are normative; the prose in this document
    is explanatory" (spec §15). A §3.2 envelope that the normative error
    schema rejects makes the document contradict itself -- which it did
    before FU-65 (the example carried ``trace_id`` and no ``retriable``).
    """
    import re

    spec = (REPO / "specs" / "v2.0" / "chess-coach-protocol-v2.md").read_text(encoding="utf-8")
    m = re.search(r"### 3\.2 Error Envelope.*?```json\n(.*?)\n```", spec, re.S)
    assert m is not None, "the spec has no §3.2 error example"
    example = json.loads(m.group(1))
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        trace = Path(tmp) / "prose-error-example.json"
        trace.write_text(
            json.dumps({"id": "prose-error-example", "schema": "error", "payload": example}),
            encoding="utf-8",
        )
        result = _run(["tools/gen/validate_trace.py", "--trace", str(trace)])
    assert result.returncode == 0, (
        "the protocol's own §3.2 error example does not satisfy the normative "
        f"error schema:\n{result.stdout}\n{result.stderr}"
    )


def test_an_error_code_assertion_that_disagrees_with_the_payload_is_rejected(
    tmp_path: Path,
) -> None:
    """NEGATIVE: an ``error_code`` assertion must be checked against the payload.

    Before FU-65 the linter processed only ``kind == "schema"`` assertions, so
    a payload whose ``error.code`` said ``example`` while its assertion named
    ``invalid_argument`` validated and exited 0. The assertion is a claim, not
    a label.
    """
    trace = tmp_path / "error-code-mismatch.json"
    trace.write_text(
        json.dumps(
            {
                "id": "error-code-mismatch",
                "schema": "error",
                "payload": {"error": {"code": "example", "message": "y", "retriable": False}},
                "assertions": [
                    {"kind": "schema", "schema": "error"},
                    {"kind": "error_code", "code": "invalid_argument"},
                ],
            }
        ),
        encoding="utf-8",
    )
    result = _run(["tools/gen/validate_trace.py", "--trace", str(trace)])
    assert result.returncode == 1, result.stdout + result.stderr
    assert "error.code is 'example', expected 'invalid_argument'" in result.stdout, result.stdout


def test_every_committed_error_vector_carries_the_code_it_asserts() -> None:
    """POSITIVE: each error vector's payload carries the code its assertion names.

    The counterpart of the negative control: all 12 committed error cases used
    to carry ``error.code == "example"`` while asserting a real code.
    """
    cases = sorted(CASES.glob("error-*.json"))
    assert cases, "no error cases found"
    for path in cases:
        doc = json.loads(path.read_text(encoding="utf-8"))
        asserted = [
            a.get("code")
            for a in doc.get("assertions") or []
            if a.get("kind") == "error_code"
        ]
        assert asserted, f"{path.name} has no error_code assertion"
        actual = doc["payload"]["error"]["code"]
        assert actual == asserted[0], (
            f"{path.name}: payload error.code {actual!r} != assertion {asserted[0]!r}"
        )

# ------------------------------------------------------------- the CI wiring


def test_the_trace_linter_is_wired_into_ci() -> None:
    """The linter must be CI-WIRED -- an unwired tool is not a gate."""
    workflow = (REPO / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
    assert "tools/gen/validate_trace.py" in workflow, (
        "the trace linter is not wired into CI"
    )
