# Conformance Test Vectors — Protocol v1.0

## What this is

A portable conformance suite that verifies whether a given backend or GUI implementation conforms to protocol v1.0. Spec §14 ('Reference Test Vectors') lists the test categories.

License: **MIT** (test code is broadly reusable; we want third parties to be able to ship their own conformance results). The fixture data is **CC-BY-4.0**, per the protocol's own licensing of the specification.

## Status: the vectors are GENERATED

The vectors in this directory are **generated**, not hand-written, by
`tools/gen/regen_vectors.py`, from the same published sources the JSON Schemas come
from:

| source | what it contributes |
|---|---|
| `specs/v1.0/schemas/*.schema.json` | the normative payload shapes (§15) |
| `specs/v1.0/chess-coach-protocol-v1.md` §4 | the endpoint table |
| `specs/v1.0/chess-coach-protocol-v1.md` §5 | the WS topic table |
| `specs/v1.0/chess-coach-protocol-v1.md` §10 | the error-code table |

**Hand-edits are not accepted**, for the same reason the schemas README gives: a
hand-written vector would be a second, silent copy of the contract, and it could
drift from the schemas. Regenerate instead:

```bash
uv run --no-sync python tools/gen/regen_vectors.py
```

CI asserts the committed set matches the regenerated one (`--check`), so a schema
change that is not reflected in the vectors fails the build.

## Layout

| File / Directory | Purpose |
|---|---|
| `vectors.json` | The suite: the index of cases, the coverage map, and the digests of the spec and the schemas each case was derived from. |
| `cases/*.json` | One file per case, so a consumer can read a single vector without parsing the index. |

## Case shape

Each case carries the assertions a third party runs:

```json
{
  "id": "http-get-engines",
  "category": "http",
  "method": "GET",
  "path_shape": "/engines",
  "role": "response",
  "schema": "engine",
  "schema_sha256": "…",
  "payload": { "…": "…" },
  "assertions": [
    { "kind": "schema", "schema": "engine" },
    { "kind": "required_keys", "keys": ["engine_id", "name", "version", "path", "state"] }
  ]
}
```

`schema_sha256` is the digest of the schema the payload was derived from, so a
consumer can tell **which contract revision** it is testing against — and so a
payload that no longer validates against the current schema is detectable, not
merely different.

The categories are `http` (per endpoint), `ws` (per topic), `error` (per code in
§10) and `auth` (per mode in §2).

## Coverage, and what it deliberately does not claim

`tools/gen/check_vector_coverage.py` measures the suite's coverage against **two
independent sources** — the protocol's own §4/§5 tables, and the reference
backend's own OpenAPI document — and reports the disagreement.

Measured at the time of writing: the protocol names **30** endpoint shapes and **5**
topics; the backend serves **34** live endpoint pairs; the two sides agree on **5**
endpoint shapes. **25** of the protocol's shapes are not served by the backend; **4**
of those are still covered because §15 publishes a schema for their payload
(`GET /games/{id}`, `GET /jobs/{job_id}`, `GET /positions/{fen}`, `POST /games`) —
a vector is *derived* from the schema, not captured, so an unserved endpoint is a
backend conformance finding rather than a reason to omit the shape. The remaining
**21** have no published payload schema, so no vector can be derived for them.

The check **fails** when the two sides agree on nothing, when a served-and-named
endpoint has no vector, or when a topic has no vector. It **reports** the
named-but-unserved gap rather than failing the build on it, because blocking here
would block the vectors that *can* be written.

## Running against an implementation

The vectors are data. A consumer validates each case's `payload` against the
schema named in its `assertions` and compares the result against its own
implementation's response for the corresponding endpoint or topic.

A future runner (`chess_coach.testkit.run_conformance`) will automate this against a
live backend; the testkit currently contains only `mock_uci.py`.

## Third-party use

A third party building a CHESS COACH-conformant backend can run these tests unmodified against their implementation and publish the result. We will link community conformance reports from `specs/README.md` once they exist.
