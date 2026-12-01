"""Turn Drik pages into a list of upcoming trigger events."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable
from zoneinfo import ZoneInfo

from . import drik, sanity

log = logging.getLogger(__name__)


@dataclass(frozen=True, order=True)
class Event:
    at: datetime        # when to fire: the interval start minus any LEAD_TIME
    timing: str         # e.g. "rahu_kalam"
    end: datetime

    @property
    def key(self) -> str:
        return f"{self.timing}@{self.at.isoformat()}"


DayGetter = Callable[[date], drik.DayPanchang]

# Fire these timings this long before their start; others fire at the start.
LEAD_TIME = {
    "abhijit": timedelta(minutes=5),
    "amrit_kalam": timedelta(minutes=5),
}


def build_events(
    now: datetime,
    timings: set[str],
    get_day: DayGetter,
    horizon: timedelta = timedelta(hours=30),
) -> list[Event]:
    """Events whose start is in (now, now + horizon].

    Fetches yesterday's, today's and tomorrow's pages: an after-midnight
    Amrit Kalam is only listed on the previous day's page, and the next
    morning's Brahma Muhurta is on the next day's page.
    """
    today = now.date()
    events: dict[str, Event] = {}
    for offset in (-1, 0, 1):
        d = today + timedelta(days=offset)
        try:
            day = get_day(d)
        except Exception as e:  # one bad page shouldn't drop the others
            log.error("failed to get panchang for %s: %s", d, e)
            if offset == 0:
                raise
            continue
        for w in day.warnings:
            log.warning("%s: %s", d, w)
        for p in sanity.check(day):
            log.warning("sanity %s: %s", d, p)
        for name in timings:
            for iv in day.timings.get(name, []):
                ev = Event(iv.start - LEAD_TIME.get(name, timedelta(0)), name, iv.end)
                if now < ev.at <= now + horizon:
                    events[ev.key] = ev
    return sorted(events.values())


def drik_getter(geoname_id: str, tz: ZoneInfo) -> DayGetter:
    cache: dict[date, drik.DayPanchang] = {}

    def get(d: date) -> drik.DayPanchang:
        if d not in cache:
            cache[d] = drik.get_day(d, geoname_id, tz)
        return cache[d]

    return get
