"""Frozen-binary keyring self-check (CI smoke / field diagnostics).

The gateway imports ``keyring`` lazily inside ``try/except ImportError`` in
:mod:`chess_coach.keychain` so a missing module degrades cleanly to the
``keyring_unavailable`` API error. That lazy pattern is invisible to
PyInstaller's static analysis, so the spec must explicitly collect keyring
and its backend metadata, and CI must prove the frozen binary can import it
and run a real set/get/delete round-trip through the keychain wrappers.

This check never touches the user's real credentials on Linux/macOS: it
installs an in-memory ``KeyringBackend`` for the probe. On Windows it first
verifies that the packaged binary can discover the real Windows backend
(the Credential Manager class) before swapping in the in-memory probe.
"""
from __future__ import annotations

import contextlib
import sys
from typing import Any


def run_self_check() -> int:
    """Return 0 on success; print a one-line OK marker on stdout."""
    try:
        import keyring
        from keyring.backend import KeyringBackend

        from chess_coach import keychain
    except Exception as exc:  # noqa: BLE001 — self-check reports import failures
        print(
            f"keyring-selfcheck: FAIL import ({type(exc).__name__})",
            file=sys.stderr,
        )
        return 1

    if sys.platform == "win32":
        try:
            from keyring.backends import Windows as win_backend

            detected = keyring.get_keyring()
            if not isinstance(detected, win_backend.WinVaultKeyring):
                print(
                    "keyring-selfcheck: FAIL Windows backend not detected "
                    f"({type(detected).__name__})",
                    file=sys.stderr,
                )
                return 1
        except Exception as exc:  # noqa: BLE001
            print(
                "keyring-selfcheck: FAIL Windows backend import "
                f"({type(exc).__name__})",
                file=sys.stderr,
            )
            return 1

    class _MemoryBackend(KeyringBackend):
        priority = 1

        def __init__(self) -> None:
            self._store: dict[tuple[str, str], str] = {}

        def get_password(self, service: str, username: str) -> str | None:
            return self._store.get((service, username))

        def set_password(self, service: str, username: str, password: str) -> None:
            self._store[(service, username)] = password

        def delete_password(self, service: str, username: str) -> None:
            from keyring.errors import PasswordDeleteError

            try:
                del self._store[(service, username)]
            except KeyError as exc:
                raise PasswordDeleteError("not found") from exc

    previous_backend = None
    try:
        previous_backend = keyring.get_keyring()
    except Exception:  # noqa: BLE001 — no usable platform backend (e.g. headless CI)
        previous_backend = None

    try:
        keyring.set_keyring(_MemoryBackend())
        probe_name = "keyring-selfcheck-probe"
        probe_value = "fixture"
        if not keychain.set_secret(probe_name, probe_value):
            print("keyring-selfcheck: FAIL set_secret", file=sys.stderr)
            return 1
        got: Any = keychain.get_secret(probe_name, dev_fallback=False)
        if got != probe_value:
            print("keyring-selfcheck: FAIL get_secret round-trip", file=sys.stderr)
            return 1
        if not keychain.delete_secret(probe_name):
            print("keyring-selfcheck: FAIL delete_secret", file=sys.stderr)
            return 1
        if keychain.get_secret(probe_name, dev_fallback=False) is not None:
            print("keyring-selfcheck: FAIL delete not effective", file=sys.stderr)
            return 1
    except Exception as exc:  # noqa: BLE001
        print(
            f"keyring-selfcheck: FAIL probe ({type(exc).__name__})",
            file=sys.stderr,
        )
        return 1
    finally:
        if previous_backend is not None:
            with contextlib.suppress(Exception):
                keyring.set_keyring(previous_backend)
    print("keyring-selfcheck: OK")
    return 0
