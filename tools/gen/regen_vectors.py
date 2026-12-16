"""Generate the protocol v1.0 reference test vectors (spec §14).

The vectors are DERIVED, not hand-written, from the same published sources the
schemas come from:

* the JSON Schemas in ``specs/v1.0/schemas/`` -- the normative payload shapes (§15);
* the endpoint table in the protocol's §4;
* the WS topic table in §5;
* the error-code table in §10.

A hand-written vector would be a second, silent copy of the contract, and it could
drift from the schemas the way a hand-written schema could. The README that governs
this directory forbids hand-edits of the schemas for exactly that reason; the same
reason applies here.

Two things this generator deliberately does NOT do:

* It does not capture live traffic. A captured vector is only meaningful for the
  implementation that produced it; the point of a reference vector is that a
  third party can diff their implementation against it.
* It does not invent a shape no published schema describes. Where §4 names an
  endpoint and §15 publishes a schema for its payload, a vector is DERIVED from
  that schema -- whether or not the reference backend serves the endpoint yet
  (FU-57, 2026-12-16: four such endpoints are covered). Where NO published schema
  describes the payload, no vector is written and the companion coverage check
  reports the gap; that is a schema gap, not something to paper over with an
  invented shape.

Provenance: every vector carries the schema it was derived from and its digest, so
a consumer can tell which contract revision it is testing against.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

SPEC = Path("specs/v1.0/chess-coach-protocol-v1.md")
SCHEMA_DIR = Path("specs/v1.0/schemas")
OUT_DIR = Path("specs/v1.0/tests")
VECTORS = OUT_DIR / "vectors.json"
CASES_DIR = OUT_DIR / "cases"

# The schema each endpoint's payload is described by, keyed by
# (METHOD, normalised path shape) -> (schema name, role).
#
# FU-57 (2026-12-16): this map used to hold ONLY the five shapes the reference
# backend also serves. That restriction was justified as "a vector for an
# endpoint that does not exist could not be CAPTURED" -- but this generator
# never captures anything: it DERIVES every vector from the protocol's own
# published sources (see the module docstring). A §4 endpoint whose payload
# §15 publishes a schema for is therefore derivable today, whether or not the
# reference backend serves it yet -- and that is the point of a *reference*
# conformance vector: §12 defines Backend conformance as implementing ALL of
# §4 AND passing these vectors, so a vector the reference backend fails is
# reporting a conformance gap, not a fictional shape.
#
# The four added entries each name a §15 schema's own wording in their §4 row:
#   GET  /games/{}      "Game with parsed moves and headers"      -> game
#   GET  /jobs/{}       "Returns job status ..."                 -> job
#   GET  /positions/{}  "Canonicalized FEN view ..."              -> position
#   POST /games         "Returns the created game"                -> game
# `position` was published in §15 and used by NO vector before this.
ENDPOINT_SCHEMAS: dict[tuple[str, str], tuple[str, str]] = {
    # (method, path shape) -> (schema name, role)  role is "request" or "response"
    # --- served by the reference backend and named by §4 ---
    ("GET", "/engines"): ("engine", "response"),
    ("GET", "/engines/{}"): ("engine", "response"),
    ("GET", "/games"): ("game", "response"),
    ("POST", "/analysis/positions"): ("analyze-request", "request"),
    ("POST", "/engines/{}/analyze"): ("analyze-request", "request"),
    # --- named by §4 and described by a §15 schema, not (yet) served ---
    ("GET", "/games/{}"): ("game", "response"),
    ("GET", "/jobs/{}"): ("job", "response"),
    ("GET", "/positions/{}"): ("position", "response"),
    ("POST", "/games"): ("game", "response"),
}

# The WS topics the protocol names (§5). Each topic's payload is described by the
# ws-envelope schema; the envelope's own "type" is the frame type.
WS_TOPICS: dict[str, str] = {
    # Only the topics whose PAYLOAD has a published schema (§15) carry one. The
    # protocol publishes nine schemas, and none of them describes the health
    # snapshot or the log line -- so `system.health` and `system.log.<level>`
    # get ENVELOPE-ONLY vectors, and that gap is visible in the suite rather
    # than papered over with an invented shape.
    "jobs.{}": "job",
    "engine.{}": "analyze-result",
    "narration.{}": "narration-result",
}

# The error codes the protocol names (§10). Every one of them is a valid shape of
# the error envelope, so each gets a vector.
ERROR_CODES: list[str] = [
    "auth_required",
    "auth_token_rotated",
    "not_found",
    "invalid_argument",
    "engine_not_installed",
    "engine_busy",
    "engine_budget_exceeded",
    "job_not_found",
    "job_cancelled",
    "narration_grounding_failed",
    "llm_budget_exhausted",
    "llm_provider_unavailable",
    "rate_limited",
    "unsupported_protocol_version",
    "internal_error",
]

# The auth modes (§2).
AUTH_MODES: list[str] = ["bearer_token", "local_loopback"]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_schema(name: str) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(
        (SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8")
    )
    return doc


def _schema_digest(name: str) -> str:
    return _sha256(SCHEMA_DIR / f"{name}.schema.json")


def _norm_path(path: str) -> str:
    """Strip the query and the /v1 prefix; collapse path params to {}."""
    q = path.split("?", 1)[0]
    if q.startswith("/v1"):
        q = q[3:]
    q = re.sub(r"\{[^}]*\}", "{}", q)
    return q.rstrip("/") or "/"


def _parse_spec_tables() -> tuple[list[tuple[str, str]], list[str]]:
    """Read the endpoint table (§4) and the WS topic table (§5) out of the spec."""
    text = SPEC.read_text(encoding="utf-8")
    sec4 = text.split("## 4. REST Endpoints", 1)[1].split("## 5. WebSocket Topics", 1)[0]
    endpoints: list[tuple[str, str]] = []
    for line in sec4.splitlines():
        m = re.match(r"^\|\s*`([A-Z]+)`\s*\|\s*`([^`]+)`", line)
        if m:
            endpoints.append((m.group(1), _norm_path(m.group(2))))

    sec5 = text.split("## 5. WebSocket Topics", 1)[1].split("## 6. ", 1)[0]
    topics: list[str] = []
    for line in sec5.splitlines():
        # The topic table writes its parameters with ANGLE brackets
        # (`jobs.<job_id>`), not braces -- so the pattern has to accept both.
        m = re.match(r"^\|\s*`([a-z][a-z0-9_.<>{}]*)`\s*\|", line)
        if m:
            topics.append(m.group(1))
    return sorted(set(endpoints)), sorted(set(topics))


def _http_case_id(method: str, shape: str) -> str:
    """A stable, readable id for an HTTP case."""
    slug = shape.strip("/").replace("/", "-").replace("{}", "by-id") or "root"
    return f"http-{method.lower()}-{slug}"


def _example_from_schema(
    schema: dict[str, Any],
    depth: int = 0,
    root: dict[str, Any] | None = None,
) -> Any:
    """A minimal instance that satisfies the schema.

    Deliberately minimal: a vector is a shape to diff against, so the fewer
    optional fields it carries, the less a third party has to match by accident.

    ``root`` is the document this schema was reached from, and it is REQUIRED
    for ``$ref`` resolution: a local reference names a ``$defs`` entry of the
    document that CONTAINS it, so the defs cannot be looked up in the
    subschema alone.

    FU-56 (2026-12-14): this function did not resolve ``$ref`` at all. A
    property whose schema is ``{"$ref": "#/$defs/ErrorDetail"}`` has no
    ``type``, no ``properties`` and no ``required``, so the object branch
    below produced ``{}`` -- an EMPTY object that violates the referenced
    schema's own ``required`` list. The generator's fallback validation only
    checked the TOP-LEVEL required keys, so it passed, and 16 committed
    vectors shipped instances that do not satisfy the schemas they name.

    That defect was invisible to the drift gate: the gate compares the
    committed vectors against THIS generator's output, and a broken
    generator is self-consistent and permanently green. It was found by the
    trace linter (FU-56), which validates the committed vectors against the
    SCHEMAS themselves -- an independent source.
    """
    if root is None:
        root = schema
    if depth > 6:
        return None
    if "$ref" in schema:
        ref = schema["$ref"]
        if not isinstance(ref, str) or not ref.startswith("#/$defs/"):
            raise SystemExit(
                f"ERROR: only local #/$defs/ references are supported, got {ref!r}"
            )
        defs = root.get("$defs") or {}
        name = ref[len("#/$defs/") :]
        if name not in defs:
            raise SystemExit(f"ERROR: $ref {ref!r} names a $def that does not exist")
        return _example_from_schema(defs[name], depth + 1, root)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    if "default" in schema:
        return schema["default"]

    for key in ("anyOf", "oneOf"):
        if key in schema:
            return _example_from_schema(schema[key][0], depth + 1, root)

    stype = schema.get("type")
    if isinstance(stype, list):
        stype = stype[0]

    if stype == "object":
        out: dict[str, Any] = {}
        props = schema.get("properties") or {}
        required = schema.get("required") or list(props)
        for name in required:
            if name in props:
                out[name] = _example_from_schema(props[name], depth + 1, root)
        return out
    if stype == "array":
        items = schema.get("items") or {}
        return [_example_from_schema(items, depth + 1, root)]
    if stype == "string":
        fmt = schema.get("format")
        if fmt == "date-time":
            return "2026-01-01T00:00:00Z"
        if fmt == "uri":
            return "https://example.invalid/resource"
        return "example"
    if stype == "integer":
        return schema.get("minimum", 0) if isinstance(schema.get("minimum"), int) else 0
    if stype == "number":
        return 0.0
    if stype == "boolean":
        return False
    if stype == "null":
        return None
    return {}


def _assert_valid(instance: Any, schema: dict[str, Any], label: str) -> None:
    """Fail closed if the example does not satisfy its own schema.

    Uses the project's own jsonschema dependency if present; otherwise falls back
    to the structural checks the generator can make itself. Either way the
    generator refuses to write an example it cannot show is valid.
    """
    try:
        import jsonschema  # type: ignore[import-untyped]
    except ImportError:
        jsonschema = None

    if jsonschema is not None:
        try:
            jsonschema.validate(instance=instance, schema=schema)
        except Exception as exc:  # noqa: BLE001 - any failure must fail the build
            raise SystemExit(
                f"ERROR: the example for {label} does not satisfy its schema: {exc}"
            ) from exc
        return

    # Fallback: the required-key check the generator can always make.
    if schema.get("type") == "object":
        missing = [k for k in (schema.get("required") or []) if k not in (instance or {})]
        if missing:
            raise SystemExit(f"ERROR: the example for {label} is missing required keys: {missing}")


_FRAME_SEQUENCE = {"subscribe": 1, "event": 2, "unsubscribe": 3}


def _frame(
    frame_type: str,
    topic: str,
    correlation_id: str,
    payload: Any = None,
) -> dict[str, Any]:
    """A complete WS envelope for one frame of a session.

    §3.3 shows EVERY WS frame carrying ``id``, ``ts``, ``type``, ``topic``
    and ``correlation_id``, and the ws-envelope schema requires the first
    four. The frames the suite carried omitted ``id`` and ``ts``, so they
    were never schema-valid.

    FU-57 (2026-12-16): §14 names the session TRIO -- "subscribe / event /
    unsubscribe". The suite carried subscribe and unsubscribe and NO event
    frame, so the one frame a consumer actually parses for content was the
    one frame the suite did not describe. ``_FRAME_SEQUENCE`` orders ``id``
    and ``ts`` as a session runs: subscribe, then event, then unsubscribe.

    ``payload`` is the topic-specific body (§3.3's ``payload`` member). It
    is passed only where a published schema describes it (``WS_TOPICS``);
    the envelope schema makes ``payload`` optional.
    """
    seq = _FRAME_SEQUENCE[frame_type]
    frame: dict[str, Any] = {
        "id": f"00000000-0000-7000-8000-{seq:012d}",
        "ts": f"2026-01-01T00:00:0{seq - 1}Z",
        "type": frame_type,
        "topic": topic,
        "correlation_id": correlation_id,
    }
    if payload is not None:
        frame["payload"] = payload
    return frame


def build() -> dict[str, Any]:
    """Build the vector suite in memory."""
    endpoints, spec_topics = _parse_spec_tables()

    cases: list[dict[str, Any]] = []

    # --- HTTP vectors, for the endpoints BOTH sides name ---
    for (method, shape), (schema_name, role) in sorted(ENDPOINT_SCHEMAS.items()):
        schema = _load_schema(schema_name)
        example = _example_from_schema(schema)
        _assert_valid(example, schema, f"{method} {shape} ({schema_name})")
        cases.append(
            {
                "id": _http_case_id(method, shape),
                "category": "http",
                "method": method,
                "path_shape": shape,
                "role": role,
                "schema": schema_name,
                "schema_sha256": _schema_digest(schema_name),
                "payload": example,
                "assertions": [
                    {"kind": "schema", "schema": schema_name},
                    {"kind": "required_keys", "keys": schema.get("required") or []},
                ],
            }
        )

    # --- WS vectors, one per topic the protocol names ---
    for topic in spec_topics:
        shape = re.sub(r"\.<[^>]+>", ".{}", topic)
        envelope = _load_schema("ws-envelope")
        payload_schema_name = WS_TOPICS.get(shape)
        envelope_example = _example_from_schema(envelope)
        _assert_valid(envelope_example, envelope, f"ws envelope {topic}")
        # The subscribe and unsubscribe frames are themselves envelopes,
        # so they are validated against the SAME schema -- an emitted frame
        # that the schema would reject is a broken vector, not a vector.
        _assert_valid(
            _frame("subscribe", topic, "corr-0001"),
            envelope,
            f"ws subscribe frame {topic}",
        )
        _assert_valid(
            _frame("unsubscribe", topic, "corr-0001"),
            envelope,
            f"ws unsubscribe frame {topic}",
        )
        # FU-57 (2026-12-16): §14's trio is "subscribe / event / unsubscribe".
        # The event frame is the one a subscription exists to receive; it is a
        # property of the topic protocol (§5/§3.3) exactly as the other two
        # frames are, so it is derived here -- not captured from a backend.
        _assert_valid(
            _frame("event", topic, "corr-0001"),
            envelope,
            f"ws event frame {topic}",
        )
        case: dict[str, Any] = {
            "id": "ws-" + re.sub(r"[^a-z0-9]+", "-", shape).strip("-"),
            "category": "ws",
            "topic": shape,
            # FU-57 (2026-12-15): §14 asks for WS sessions "including
            # subscribe / event / unsubscribe", and §5 says the GUI sends
            # BOTH subscribe and unsubscribe. The suite carried only the
            # subscribe frame, so the unsubscribe half of the protocol was
            # untested by the vectors.
            #
            # This is the part of FU-57 that is NOT blocked on the backend:
            # subscribe/unsubscribe is a property of the TOPIC protocol, not
            # of any endpoint. Both frames are validated against the SAME
            # ws-envelope schema -- whose `type` enum already lists
            # "unsubscribe".
            #
            # The `id` and `ts` fields are NOT optional: §3.3 shows every
            # WS frame carrying them, and the schema requires them. The
            # previous subscribe_frame omitted both and was therefore never
            # schema-valid -- nothing checked it, because the drift gate
            # compares the vectors against this generator, not against the
            # schema. Both frames now carry the full envelope.
            "subscribe_frame": _frame("subscribe", topic, "corr-0001"),
            # FU-57 (2026-12-15): §14 asks for WS sessions "including
            # subscribe / event / unsubscribe", and §5 says the GUI sends
            # BOTH subscribe and unsubscribe. The suite carried only the
            # subscribe frame, so the unsubscribe half of the protocol was
            # untested by the vectors.
            #
            # This is the part of FU-57 that is NOT blocked on the backend:
            # subscribe/unsubscribe is a property of the TOPIC protocol, not
            # of any endpoint. The frame is validated against the SAME
            # ws-envelope schema the other frames use -- and that schema's own
            # `type` enum already lists "unsubscribe".
            "unsubscribe_frame": _frame("unsubscribe", topic, "corr-0001"),
            # The event frame carries the topic payload where §15 publishes a
            # schema for it; the payload is attached below, next to pex.
            "event_frame": _frame("event", topic, "corr-0001"),
            "schema": "ws-envelope",
            "schema_sha256": _schema_digest("ws-envelope"),
            "payload": envelope_example,
            "assertions": [
                {"kind": "schema", "schema": "ws-envelope"},
                {"kind": "required_keys", "keys": envelope.get("required") or []},
            ],
        }
        if payload_schema_name:
            ps = _load_schema(payload_schema_name)
            pex = _example_from_schema(ps)
            _assert_valid(pex, ps, f"ws payload {topic}")
            case["payload_schema"] = payload_schema_name
            case["payload_schema_sha256"] = _schema_digest(payload_schema_name)
            case["payload_example"] = pex
            case["assertions"].append({"kind": "schema", "schema": payload_schema_name})
            # FU-57 (2026-12-16): the event frame is the frame that DELIVERS
            # this payload. Attach the same example the case already asserts,
            # so the frame and the payload cannot describe different shapes.
            case["event_frame"] = _frame("event", topic, "corr-0001", payload=pex)
            _assert_valid(case["event_frame"], envelope, f"ws event frame {topic}")
        case["topic_shape"] = shape
        cases.append(case)

    # --- error vectors, one per code in the protocol's table ---
    error_schema = _load_schema("error")
    for code in ERROR_CODES:
        example = _example_from_schema(error_schema)
        _assert_valid(example, error_schema, f"error {code}")
        cases.append(
            {
                "id": f"error-{code.replace('_', '-')}",
                "category": "error",
                "code": code,
                "schema": "error",
                "schema_sha256": _schema_digest("error"),
                "payload": example,
                "assertions": [
                    {"kind": "schema", "schema": "error"},
                    {"kind": "error_code", "code": code},
                ],
            }
        )

    # --- auth vectors, one per mode in §2 ---
    for mode in AUTH_MODES:
        cases.append(
            {
                "id": f"auth-{mode.replace('_', '-')}",
                "category": "auth",
                "mode": mode,
                "assertions": [{"kind": "auth_mode", "mode": mode}],
            }
        )

    return {
        "protocol_version": "1.0",
        "spec": "specs/v1.0/chess-coach-protocol-v1.md",
        "spec_sha256": _sha256(SPEC),
        "generated_by": "tools/gen/regen_vectors.py",
        "coverage": {
            "http_endpoints_covered": sorted(f"{m} {p}" for (m, p) in ENDPOINT_SCHEMAS),
            # The SHAPE, not the raw topic text: the shape is what a consumer
            # matches on, and it is what the coverage check compares against
            # the protocol's own table.
            "ws_topics_covered": sorted(
                re.sub(r"\.<[^>]+>", ".{}", t) for t in spec_topics
            ),
            "error_codes_covered": sorted(ERROR_CODES),
            "auth_modes_covered": sorted(AUTH_MODES),
        },
        "cases": cases,
    }


def write() -> int:
    suite = build()
    CASES_DIR.mkdir(parents=True, exist_ok=True)
    for stale in CASES_DIR.glob("*.json"):
        stale.unlink()
    for case in suite["cases"]:
        path = CASES_DIR / f"{case['id']}.json"
        path.write_text(json.dumps(case, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    VECTORS.write_text(json.dumps(suite, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    n = len(suite["cases"])
    coverage = suite["coverage"]
    print(
        f"OK: {n} vector(s) under {OUT_DIR} "
        f"({len(coverage['http_endpoints_covered'])} endpoint(s), "
        f"{len(coverage['ws_topics_covered'])} topic(s), "
        f"{len(coverage['error_codes_covered'])} error code(s))"
    )
    return 0


def check() -> int:
    """Fail if the committed suite differs from the regenerated one."""
    suite = build()
    if not VECTORS.exists():
        print(f"ERROR: {VECTORS} does not exist")
        return 1
    actual = json.loads(VECTORS.read_text(encoding="utf-8"))
    expected = json.dumps(suite, indent=2, sort_keys=True) + "\n"
    if actual != json.loads(expected):
        print("ERROR: the committed vectors do not match the regenerated set")
        print("regenerate with: uv run --no-sync python tools/gen/regen_vectors.py")
        return 1
    # every per-case file must match its case in the index
    for case in suite["cases"]:
        path = CASES_DIR / f"{case['id']}.json"
        if not path.exists():
            print(f"ERROR: the case file {path} is missing")
            return 1
        if json.loads(path.read_text(encoding="utf-8")) != case:
            print(f"ERROR: the case file {path} does not match the index")
            return 1
    extra = {p.name for p in CASES_DIR.glob("*.json")} - {f"{c['id']}.json" for c in suite["cases"]}
    if extra:
        print(f"ERROR: stale case file(s) in {CASES_DIR}: {sorted(extra)}")
        return 1
    print(f"OK: the committed vectors match the regenerated set ({len(suite['cases'])} case(s))")
    return 0


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--check",
        action="store_true",
        help="Assert the committed vectors match the regenerated set.",
    )
    group.add_argument(
        "--write",
        action="store_true",
        help="Write the regenerated vectors (default).",
    )
    args = parser.parse_args()
    if args.check:
        return check()
    return write()


if __name__ == "__main__":
    raise SystemExit(main())
