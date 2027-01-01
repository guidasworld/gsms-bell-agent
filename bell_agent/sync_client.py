from __future__ import annotations

import logging
import platform
from pathlib import Path
from typing import Any

import httpx

from . import __version__
from .config import AgentConfig
from .scheduler import BellAgentScheduler
from .store import BellStore

logger = logging.getLogger(__name__)


class BellSyncClient:
    """Two-way HTTP sync client authenticating solely with X-Bell-Sync-Key."""

    def __init__(
        self,
        config: AgentConfig,
        store: BellStore,
        scheduler: BellAgentScheduler,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.config = config
        self.store = store
        self.scheduler = scheduler
        self._base_url = config.cloud_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self._base_url,
            headers=self._build_headers(),
            timeout=20.0,
            transport=transport,
        )

    def _build_headers(self) -> dict[str, str]:
        headers = {"X-Bell-Sync-Key": self.config.bell_sync_api_key}
        if self.config.demo_slug:
            headers["X-Demo-Slug"] = self.config.demo_slug
        if self.config.tenant_domain:
            headers["X-Tenant-Domain"] = self.config.tenant_domain
        return headers

    def close(self) -> None:
        self._client.close()

    def flush_pending_pushes(self) -> int:
        pushed = 0
        for push_id, payload in self.store.get_pending_pushes():
            res = self._client.post("/api/v1/bell/sync/push", json=payload)
            res.raise_for_status()
            self.store.delete_pending_push(push_id)
            pushed += 1
        return pushed

    def pull_snapshot(self) -> dict[str, Any]:
        current_ver = self.store.get_meta("sync_version", "")
        params = {"since_version": current_ver} if current_ver else {}
        res = self._client.get("/api/v1/bell/sync/snapshot", params=params)
        res.raise_for_status()
        data = res.json()
        if data.get("up_to_date"):
            return data

        self.store.apply_snapshot(data)
        self.sync_audio_files(data)
        return data

    def sync_audio_files(self, snapshot: dict[str, Any]) -> int:
        cache_dir = self.config.audio_cache_dir()
        cache_dir.mkdir(parents=True, exist_ok=True)
        downloaded = 0

        needed: dict[str, str | None] = {}
        for t in snapshot.get("themes", []):
            fname = t.get("audio_file_name")
            if fname:
                needed[Path(fname).name] = t.get("sha256")
        for ev in snapshot.get("events", []):
            fname = ev.get("audio_file_name")
            if fname and Path(fname).name not in needed:
                needed[Path(fname).name] = None

        for fname, expected_sha in needed.items():
            dest = cache_dir / fname
            if dest.is_file():
                if expected_sha is None:
                    continue
                if self.store.file_sha256(dest) == expected_sha:
                    continue

            res = self._client.get(f"/api/v1/bell/sync/media/{fname}")
            if res.status_code == 200:
                dest.write_bytes(res.content)
                downloaded += 1
                logger.info("Downloaded bell audio: %s", fname)
            else:
                logger.warning("Failed to download audio %s (HTTP %s)", fname, res.status_code)

        return downloaded

    def send_heartbeat(self) -> dict[str, Any]:
        payload = {
            "os_platform": f"{platform.system()} {platform.release()}",
            "agent_version": __version__,
            "sync_version": self.store.get_meta("sync_version", ""),
            "next_bell_at": self.scheduler.next_bell_description(),
        }
        res = self._client.post("/api/v1/bell/sync/heartbeat", json=payload)
        res.raise_for_status()
        return res.json()

    def poll_and_execute_commands(self) -> int:
        res = self._client.get("/api/v1/bell/sync/commands")
        res.raise_for_status()
        commands = res.json()
        handled = 0

        for cmd in commands:
            cmd_id = cmd.get("id")
            action = cmd.get("command")
            audio_name = cmd.get("audio_file_name")

            if action == "stop_bell":
                self.scheduler.player.stop()
            elif action == "ring_now":
                audio_path = self.scheduler._resolve_audio_path(audio_name)
                if not audio_path:
                    # Fallback to first cached audio file
                    cached = sorted(self.config.audio_cache_dir().glob("*.mp3")) + sorted(
                        self.config.audio_cache_dir().glob("*.wav")
                    )
                    audio_path = cached[0] if cached else None
                if audio_path:
                    self.scheduler.player.play(audio_path)

            if cmd_id:
                ack = self._client.post(f"/api/v1/bell/sync/commands/{cmd_id}/ack")
                ack.raise_for_status()
                handled += 1

        return handled

    def sync_once(self) -> dict[str, Any]:
        pushed = self.flush_pending_pushes()
        snap = self.pull_snapshot()
        hb = self.send_heartbeat()
        return {"pushed": pushed, "up_to_date": snap.get("up_to_date", False), "online": hb.get("online", True)}
