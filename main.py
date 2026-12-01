"""Trigger actions (e.g. Alexa routines) at Drik Panchang muhurta start times.

Usage:
    python main.py show [--date YYYY-MM-DD]   # print parsed timings for a day
    python main.py upcoming                   # events the runner would fire next ~30h
    python main.py fire TIMING                # fire one action now (test your routine)
    python main.py run                        # long-running scheduler
"""

from __future__ import annotations

import argparse
import logging
import sys
import tomllib
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from panchang_trigger import actions as act
from panchang_trigger import drik, rules, runner, sanity
from panchang_trigger.schedule import Event, build_events, drik_getter


def load_config(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        hint = ""
        if "overwrite" in str(e):
            hint = ("\nA key appears twice in the same [section], e.g. two 'type =' lines. "
                    "Keep only one.")
        sys.exit(f"Error in {path}: {e}{hint}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, default=Path("config.toml"))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("--date", type=date.fromisoformat, default=None)
    sub.add_parser("upcoming")
    f = sub.add_parser("fire")
    f.add_argument("timing")
    sub.add_parser("run")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    tz = ZoneInfo(cfg["location"]["timezone"])
    geoname_id = str(cfg["location"]["geoname_id"])
    action_cfgs = cfg.get("actions", {})
    actions = {name: act.from_config(c) for name, c in action_cfgs.items()}
    unknown = set(actions) - set(drik.LABELS.values())
    if unknown:
        p.error(f"unknown timing(s) in [actions]: {sorted(unknown)}")

    if args.cmd == "show":
        d = args.date or datetime.now(tz).date()
        day = drik.get_day(d, geoname_id, tz)
        print(day.location_title)
        print(f"sunrise {day.sunrise:%H:%M}  sunset {day.sunset:%H:%M}")
        for name, ivs in day.timings.items():
            spans = ", ".join(f"{i.start:%d %b %H:%M} - {i.end:%d %b %H:%M}" for i in ivs) or "none"
            print(f"  {name:16} {spans}")
        for w in day.warnings + sanity.check(day):
            print("  WARNING:", w)
    elif args.cmd == "upcoming":
        get_day = drik_getter(geoname_id, tz)
        now = datetime.now(tz)
        events = build_events(now, set(actions), get_day)
        _, skipped = rules.split(events, rules.overriding_periods(now.date(), get_day))
        for e in events:
            note = "  (skipped: overlaps Rahu Kalam)" if e in skipped else ""
            print(f"{e.at:%a %d %b %H:%M}  {e.timing}{note}")
    elif args.cmd == "fire":
        now = datetime.now(tz)
        actions[args.timing].fire(Event(now, args.timing, now))
    elif args.cmd == "run":
        state = Path(cfg.get("state_file", "fired_events.json"))
        runner.run(tz, actions, lambda: drik_getter(geoname_id, tz), state)
    return 0


if __name__ == "__main__":
    sys.exit(main())


# Entry point for the Google Cloud deployment (see cloud/SETUP.md).
from panchang_trigger.cloud import plan_http  # noqa: E402,F401
