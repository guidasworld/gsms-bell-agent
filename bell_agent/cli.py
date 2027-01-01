from __future__ import annotations

import argparse
import collections
import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__
from .config import AgentConfig
from .scheduler import BellAgentScheduler
from .store import BellStore
from .sync_client import BellSyncClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("gsms-bell-agent")


def _configure_file_logging(log_path: Path) -> None:
    """Attach a rotating file handler so `gsms-bell-agent logs` works on all OSes."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    resolved = str(log_path.resolve())
    for h in root.handlers:
        if isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", None) == resolved:
            return
    handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root.addHandler(handler)


def _load_runtime(config_path: str | None):
    cfg = AgentConfig.load(Path(config_path) if config_path else None)
    _configure_file_logging(cfg.log_file_path())
    store = BellStore(cfg.db_path())
    scheduler = BellAgentScheduler(store, cfg.audio_cache_dir())
    return cfg, store, scheduler


def _tail_lines(log_path: Path, n: int) -> list[str]:
    if n <= 0 or not log_path.is_file():
        return []
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        return list(collections.deque(f, maxlen=n))


def cmd_logs(args: argparse.Namespace) -> int:
    cfg = AgentConfig.load(Path(args.config) if args.config else None)
    log_path = cfg.log_file_path()
    lines_count = max(0, int(args.lines))

    if not log_path.is_file() and not args.follow:
        print(f"No log file found yet at {log_path}")
        print("Start the agent with 'gsms-bell-agent run' or restart the background service.")
        return 1

    if lines_count > 0 and log_path.is_file():
        for line in _tail_lines(log_path, lines_count):
            sys.stdout.write(line)
        sys.stdout.flush()

    if not args.follow:
        return 0

    print(f"--- Following {log_path} (Ctrl+C to stop) ---", file=sys.stderr)
    pos = log_path.stat().st_size if log_path.is_file() else 0
    try:
        while True:
            if not log_path.is_file():
                pos = 0
                time.sleep(0.5)
                continue
            size = log_path.stat().st_size
            if size < pos:
                # Log file was rotated or truncated
                pos = 0
            if size > pos:
                with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                if chunk:
                    sys.stdout.write(chunk)
                    sys.stdout.flush()
            time.sleep(0.3)
    except KeyboardInterrupt:
        return 0


def cmd_setup(args: argparse.Namespace) -> int:
    print(f"=== GSMS Bell Agent Setup (v{__version__}) ===")
    cloud_url = args.cloud_url or input("Cloud Gateway URL (e.g. https://app.yourschool.com): ").strip()
    bell_key = args.bell_key or input("Bell Sync API Key (bell_...): ").strip()
    demo_slug = args.demo_slug if args.demo_slug is not None else input("Demo Slug (leave blank for live school): ").strip()
    tenant_domain = args.tenant_domain if args.tenant_domain is not None else input("Tenant Domain (optional): ").strip()

    cfg = AgentConfig(
        cloud_url=cloud_url,
        bell_sync_api_key=bell_key,
        demo_slug=demo_slug,
        tenant_domain=tenant_domain,
    )
    saved_path = cfg.save(Path(args.config) if args.config else None)
    print(f"Saved config to {saved_path}")

    store = BellStore(cfg.db_path())
    scheduler = BellAgentScheduler(store, cfg.audio_cache_dir())
    sync = BellSyncClient(cfg, store, scheduler)
    try:
        result = sync.sync_once()
        print(f"Connection OK! Synced version: {store.get_meta('sync_version')} ({result})")
    except Exception as e:
        print(f"Warning: initial sync failed: {e}")
        return 1
    finally:
        sync.close()
    return 0


def cmd_sync_now(args: argparse.Namespace) -> int:
    cfg, store, scheduler = _load_runtime(args.config)
    sync = BellSyncClient(cfg, store, scheduler)
    try:
        res = sync.sync_once()
        print(f"Sync complete: {res} (version={store.get_meta('sync_version')})")
    finally:
        sync.close()
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg, store, scheduler = _load_runtime(args.config)
    sched = store.get_active_schedule()
    print(f"GSMS Bell Agent v{__version__}")
    print(f"Cloud URL     : {cfg.cloud_url or '(not configured)'}")
    print(f"Demo Slug     : {cfg.demo_slug or '(none)'}")
    print(f"Sync Version  : {store.get_meta('sync_version', '(never synced)')}")
    print(f"Active Sched  : {sched['name'] if sched else '(none)'}")
    print(f"Next Bell     : {scheduler.next_bell_description() or '(none)'}")
    print(f"Pending Pushes: {len(store.get_pending_pushes())}")
    return 0


def cmd_test_bell(args: argparse.Namespace) -> int:
    cfg, _store, scheduler = _load_runtime(args.config)
    if args.file:
        target = Path(args.file)
    else:
        cached = sorted(cfg.audio_cache_dir().glob("*.mp3")) + sorted(
            cfg.audio_cache_dir().glob("*.wav")
        )
        if not cached:
            print("No cached bell audio files found. Run 'sync-now' first or pass --file.")
            return 1
        target = cached[0]
    ok = scheduler.player.play(target)
    if ok:
        print(f"Playing test bell: {target}")
        time.sleep(3)
        scheduler.player.stop()
        return 0
    print("Failed to play audio. Ensure ffmpeg (ffplay) is installed.")
    return 1


def cmd_run(args: argparse.Namespace) -> int:
    cfg, store, scheduler = _load_runtime(args.config)
    if not cfg.cloud_url or not cfg.bell_sync_api_key:
        logger.error("Agent not configured. Run 'gsms-bell-agent setup' first.")
        return 1

    scheduler.start()
    sync = BellSyncClient(cfg, store, scheduler)
    last_sync = 0.0
    last_hb = 0.0

    try:
        logger.info("GSMS Bell Agent v%s running (sync=%ss, heartbeat=%ss, cmd=%ss)",
                    __version__,
                    cfg.poll_interval_seconds,
                    cfg.heartbeat_interval_seconds,
                    cfg.command_poll_interval_seconds)
        while True:
            now = time.monotonic()
            try:
                if now - last_sync >= cfg.poll_interval_seconds:
                    sync.flush_pending_pushes()
                    sync.pull_snapshot()
                    last_sync = now
                if now - last_hb >= cfg.heartbeat_interval_seconds:
                    sync.send_heartbeat()
                    last_hb = now
                sync.poll_and_execute_commands()
            except Exception as e:
                logger.warning("Cloud sync/command cycle failed (offline mode active): %s", e)

            time.sleep(max(1, cfg.command_poll_interval_seconds))
    except KeyboardInterrupt:
        logger.info("Shutting down GSMS Bell Agent...")
    finally:
        sync.close()
        scheduler.stop()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gsms-bell-agent", description="GSMS Standalone Bell Agent")
    parser.add_argument("--config", help="Path to config.json override")
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", help="Configure cloud URL and Bell Sync API key")
    p_setup.add_argument("--cloud-url")
    p_setup.add_argument("--bell-key")
    p_setup.add_argument("--demo-slug")
    p_setup.add_argument("--tenant-domain")
    p_setup.set_defaults(func=cmd_setup)

    p_run = sub.add_parser("run", help="Run scheduler + cloud sync loop")
    p_run.set_defaults(func=cmd_run)

    p_sync = sub.add_parser("sync-now", help="Run a one-shot two-way sync")
    p_sync.set_defaults(func=cmd_sync_now)

    p_status = sub.add_parser("status", help="Show local agent status")
    p_status.set_defaults(func=cmd_status)

    p_test = sub.add_parser("test-bell", help="Play a local test chime")
    p_test.add_argument("--file", help="Path to .mp3 or .wav file")
    p_test.set_defaults(func=cmd_test_bell)

    p_logs = sub.add_parser("logs", help="View or follow agent logs (like tail)")
    p_logs.add_argument("-f", "--follow", action="store_true", help="Stream live log output")
    p_logs.add_argument("-n", "--lines", type=int, default=50, help="Number of trailing lines to show (default: 50)")
    p_logs.set_defaults(func=cmd_logs)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
