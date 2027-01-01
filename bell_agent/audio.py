from __future__ import annotations

import datetime
import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

logger = logging.getLogger(__name__)


def build_audio_command(
    file_path: str,
    *,
    loop: bool = False,
    platform_name: str | None = None,
    which_fn=shutil.which,
) -> list[str] | None:
    """
    Selects the best available cross-platform audio playback command for
    Linux, macOS, or Windows without relying on Linux-only tools.
    """
    plat = platform_name or sys.platform

    if which_fn("ffplay"):
        cmd = ["ffplay", "-nodisp", "-autoexit", "-hide_banner", "-loglevel", "error"]
        if loop:
            cmd.extend(["-loop", "0"])
        cmd.append(file_path)
        return cmd

    if plat == "darwin":
        if which_fn("afplay"):
            return ["afplay", file_path]
        return None

    if plat == "win32":
        safe = file_path.replace("'", "''")
        if file_path.lower().endswith(".wav"):
            script = f"(New-Object Media.SoundPlayer '{safe}').PlaySync()"
        else:
            script = (
                "$p = New-Object -ComObject WMPlayer.OCX; "
                f"$p.URL = '{safe}'; $p.controls.play(); "
                "Start-Sleep -Milliseconds 500; "
                "while ($p.playState -eq 3) { Start-Sleep -Milliseconds 250 }"
            )
        return ["powershell", "-NoProfile", "-Command", script]

    # Linux fallbacks
    if which_fn("paplay"):
        return ["paplay", file_path]
    if which_fn("aplay"):
        return ["aplay", file_path]
    return None


def build_audio_env(platform_name: str | None = None) -> dict[str, str]:
    """Build subprocess environment; inject XDG_RUNTIME_DIR ONLY on Linux."""
    plat = platform_name or sys.platform
    env = os.environ.copy()
    if plat.startswith("linux") and hasattr(os, "getuid"):
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return env


class CrossPlatformAudioPlayer:
    """Manages non-blocking audio playback and clean stop across Linux, macOS, and Windows."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    def stop(self) -> None:
        with self._lock:
            if self._timer is not None:
                try:
                    self._timer.cancel()
                except Exception:
                    pass
                self._timer = None

            if self._process is not None:
                proc = self._process
                self._process = None
                try:
                    proc.terminate()
                    proc.wait(timeout=1.5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                logger.info("Bell audio playback stopped.")

    def play(
        self,
        file_path: str | Path,
        *,
        loop: bool = False,
        end_time: datetime.datetime | None = None,
    ) -> bool:
        self.stop()
        target = str(file_path)
        if not os.path.isfile(target):
            logger.warning("Audio file not found: %s", target)
            return False

        cmd = build_audio_command(target, loop=loop)
        if not cmd:
            logger.error(
                "No supported audio player found on %s. Install ffmpeg (ffplay) for full MP3/WAV support.",
                sys.platform,
            )
            return False

        env = build_audio_env()
        logger.info("Playing bell audio: %s (loop=%s)", target, loop)

        try:
            with self._lock:
                self._process = subprocess.Popen(
                    cmd,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.STDOUT,
                )
                if end_time is not None:
                    delay = (end_time - datetime.datetime.now()).total_seconds()
                    if delay > 0:
                        self._timer = threading.Timer(delay, self.stop)
                        self._timer.daemon = True
                        self._timer.start()
                    else:
                        self.stop()
            return True
        except Exception as e:
            logger.error("Failed to start audio playback: %s", e)
            return False
