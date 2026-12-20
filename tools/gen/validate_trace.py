"""Validate a captured trace against the protocol's published JSON Schemas.

§14 of the protocol spec asks for four things. Three are quantity or model
gaps (FU-57, FU-58); this tool is the fourth -- *a linter that consumes the
JSON Schemas (§15) and validates any captured trace*.

WHAT EXISTED BEFORE. ``tools/gen/check_vector_coverage.py`` compares the
protocol's own §4/§5 tables against the backend's own OpenAPI document and
REPORTS where they disagree. That is a coverage REPORTER. It does not consume
a captured trace and it does not validate anything against a schema. This tool
is the other half.

WHY NO ``jsonschema`` DEPENDENCY. The project has no JSON Schema validator in
its lock file -- MEASURED: ``grep -c 'name = "jsonschema"' uv.lock`` returns 0,
and ``pyproject.toml``'s ``dev`` extra carries only pytest, pytest-asyncio,
pytest-cov, ruff and mypy. So ``tools/gen/regen_vectors.py``'s ``_assert_valid``
falls back to a required-keys check, which cannot see a nested constraint.

That fallback is WEAKER than a real validator, and a trace linter must be at
least as strict as the tool that produced its inputs -- so this tool implements
the keyword subset the nine published schemas actually use, and fails CLOSED on
any keyword it does not implement.

THE KEYWORD SUBSET IS MEASURED, NOT ASSUMED. The nine committed schemas use
exactly these keywords: ``type``, ``properties``, ``required``,
``additionalProperties``, ``items``, ``enum``, ``minimum``, ``maximum``,
``minItems``, ``anyOf``, ``$ref``/``$defs``, plus the annotations ``$id``,
``$schema``, ``title``, ``description``, ``default``, ``examples``,
``$comment``. A schema using a keyword outside that set is REJECTED rather than
partially validated -- a linter that silently ignores a constraint is worse
than one that refuses to run.

Exit codes:
  0  every trace that DECLARED a schema validated
  1  a trace failed validation, or a schema used an unsupported keyword
  2  usage error

A trace that declares no schema is SKIPPED, not passed: the summary always
names how many traces were validated, how many were skipped and why, so the
denominator is never silently smaller than the file count.

Usage:
  python tools/gen/validate_trace.py --trace <file> [<file> ...]
  python tools/gen/validate_trace.py --trace-dir <dir>
  python tools/gen/validate_trace.py --schema-dir specs/v1.0/schemas \
                                      --trace-dir specs/v1.0/tests/cases
  python tools/gen/validate_trace.py --list-schemas
  python tools/gen/validate_trace.py --self-test
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = REPO_ROOT / "specs" / "v2.0" / "schemas"

# The keyword subset this validator implements. A schema that uses anything
# outside it is rejected, not partially validated.
SUPPORTED_KEYWORDS = {
    "$comment",
    "$defs",
    "$id",
    "$ref",
    "$schema",
    "additionalProperties",
    "anyOf",
    "default",
    "description",
    "enum",
    "examples",
    "items",
    "maximum",
    "minItems",
    "minimum",
    "properties",
    "required",
    "title",
    "type",
}


class UnsupportedSchema(Exception):
    """A schema uses a keyword this validator does not implement."""


# --------------------------------------------------------------------------
# schema loading
# --------------------------------------------------------------------------
def _resolve_schema_dir(schema_dir: Path | None) -> Path:
    """The schema directory for THIS call: the explicit one, else the default.

    The directory is invocation-local. A ``--schema-dir`` selection must not
    mutate process state: an in-process caller that passes nothing must keep
    validating against the default v2.0 set, not against whatever an earlier
    call selected.
    """
    return SCHEMA_DIR if schema_dir is None else schema_dir


def schema_path(name: str, schema_dir: Path | None = None) -> Path:
    """Resolve a schema by its protocol name.

    The name is the schema's file stem (what the vectors' assertions carry) or
    its ``title``. Both are accepted because the vectors use one and a human
    writing a trace will use the other.
    """
    base = _resolve_schema_dir(schema_dir)
    direct = base / f"{name}.schema.json"
    if direct.is_file():
        return direct
    for path in sorted(base.glob("*.schema.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("title") == name:
            return path
    raise FileNotFoundError(f"no schema named {name!r} in {base}")


def load_schema(name: str, schema_dir: Path | None = None) -> dict[str, Any]:
    data: Any = json.loads(
        schema_path(name, schema_dir).read_text(encoding="utf-8")
    )
    if not isinstance(data, dict):
        raise UnsupportedSchema(f"schema {name!r} is not a JSON object")
    return data


def schema_names(schema_dir: Path | None = None) -> list[str]:
    base = _resolve_schema_dir(schema_dir)
    return sorted(p.name[: -len(".schema.json")] for p in base.glob("*.schema.json"))


def _check_keywords(schema: Any, where: str = "schema") -> None:
    """Fail closed on a keyword this validator does not implement.

    Two containers are NOT keyword maps and must not be scanned as such:

    * the VALUE of ``$defs`` -- those are named subschemas, and their KEYS are
      names (e.g. ``ErrorDetail``), not keywords;
    * the VALUE of ``properties`` -- those are named subschemas too, and their
      keys are property names.

    Scanning either as a keyword map is a false positive: every schema with a
    ``$defs`` would be rejected for its own definition names.
    """
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key not in SUPPORTED_KEYWORDS:
                raise UnsupportedSchema(
                    f"{where}: unsupported JSON Schema keyword {key!r}; "
                    "this validator refuses to partially validate a schema"
                )
            if key in ("$defs", "properties"):
                # A MAP OF NAMED SUBSCHEMAS.
                if isinstance(value, dict):
                    for name, sub in value.items():
                        _check_keywords(sub, f"{where} -> {key}/{name}")
                continue
            _check_keywords(value, f"{where} -> {key}")
    elif isinstance(schema, list):
        for index, value in enumerate(schema):
            _check_keywords(value, f"{where}[{index}]")


# --------------------------------------------------------------------------
# the validator
# --------------------------------------------------------------------------
def _type_ok(instance: Any, expected: Any) -> bool:
    """Check an instance against a JSON Schema ``type``."""
    names = expected if isinstance(expected, list) else [expected]
    # A bool is an int in Python, but JSON Schema keeps them distinct.
    is_bool = isinstance(instance, bool)
    is_int = isinstance(instance, int) and not is_bool
    is_number = isinstance(instance, (int, float)) and not is_bool
    for name in names:
        if name == "object" and isinstance(instance, dict):
            return True
        if name == "array" and isinstance(instance, list):
            return True
        if name == "string" and isinstance(instance, str):
            return True
        if name == "integer" and is_int:
            return True
        if name == "number" and is_number:
            return True
        if name == "boolean" and is_bool:
            return True
        if name == "null" and instance is None:
            return True
    return False


def _resolve_ref(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    """Resolve a local ``$ref`` against the schema's own ``$defs``."""
    if not ref.startswith("#/$defs/"):
        raise UnsupportedSchema(f"only local #/$defs/ references are supported, got {ref!r}")
    name = ref[len("#/$defs/") :]
    defs = root.get("$defs") or {}
    if name not in defs:
        raise UnsupportedSchema(f"$ref {ref!r} names a $def that does not exist")
    target: Any = defs[name]
    if not isinstance(target, dict):
        raise UnsupportedSchema(f"$def {name!r} is not a JSON object")
    return target


