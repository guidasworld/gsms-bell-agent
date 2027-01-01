from __future__ import annotations

import datetime
import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx

from bell_agent.audio import build_audio_command, build_audio_env
from bell_agent.config import AgentConfig
from bell_agent.scheduler import BellAgentScheduler
from bell_agent.store import BellStore
from bell_agent.sync_client import BellSyncClient


def test_cross_platform_audio_commands_and_env():
    # Linux fallback to paplay when ffplay missing
    cmd_linux = build_audio_command(
        "/tmp/bell.wav",
        platform_name="linux",
        which_fn=lambda name: "/usr/bin/paplay" if name == "paplay" else None,
    )
    assert cmd_linux == ["paplay", "/tmp/bell.wav"]
    assert "killall" not in " ".join(cmd_linux)

    # macOS fallback to afplay
    cmd_mac = build_audio_command(
        "/tmp/bell.mp3",
        platform_name="darwin",
        which_fn=lambda name: "/usr/bin/afplay" if name == "afplay" else None,
    )
    assert cmd_mac == ["afplay", "/tmp/bell.mp3"]

    # Windows fallback to PowerShell
    cmd_win = build_audio_command(
        r"C:\bells\chime.mp3",
        platform_name="win32",
        which_fn=lambda name: None,
    )
    assert cmd_win is not None
    assert cmd_win[0] == "powershell"

    # XDG_RUNTIME_DIR must NOT be injected on Windows/macOS
    assert "XDG_RUNTIME_DIR" not in build_audio_env(platform_name="win32") or build_audio_env("win32").get("XDG_RUNTIME_DIR") == build_audio_env("darwin").get("XDG_RUNTIME_DIR")


def test_offline_sqlite_store_and_scheduler_trigger(tmp_path: Path):
    store = BellStore(tmp_path / "bell.db")
    cache_dir = tmp_path / "audio"
    cache_dir.mkdir()
    chime = cache_dir / "chime.mp3"
    chime.write_bytes(b"FAKEAUDIO")

    store.apply_snapshot(
        {
            "sync_version": "v1",
            "schedules": [{"id": "s1", "name": "Regular", "is_active": True}],
            "events": [
                {
                    "id": "e1",
                    "schedule_id": "s1",
                    "time": "08:00",
                    "end_time": None,
                    "days_of_week": json.dumps(["Mon"]),
                    "name": "[Primary] Start Lesson",
                    "event_type": "start_lesson",
                    "audio_file_name": None,
                    "volume": 100,
                    "is_muted": False,
                }
            ],
            "holidays": [],
            "themes": [
                {
                    "id": "t1",
                    "department": "Primary",
                    "event_type": "start_lesson",
                    "audio_file_name": "chime.mp3",
                    "sha256": BellStore.file_sha256(chime),
                    "play_duration_seconds": 5,
                    "loop_playback": False,
                }
            ],
        }
    )

    player = MagicMock()
    sched = BellAgentScheduler(store, cache_dir, player=player)

    # Monday 08:00 -> triggers chime.mp3
    mon_8am = datetime.datetime(2027, 1, 4, 8, 0)
    assert sched.check_and_ring(now=mon_8am) == 1
    assert player.play.call_count == 1

    # Add holiday -> muted
    store.apply_snapshot(
        {
            "sync_version": "v2",
            "schedules": [{"id": "s1", "name": "Regular", "is_active": True}],
            "events": [],
            "holidays": [{"id": "h1", "date": "2027-01-04", "description": "Holiday"}],
            "themes": [],
        }
    )
    assert sched.check_and_ring(now=mon_8am) == 0


def test_sync_client_checksum_skip_push_flush_and_command_ack(tmp_path: Path):
    cfg = AgentConfig(
        cloud_url="https://school.test",
        bell_sync_api_key="bell_test_key",
        data_dir=str(tmp_path),
    )
    store = BellStore(cfg.db_path())
    player = MagicMock()
    scheduler = BellAgentScheduler(store, cfg.audio_cache_dir(), player=player)
    store.queue_push({"holidays": [{"date": "2027-02-01", "description": "Mute"}], "event_mutes": []})

    calls: list[str] = []
    audio_bytes = b"AUDIO123"
    import hashlib
    audio_sha = hashlib.sha256(audio_bytes).hexdigest()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("X-Bell-Sync-Key") == "bell_test_key"
        calls.append(f"{request.method} {request.url.path}")
        if request.url.path == "/api/v1/bell/sync/push":
            return httpx.Response(200, json={"status": "success"})
        if request.url.path == "/api/v1/bell/sync/snapshot":
            return httpx.Response(
                200,
                json={
                    "up_to_date": False,
                    "sync_version": "abc123",
                    "schedules": [],
                    "events": [],
                    "holidays": [],
                    "themes": [
                        {
                            "id": "t1",
                            "department": "Primary",
                            "event_type": "start_lesson",
                            "audio_file_name": "bell.mp3",
                            "sha256": audio_sha,
                            "play_duration_seconds": 5,
                            "loop_playback": False,
                        }
                    ],
                },
            )
        if request.url.path == "/api/v1/bell/sync/media/bell.mp3":
            return httpx.Response(200, content=audio_bytes)
        if request.url.path == "/api/v1/bell/sync/heartbeat":
            return httpx.Response(200, json={"status": "ok", "online": True})
        if request.url.path == "/api/v1/bell/sync/commands":
            return httpx.Response(200, json=[{"id": "cmd-1", "command": "stop_bell"}])
        if request.url.path == "/api/v1/bell/sync/commands/cmd-1/ack":
            return httpx.Response(200, json={"status": "acked"})
        return httpx.Response(404)

    client = BellSyncClient(cfg, store, scheduler, transport=httpx.MockTransport(handler))
    try:
        res = client.sync_once()
        assert res["pushed"] == 1
        assert store.get_pending_pushes() == []
        assert (cfg.audio_cache_dir() / "bell.mp3").read_bytes() == audio_bytes

        # Re-syncing audio with same SHA-256 must skip re-downloading
        media_downloads_before = calls.count("GET /api/v1/bell/sync/media/bell.mp3")
        client.sync_audio_files(
            {
                "themes": [
                    {"audio_file_name": "bell.mp3", "sha256": audio_sha}
                ]
            }
        )
        assert calls.count("GET /api/v1/bell/sync/media/bell.mp3") == media_downloads_before

        handled = client.poll_and_execute_commands()
        assert handled == 1
        assert player.stop.call_count == 1
    finally:
        client.close()
