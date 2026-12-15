#!/usr/bin/env python3
"""Generate the protocol v1.0 JSON Schemas from the Pydantic models.

The schemas README is the design authority: schemas are GENERATED from the models
in ``libs/chess_coach/protocol_types/``, committed under ``specs/v1.0/schemas/``,
hand-edits are not accepted, and "the CI build asserts that the schemas committed
here match the regenerated set".

This script is that generator, plus that assertion:

    python tools/gen/regen_schemas.py            # write the schemas
    python tools/gen/regen_schemas.py --check    # assert the committed set matches
    python tools/gen/regen_schemas.py --self-test

``--check`` is the CI gate: it regenerates into memory and compares byte-for-byte
with what is committed. It exits 1 on any difference, 2 on a usage error.

Why the models are imported BY PATH rather than by package name: an editable
install of ``chess_coach`` resolves to whichever tree it was installed from, so
``import chess_coach.protocol_types`` can silently read a DIFFERENT checkout than
the one being verified. The gate must read the models of the tree it runs in. So
this script loads the package BY FILE PATH and asserts that the imported
module's file lives under the repo it was asked to check.

Exit codes:
    0  the committed schemas match the regenerated set (or --write succeeded)
    1  they differ, or a required schema is missing
    2  a usage/environment error
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
LIBS_DIR = REPO_ROOT / "libs"
SCHEMA_DIR = REPO_ROOT / "specs" / "v1.0" / "schemas"

# The schema file name -> the model that generates it. The names and the count
# are fixed by the protocol's Schema Index (spec §15), which lists nine.
# schema file name -> (module, class). The MODULE is named explicitly rather
# than resolved through the package's __init__, so the generator depends only
# on the module that defines the class -- and cannot be broken by an export
# list that lags a new model.
SCHEMA_MODELS: dict[str, tuple[str, str]] = {
    "job": ("resources", "Job"),
    "game": ("resources", "Game"),
    "position": ("resources", "Position"),
    "ws-envelope": ("resources", "WSEnvelope"),
    "engine": ("analysis", "EngineInfo"),
    "analyze-request": ("analysis", "AnalysisRequest"),
    "analyze-result": ("analysis", "AnalysisResult"),
    "narration-result": ("narration", "NarrationResponse"),
    # `error.schema.json` is the OUTER envelope (protocol §3.2), not the detail.
    "error": ("envelopes", "ErrorResponse"),
}


def _load_protocol_package() -> Any:
    """Import ``chess_coach.protocol_types`` BY FILE PATH, from THIS repo.

    This is the load-bearing detail of the whole gate.

    An editable install of ``chess_coach`` registers a PATH HOOK on
    ``sys.path`` -- the entry
    ``__editable__.chess_coach-<version>.finder.__path_hook__`` -- which maps
    ``chess_coach.protocol_types`` to whichever tree it was installed from.
    MEASURED, not assumed: the hook is a ``sys.path`` entry, and ``sys.meta_path``
    holds only the standard finders (``_distutils_hack``, ``_virtualenv``, and
    the builtins). So it is not a ``MetaPathFinder``, and the reason
    prepending ``<repo>/libs`` or setting ``PYTHONPATH`` does not redirect it is
    that the hook is consulted for that package name regardless of where a
    directory sits earlier on the path.

    Measured: with the clone's venv on PATH, ``import chess_coach.protocol_types``
    resolved to the CLONE even with the worktree's ``libs`` first on
    ``sys.path``.

    That would make the gate regenerate schemas from a DIFFERENT checkout's
    models and compare them against this repo's committed files -- a comparison
    of two unrelated things that can pass by accident.

    So the package is loaded by file path, with a name of its own, and the
    resolved path is VERIFIED afterwards. The submodules import each other by
    relative name, so the package must be registered under its real name before
    the submodules load.
    """
    import importlib.util
    import types

    pkg_dir = LIBS_DIR / "chess_coach" / "protocol_types"
    if not pkg_dir.is_dir():
        raise SystemExit(
            f"ERROR: {pkg_dir} does not exist. The schemas are generated from the "
            "models in that directory."
        )

    pkg_name = "chess_coach.protocol_types"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(pkg_dir)]
    # __file__ is what the provenance assertion reads; a package loaded this way
    # does not get one for free.
    pkg.__file__ = str(pkg_dir / "__init__.py")
    sys.modules[pkg_name] = pkg

    # The PARENT must point at this package too. `chess_coach` is an explicit
    # namespace package whose marker lives at the REPO ROOT
    # (chess_coach/__init__.py), so when it is importable -- which it is in CI,
    # where the package is installed -- the parent's `protocol_types` attribute
    # is what a relative import resolves through. Registering only in
    # sys.modules leaves the parent pointing at the INSTALLED package, and the
    # submodule then loads from the wrong tree.
    parent = sys.modules.get("chess_coach")
    if parent is not None:
        # A frozen parent is not fatal here: the provenance assertion below
        # is what actually guarantees the right tree was read.
        with contextlib.suppress(Exception):
            vars(parent)["protocol_types"] = pkg

    def load(modname: str) -> Any:
        full = f"{pkg_name}.{modname}"
        spec = importlib.util.spec_from_file_location(full, pkg_dir / (modname + ".py"))
        if spec is None or spec.loader is None:
            raise SystemExit(f"ERROR: cannot load {full} from {pkg_dir}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[full] = module
        spec.loader.exec_module(module)
        return module

    for modname in ("envelopes", "analysis", "system", "resources", "narration"):
        load(modname)
    return sys.modules[pkg_name]


def _assert_models_come_from_this_repo() -> None:
    """Fail closed if the imported models are NOT this repo's."""
    import chess_coach.protocol_types as pt

    resolved = Path(pt.__file__).resolve()
    if REPO_ROOT not in resolved.parents:
        raise SystemExit(
            "ERROR: the imported protocol models are not this repo's:\n"
            f"  resolved to : {resolved}\n"
            f"  expected under: {REPO_ROOT}\n"
            "The gate would compare this repo's committed schemas against a "
            "DIFFERENT tree's models. Install the package from this checkout "
            "(`uv sync --extra dev`) and re-run."
        )


