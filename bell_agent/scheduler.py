from __future__ import annotations

import datetime
import json
import logging
import re
from pathlib import Path

from .audio import CrossPlatformAudioPlayer
from .store import BellStore

logger = logging.getLogger(__name__)

_TIME_FORMATS = ("%I:%M:%S %p", "%H:%M:%S", "%I:%M %p", "%H:%M")
_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def parse_event_time(time_str: str | None) -> datetime.time | None:
    if not time_str:
        return None
    cleaned = time_str.strip()
    for fmt in _TIME_FORMATS:
        try:
            return datetime.datetime.strptime(cleaned, fmt).time()
        except ValueError:
            pass
    return None


class BellAgentScheduler:
    """Offline-first 1-minute cron scheduler reading from the local BellStore."""

    def __init__(
        self,
        store: BellStore,
        audio_cache_dir: Path,
        player: CrossPlatformAudioPlayer | None = None,
    ) -> None:
        self.store = store
        self.audio_cache_dir = Path(audio_cache_dir)
        self.player = player or CrossPlatformAudioPlayer()
        self._scheduler = None

    def start(self) -> None:
        from apscheduler.schedulers.background import BackgroundScheduler

        logging.getLogger("apscheduler").setLevel(logging.WARNING)
        self._scheduler = BackgroundScheduler()
        self._scheduler.add_job(
            self.check_and_ring,
            "cron",
            second=0,
            max_instances=2,
            misfire_grace_time=None,
        )
        self._scheduler.start()
        logger.info("BellAgentScheduler started.")

    def stop(self) -> None:
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None
        self.player.stop()

    def _resolve_audio_path(self, filename: str | None) -> Path | None:
        if not filename:
            return None
        candidate = self.audio_cache_dir / Path(filename).name
        return candidate if candidate.is_file() else None

    def next_bell_description(self, now: datetime.datetime | None = None) -> str | None:
        current = now or datetime.datetime.now()
        sched = self.store.get_active_schedule()
        if not sched:
            return None
        events = self.store.get_events_for_schedule(sched["id"])
        best_dt: datetime.datetime | None = None
        best_name = ""

        for offset in range(7):
            target_date = current.date() + datetime.timedelta(days=offset)
            if self.store.is_holiday(target_date.isoformat()):
                continue
            day_str = _WEEKDAYS[target_date.weekday()]
            for ev in events:
                if ev.get("is_muted"):
                    continue
                t = parse_event_time(ev.get("time"))
                if not t:
                    continue
                try:
                    days = json.loads(ev.get("days_of_week") or "[]")
                except Exception:
                    days = []
                if day_str not in days:
                    continue
                candidate_dt = datetime.datetime.combine(target_date, t)
                if candidate_dt <= current:
                    continue
                if best_dt is None or candidate_dt < best_dt:
                    best_dt = candidate_dt
                    best_name = ev.get("name") or "Bell"
            if best_dt is not None:
                break

        return f"{best_name} @ {best_dt.isoformat(timespec='minutes')}" if best_dt else None

    def check_and_ring(self, now: datetime.datetime | None = None) -> int:
        current = now or datetime.datetime.now()
        if self.store.is_holiday(current.date().isoformat()):
            logger.debug("Holiday/mute active for %s — bell muted.", current.date().isoformat())
            return 0

        sched = self.store.get_active_schedule()
        if not sched:
            return 0

        day_str = _WEEKDAYS[current.weekday()]
        events = self.store.get_events_for_schedule(sched["id"])
        triggered = 0

        for ev in events:
            if ev.get("is_muted"):
                continue
            ev_time = parse_event_time(ev.get("time"))
            if not ev_time or ev_time.hour != current.hour or ev_time.minute != current.minute:
                continue
            try:
                days = json.loads(ev.get("days_of_week") or "[]")
            except Exception:
                continue
            if day_str not in days:
                continue

            loop_audio = False
            end_dt: datetime.datetime | None = None
            parsed_end = parse_event_time(ev.get("end_time"))
            if parsed_end:
                end_dt = datetime.datetime.combine(current.date(), parsed_end)
                loop_audio = True

            audio_name = ev.get("audio_file_name")
            if not audio_name and ev.get("event_type"):
                match = re.match(r"^\[(.*?)\]", ev.get("name") or "")
                if match:
                    theme = self.store.get_sound_theme(match.group(1), ev["event_type"])
                    if theme:
                        audio_name = theme.get("audio_file_name")
                        loop_audio = bool(theme.get("loop_playback"))
                        duration = int(theme.get("play_duration_seconds") or 5)
                        end_dt = current + datetime.timedelta(seconds=duration)

            audio_path = self._resolve_audio_path(audio_name)
            if audio_path:
                self.player.play(audio_path, loop=loop_audio, end_time=end_dt)
                triggered += 1
            else:
                logger.warning("Bell event '%s' matched but audio '%s' not cached.", ev.get("name"), audio_name)

        return triggered
