# JSON Schemas — Protocol v1.0

One `*.schema.json` per payload shape spec §15 lists, drawing from spec §3 (Envelope
Conventions) and §4 (REST Endpoints). Not one per §4 endpoint: the nine files here are
the ones the protocol's Schema Index (§15) names.

## Status (v1.0.0)

This is a **frozen published snapshot** of the v1.0.0 contract. Its `error.schema.json`
`code` description and examples were corrected by the dated erratum
(`../ERRATUM-2026-12-20.md`) (the
schema's shape is unchanged). `tools/gen/regen_schemas.py` targets the v2.0 set
(`specs/v2.0/schemas/`) and its `--check` gate covers that set only; the v1.0 set is
not regenerated.

## Use by third parties

A third-party implementation in any language can ingest these schemas with the standard tooling for that language (e.g. `quicktype`, `datamodel-codegen`, `json-schema-to-typescript`). License is CC-BY-4.0 same as the spec document; no special permission needed for derivative works.

## Provenance

The schemas were authored 2026-12-13 under FU-54 from the Pydantic models in
`libs/chess_coach/protocol_types/` (the four protocol shapes `job`, `game`, `position`
and `ws-envelope` gained models in `resources.py` first). The v2.0 schema set carries
the CI gate (`protocol schemas codegen` job in `.github/workflows/smoke.yml`).

The **reference test vectors** (§14) live under `../tests/` and are derived from the
v1.0 payload schemas by `tools/gen/regen_vectors.py --protocol 1.0`.
