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


def test_abhijit_and_amrit_fire_even_when_overlapping_rahu():
    amrit_inside = ev("amrit_kalam", 15, 2, 16, 38)
    abhijit_before = ev("abhijit", 14, 0, 15, 0)
    assert rules.split([amrit_inside, abhijit_before], RAHU) == ([amrit_inside, abhijit_before], [])


def test_brahma_or_nishita_overlapping_rahu_is_skipped():
    # Shouldn't happen in practice; the rule is a safety net.
    brahma = ev("brahma_muhurta", 15, 2, 15, 50)
    nishita = ev("nishita_muhurta", 14, 0, 15, 0)
    assert rules.split([brahma, nishita], RAHU) == ([], [brahma, nishita])


def test_touching_periods_still_fire():
    before = ev("nishita_muhurta", 14, 0, 14, 48)  # ends exactly as Rahu starts
    after = ev("brahma_muhurta", 16, 6, 17, 0)     # starts exactly as Rahu ends
    assert rules.split([before, after], RAHU) == ([before, after], [])


def test_rahu_itself_always_fires():
    rahu = ev("rahu_kalam", 14, 48, 16, 6)
    assert rules.split([rahu], RAHU) == ([rahu], [])


def test_plan_keeps_overlapping_amrit_and_removes_overlapping_brahma():
    def get(d):
        if d != DAY:
            raise RuntimeError("no page")
        return drik.DayPanchang(d, "Katy", at(7, 1), at(17, 23), {
            "rahu_kalam": RAHU,
            "amrit_kalam": [iv(15, 2, 16, 38)],
            "brahma_muhurta": [iv(16, 0, 16, 50)],  # artificial overlap
            "nishita_muhurta": [drik.Interval(at(23, 45), at(0, 40, DAY + timedelta(days=1)))],
        }, [])

    queued = {"brahma_muhurta-20261201-1600": ("https://b", at(16, 0))}  # from an earlier run

    def enqueue(tid, url, when):
        if tid in queued:
            return False
        queued[tid] = (url, when)
        return True

    def remove(tid):
        return queued.pop(tid, None) is not None

    urls = {"rahu_kalam": "https://r", "amrit_kalam": "https://a",
            "brahma_muhurta": "https://b", "nishita_muhurta": "https://n"}
    result = cloud.plan(at(13, 0), urls, get, enqueue, remove)
    assert result.skipped == ["brahma_muhurta-20261201-1600"]
    assert result.queued == ["rahu_kalam-20261201-1448", "amrit_kalam-20261201-1457",
                             "nishita_muhurta-20261201-2345"]
    assert "brahma_muhurta-20261201-1600" not in queued
