from __future__ import annotations

import argparse
import logging
import sys
import time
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


def _load_runtime(config_path: str | None):
    cfg = AgentConfig.load(Path(config_path) if config_path else None)
    store = BellStore(cfg.db_path())
    scheduler = BellAgentScheduler(store, cfg.audio_cache_dir())
    return cfg, store, scheduler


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

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
