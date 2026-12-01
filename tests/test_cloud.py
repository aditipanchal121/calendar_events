from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from panchang_trigger import cloud, drik

FIX = Path(__file__).parent / "fixtures"
IST = ZoneInfo("Asia/Kolkata")
PAGES = {
    date(2026, 12, d): f"bengaluru_2026-12-0{d}" for d in (1, 2)
}


def get(d):
    if d not in PAGES:
        raise RuntimeError("no fixture")
    return drik.parse_day_html((FIX / f"{PAGES[d]}.html").read_text(), d, IST)


class FakeQueue:
    def __init__(self):
        self.tasks = {}

    def enqueue(self, tid, url, at):
        if tid in self.tasks:
            return False
        self.tasks[tid] = (url, at)
        return True

    def remove(self, tid):
        return self.tasks.pop(tid, None) is not None


def test_plan_queues_once_and_dedupes_reruns():
    urls = {"rahu_kalam": "https://r", "amrit_kalam": "https://a"}
    q = FakeQueue()
    now = datetime(2026, 12, 2, 0, 5, tzinfo=IST)
    first = cloud.plan(now, urls, get, q.enqueue, q.remove)
    assert first.queued == [
        "amrit_kalam-20261202-0232",
        "rahu_kalam-20261202-1209",
        "amrit_kalam-20261203-0203",
    ]
    assert q.tasks["rahu_kalam-20261202-1209"] == ("https://r", datetime(2026, 12, 2, 12, 9, tzinfo=IST))

    again = cloud.plan(now, urls, get, q.enqueue, q.remove)
    assert again.queued == [] and again.already_queued == first.queued


def test_unknown_timing_rejected():
    q = FakeQueue()
    with pytest.raises(ValueError):
        cloud.plan(datetime(2026, 12, 2, tzinfo=IST), {"rahu_kaalam": "x"}, get, q.enqueue, q.remove)
