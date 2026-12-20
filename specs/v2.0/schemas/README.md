# JSON Schemas — Protocol v2.0

One `*.schema.json` per payload shape §15 lists, drawing from spec §3 (Envelope Conventions) and §4 (REST Endpoints). Not one per §4 endpoint: an endpoint whose payload §4 describes in prose only has no schema document.

The nine files below are the ones the protocol's Schema Index (§15) names. Under
v2.0, `job.schema.json` is retained as a **reserved future-version schema**: the job
surface was removed from the v2.0 tables and reserved for a future version, and the
schema is kept so a later version can reintroduce the shape.

## Authoring policy

- Schemas are **generated** from the Pydantic v2 models in `libs/chess_coach/protocol_types/` at the gateway build step, then committed here.
- Hand-edits are not accepted; if a schema is wrong, fix the Pydantic model and regenerate.
- The CI build asserts that the schemas committed here match the regenerated set.

## Regenerating

```bash
python tools/gen/regen_schemas.py             # write the committed set
python tools/gen/regen_schemas.py --check     # assert they match (this is the CI gate)
python tools/gen/regen_schemas.py --self-test # prove the check detects drift
```

The generator loads the models **by file path** and verifies they resolve under the
repository it is checking. That is deliberate: an editable install of `chess_coach` maps
the package to whichever tree it was installed from, so a generator that imported it
normally could regenerate the schemas from a *different* checkout and compare them
against this one — a comparison of two unrelated things that can pass by accident. It
fails closed instead.

## Use by third parties

A third-party implementation in any language can ingest these schemas with the standard tooling for that language (e.g. `quicktype`, `datamodel-codegen`, `json-schema-to-typescript`). License is CC-BY-4.0 same as the spec document; no special permission needed for derivative works.

## Status

The schemas exist and the CI assertion exists (the `protocol schemas codegen` job in
`.github/workflows/smoke.yml`). They were authored 2026-12-13 under FU-54, which also
added the four protocol shapes that previously had no model — `job`, `game`, `position`
and `ws-envelope` — in `libs/chess_coach/protocol_types/resources.py`. A schema with no
model could only have been hand-written, which this policy forbids, so the models came
first.

The **reference test vectors** (§14) are tracked separately as FU-53 and are derived
from these same models. Under v2.0 the vectors live under `specs/v2.0/tests/`.