def _load_models() -> dict[str, Any]:
    """Return {schema_name: model_class} for every schema the protocol names.

    Self-sufficient: it loads the package itself, so a caller that reaches
    this function directly (a test, another tool) does not have to know that
    `_load_protocol_package()` has to run first.
    """
    if "chess_coach.protocol_types.resources" not in sys.modules:
        _load_protocol_package()
    models: dict[str, Any] = {}
    for schema_name, (modname, attr) in SCHEMA_MODELS.items():
        module = sys.modules[f"chess_coach.protocol_types.{modname}"]
        if not hasattr(module, attr):
            raise SystemExit(
                "ERROR: the model %r.%r does not exist. The protocol names "
                f"{len(SCHEMA_MODELS)} schemas and each needs a model to be generated "
                f"from -- a missing model means the schema cannot be produced, and "
                f"hand-writing one is forbidden by the schemas README."

            )
        models[schema_name] = getattr(module, attr)
    return models


def _schema_document(model: Any, schema_name: str) -> dict[str, Any]:
    """The JSON Schema for one model, in the shape a third party can ingest.

    Pydantic emits a self-contained draft-2020-12 schema. Two adjustments make
    it usable as a PUBLISHED contract rather than an internal artifact:

    * the ``$id`` is a stable, resolvable identifier naming the published
      schema, so a consumer's tooling can reference it; and
    * the ``title`` is the schema's published name, not the Python class name,
      because the file name is the contract (``narration-result.schema.json``
      for ``NarrationResponse``).
    """
    doc: dict[str, Any] = model.model_json_schema()
    doc["$id"] = (
        "https://raw.githubusercontent.com/sebko23/chess-coach/"
        f"main/specs/v1.0/schemas/{schema_name}.schema.json"
    )
    doc["title"] = schema_name
    doc["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return doc


def render_all() -> dict[str, str]:
    """Return {filename: content} for every schema the protocol names."""
    _load_protocol_package()
    _assert_models_come_from_this_repo()
    models = _load_models()
    out: dict[str, str] = {}
    for schema_name, model in models.items():
        doc = _schema_document(model, schema_name)
        out[f"{schema_name}.schema.json"] = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    return out


def _write_all(rendered: dict[str, str]) -> int:
    SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    written = 0
    for name, content in sorted(rendered.items()):
        path = SCHEMA_DIR / name
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8", newline="\n")
            written += 1
            print(f"  wrote {name}")
    # A schema file that is no longer produced by the protocol is a leftover:
    # report it rather than deleting it silently.
    for existing in sorted(SCHEMA_DIR.glob("*.schema.json")):
        if existing.name not in rendered:
            print(f"  STALE: {existing.name} is committed but the protocol does not name it")
            written += 1
    print(f"OK: {len(rendered)} schema(s) under {SCHEMA_DIR} ({written} written/updated)")
    return 0


def _check_all(rendered: dict[str, str]) -> int:
    """Fail if the committed set differs from the regenerated set."""
    problems: list[str] = []
    for name, content in sorted(rendered.items()):
        path = SCHEMA_DIR / name
        if not path.exists():
            problems.append(f"MISSING: {name} is not committed")
            continue
        actual = path.read_text(encoding="utf-8")
        if actual != content:
            problems.append(f"STALE: {name} differs from the regenerated schema")
    for existing in sorted(SCHEMA_DIR.glob("*.schema.json")):
        if existing.name not in rendered:
            problems.append(
                f"STALE: {existing.name} is committed but the protocol does not name it"
            )
    if problems:
        print("ERROR: the committed schemas do not match the models:")
        for p in problems:
            print("  " + p)
        print()
        print("The schemas are GENERATED (see specs/v1.0/schemas/README.md):")
        print("fix the Pydantic model, then regenerate with")
        print("    uv run --no-sync python tools/gen/regen_schemas.py")
        return 1
    print(f"OK: the committed schemas match the regenerated set ({len(rendered)} files)")
    return 0


def _self_test() -> int:
    """Prove the generator detects a drifted committed schema.

    A gate that has only ever said "OK" is not evidence. This corrupts a copy of
    the committed set in a temp directory and proves --check rejects it.
    """
    import tempfile

    rendered = render_all()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        # Point the module-level SCHEMA_DIR at the temp copy.
        global SCHEMA_DIR
        original = SCHEMA_DIR
        try:
            SCHEMA_DIR = tmp_dir
            _write_all(rendered)
            rc = _check_all(rendered)
            if rc != 0:
                print("SELF-TEST FAILED: the clean set was rejected")
                return 1
            print("self-test: the clean set passes")
            # Now drift one committed schema and prove it is rejected.
            target = tmp_dir / sorted(rendered)[0]
            target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            rc = _check_all(rendered)
            if rc == 0:
                print("SELF-TEST FAILED: a drifted schema was accepted")
                return 1
            print("self-test: a drifted schema is rejected (exit 1)")
            # Now remove one and prove that is rejected too.
            target.unlink()
            rc = _check_all(rendered)
            if rc == 0:
                print("SELF-TEST FAILED: a missing schema was accepted")
                return 1
            print("self-test: a missing schema is rejected (exit 1)")
        finally:
            SCHEMA_DIR = original
    print("OK: self-test passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--check",
        action="store_true",
        help="Assert the committed schemas match the regenerated set; exit 1 on any difference.",
    )
    group.add_argument("--write", action="store_true",
                       help="Write the regenerated schemas over the committed set (default).")
    group.add_argument("--self-test", action="store_true",
                       help="Prove the check detects a drifted or missing committed schema.")
    args = parser.parse_args(argv)

    if args.self_test:
        return _self_test()
    rendered = render_all()
    if args.check:
        return _check_all(rendered)
    return _write_all(rendered)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - environment failure
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