def validate(instance: Any, schema: dict[str, Any], root: dict[str, Any] | None = None,
             path: str = "$") -> list[str]:
    """Validate ``instance`` against ``schema``; return a list of errors.

    An empty list means valid. Every error names the JSON path that failed,
    so a trace author can find the offending node.
    """
    root = root if root is not None else schema
    errors: list[str] = []

    if "$ref" in schema:
        target = _resolve_ref(schema["$ref"], root)
        return validate(instance, target, root, path)

    if "type" in schema and not _type_ok(instance, schema["type"]):
        errors.append(f"{path}: expected type {schema['type']!r}, got {type(instance).__name__}")
        return errors

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} is not one of {schema['enum']!r}")

    if "anyOf" in schema:
        branch_errors = []
        matched = False
        for index, branch in enumerate(schema["anyOf"]):
            sub = validate(instance, branch, root, path)
            if not sub:
                matched = True
                break
            branch_errors.append(f"anyOf[{index}]: {sub[0]}")
        if not matched:
            errors.append(f"{path}: matched no anyOf branch ({'; '.join(branch_errors)})")

    if isinstance(instance, dict):
        properties = schema.get("properties") or {}
        for key in schema.get("required") or []:
            if key not in instance:
                errors.append(f"{path}: missing required property {key!r}")
        additional = schema.get("additionalProperties")
        for key, value in instance.items():
            if key in properties:
                errors.extend(validate(value, properties[key], root, f"{path}.{key}"))
            elif additional is False:
                errors.append(f"{path}: unexpected property {key!r}")
            elif isinstance(additional, dict):
                # A SCHEMA for every property the named ones do not cover.
                errors.extend(validate(value, additional, root, f"{path}.{key}"))

    if isinstance(instance, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for index, value in enumerate(instance):
                errors.extend(validate(value, items, root, f"{path}[{index}]"))
        minimum_items = schema.get("minItems")
        if isinstance(minimum_items, int) and len(instance) < minimum_items:
            errors.append(f"{path}: has {len(instance)} item(s), minItems is {minimum_items}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        minimum = schema.get("minimum")
        if isinstance(minimum, (int, float)) and instance < minimum:
            errors.append(f"{path}: {instance} is below minimum {minimum}")
        maximum = schema.get("maximum")
        if isinstance(maximum, (int, float)) and instance > maximum:
            errors.append(f"{path}: {instance} is above maximum {maximum}")

    return errors


# --------------------------------------------------------------------------
# trace loading -- which instance goes with which schema
# --------------------------------------------------------------------------
def trace_targets(trace: dict[str, Any]) -> tuple[list[tuple[str, Any]], str | None]:
    """The (schema-name, instance) pairs a trace declares, and why it was skipped.

    A trace may carry TWO instances and TWO schemas:

    * ``payload`` -- the envelope (for a WS frame) or the body (for an HTTP
      response). It is validated against the schema named by ``schema``.
    * ``payload_example`` -- the INNER payload of a WS frame. It is validated
      against the schema named by ``payload_schema``.

    Binding both schemas to ``payload`` is a bug: the envelope schema would be
    checked against the inner payload (and vice versa), and the linter would
    report failures against the wrong instance. So the binding is BY ROLE.

    The ``assertions`` list carries ``{"kind": "schema", "schema": <name>}``
    entries, which name a schema but NOT an instance. They are resolved
    against the two declared roles; a name matching neither role, when two
    instances exist, is AMBIGUOUS and the trace is skipped rather than
    validated against a guess.
    """
    envelope_schema = trace.get("schema") if isinstance(trace.get("schema"), str) else None
    payload_schema = (
        trace.get("payload_schema") if isinstance(trace.get("payload_schema"), str) else None
    )

    payload = trace.get("payload")
    payload_example = trace.get("payload_example")

    def instance_for(name: str) -> Any | None:
        if name == envelope_schema:
            return payload
        if name == payload_schema:
            return payload_example if payload_example is not None else payload
        # Not a declared role: only one instance exists, so it is unambiguous.
        if payload_example is None:
            return payload
        if payload is None:
            return payload_example
        return None

    targets: list[tuple[str, Any]] = []
    skipped_reason: str | None = None

    for name in (envelope_schema, payload_schema):
        if not name:
            continue
        instance = instance_for(name)
        if instance is None:
            skipped_reason = (
                f"declares schema {name!r} but the matching instance is absent"
            )
            continue
        targets.append((name, instance))

    # A WS session's subscribe/event/unsubscribe frames are envelopes in
    # their own right, and §3.3 requires them to carry id, ts, type and
    # topic. They are NOT the payload, so the payload-binding above never
    # sees them -- but they are exactly the shape a consumer parses, so they
    # must validate against the same schema.
    #
    # FU-57 (2026-12-16): §14 names the trio "subscribe / event /
    # unsubscribe". `event_frame` was not in this loop because the suite did
    # not carry one; the check and the artefact landed together.
    for frame_key in ("subscribe_frame", "event_frame", "unsubscribe_frame"):
        frame = trace.get(frame_key)
        if frame is None:
            continue
        if envelope_schema:
            targets.append((envelope_schema, frame))
        else:
            skipped_reason = (
                f"carries a {frame_key} but declares no envelope schema"
            )

    # The event frame is the one frame that carries CONTENT for the consumer.
    # Where the case names a payload schema, the event frame's payload is an
    # instance of that schema -- validated here, not only inside the envelope.
    event_frame = trace.get("event_frame")
    if isinstance(event_frame, dict) and payload_schema and event_frame.get("payload") is not None:
        targets.append((payload_schema, event_frame["payload"]))

    for assertion in trace.get("assertions") or []:
        if not isinstance(assertion, dict) or assertion.get("kind") != "schema":
            continue
        name = assertion.get("schema")
        if not isinstance(name, str):
            continue
        instance = instance_for(name)
        if instance is None:
            skipped_reason = (
                f"asserts schema {name!r}, but two instances are present and the "
                "assertion does not say which one it refers to"
            )
            continue
        if all(name != existing for existing, _ in targets):
            targets.append((name, instance))

    return targets, skipped_reason


def _error_code_errors(trace: dict[str, Any], label: str) -> list[str]:
    """Check every ``error_code`` assertion against ``payload.error.code``.

    An ``error_code`` assertion is a claim about the payload, not a label:
    the vector says "this envelope carries code X", so the validator must
    compare it with what the payload actually carries. Before FU-65 the
    assertion loop processed only ``kind == "schema"``, so all 12 error
    vectors were validated against the schema alone and a payload whose code
    disagreed with its assertion passed.
    """
    errors: list[str] = []
    payload = trace.get("payload")
    actual: Any = None
    if isinstance(payload, dict):
        detail = payload.get("error")
        if isinstance(detail, dict):
            actual = detail.get("code")
    for assertion in trace.get("assertions") or []:
        if not isinstance(assertion, dict) or assertion.get("kind") != "error_code":
            continue
        asserted = assertion.get("code")
        if not isinstance(asserted, str) or not asserted:
            errors.append(f"{label}: an error_code assertion carries no code")
            continue
        if actual is None:
            errors.append(
                f"{label}: error_code assertion {asserted!r} but the payload has no error.code"
            )
        elif actual != asserted:
            errors.append(
                f"{label}: error.code is {actual!r}, expected {asserted!r} "
                f"(the error_code assertion)"
            )
    return errors


def validate_trace(
    trace: dict[str, Any],
    label: str,
    schema_dir: Path | None = None,
) -> tuple[list[str], str | None]:
    """Validate one trace. Returns (errors, skipped-reason).

    An empty error list with a non-None skip reason means the trace was NOT
    validated -- the caller must not count it as a pass.

    ``schema_dir`` is invocation-local: pass the directory to validate against,
    or ``None`` for the default v2.0 schema set.
    """
    errors: list[str] = _error_code_errors(trace, label)
    targets, skipped_reason = trace_targets(trace)
    if not targets:
        if skipped_reason is None and not errors:
            skipped_reason = "declares no schema -- nothing to validate"
        return errors, (skipped_reason if not errors else None)

    for name, instance in targets:
        try:
            schema = load_schema(name, schema_dir)
        except FileNotFoundError as exc:
            errors.append(f"{label}: {exc}")
            continue
        try:
            _check_keywords(schema, f"schema {name}")
        except UnsupportedSchema as exc:
            errors.append(f"{label}: {exc}")
            continue
        if instance is None:
            errors.append(f"{label}: declares schema {name!r} but carries no payload")
            continue
        for message in validate(instance, schema):
            errors.append(f"{label}: {message}")
    return errors, None


# --------------------------------------------------------------------------
# the self-test
# --------------------------------------------------------------------------
def _self_test() -> int:
    """Prove the linter REJECTS broken traces.

    A gate that has only ever said "OK" is not evidence. This feeds the REAL
    validation function deliberately broken traces and asserts each is
    rejected -- and asserts that a GOOD trace passes, so the test would also
    catch a linter that rejects everything.

    Every attack names the keyword it is meant to trip, and the assertion
    checks that the reported error actually mentions that keyword. A linter
    that failed for the wrong reason would pass a weaker test.
    """
    failures: list[str] = []

    # Built from the REAL committed schemas, not from memory: the error
    # schema's $def ErrorDetail requires code, message and retriable, and the
    # outer object requires "error".
    good = {
        "id": "good",
        "schema": "error",
        "payload": {
            "error": {
                "code": "not_found",
                "message": "no such game",
                "retriable": False,
            }
        },
    }
    errors, skipped = validate_trace(good, "good")
    if errors:
        failures.append(f"a VALID trace was rejected: {errors}")
    if skipped:
        failures.append(f"a VALID trace was skipped: {skipped}")

    # (name, trace, the keyword the error must mention)
    attacks: list[tuple[str, dict[str, Any], str]] = [
        (
            "a missing required property",
            {"id": "a1", "schema": "error",
             "payload": {"error": {"code": "x", "message": "y"}}},
            "missing required property",
        ),
        (
            "a wrong property type",
            {"id": "a2", "schema": "error", "payload": {"error": "not an object"}},
            "expected type",
        ),
        (
            "an unknown property (additionalProperties: false)",
            {"id": "a3", "schema": "error",
             "payload": {"error": {"code": "x", "message": "y", "retriable": False},
                         "surprise": 1}},
            "unexpected property",
        ),
        (
            "an enum value outside the set",
            {"id": "a4", "schema": "ws-envelope",
             "payload": {"id": "e", "ts": "t", "type": "not_a_frame_type", "topic": "x"}},
            "is not one of",
        ),
        (
            "a numeric value below the minimum",
            {"id": "a5", "schema": "analyze-result",
             "payload": {"engine_id": "e", "engine_version": "v", "fen": "f",
                         "depth_reached": 0, "multipv": 1, "settings_hash": "s",
                         "cpu_arch": "x", "thread_count": 1, "pvs": []}},
            "below minimum",
        ),
        (
            "a nested object missing a required property (inside a $def)",
            {"id": "a6", "schema": "analyze-result",
             "payload": {"engine_id": "e", "engine_version": "v", "fen": "f",
                         "depth_reached": 1, "multipv": 1, "settings_hash": "s",
                         "cpu_arch": "x", "thread_count": 1,
                         "pvs": [{"depth": 1}]}},
            "missing required property",
        ),
        (
            "a trace naming a schema that does not exist",
            {"id": "a7", "schema": "no-such-schema", "payload": {}},
            "no schema named",
        ),
        (
            "an error_code assertion that disagrees with the payload",
            {"id": "a9", "schema": "error",
             "payload": {"error": {"code": "example", "message": "y", "retriable": False}},
             "assertions": [{"kind": "schema", "schema": "error"},
                            {"kind": "error_code", "code": "invalid_argument"}]},
            "error.code is",
        ),
    ]

    # The count of REJECTIONS, not the count of cases. Every rejection path
    # increments it, so the summary can never disagree with the lines printed
    # above it.
    rejected = 0

    for name, trace, keyword in attacks:
        errors, _ = validate_trace(trace, name)
        if not errors:
            failures.append(f"an INVALID trace was accepted: {name}")
            continue
        if not any(keyword in message for message in errors):
            failures.append(
                f"the attack {name!r} was rejected, but not for the reason it "
                f"targets (expected {keyword!r}; got {errors[0]!r})"
            )
            continue
        rejected += 1
        print(f"  rejected: {name}")

    # A schema using an UNSUPPORTED keyword must be rejected, not partially
    # validated -- otherwise the linter would silently ignore a constraint.
    unsupported = {
        "type": "object",
        "properties": {"a": {"type": "string", "pattern": "^x$"}},
    }
    try:
        _check_keywords(unsupported, "probe")
    except UnsupportedSchema:
        rejected += 1
        print("  rejected: a schema using an unsupported keyword")
    else:
        failures.append("a schema with an unsupported keyword was accepted")

    # A trace that declares no schema must be SKIPPED, never counted as a
    # validated pass -- that is the vacuous-pass trap.
    errors, skipped = validate_trace({"id": "a8", "payload": {"anything": 1}}, "a8")
    if errors:
        failures.append(f"a schema-less trace produced errors instead of a skip: {errors}")
    elif skipped is None:
        failures.append("a schema-less trace was neither validated nor skipped")
    else:
        print(f"  skipped (not counted as a pass): {skipped}")

    if failures:
        for message in failures:
            print(f"SELF-TEST FAILED: {message}")
        return 1
    print(
        f"self-test: {rejected} distinct attacks rejected for the right reason, "
        f"the valid trace accepted, 1 schema-less trace skipped"
    )
    return 0


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def _iter_trace_files(args: argparse.Namespace) -> list[Path]:
    paths: list[Path] = []
    for value in args.trace or []:
        path = Path(value)
        if not path.is_file():
            raise FileNotFoundError(f"no such trace file: {value}")
        paths.append(path)
    for directory in args.trace_dir or []:
        root = Path(directory)
        if not root.is_dir():
            raise FileNotFoundError(f"no such directory: {directory}")
        paths.extend(sorted(root.glob("*.json")))
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate captured traces against the protocol's JSON Schemas."
    )
    parser.add_argument("--trace", action="append", metavar="FILE",
                        help="a captured trace to validate (repeatable)")
    parser.add_argument("--trace-dir", action="append", metavar="DIR",
                        help="a directory of captured traces to validate (repeatable)")
    parser.add_argument("--schema-dir", metavar="DIR",
                        help="directory holding the *.schema.json set to validate against "
                             "(default: the v2.0 schema directory)")
    parser.add_argument("--list-schemas", action="store_true",
                        help="list the schema names this linter can validate against")
    parser.add_argument("--self-test", action="store_true",
                        help="prove the linter rejects broken traces, then exit")
    args = parser.parse_args(argv)

    schema_dir: Path | None = None
    if args.schema_dir:
        candidate = Path(args.schema_dir)
        if not candidate.is_dir():
            print(f"ERROR: no such schema directory: {args.schema_dir}", file=sys.stderr)
            return 2
        schema_dir = candidate

    if args.self_test:
        return _self_test()

    if args.list_schemas:
        for name in schema_names(schema_dir):
            print(name)
        return 0

    if not args.trace and not args.trace_dir:
        parser.error("give --trace, --trace-dir, --list-schemas or --self-test")

    try:
        paths = _iter_trace_files(args)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if not paths:
        print("ERROR: no trace files found", file=sys.stderr)
        return 2

    all_errors: list[str] = []
    validated = 0
    skipped: list[str] = []
    for path in paths:
        try:
            trace = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            all_errors.append(f"{path}: cannot read: {exc}")
            continue
        if not isinstance(trace, dict):
            all_errors.append(f"{path}: a trace must be a JSON object")
            continue
        errors, skip_reason = validate_trace(trace, path.name, schema_dir)
        all_errors.extend(errors)
        if errors:
            continue
        if skip_reason:
            skipped.append(f"{path.name}: {skip_reason}")
        else:
            validated += 1

    if all_errors:
        print(f"FAIL: {len(all_errors)} validation error(s) across {len(paths)} trace(s):")
        for message in all_errors:
            print(f"  {message}")
        return 1

    print(
        f"OK: {validated} of {len(paths)} trace(s) validate against the published "
        f"schemas ({len(schema_names(schema_dir))} schemas available); "
        f"{len(skipped)} skipped"
    )
    for message in skipped:
        print(f"  skipped: {message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
