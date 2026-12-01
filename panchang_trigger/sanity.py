"""Cross-check Drik's timings against the standard sunrise/sunset rules.

This catches parser bugs and page-layout changes. It does not replace Drik as
the source of truth. Amrit Kalam depends on nakshatra positions, so it can't be
checked this way.

Rules (day = sunrise..sunset, night = sunset..next sunrise):
  * Rahu Kalam: day / 8, segment fixed by weekday.
  * Abhijit: 8th of 15 day muhurtas (Drik lists none on Wednesdays).
  * Nishita: 8th of 15 night muhurtas.
  * Brahma Muhurta: 14th of 15 night muhurtas of the preceding night.
Night length is approximated from the same day's sunrise/sunset (error ~1 min).
"""

from __future__ import annotations

from datetime import timedelta

from .drik import DayPanchang

# Python weekday() (Mon=0) -> 1-based eighth of the day holding Rahu Kalam.
RAHU_SEGMENT = {0: 2, 1: 7, 2: 5, 3: 6, 4: 4, 5: 3, 6: 8}


def check(day: DayPanchang, tolerance_min: float = 3.0) -> list[str]:
    if not (day.sunrise and day.sunset):
        return ["sunrise/sunset missing; skipped sanity check"]
    dayl = day.sunset - day.sunrise
    night = timedelta(hours=24) - dayl
    expected = {
        "rahu_kalam": day.sunrise + dayl / 8 * (RAHU_SEGMENT[day.page_date.weekday()] - 1),
        "abhijit": day.sunrise + dayl / 15 * 7,
        "nishita_muhurta": day.sunset + night / 15 * 7,
        "brahma_muhurta": day.sunrise - night / 15 * 2,
    }
    problems = []
    for name, exp in expected.items():
        ivs = day.timings.get(name)
        if not ivs:
            if not (name == "abhijit" and day.page_date.weekday() == 2):
                problems.append(f"{name}: missing")
            continue
        diff = abs((ivs[0].start - exp).total_seconds()) / 60
        if diff > tolerance_min:
            problems.append(
                f"{name}: Drik {ivs[0].start:%H:%M} vs rule {exp:%H:%M} ({diff:.1f} min apart)")
    return problems
