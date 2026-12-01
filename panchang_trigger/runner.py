"""Long-running scheduler: refresh timings daily, sleep until each event, fire it."""

from __future__ import annotations

import json
import logging
import time as _time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .actions import Action
from .schedule import DayGetter, Event, build_events

log = logging.getLogger(__name__)


def should_fire(event: Event) -> bool:
    """Hook for the extra condition you plan to add later. Fires everything for now."""
    return True


class FiredLog:
    """Remembers fired events on disk so a restart never double-fires."""

    def __init__(self, path: Path):
        self.path = path
        self.keys: set[str] = set(json.loads(path.read_text())) if path.exists() else set()

    def add(self, key: str, now: datetime) -> None:
        self.keys.add(key)
        cutoff = (now - timedelta(days=3)).isoformat()
        self.keys = {k for k in self.keys if k.split("@", 1)[1] >= cutoff}
        self.path.write_text(json.dumps(sorted(self.keys)))


def run(
    tz: ZoneInfo,
    actions: dict[str, Action],
    make_getter: "callable[[], DayGetter]",
    state_path: Path,
    refresh_every: timedelta = timedelta(hours=6),
    late_grace: timedelta = timedelta(minutes=2),
) -> None:
    fired = FiredLog(state_path)
    events: list[Event] = []
    next_refresh = datetime.now(tz)

    while True:
        now = datetime.now(tz)
        if now >= next_refresh:
            try:
                # Look back by the grace period so a just-started event still fires.
                events = build_events(now - late_grace, set(actions), make_getter())
                next_refresh = now + refresh_every
                log.info("schedule refreshed: %d upcoming events", len(events))
                for e in events:
                    log.info("  %s  %-16s (until %s)", e.at.strftime("%a %d %b %H:%M"), e.timing, e.end.strftime("%H:%M"))
            except Exception as e:
                log.error("refresh failed, retrying in 10 min: %s", e)
                next_refresh = now + timedelta(minutes=10)

        pending = [e for e in events if e.key not in fired.keys]
        due = [e for e in pending if e.at <= now]
        for e in due:
            if now - e.at > late_grace:
                log.warning("missed %s at %s (now %s); skipping", e.timing, e.at, now)
            elif should_fire(e):
                try:
                    actions[e.timing].fire(e)
                except Exception as err:
                    log.error("action for %s failed: %s", e.timing, err)
            fired.add(e.key, now)

        upcoming = [e.at for e in pending if e.at > now]
        wake = min(upcoming + [next_refresh])
        # Sleep in short chunks so laptop suspend/clock jumps are noticed quickly.
        _time.sleep(max(1.0, min(30.0, (wake - datetime.now(tz)).total_seconds())))
