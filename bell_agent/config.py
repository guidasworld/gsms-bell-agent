from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


def default_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.getenv("PROGRAMDATA") or os.getenv("APPDATA") or str(Path.home())
        return Path(base) / "GSMSBellAgent"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "GSMSBellAgent"
    return Path.home() / ".config" / "gsms-bell-agent"


@dataclass
class AgentConfig:
    cloud_url: str = ""
    bell_sync_api_key: str = ""
    demo_slug: str = ""
    tenant_domain: str = ""
    poll_interval_seconds: int = 30
    heartbeat_interval_seconds: int = 30
    command_poll_interval_seconds: int = 5
    data_dir: str = ""

    def resolved_data_dir(self) -> Path:
        return Path(self.data_dir) if self.data_dir else default_data_dir()

    def config_path(self) -> Path:
        return self.resolved_data_dir() / "config.json"

    def db_path(self) -> Path:
        return self.resolved_data_dir() / "bell_agent.db"

    def audio_cache_dir(self) -> Path:
        return self.resolved_data_dir() / "audio_cache"

    def log_file_path(self) -> Path:
        return self.resolved_data_dir() / "logs" / "bell-agent.log"

    @classmethod
    def load(cls, path: Path | None = None) -> "AgentConfig":
        cfg_path = path or (default_data_dir() / "config.json")
        if not cfg_path.is_file():
            return cls()
        with open(cfg_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        allowed = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(**allowed)

    def save(self, path: Path | None = None) -> Path:
        cfg_path = path or self.config_path()
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)
        return cfg_path
