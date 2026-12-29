"""PR-B5: static invariants for the Beta-1 artifact + beta pre-release workflows.

These tests are text/YAML assertions on `.github/workflows/` because the
Windows installer build cannot run inside unit tests. They encode the PR-B5
acceptance bar so a later edit cannot silently drop the retention window, the
pre-release flag, the checksum file, the least-privilege permission, or the
no-updater boundary.
"""
from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SMOKE = REPO_ROOT / ".github" / "workflows" / "smoke.yml"
BETA_RELEASE = REPO_ROOT / ".github" / "workflows" / "beta-release.yml"


def _load(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_beta_release_triggers_only_on_beta_tags() -> None:
    data = _load(BETA_RELEASE)
    # PyYAML parses the unquoted YAML key `on` as the boolean True.
    triggers = data.get("on", data.get(True))
    assert triggers is not None
    tags = triggers["push"]["tags"]
    assert "v*-beta.*" in tags
    # No branch / workflow_dispatch trigger that could publish from main.
    assert set(triggers) == {"push"}
    assert set(triggers["push"]) == {"tags"}


def test_beta_release_is_least_privilege_windows_prerelease() -> None:
    data = _load(BETA_RELEASE)
    assert "permissions" not in data, "permissions must be scoped to the job"
    job = data["jobs"]["beta-release"]
    assert job["runs-on"] == "windows-latest"
    assert job["permissions"] == {"contents": "write"}

    runs = [step.get("run", "") for step in job["steps"]]
    joined = "\n".join(runs)
    assert "gh release create" in joined
    assert "--prerelease" in joined
    assert "--title" in joined
    # Builds and verifies the same artifacts as smoke.yml's installer job.
    assert any("pnpm build" in r for r in runs)
    assert any("scripts/dev/verify_tauri_installers.py" in r for r in runs)


def test_beta_release_writes_lf_checksums_for_both_installers() -> None:
    data = _load(BETA_RELEASE)
    steps = data["jobs"]["beta-release"]["steps"]
    checksum = [s for s in steps if "SHA256SUMS.txt" in s.get("run", "")]
    assert checksum, "no step writes SHA256SUMS.txt"
    script = checksum[0]["run"]
    assert "Get-FileHash -Algorithm SHA256" in script
    assert ".msi" in script
    assert "*-setup.exe" in script
    # Explicit LF write: WriteAllLines would emit CRLF on the Windows runner
    # and GNU `sha256sum -c` rejects a CRLF checksum file.
    assert "WriteAllText" in script
    assert "`n" in script
    # GitHub sanitizes spaces in uploaded asset names to dots; the checksum
    # lines must name the published asset so downloaded files verify.
    assert "-replace ' ', '.'" in script

    release_steps = [s for s in steps if "gh release create" in s.get("run", "")]
    assert release_steps
    release = release_steps[0]["run"]
    for asset_expr in ("$msi.FullName", "$nsis.FullName", "$sums"):
        assert asset_expr in release


def test_beta_release_does_not_touch_the_auto_updater_surface() -> None:
    text = BETA_RELEASE.read_text(encoding="utf-8")
    forbidden = (
        "TAURI_SIGNING_PRIVATE_KEY",
        "TAURI_SIGNING_PRIVATE_KEY_PASSWORD",
        "includeUpdaterJson",
        "createUpdaterArtifacts",
        "updater:",
    )
    for token in forbidden:
        assert token not in text, f"beta-release.yml must not reference {token}"


def test_smoke_installer_job_uploads_artifacts_for_14_days() -> None:
    data = _load(SMOKE)
    job = data["jobs"]["rust-installer-build"]
    uploads = [
        s
        for s in job["steps"]
        if str(s.get("uses", "")).startswith("actions/upload-artifact@")
    ]
    assert len(uploads) == 1, "expected one upload-artifact step in rust-installer-build"
    with_ = uploads[0]["with"]
    assert with_["retention-days"] == 14
    assert with_["if-no-files-found"] == "error"
    assert "*.msi" in with_["path"]
    assert "*-setup.exe" in with_["path"]
    names = [s.get("name", "") for s in job["steps"]]
    # Upload must come AFTER both installer assertions.
    upload_name = uploads[0]["name"]
    assert upload_name in names
    assert names.index(upload_name) > names.index("Assert both installers were produced")
    assert names.index(upload_name) > names.index(
        "Assert the sidecar payload the bundler consumed exists"
    )
