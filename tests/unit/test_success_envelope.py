"""FU-63 — one envelope for successful responses: the resource, not {"data": ...}.

Protocol §3.1 (both published versions) defines the **resource form** as the
resource returned directly — the response body IS the resource. There is no
``{"data": ...}`` wrapper in the contract, and the §15 JSON Schemas are the
resource shapes directly. A handful of gateway returns used to wrap their
payload in ``{"data": ...}``; that wrapper and the ``OkResponse`` model are
gone. These tests pin the absence so the wrapper cannot quietly come back.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROUTES_DIR = REPO_ROOT / "services" / "chess_coach" / "gateway" / "routes"
ENVELOPES = REPO_ROOT / "libs" / "chess_coach" / "protocol_types" / "envelopes.py"


def _data_wrapper_offenders(sources: dict[str, str]) -> list[str]:
    """Return the names of sources containing a ``{"data": ...}`` dict literal.

    The wrapper shape is a dict literal whose body starts with the key
    ``"data"`` (whitespace and single quotes normalised). Comments/docstrings
    that merely mention the wrapper are not this pattern.
    """
    offenders: list[str] = []
    for name, src in sources.items():
        normalised = src.replace(" ", "").replace("'", '"')
        if '{"data":' in normalised:
            offenders.append(name)
    return offenders


def _route_sources() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(ROUTES_DIR.glob("*.py"))}


class TestNoSuccessEnvelopeWrapper:
    """The success envelope is the resource itself (protocol §3.1)."""

    def test_no_route_returns_a_data_wrapper(self) -> None:
        """No gateway route returns ``{"data": ...}``.

        The wrapper is not in the contract: §3.1 resource form is the body
        itself, and all nine §15 schemas are the payload shapes directly.
        """
        offenders = _data_wrapper_offenders(_route_sources())
        assert not offenders, (
            "gateway route(s) return a {\"data\": ...} wrapper: "
            + ", ".join(offenders)
            + " -- protocol §3.1 resource form is the resource returned directly"
        )

    def test_the_data_wrapper_scan_can_fail(self) -> None:
        """NEGATIVE CONTROL: a synthetic wrapped route IS flagged.

        The scan above is shown to bite on the shape it exists to catch, and
        to NOT flag the direct return.
        """
        wrapped = {
            "synthetic.py": '    return {"data": {"created": created}}\n',
            "synthetic_single_quote.py": "    return {'data': info}\n",
        }
        direct = {
            "synthetic.py": '    return {"created": created}\n',
            "synthetic.py2": "    return info\n",
        }
        assert _data_wrapper_offenders(wrapped) == [
            "synthetic.py",
            "synthetic_single_quote.py",
        ]
        assert _data_wrapper_offenders(direct) == []

    def test_okresponse_model_is_gone(self) -> None:
        """The OkResponse wrapper model is removed from the protocol types."""
        src = ENVELOPES.read_text(encoding="utf-8")
        assert "class OkResponse" not in src, (
            "OkResponse is back in libs/chess_coach/protocol_types/envelopes.py; "
            "the success-envelope wrapper is not part of protocol §3.1"
        )

    def test_okresponse_is_not_exported(self) -> None:
        """protocol_types does not export an OkResponse wrapper."""
        from chess_coach import protocol_types

        assert not hasattr(protocol_types, "OkResponse"), (
            "chess_coach.protocol_types exports OkResponse again"
        )


class TestEnvelopeShapesAreResources:
    """The seven formerly-wrapped endpoints answer with the resource itself."""

    def test_system_info_and_health_use_the_model_directly(self) -> None:
        src = (ROUTES_DIR / "system.py").read_text(encoding="utf-8")
        assert "OkResponse" not in src, "system.py still imports/uses OkResponse"
        assert "response_model=SystemInfo," in src
        assert "response_model=HealthCheck," in src

    def test_engine_routes_return_the_payload_directly(self) -> None:
        src = (ROUTES_DIR / "engines.py").read_text(encoding="utf-8")
        assert '{"engine_ids": ids}' in src
        assert "return info" in src
        assert "return result.model_dump()" in src

    def test_analysis_and_training_seed_return_the_payload_directly(self) -> None:
        analysis = (ROUTES_DIR / "analysis.py").read_text(encoding="utf-8")
        training = (ROUTES_DIR / "training.py").read_text(encoding="utf-8")
        assert "return result.model_dump()" in analysis
        assert '{"created": created}' in training
