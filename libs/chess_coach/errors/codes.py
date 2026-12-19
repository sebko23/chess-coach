"""Error-code registry.

Mirror of protocol §10. The protocol document is the authoritative source of
which codes exist; this module is the Python-side enumeration used by the
typed exception hierarchy in ``chess_coach.errors.exceptions``.

FU-64 (2026-12-19): the gateway emits ``ErrorCode`` values, so the public
codes carry the published §10 names (``auth_required``, ``not_found``,
``invalid_argument``, ...) rather than a private dotted vocabulary. The public
names are pinned to the spec by tests/unit/test_error_code_vocabulary.py, which
parses the §10 table out of the spec text. Codes that §10 does not name keep
the ADR-0002 namespaced form (``<category>.<subcategory>.<detail>``) and are
internal extension codes.

Note: this module is intentionally dependency-free so it can be imported by
anything (including the gateway's earliest startup hooks).
"""
from __future__ import annotations

from enum import StrEnum


class ErrorCode(StrEnum):
    """Stable, registered error codes returned to clients in the error envelope."""

    # ----- public protocol §10 codes (snake_case; the published vocabulary) -----
    UNAUTHORIZED = "auth_required"
    AUTH_TOKEN_ROTATED = "auth_token_rotated"  # noqa: S105 - a code name, not a credential
    NOT_FOUND = "not_found"
    #: Request-body / query validation error (HTTP 400 or 422 both use it).
    BAD_REQUEST = "invalid_argument"
    ENGINE_NOT_FOUND = "engine_not_installed"
    ENGINE_BUDGET_EXCEEDED = "engine_budget_exceeded"
    NARRATION_GROUNDING_FAILED = "narration_grounding_failed"
    LLM_BUDGET_EXCEEDED = "llm_budget_exhausted"
    LLM_PROVIDER_ERROR = "llm_provider_unavailable"
    RATE_LIMITED = "rate_limited"
    UNSUPPORTED_VERSION = "unsupported_protocol_version"
    INTERNAL = "internal_error"

    # ----- internal extension codes (ADR-0002 namespaced; not in §10) ----------
    NOT_IMPLEMENTED = "internal.not_implemented"
    #: A containment/sandbox setup stage failed, so the parser was never
    #: executed. Distinct from a malformed PDF, a missing tool, a parser
    #: failure, a timeout, and a memory-limit hit.
    NETWORK_ISOLATION_SETUP_FAILED = "internal.network_isolation_setup_failed"

    FORBIDDEN = "client.forbidden"
    CONFLICT = "client.conflict"
    PAYLOAD_TOO_LARGE = "client.payload_too_large"
    #: A stored Polyglot book's bytes are not a valid Polyglot book
    #: (its length is not a multiple of the 16-byte entry size). The
    #: stored file is corrupt, not absent — it must never be reported
    #: as an empty book. Distinct from BAD_REQUEST (a malformed
    #: REQUEST) and from NOT_FOUND (no book stored).
    MALFORMED_BOOK = "client.malformed_book"

    SERVER_UNAVAILABLE = "server.unavailable"

    # ----- engine domain -----
    ENGINE_FAILED_TO_START = "engine.failed_to_start"
    ENGINE_TIMEOUT = "engine.timeout"
    ENGINE_CRASHED = "engine.crashed"
    ENGINE_BAD_OUTPUT = "engine.bad_output"

    # ----- analysis domain -----
    ANALYSIS_INVALID_POSITION = "analysis.invalid_position"
    ANALYSIS_NO_LEGAL_MOVES = "analysis.no_legal_moves"

    # ----- storage / cache -----
    STORAGE_LOCKED = "storage.locked"
    STORAGE_MIGRATION_FAILED = "storage.migration_failed"
    STORAGE_CORRUPTION = "storage.corruption"
    CACHE_MISS_TRANSIENT = "cache.miss.transient"

    # ----- llm router / narration -----
    LLM_TIMEOUT = "llm.timeout"
    NARRATION_VALIDATION_FAILED = "narration.validation_failed"

    # ----- jobs / async -----
    JOB_NOT_FOUND = "job.not_found"
    JOB_CANCELLED = "job.cancelled"
    JOB_FAILED = "job.failed"


#: Codes that are normally retriable by clients (transient conditions).
RETRIABLE: frozenset[ErrorCode] = frozenset(
    {
        ErrorCode.RATE_LIMITED,
        ErrorCode.STORAGE_LOCKED,
        ErrorCode.CACHE_MISS_TRANSIENT,
        ErrorCode.LLM_TIMEOUT,
        ErrorCode.LLM_PROVIDER_ERROR,
        ErrorCode.ENGINE_TIMEOUT,
    }
)
