"""FU-65 — the published v1.0 conformance suite is generated, valid and CI-gated.

The v1.0 error vectors asserted an ``error_code`` while their payload carried the
placeholder ``"example"``; the linter already enforced the assertion, so they
failed it — but the v1.0 suite was not targeted by the generator, the linter or
CI at all after the v2.0 split, so the failing suite went unnoticed.

Every guard below is paired with a SHOULD-FAIL control: a gate that has only ever
said "OK" is not evidence that it can fail.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
V1 = REPO / "specs" / "v1.0"
V1_CASES = V1 / "tests" / "cases"
V1_SCHEMAS = V1 / "schemas"
V1_SPEC = V1 / "chess-coach-protocol-v1.md"

#: The published v1.0.0 specification blob. Pinned so no edit of the frozen
#: document can pass as an erratum; the erratum lives in its own file.
V1_SPEC_SHA256 = "22435f465ae4d937543362f3ad238c3ff346fb42b1e512c2555884f588fe7be7"


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


# ------------------------------------------------------------- the suite itself


def test_the_v1_suite_regenerates_to_its_committed_set() -> None:
    """POSITIVE: the committed v1.0 suite is what --protocol 1.0 produces."""
    result = _run(["tools/gen/regen_vectors.py", "--protocol", "1.0", "--check"])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "match the regenerated set" in result.stdout


def test_the_v1_suite_validates_and_reports_zero_skips() -> None:
    """POSITIVE: every v1.0 case validates against the v1.0 schema set."""
    result = _run([
        "tools/gen/validate_trace.py",
        "--schema-dir", str(V1_SCHEMAS),
        "--trace-dir", str(V1_CASES),
    ])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "29 of 29" in result.stdout, result.stdout
    assert "0 skipped" in result.stdout, result.stdout


def test_the_v1_coverage_check_passes() -> None:
    """POSITIVE: the coverage check agrees with the v1.0 tree."""
    result = _run(["tools/gen/check_vector_coverage.py", "--protocol", "1.0"])
    assert result.returncode == 0, result.stdout + result.stderr


def test_every_v1_error_vector_carries_the_code_it_asserts() -> None:
    """Each of the 15 v1.0 error vectors carries its asserted code, not 'example'."""
    cases = sorted(V1_CASES.glob("error-*.json"))
    assert len(cases) == 15, [p.name for p in cases]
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


def test_the_v1_suite_has_no_schema_less_case() -> None:
    """A skipped case is not a conformance case: no auth-mode cases remain."""
    suite = json.loads((V1 / "tests" / "vectors.json").read_text(encoding="utf-8"))
    categories = {c["category"] for c in suite["cases"]}
    assert categories == {"http", "ws", "error"}, categories
    for case in suite["cases"]:
        assert case.get("schema"), f"{case['id']} declares no schema"


def test_the_v1_error_schema_no_longer_says_dotted() -> None:
    """The v1.0 error schema's stale 'dotted' wording and dotted examples are gone."""
    doc = json.loads((V1_SCHEMAS / "error.schema.json").read_text(encoding="utf-8"))
    code = doc["$defs"]["ErrorDetail"]["properties"]["code"]
    assert "dotted" not in code.get("description", "").lower()
    for example in code.get("examples") or []:
        assert "." not in example, example


def test_the_v1_specification_blob_is_byte_identical() -> None:
    """The published v1.0.0 document is unchanged by this erratum."""
    digest = hashlib.sha256(V1_SPEC.read_bytes()).hexdigest()
    assert digest == V1_SPEC_SHA256, digest


def test_the_erratum_is_discoverable_from_the_v1_readme() -> None:
    """The dated erratum must be reachable from the v1.0 directory README."""
    readme = (V1 / "README.md").read_text(encoding="utf-8")
    assert "ERRATUM-2026-12-20.md" in readme
    assert (V1 / "ERRATUM-2026-12-20.md").is_file()


