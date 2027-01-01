"""Tests for rotating file logging and `gsms-bell-agent logs` tail command."""

from bell_agent.cli import _configure_file_logging, _tail_lines, build_parser, main
from bell_agent.config import AgentConfig


def test_tail_lines_returns_last_n(tmp_path):
    log_file = tmp_path / "bell-agent.log"
    log_file.write_text("".join(f"line {i}\n" for i in range(1, 11)), encoding="utf-8")
    assert _tail_lines(log_file, 3) == ["line 8\n", "line 9\n", "line 10\n"]
    assert _tail_lines(log_file, 0) == []
    assert _tail_lines(tmp_path / "missing.log", 5) == []


def test_logs_cli_prints_trailing_lines(tmp_path, capsys):
    cfg = AgentConfig(data_dir=str(tmp_path))
    cfg_path = cfg.save()
    log_path = cfg.log_file_path()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("a\nb\nc\nd\n", encoding="utf-8")

    rc = main(["--config", str(cfg_path), "logs", "-n", "2"])
    assert rc == 0
    captured = capsys.readouterr()
    assert captured.out == "c\nd\n"


def test_logs_cli_returns_nonzero_when_missing_without_follow(tmp_path, capsys):
    cfg = AgentConfig(data_dir=str(tmp_path))
    cfg_path = cfg.save()

    rc = main(["--config", str(cfg_path), "logs"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "No log file found yet" in captured.out


def test_logs_parser_supports_follow_and_lines_flags():
    parser = build_parser()
    args = parser.parse_args(["logs", "-f", "-n", "100"])
    assert args.command == "logs"
    assert args.follow is True
    assert args.lines == 100


def test_configure_file_logging_is_idempotent(tmp_path):
    import logging

    log_path = tmp_path / "logs" / "bell-agent.log"
    _configure_file_logging(log_path)
    before = len(logging.getLogger().handlers)
    _configure_file_logging(log_path)
    after = len(logging.getLogger().handlers)
    assert after == before
    assert log_path.parent.is_dir()
