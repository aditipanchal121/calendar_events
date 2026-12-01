"""Rules that decide whether an event fires.

Rahu Kalam override: Rahu Kalam always fires at its start. Brahma Muhurta and
Nishita Muhurta are skipped if their period overlaps a Rahu Kalam period at
all, even if they start before it. That shouldn't happen (Rahu Kalam is
daytime, those two are night), so this is a safety net. Abhijit and Amrit
Kalam always fire, even when they overlap Rahu Kalam. Periods that only touch
(one ends exactly when the other starts) don't overlap.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from .drik import Interval
from .schedule import DayGetter, Event

log = logging.getLogger(__name__)

OVERRIDER = "rahu_kalam"
OVERRIDDEN = {"brahma_muhurta", "nishita_muhurta"}  # timings Rahu Kalam can replace


def overriding_periods(today: date, get_day: DayGetter) -> list[Interval]:
    """Rahu Kalam periods from yesterday's, today's and tomorrow's pages.

    Includes periods that already started, so an event starting inside a
    Rahu Kalam that began before 'now' is still caught.
    """
    periods: list[Interval] = []
    for offset in (-1, 0, 1):
        d = today + timedelta(days=offset)
        try:
            periods += get_day(d).timings.get(OVERRIDER, [])
        except Exception as e:
            if offset == 0:
                raise
            log.error("no Rahu Kalam data for %s: %s", d, e)
    return periods


def overridden_by(event: Event, periods: list[Interval]) -> Interval | None:
    if event.timing not in OVERRIDDEN:
        return None
    for p in periods:
        if event.at < p.end and p.start < event.end:
            return p
    return None


def split(events: list[Event], periods: list[Interval]) -> tuple[list[Event], list[Event]]:
    """Return (events to fire, events skipped because Rahu Kalam overrides them)."""
    fire, skip = [], []
    for e in events:
        p = overridden_by(e, periods)
        if p:
            log.info("skip %s at %s: overlaps Rahu Kalam %s-%s",
                     e.timing, e.at.strftime("%d %b %H:%M"), p.start.strftime("%H:%M"), p.end.strftime("%H:%M"))
            skip.append(e)
        else:
            fire.append(e)
    return fire, skip
