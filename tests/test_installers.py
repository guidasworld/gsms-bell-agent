"""Tests for bell_agent self-downloading installers and dual .tar.gz / .zip packaging."""

import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_shell_installers_pass_bash_syntax():
    for name in ("install_linux.sh", "install_macos.sh"):
        script = ROOT / name
        assert script.exists(), f"Missing {script}"
        res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        assert res.returncode == 0, f"bash -n failed for {name}: {res.stderr}"


def test_shell_installers_support_github_download_and_zip_fallback():
    for name, asset_base in (
        ("install_linux.sh", "gsms-bell-agent-linux-x64"),
        ("install_macos.sh", "gsms-bell-agent-macos"),
    ):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "https://github.com/${REPO}/releases" in text
        assert "--version" in text
        assert "--zip" in text
        assert "--repo" in text
        assert "trap cleanup EXIT" in text
        assert f'ASSET_BASE="{asset_base}"' in text
        assert "${ASSET_BASE}.tar.gz" in text
        assert "${ASSET_BASE}.zip" in text
        assert "gsms-bell-agent" in text


def test_windows_installer_supports_github_download_and_local_fallback():
    text = (ROOT / "install_windows.ps1").read_text(encoding="utf-8")
    assert "gsms-bell-agent-windows-x64.zip" in text
    assert "https://github.com/$Repo/releases" in text
    assert "Invoke-WebRequest" in text
    assert "Expand-Archive" in text
    assert "gsms-bell-agent.exe" in text
    assert "finally" in text


def test_ci_workflows_emit_both_tar_gz_and_zip():
    gh_path = ROOT / ".github" / "workflows" / "build-bell-agent.yml"
    gh_data = yaml.safe_load(gh_path.read_text(encoding="utf-8"))
    gh_text = gh_path.read_text(encoding="utf-8")
    assert "jobs" in gh_data and "build" in gh_data["jobs"]
    assert ".tar.gz" in gh_text
    assert ".zip" in gh_text

    cm_path = ROOT / "codemagic.yaml"
    cm_data = yaml.safe_load(cm_path.read_text(encoding="utf-8"))
    for wf_name in ("bell-agent-macos", "bell-agent-linux"):
        artifacts = cm_data["workflows"][wf_name]["artifacts"]
        assert any(a.endswith(".tar.gz") for a in artifacts), f"{wf_name} missing .tar.gz artifact"
        assert any(a.endswith(".zip") for a in artifacts), f"{wf_name} missing .zip artifact"


def test_pyinstaller_uses_entrypoint_wrapper():
    entrypoint = ROOT / "entrypoint.py"
    assert entrypoint.exists(), "Missing entrypoint.py wrapper for PyInstaller"
    for cfg in (
        ROOT / ".github" / "workflows" / "build-bell-agent.yml",
        ROOT / "codemagic.yaml",
    ):
        text = cfg.read_text(encoding="utf-8")
        assert "entrypoint.py" in text, f"{cfg.name} should build from entrypoint.py"
        assert "bell_agent/cli.py" not in text, f"{cfg.name} must not pass bell_agent/cli.py directly to PyInstaller"
