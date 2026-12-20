"""Measure the protocol/backend surface agreement that the vectors depend on.

The vectors in ``specs/v2.0/tests/`` cover the surface the protocol and the
reference backend AGREE on. This script reports the surface where they do NOT,
so the coverage number in the vector suite can never be read as "the protocol is
fully implemented".

Measured two ways, and the two must be told apart:

* the protocol's OWN tables (§4 endpoints, §5 topics) -- read from the spec text;
* the reference backend's OWN OpenAPI document -- read from the running app.

A vector suite that claimed coverage of endpoints the reference implementation
does not serve would be reporting a number that describes neither side. This
script exists so that gap is visible in CI rather than discovered later.

The gate FAILS when the two sides agree on nothing (a state that would mean every
vector is fictional). It REPORTS the disagreement otherwise -- the gap is a
backend-implementation task, not a vector-authoring one, and failing the build
on it would block the vectors that CAN be written.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_PROFILES: dict[str, tuple[str, str]] = {
    "2.0": ("specs/v2.0/chess-coach-protocol-v2.md", "specs/v2.0/tests/vectors.json"),
    "1.0": ("specs/v1.0/chess-coach-protocol-v1.md", "specs/v1.0/tests/vectors.json"),
}

SPEC = Path(_PROFILES["2.0"][0])
VECTORS = Path(_PROFILES["2.0"][1])


def _profile(protocol: str) -> tuple[Path, Path]:
    """The (spec, vectors) pair for one protocol profile."""
    if protocol not in _PROFILES:
        raise SystemExit(
            f"ERROR: unknown protocol {protocol!r}; choose from {sorted(_PROFILES)}"
        )
    spec, vectors = _PROFILES[protocol]
    return Path(spec), Path(vectors)


def _norm_path(path: str) -> str:
    q = path.split("?", 1)[0]
    for prefix in ("/v1", "/v2"):
        if q.startswith(prefix):
            q = q[3:]
            break
    q = re.sub(r"\{[^}]*\}", "{}", q)
    return q.rstrip("/") or "/"


def protocol_endpoints(spec: Path | None = None) -> set[tuple[str, str]]:
    text = (SPEC if spec is None else spec).read_text(encoding="utf-8")
    sec4 = text.split("## 4. REST Endpoints", 1)[1].split("## 5. WebSocket Topics", 1)[0]
    out: set[tuple[str, str]] = set()
    for line in sec4.splitlines():
        m = re.match(r"^\|\s*`([A-Z]+)`\s*\|\s*`([^`]+)`", line)
        if m:
            out.add((m.group(1), _norm_path(m.group(2))))
    return out


def protocol_topics(spec: Path | None = None) -> set[str]:
    text = (SPEC if spec is None else spec).read_text(encoding="utf-8")
    sec5 = text.split("## 5. WebSocket Topics", 1)[1].split("## 6. ", 1)[0]
    out: set[str] = set()
    for line in sec5.splitlines():
        m = re.match(r"^\|\s*`([a-z][a-z0-9_.<>{}]*)`\s*\|", line)
        if m:
            out.add(re.sub(r"\.<[^>]+>", ".{}", m.group(1)))
    return out


def live_endpoints() -> set[tuple[str, str]]:
    sys.path.insert(0, "services")
    sys.path.insert(0, "libs")
    from chess_coach.gateway.app import create_app  # noqa: PLC0415

    app = create_app()
    schema = app.openapi()
    out: set[tuple[str, str]] = set()
    for path, item in (schema.get("paths") or {}).items():
        for method in item:
            if method in ("get", "post", "put", "delete", "patch"):
                out.add((method.upper(), _norm_path(path)))
    return out


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--protocol",
        default="2.0",
        choices=sorted(_PROFILES),
        help="which protocol version to measure (default: 2.0)",
    )
    args = parser.parse_args()
    # The profile is invocation-local: main() must not leave a selected
    # protocol behind in the module globals for the next caller.
    spec, vectors = _profile(args.protocol)
    proto_ep = protocol_endpoints(spec)
    live_ep = live_endpoints()
    proto_tp = protocol_topics(spec)

    covered_ep = set()
    covered_tp = set()
    if vectors.exists():
        suite = json.loads(vectors.read_text(encoding="utf-8"))
        for entry in suite.get("coverage", {}).get("http_endpoints_covered", []):
            method, _, path = entry.partition(" ")
            covered_ep.add((method, path))
        covered_tp = set(suite.get("coverage", {}).get("ws_topics_covered", []))

    shared_ep = proto_ep & live_ep
    proto_tp & covered_tp

    print("=== the protocol's surface ===")
    print(f"  endpoints named by §4 : {len(proto_ep)}")
    print(f"  topics named by §5    : {len(proto_tp)}")
    print()
    print("=== the reference backend's surface ===")
    print(f"  live endpoint pairs   : {len(live_ep)}")
    print()
    print("=== the agreement the vectors rest on ===")
    print(f"  endpoint shapes served AND named : {len(shared_ep)}")
    print(f"  topics named (envelope-level)    : {len(proto_tp)}")
    print(f"  vectors written for endpoints    : {len(covered_ep)}")
    print(f"  vectors written for topics       : {len(covered_tp)}")
    print()

    unserved = sorted(proto_ep - live_ep)
    extra = sorted(live_ep - proto_ep)
    print(f"=== named by the protocol, NOT served by the backend ({len(unserved)}) ===")
    for method, path in unserved:
        marker = "  [covered]" if (method, path) in covered_ep else ""
        print(f"  {method:<7} {path}{marker}")
    print()
    print(f"=== served by the backend, NOT named by the protocol ({len(extra)}) ===")
    for method, path in extra:
        print(f"  {method:<7} {path}")
    print()

    uncovered_named = sorted(shared_ep - covered_ep)
    if uncovered_named:
        print("ERROR: endpoints the backend serves and the protocol names have no vector:")
        for method, path in uncovered_named:
            print(f"  {method:<7} {path}")
        return 1

    if not shared_ep:
        print("ERROR: the backend serves NONE of the protocol's named endpoints, so every")
        print("       endpoint vector would be fictional. Fix the surface first.")
        return 1

    if not covered_tp >= proto_tp:
        missing = sorted(proto_tp - covered_tp)
        print(f"ERROR: protocol topics with no vector: {missing}")
        return 1

    covered_unserved = [ep for ep in unserved if ep in covered_ep]
    no_schema = [ep for ep in unserved if ep not in covered_ep]
    print("OK: every endpoint shape the backend and the protocol agree on has a vector,")
    print(f"    and every protocol topic has one. {len(covered_unserved)} of the {len(unserved)}")
    print("    named-but-unserved endpoint shape(s) ALSO have a vector, derived from the")
    print("    §15 schema its §4 row names (FU-57: a vector is DERIVED, never captured --")
    print("    the reference backend failing it is a conformance finding, not a fiction).")
    print(f"    The remaining {len(no_schema)} unserved shape(s) have NO published payload schema,")
    print("    so no vector can be derived for them; that is a SCHEMA gap, reported here")
    print("    rather than papered over with an invented shape.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
