"""Log-output secret redaction.

Per A-F10 (``docs/08_security/security-strategy.md:55``):
"Secrets are NEVER logged. A redaction filter wraps the logger
and replaces matched key patterns with ``***``."

This module provides a ``logging.Filter`` that scans every log
record's formatted message for known secret-bearing patterns and
replaces the secret value with ``***REDACTED***``. The filter is
applied at the logger level (via ``addFilter`` on each logger that
might emit secrets) or at the handler level (via ``addFilter`` on
the StreamHandler that writes to stdout/stderr).

The pattern set is intentionally narrow: only the patterns we
actually emit in this codebase (OpenRouter-style API keys, Lichess
PATs, our own ``OPENROUTER_API_KEY=sk-...`` form) are redacted.
Wider pattern sets have false-positive costs (redacting strings
that are not secrets, e.g. a base64-encoded body of a Lichess game
that happens to start with ``sk-``).
"""
from __future__ import annotations

import logging
import re
import threading
from collections.abc import Iterable

# Patterns we redact:
#   - sk-... (OpenAI / OpenRouter / similar API key prefix)
#   - sk-ant-..., sk-cp-... (Anthropic / MiniMax prefixes)
#   - AIza... (Google API keys)
#   - gsk_... (Groq keys)
#   - ghp_... / gho_... / ghu_... / ghs_... (GitHub PAT prefixes)
#   - lip_... (Lichess PAT prefix)
#   - xai-... (xAI API key prefix)
#   - URL userinfo (user:pass@) in provider errors
#
# The pattern is matched anywhere in the formatted log message.
# We replace the secret with `***REDACTED***` to make redaction
# visible (a literal `***` is more subtle and could be missed by
# an operator scanning logs).
_REDACT_PATTERNS = (
    re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-cp-[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{20,}"),
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"ghu_[A-Za-z0-9]{20,}"),
    re.compile(r"ghs_[A-Za-z0-9]{20,}"),
    re.compile(r"lip_[A-Za-z0-9]{20,}"),
    re.compile(r"xai-[A-Za-z0-9_-]{20,}"),
)
_USERINFO_PATTERN = re.compile(r"(https?://)([^/\s:@]+):([^/\s@]+)@")
_REDACTION = "***REDACTED***"
_EXACT_LOCK = threading.Lock()
_EXACT_SECRETS: set[str] = set()



class SecretRedactionFilter(logging.Filter):
    """A ``logging.Filter`` that redacts known secret patterns in
    the formatted log message.

    Per A-F10 contract: secrets are NEVER logged. This filter is
    defense-in-depth: code that calls ``logger.info("...%s", key)``
    will still have the secret value rendered into the log record
    by Python's logging machinery, and the redactor strips it
    before the record reaches a handler.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        # Redact the formatted message (after %-formatting).
        try:
            msg = record.getMessage()
        except Exception:  # noqa: BLE001 — logging filter must never raise
            return True
        redacted = msg
        with _EXACT_LOCK:
            exact_values = sorted(
                (s for s in _EXACT_SECRETS if s), key=len, reverse=True
            )
        for secret in exact_values:
            if secret in redacted:
                redacted = redacted.replace(secret, _REDACTION)
        redacted = _USERINFO_PATTERN.sub(rf"\1{_REDACTION}@", redacted)
        for pattern in _REDACT_PATTERNS:
            redacted = pattern.sub(_REDACTION, redacted)
        if redacted != msg:
            # Replace the formatted message. The args are left alone
            # (they are still in record.args) but the formatted
            # output is now safe.
            record.msg = redacted
            record.args = ()
        return True  # always allow the record; we only mutate it


def register_redaction_secret(value: str | None) -> None:
    """Register an exact loaded secret value for redaction.

    Exact-value redaction closes the gap for providers whose keys do not
    match a known prefix (Google AIza..., custom bearer tokens). Values
    shorter than 4 characters are ignored to avoid mangling ordinary text.
    """
    if not isinstance(value, str):
        return
    cleaned = value.strip()
    if len(cleaned) < 4:
        return
    with _EXACT_LOCK:
        _EXACT_SECRETS.add(cleaned)


def register_redaction_secrets(values: Iterable[str | None]) -> None:
    for value in values:
        register_redaction_secret(value)


def install_default_redaction() -> None:
    """Install the redactor on the root logger and every root handler.

    Logger-level filters on the root logger do not run for records emitted by
    child loggers (they are consulted only by the originating logger); handler
    filters do. Attach the filter to both so production child loggers are
    actually covered, and keep the call idempotent.
    """
    redactor = SecretRedactionFilter()
    root = logging.getLogger()
    if not any(isinstance(existing, SecretRedactionFilter) for existing in root.filters):
        root.addFilter(redactor)
    for handler in root.handlers:
        if not any(isinstance(existing, SecretRedactionFilter) for existing in handler.filters):
            handler.addFilter(redactor)
