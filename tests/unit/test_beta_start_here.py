"""PR-B6: BETA-START-HERE.md content, licensing agreement, and no-telemetry guards.

The guide is the only thing a clean-machine tester is told to follow, so these
assertions encode the acceptance bar (plain language, all required disclosures)
and keep the repository's licensing statements and telemetry posture aligned.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GUIDE = REPO_ROOT / "BETA-START-HERE.md"
LICENSE = REPO_ROOT / "LICENSE"
LICENSING = REPO_ROOT / "LICENSING.md"
COMPONENTS = REPO_ROOT / "infra" / "installer" / "COMPONENTS.md"
PYPROJECT = REPO_ROOT / "pyproject.toml"
BETA_RELEASE = REPO_ROOT / ".github" / "workflows" / "beta-release.yml"
DESKTOP = REPO_ROOT / "apps" / "desktop"
# Bump this with each beta release; the guide must point at the artifact being
# cut, not at a superseded tag. The URL exists once the tag is pushed.
CURRENT_BETA_TAG = "v0.1.0-beta.10"


def _guide() -> str:
    assert GUIDE.exists(), "BETA-START-HERE.md is missing"
    return GUIDE.read_text(encoding="utf-8")


def test_guide_is_short_and_free_of_developer_jargon() -> None:
    text = _guide()
    words = text.split()
    # Under 3 minutes for a non-developer: ~700 words at ordinary reading speed.
    assert len(words) <= 700, f"guide is {len(words)} words; keep it under 3 minutes"
    for jargon in ("PyInstaller", "namespace package", "ADR", "BBF", "FU-55"):
        assert jargon not in text, f"guide uses developer jargon: {jargon}"


def test_guide_covers_every_owner_criterion() -> None:
    text = _guide()
    required = [
        # SmartScreen + checksum verification
        "SmartScreen",
        "More info",
        "Run anyway",
        "SHA256SUMS.txt",
        "Get-FileHash",
        # Stockfish install + engine-only reassurance
        "stockfishchess.org",
        "CHESS_COACH_STOCKFISH_PATH",
        "Engine-only",
        # Optional AI setup pointer + egress
        "Settings → AI / Models",
        "OPENROUTER_API_KEY",
        "OpenRouter",
        "chessvision.ai",
        "not fully offline",
        "There is no telemetry",
        # Diagnostic bundle
        "Copy Diagnostic Bundle",
        "does **not** contain",
        # Uninstall / reset
        "Uninstall",
        "CHESS_COACH_DATA_DIR",
        r"%LOCALAPPDATA%\chess-coach",
        # Sample PGN script
        "beta-sample-game.pgn",
        "Nxe5",
        # Practice drill completes from the handoff
        "Practice this position",
        "The correct move was",
        # Provider endpoint reference lives in SELF-HOSTING.md
        "SELF-HOSTING.md",
        "MiniMax",
        # Licensing and GPL-3.0 section 6 source
        "GPL-3.0-only",
        "Apache-2.0",
        f"https://github.com/sebko23/chess-coach/tree/{CURRENT_BETA_TAG}",
    ]
    normalized = " ".join(text.split())
    for needle in required:
        assert " ".join(needle.split()) in normalized, (
            f"guide is missing required content: {needle!r}"
        )


def test_guide_points_at_the_current_tag_and_published_asset_names() -> None:
    """Keep the guide current: stale tag URLs and spaced asset names are NO-GO."""
    text = _guide()
    normalized = " ".join(text.split())

    # Every release/tag reference must name the release being cut.
    tags = set(re.findall(r"v0\.1\.0-beta\.\d+", text))
    assert tags == {CURRENT_BETA_TAG}, f"guide cites stale or mixed tags: {sorted(tags)}"

    assert f"releases/tag/{CURRENT_BETA_TAG}" in text
    assert f"/{CURRENT_BETA_TAG}/samples/beta-sample-game.pgn" in text
    assert f"tree/{CURRENT_BETA_TAG}" in text

    # Published filenames use dots, not spaces (the beta.1 checksum defect).
    assert "Chess.Coach_0.1.0_x64_en-US.msi" in text
    assert "Chess.Coach_0.1.0_x64-setup.exe" in text
    assert "Chess Coach_" not in text

    # MSI needs elevation; surface the Windows error code testers hit.
    assert "as administrator" in normalized
    assert "Error 1925" in text


def test_guide_does_not_describe_the_backend_as_mit() -> None:
    text = _guide()
    assert "MIT" not in text
    assert "backend is Apache-2.0" in text


def test_licensing_files_agree_on_apache_backend() -> None:
    license_text = LICENSE.read_text(encoding="utf-8")
    licensing_text = LICENSING.read_text(encoding="utf-8")
    components_text = COMPONENTS.read_text(encoding="utf-8")
    pyproject_text = PYPROJECT.read_text(encoding="utf-8")

    # Root LICENSE is no longer the stale MIT template; it defers to LICENSING.md.
    assert "MIT License" not in license_text
    assert "Permission is hereby granted" not in license_text
    assert "LICENSING.md" in license_text
    assert "Apache-2.0" in license_text
    assert "GPL-3.0-only" in license_text

    assert "Repository root `LICENSE`" in licensing_text
    assert "Apache-2.0" in licensing_text
    assert "Apache-2.0" in components_text
    assert "MIT (project's own code)" not in components_text
    assert 'license = "Apache-2.0"' in pyproject_text


def test_release_notes_state_both_licences_and_source_tag() -> None:
    text = BETA_RELEASE.read_text(encoding="utf-8")
    assert "GUI: GPL-3.0-only; backend: Apache-2.0" in text
    assert "https://github.com/sebko23/chess-coach/tree/$env:RELEASE_TAG" in text
    assert "BETA-START-HERE.md" in text
    assert "MIT" not in text


def test_no_telemetry_in_shipped_frontend() -> None:
    pkg = json.loads((DESKTOP / "package.json").read_text(encoding="utf-8"))
    assert "posthog-js" not in pkg.get("dependencies", {})
    assert "posthog" not in (DESKTOP / "pnpm-lock.yaml").read_text(encoding="utf-8").lower()

    src = DESKTOP / "src"
    offending = []
    for path in src.rglob("*"):
        if path.suffix not in {".ts", ".tsx", ".js", ".jsx"} or not path.is_file():
            continue
        body = path.read_text(encoding="utf-8", errors="replace").lower()
        if "posthog" in body or "telemetryenabledatom" in body:
            offending.append(str(path.relative_to(REPO_ROOT)))
    assert offending == [], f"telemetry surface still present: {offending}"

    # The Privacy settings tab states the posture in-app.
    settings = (src / "components" / "settings" / "SettingsPage.tsx").read_text(encoding="utf-8")
    assert "collects no telemetry" in settings


def test_guide_has_no_markdown_link_to_a_missing_local_file() -> None:
    text = _guide()
    # Only URLs and in-repo file names are referenced; make sure no relative
    # markdown links point at non-existent files.
    for target in re.findall(r"\]\(([^)]+)\)", text):
        if target.startswith(("http://", "https://", "#")):
            continue
        assert (REPO_ROOT / target).exists(), f"guide links a missing file: {target}"


def test_guide_is_not_labelled_beta1_and_does_not_misdescribe_bundle_format() -> None:
    """F-07/F-06 regressions: the guide must not tell a beta.7+ tester they are
    on Beta-1, and the Diagnostic Bundle is JSON rather than plain text."""
    text = _guide()
    assert "Beta-1" not in text
    assert "copies plain text" not in text
    assert "copies JSON" in " ".join(text.split())
