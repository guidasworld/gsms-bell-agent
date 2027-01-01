from __future__ import annotations

import py_compile
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_all_python_files_compile_cleanly():
    py_files = sorted(
        p for p in ROOT.rglob("*.py")
        if ".venv" not in p.parts and "build" not in p.parts and "dist" not in p.parts
    )
    assert py_files, "Expected Python files in bell_agent/"
    for py_file in py_files:
        py_compile.compile(str(py_file), doraise=True)


def test_shell_installers_pass_bash_syntax():
    if sys.platform == "win32" or shutil.which("bash") is None:
        return
    for name in ("install_linux.sh", "install_macos.sh"):
        script = ROOT / name
        assert script.is_file(), f"Missing installer script: {name}"
        res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        assert res.returncode == 0, f"bash -n failed for {name}: {res.stderr}"


def test_ci_yaml_files_are_valid():
    try:
        import yaml
    except ImportError:
        return
    for rel in (".github/workflows/build-bell-agent.yml", "codemagic.yaml"):
        path = ROOT / rel
        assert path.is_file(), f"Missing CI file: {rel}"
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(parsed, dict) and parsed, f"Invalid CI YAML: {rel}"


def test_cli_help_and_parser_smoke():
    from bell_agent.cli import build_parser

    parser = build_parser()
    sub_choices = parser._subparsers._group_actions[0].choices
    for cmd in ("setup", "run", "sync-now", "status", "test-bell"):
        assert cmd in sub_choices


def test_ruff_lint_clean_when_installed():
    ruff = shutil.which("ruff")
    if ruff is None:
        return
    res = subprocess.run([ruff, "check", str(ROOT)], capture_output=True, text=True)
    assert res.returncode == 0, f"Ruff lint issues found:\n{res.stdout}\n{res.stderr}"
