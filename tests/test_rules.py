from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from panchang_trigger import cloud, drik, rules
from panchang_trigger.schedule import Event

CT = ZoneInfo("America/Chicago")
DAY = date(2026, 12, 1)


def at(h, m, day=DAY):
    return datetime(day.year, day.month, day.day, h, m, tzinfo=CT)


def iv(h1, m1, h2, m2):
    return drik.Interval(at(h1, m1), at(h2, m2))


RAHU = [iv(14, 48, 16, 6)]  # Katy, Tue 1 Dec 2026


def ev(timing, h1, m1, h2, m2):
    return Event(at(h1, m1), timing, at(h2, m2))


def test_event_starting_inside_rahu_is_skipped():
    amrit = ev("amrit_kalam", 15, 2, 16, 38)
    assert rules.split([amrit], RAHU) == ([], [amrit])


def test_event_starting_before_rahu_but_overlapping_is_skipped():
    amrit = ev("amrit_kalam", 14, 0, 15, 0)
    assert rules.split([amrit], RAHU) == ([], [amrit])


def test_touching_or_separate_periods_still_fire():
    before = ev("abhijit", 14, 0, 14, 48)   # ends exactly as Rahu starts
    after = ev("amrit_kalam", 16, 6, 17, 0)  # starts exactly as Rahu ends
    assert rules.split([before, after], RAHU) == ([before, after], [])


def test_rahu_itself_always_fires():
    rahu = ev("rahu_kalam", 14, 48, 16, 6)
    assert rules.split([rahu], RAHU) == ([rahu], [])


def test_plan_skips_and_removes_already_queued_overlap():
    # Katy today: Rahu 14:48-16:06, Amrit 15:02-16:38, Nishita 23:45-00:40.
    def get(d):
        if d != DAY:
            raise RuntimeError("no page")
        return drik.DayPanchang(d, "Katy", at(7, 1), at(17, 23), {
            "rahu_kalam": RAHU,
            "amrit_kalam": [iv(15, 2, 16, 38)],
            "nishita_muhurta": [drik.Interval(at(23, 45), at(0, 40, DAY + timedelta(days=1)))],
        }, [])

    queued = {"amrit_kalam-20261201-1502": ("https://a", at(15, 2))}  # from the old planner

    def enqueue(tid, url, when):
        if tid in queued:
            return False
        queued[tid] = (url, when)
        return True

    def remove(tid):
        return queued.pop(tid, None) is not None

    urls = {"rahu_kalam": "https://r", "amrit_kalam": "https://a", "nishita_muhurta": "https://n"}
    result = cloud.plan(at(13, 0), urls, get, enqueue, remove)
    assert result.skipped == ["amrit_kalam-20261201-1502"]
    assert result.queued == ["rahu_kalam-20261201-1448", "nishita_muhurta-20261201-2345"]
    assert sorted(queued) == ["nishita_muhurta-20261201-2345", "rahu_kalam-20261201-1448"]