# --------------------------------------------------------- the SHOULD-FAIL controls


def test_a_v1_error_vector_with_the_placeholder_code_is_rejected() -> None:
    """SHOULD-FAIL: restoring 'example' makes the v1.0 suite fail its linter."""
    victim = V1_CASES / "error-not-found.json"
    original = victim.read_bytes()
    try:
        doc = json.loads(original.decode("utf-8"))
        doc["payload"]["error"]["code"] = "example"
        victim.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result = _run([
            "tools/gen/validate_trace.py",
            "--schema-dir", str(V1_SCHEMAS),
            "--trace", str(victim),
        ])
        assert result.returncode == 1, result.stdout + result.stderr
        assert "error.code is 'example', expected 'not_found'" in result.stdout, result.stdout
    finally:
        victim.write_bytes(original)


def test_a_v1_case_with_no_schema_is_skipped_not_counted() -> None:
    """SHOULD-FAIL: a schema-less trace is skipped, never counted as a pass."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_fu65_vt", str(REPO / "tools" / "gen" / "validate_trace.py")
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    errors, skipped = module.validate_trace({"id": "x", "payload": {}}, "x")
    assert not errors
    assert skipped is not None


# ------------------------------------------------------------- the CI wiring


def _is_disabled(condition: object) -> bool:
    """True when an ``if:`` value is an EXPLICIT literal false.

    Handles the YAML boolean (``if: false``) and the string forms GitHub accepts
    (``if: "false"``, ``if: ${{ false }}``, ``if: 'false'``). A general expression
    is NOT evaluated: this helper only rejects a condition that is literally
    false, which is the mutation a disabled job/step carries. Every other
    condition (``${{ github.event_name == 'push' }}`` or absent) counts as
    active.
    """
    if condition is False:
        return True
    if isinstance(condition, str):
        text = condition.strip()
        if text.startswith("${{") and text.endswith("}}"):
            text = text[3:-2].strip()
        text = text.strip("'\"").strip().lower()
        return text == "false"
    return False


def _active_run_commands_in(doc: dict, job_id: str) -> list[str]:
    """The ``run:`` commands of one job in an ALREADY-PARSED workflow document.

    A job-level ``if:`` that is explicitly false disables every step in the job,
    and a step-level one disables that step; neither counts as wired. Taking the
    parsed document (rather than a path) lets the negative controls mutate the
    YAML in memory and re-run the same helper.
    """
    job = (doc.get("jobs") or {}).get(job_id)
    assert isinstance(job, dict), f"no CI job named {job_id!r} in smoke.yml"
    if _is_disabled(job.get("if")):
        return []
    out: list[str] = []
    for step in job.get("steps") or []:
        if not isinstance(step, dict) or not step.get("run"):
            continue
        if _is_disabled(step.get("if")):
            continue
        out.append(str(step["run"]))
    return out


def _active_run_commands(job_id: str) -> list[str]:
    """The ``run:`` commands of one job, parsed from the committed workflow.

    Parsed with PyYAML, not substring-matched on the file text: a commented-out
    ``run:`` line still contains the command string, and a job/step with an
    explicit ``if: false`` is disabled even though its ``run:`` text is present.
    """
    import yaml  # PyYAML is a declared dev dependency (pyproject.toml, FU-52)

    doc = yaml.safe_load(
        (REPO / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
    )
    return _active_run_commands_in(doc, job_id)


def test_the_v1_gates_are_wired_into_ci() -> None:
    """The three v1.0 gates must be ACTIVE steps of the vectors codegen job.

    A substring match on the file would pass with every step commented out;
    this parses the workflow and looks at the run commands of the job itself.
    """
    runs = _active_run_commands("protocol-vectors-codegen")
    assert any("regen_vectors.py --protocol 1.0 --check" in r for r in runs), runs
    assert any("check_vector_coverage.py --protocol 1.0" in r for r in runs), runs
    assert any(
        "--schema-dir specs/v1.0/schemas" in r and "--trace-dir specs/v1.0/tests/cases" in r
        for r in runs
    ), f"the v1.0 trace-validation step is not a run step in the job: {runs}"


def test_a_commented_out_v1_gate_is_not_counted_as_wired(tmp_path: Path) -> None:
    """SHOULD-FAIL: a commented-out run line must not satisfy the wiring check."""
    workflow = (REPO / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
    return_count = workflow.count("regen_vectors.py --protocol 1.0 --check")
    assert return_count >= 1
    lines = workflow.splitlines()
    mutated = []
    for line in lines:
        if "regen_vectors.py --protocol 1.0 --check" in line and line.lstrip().startswith("run:"):
            mutated.append("      # " + line.strip())
        else:
            mutated.append(line)
    assert mutated != lines, "the v1.0 regen step was not found as an active run line"
    temp = tmp_path / "smoke.yml"
    temp.write_text("\n".join(mutated) + "\n", encoding="utf-8")
    import yaml

    doc = yaml.safe_load(temp.read_text(encoding="utf-8"))
    job = (doc.get("jobs") or {}).get("protocol-vectors-codegen") or {}
    runs = [
        str(step["run"])
        for step in job.get("steps") or []
        if isinstance(step, dict) and step.get("run")
    ]
    assert not any("regen_vectors.py --protocol 1.0 --check" in r for r in runs), (
        "a commented-out run line was still counted as an active step"
    )
    # and the raw-text match that the old test used WOULD still have passed
    assert "regen_vectors.py --protocol 1.0 --check" in temp.read_text(encoding="utf-8")


def _smoke_doc_with_job_if(disabled: bool) -> dict:
    """The committed workflow with the vectors job's ``if:`` set to false/true."""
    import yaml

    text = (REPO / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
    lines = text.splitlines()
    out: list[str] = []
    inserted = False
    for line in lines:
        out.append(line)
        if not inserted and line.strip() == "protocol-vectors-codegen:":
            out.append("    if: false" if disabled else "    if: true")
            inserted = True
    assert inserted, "the protocol-vectors-codegen job key was not found"
    return yaml.safe_load("\n".join(out) + "\n")


def test_a_job_level_if_false_disables_every_step(tmp_path: Path) -> None:
    """Residual 1 control: a job with ``if: false`` is NOT wired."""
    doc = _smoke_doc_with_job_if(disabled=True)
    assert _active_run_commands_in(doc, "protocol-vectors-codegen") == []
    # the positive direction: the committed job has no if:, so it IS wired
    yaml_doc = _smoke_doc_with_job_if(disabled=False)
    runs = _active_run_commands_in(yaml_doc, "protocol-vectors-codegen")
    assert any("regen_vectors.py --protocol 1.0 --check" in r for r in runs)
    # and the raw text still contains all three commands even when disabled
    text = (REPO / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
    assert "regen_vectors.py --protocol 1.0 --check" in text


def test_a_step_level_if_false_disables_that_step() -> None:
    """Residual 1 control: a step with ``if: false`` is NOT wired."""
    import yaml

    text = (REPO / ".github" / "workflows" / "smoke.yml").read_text(encoding="utf-8")
    lines = text.splitlines()
    out: list[str] = []
    hit = 0
    for line in lines:
        out.append(line)
        if "regen_vectors.py --protocol 1.0 --check" in line and line.lstrip().startswith("run:"):
            # insert the if: line BEFORE the run line, at the step's indentation
            out.insert(len(out) - 1, "        if: false")
            hit += 1
    assert hit == 1, f"expected exactly one v1.0 regen step line, found {hit}"
    doc = yaml.safe_load("\n".join(out) + "\n")
    runs = _active_run_commands_in(doc, "protocol-vectors-codegen")
    assert not any("regen_vectors.py --protocol 1.0 --check" in r for r in runs), runs
    # the other two v1.0 gates in the same job remain active
    assert any("check_vector_coverage.py --protocol 1.0" in r for r in runs)
    assert any("--schema-dir specs/v1.0/schemas" in r for r in runs)


# ----------------------------------------------------- profile isolation


def test_regen_vectors_profiles_do_not_leak_across_selections() -> None:
    """MEDIUM 1 regression: a 1.0 -> 2.0 switch restores the FULL v2.0 profile.

    Each profile owns every mapping it uses. Before the fix, selecting 2.0
    after 1.0 left the v1.0 WS topic map and error-code list in place.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_fu65_regen_vectors", str(REPO / "tools" / "gen" / "regen_vectors.py")
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    assert module.PROTOCOL_VERSION == "2.0"
    module._select_protocol("1.0")
    assert "engine_busy" in module.ERROR_CODES
    assert len(module.WS_TOPICS) == 3
    module._select_protocol("2.0")
    v1_only = sorted(
        set(module.ERROR_CODES) & {"engine_busy", "job_not_found", "job_cancelled"}
    )
    assert not v1_only, f"v1.0 error codes leaked into the 2.0 profile: {v1_only}"
    assert module.WS_TOPICS == {}, module.WS_TOPICS
    assert len(module.ERROR_CODES) == 12
    assert ("GET", "/jobs/{}") not in module.ENDPOINT_SCHEMAS
    assert ("POST", "/narration/explain") in module.ENDPOINT_SCHEMAS


def test_check_vector_coverage_profile_does_not_leak_across_calls() -> None:
    """Sibling of MEDIUM 2: --protocol must not mutate the module default.

    The locality question is about profile selection, not about the backend.
    ``live_endpoints()`` imports ``chess_coach.gateway.app``, and the repo-root
    ``chess_coach/`` namespace marker can shadow the split ``libs/`` /
    ``services/`` package under a plain interpreter (ModuleNotFoundError:
    No module named 'chess_coach.gateway'). So the provider is stubbed for this
    test and the real backend import is never touched.
    """
    import importlib.util
    import sys as _sys

    spec = importlib.util.spec_from_file_location(
        "_fu65_check_vector_coverage",
        str(REPO / "tools" / "gen" / "check_vector_coverage.py"),
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    default_spec, default_vectors = module.SPEC, module.VECTORS

    # Stub the live-endpoint provider: a single served endpoint that the v1.0
    # vector suite already covers keeps the coverage check green without
    # importing the gateway.
    module.live_endpoints = lambda: {("GET", "/engines")}  # type: ignore[assignment]
    argv_before = _sys.argv[:]
    try:
        _sys.argv = ["check_vector_coverage.py", "--protocol", "1.0"]
        assert module.main() == 0
    finally:
        _sys.argv = argv_before
    assert default_spec == module.SPEC
    assert default_vectors == module.VECTORS


def test_validate_trace_schema_dir_does_not_leak_across_calls() -> None:
    """MEDIUM 2 regression: --schema-dir is invocation-local, not process state."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_fu65_validate_trace", str(REPO / "tools" / "gen" / "validate_trace.py")
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    assert module.SCHEMA_DIR == REPO / "specs" / "v2.0" / "schemas"
    rc = module.main(
        ["--schema-dir", str(V1_SCHEMAS), "--trace-dir", str(V1_CASES)]
    )
    assert rc == 0
    assert module.SCHEMA_DIR == REPO / "specs" / "v2.0" / "schemas", (
        "the --schema-dir selection mutated the module default"
    )
    # a later call with no schema_dir still validates against the default v2.0 set
    doc = json.loads(
        (REPO / "specs" / "v2.0" / "tests" / "cases" / "error-not-found.json").read_text(
            encoding="utf-8"
        )
    )
    errors, skipped = module.validate_trace(doc, "after-v1-call")
    assert errors == [], errors
    assert skipped is None, skipped
