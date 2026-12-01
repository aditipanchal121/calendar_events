"""Fetch and parse the Drik Panchang "Dainik Panchang" (day panchang) page.

The page is server-rendered. The muhurta table is laid out as rows of
``div.dpTableRow`` holding ``key, value, key, value`` cells. A row whose key
cell is empty continues the key in the same column of the row above (this is
how Drik lists a second Amrit Kalam in one day).

Times are shown in the location's local time. A time after midnight carries a
date suffix, e.g. ``11:44 PM to 12:34 AM , Dec 02``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

DAY_PANCHANG_URL = "https://www.drikpanchang.com/panchang/day-panchang.html"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120 Safari/537.36"
)

# Drik's row label -> our timing key. Labels are matched case-insensitively.
LABELS = {
    "sunrise": "sunrise",
    "sunset": "sunset",
    "brahma muhurta": "brahma_muhurta",
    "abhijit": "abhijit",
    "amrit kalam": "amrit_kalam",
    "nishita muhurta": "nishita_muhurta",
    "rahu kalam": "rahu_kalam",
}

_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2})\s*(AM|PM)(?:\s*,\s*([A-Z][a-z]{2})\s+(\d{1,2}))?"
)
_MONTHS = {m: i for i, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), start=1)}


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime


@dataclass
class DayPanchang:
    page_date: date
    location_title: str
    sunrise: datetime | None
    sunset: datetime | None
    timings: dict[str, list[Interval]]  # e.g. {"amrit_kalam": [Interval, Interval]}
    warnings: list[str]


class DrikParseError(RuntimeError):
    pass


def fetch_day_html(page_date: date, geoname_id: str, timeout: float = 20) -> str:
    resp = requests.get(
        DAY_PANCHANG_URL,
        params={"geoname-id": geoname_id, "date": page_date.strftime("%d/%m/%Y")},
        headers={"User-Agent": USER_AGENT},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.text


def _resolve_dt(m: re.Match, page_date: date, tz: ZoneInfo) -> datetime:
    hh, mm, ampm, mon, day = m.groups()
    h = int(hh) % 12 + (12 if ampm == "PM" else 0)
    if mon:
        month, dom = _MONTHS[mon], int(day)
        # Choose the year that puts the date closest to the page date
        # (handles Dec 31 -> "Jan 01").
        d = min(
            (date(y, month, dom) for y in (page_date.year - 1, page_date.year, page_date.year + 1)),
            key=lambda c: abs((c - page_date).days),
        )
    else:
        d = page_date
    return datetime.combine(d, time(h, int(mm)), tzinfo=tz)


def parse_times(text: str, page_date: date, tz: ZoneInfo) -> list[datetime]:
    return [_resolve_dt(m, page_date, tz) for m in _TIME_RE.finditer(text)]


def parse_interval(text: str, page_date: date, tz: ZoneInfo) -> Interval | None:
    """Parse '06:40 AM to 08:14 AM' style text. Returns None for 'None'."""
    if text.strip().lower() in {"none", ""}:
        return None
    dts = parse_times(text, page_date, tz)
    if len(dts) != 2:
        raise DrikParseError(f"expected 2 times in {text!r}, got {len(dts)}")
    start, end = dts
    if end <= start:  # defensive: a missing date suffix on a post-midnight end
        end += timedelta(days=1)
    return Interval(start, end)


def parse_day_html(html: str, page_date: date, tz: ZoneInfo) -> DayPanchang:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    raw: dict[str, list[str]] = {}
    prev_keys: list[str] = []

    for row in soup.select("div.dpTableRow"):
        cells = row.find_all("div", class_="dpTableCell", recursive=False)
        texts = [c.get_text(" ", strip=True) for c in cells]
        keys_this_row: list[str] = []
        for col in range(0, len(texts) - 1, 2):
            key, value = texts[col], texts[col + 1]
            if not key and col // 2 < len(prev_keys):
                key = prev_keys[col // 2]  # continuation row
            keys_this_row.append(key)
            if key and value:
                raw.setdefault(key.lower(), []).append(value)
        prev_keys = keys_this_row

    warnings: list[str] = []
    timings: dict[str, list[Interval]] = {}
    sunrise = sunset = None
    for label, name in LABELS.items():
        values = raw.get(label)
        if not values:
            warnings.append(f"label {label!r} not found on page")
            continue
        if name in ("sunrise", "sunset"):
            dts = parse_times(values[0], page_date, tz)
            if dts:
                if name == "sunrise":
                    sunrise = dts[0]
                else:
                    sunset = dts[0]
            continue
        intervals = []
        for v in values:
            try:
                iv = parse_interval(v, page_date, tz)
            except DrikParseError as e:
                warnings.append(f"{name}: {e}")
                continue
            if iv:
                intervals.append(iv)
        timings[name] = intervals

    if sunrise is None or not any(timings.values()):
        raise DrikParseError(
            f"page for {page_date} did not parse (layout change?): {warnings}")
    return DayPanchang(page_date, title, sunrise, sunset, timings, warnings)


def get_day(page_date: date, geoname_id: str, tz: ZoneInfo) -> DayPanchang:
    return parse_day_html(fetch_day_html(page_date, geoname_id), page_date, tz)
