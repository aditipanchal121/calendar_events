from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from panchang_trigger import drik, sanity
from panchang_trigger.schedule import build_events

FIX = Path(__file__).parent / "fixtures"
IST = ZoneInfo("Asia/Kolkata")
NY = ZoneInfo("America/New_York")


def load(name, d, tz=IST):
    return drik.parse_day_html((FIX / f"{name}.html").read_text(), d, tz)


def hm(dt):
    return dt.strftime("%Y-%m-%d %H:%M")


def test_basic_day():
    day = load("bengaluru_2026-12-01", date(2026, 12, 1))
    t = day.timings
    assert hm(day.sunrise) == "2026-12-01 06:26"
    assert hm(t["brahma_muhurta"][0].start) == "2026-12-01 04:45"
    assert hm(t["abhijit"][0].start) == "2026-12-01 11:46"
    assert hm(t["rahu_kalam"][0].start) == "2026-12-01 15:00"
    # Nishita crosses midnight
    assert hm(t["nishita_muhurta"][0].start) == "2026-12-01 23:44"
    assert hm(t["nishita_muhurta"][0].end) == "2026-12-02 00:34"
    # Two Amrit Kalams; the second is on the continuation row and after midnight
    assert [hm(i.start) for i in t["amrit_kalam"]] == ["2026-12-01 06:40", "2026-12-02 02:32"]
    assert sanity.check(day) == []


def test_wednesday_has_no_abhijit():
    day = load("bengaluru_2026-12-02", date(2026, 12, 2))
    assert day.timings["abhijit"] == []
    assert sanity.check(day) == []


def test_year_rollover():
    day = load("bengaluru_2026-12-31", date(2026, 12, 31))
    assert hm(day.timings["nishita_muhurta"][0].end) == "2027-01-01 00:48"
    assert sanity.check(day) == []


def test_non_india_location():
    day = load("nyc_2026-12-01", date(2026, 12, 1), NY)
    assert hm(day.timings["rahu_kalam"][0].start) == "2026-12-01 14:07"
    assert day.timings["rahu_kalam"][0].start.utcoffset().total_seconds() == -5 * 3600
    assert sanity.check(day) == []


def test_garbage_page_raises():
    with pytest.raises(drik.DrikParseError):
        drik.parse_day_html("<html><title>x</title></html>", date(2026, 12, 1), IST)


def test_build_events_merges_pages_and_dedupes():
    pages = {
        date(2026, 12, 1): load("bengaluru_2026-12-01", date(2026, 12, 1)),
        date(2026, 12, 2): load("bengaluru_2026-12-02", date(2026, 12, 2)),
    }

    def get(d):
        if d not in pages:
            raise RuntimeError("no fixture")
        return pages[d]

    # Just after midnight on Dec 2: the 02:32 Amrit Kalam only exists on Dec 1's page.
    now = datetime(2026, 12, 2, 0, 5, tzinfo=IST)
    evs = [(e.timing, hm(e.at)) for e in build_events(now, set(drik.LABELS.values()), get)]
    assert ("amrit_kalam", "2026-12-02 02:27") in evs
    assert ("brahma_muhurta", "2026-12-02 04:46") in evs
    assert ("rahu_kalam", "2026-12-02 12:09") in evs
    assert ("nishita_muhurta", "2026-12-02 23:44") in evs
    assert ("amrit_kalam", "2026-12-03 01:58") in evs
    assert not any(t == "abhijit" for t, _ in evs)  # Wednesday
    assert len(evs) == len(set(evs))
    assert evs == sorted(evs, key=lambda x: x[1])
