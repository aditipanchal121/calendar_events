"""Google Cloud version: a daily planner that queues one Cloud Task per event.

Cloud Scheduler calls ``plan_http`` once a day (just after local midnight).
It fetches the Drik pages, works out the next ~26 h of start times, and
creates a Cloud Tasks task for each one. At the start time, Cloud Tasks
calls the trigger URL itself, so nothing has to stay running.

Configuration (set on the deployed function):
  GEONAME_ID    Drik / GeoNames location id
  TIMEZONE      IANA timezone of that location
  TASKS_QUEUE   projects/<project>/locations/<region>/queues/<queue>
  TRIGGER_URLS  JSON {"rahu_kalam": "https://...", ...}, from Secret Manager.
                Its keys decide which timings fire.

Each task is named after its timing and start time, so re-running the
planner (overlapping windows, retries, manual runs) never double-queues.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from . import drik, rules
from .schedule import DayGetter, Event, build_events

log = logging.getLogger(__name__)

HORIZON = timedelta(hours=26)  # daily runs overlap by 2 h; task names dedupe


def task_id(event: Event) -> str:
    # Allowed characters: letters, digits, hyphens, underscores.
    return f"{event.timing}-{event.at:%Y%m%d-%H%M}"


@dataclass
class PlanResult:
    queued: list[str]
    already_queued: list[str]
    skipped: list[str]


# enqueue(task_id, url, at) -> True if created, False if it already existed
Enqueue = Callable[[str, str, datetime], bool]
# remove(task_id) -> True if a queued task was deleted, False if there was none
Remove = Callable[[str], bool]


def plan(now: datetime, urls: dict[str, str], get_day: DayGetter,
         enqueue: Enqueue, remove: Remove) -> PlanResult:
    unknown = set(urls) - set(drik.LABELS.values())
    if unknown:
        raise ValueError(f"unknown timing(s) in TRIGGER_URLS: {sorted(unknown)}")
    result = PlanResult([], [], [])
    events = build_events(now, set(urls), get_day, HORIZON)
    fire, skip = rules.split(events, rules.overriding_periods(now.date(), get_day))
    for ev in skip:
        # Remove it if an earlier run (before this rule, or with different data) queued it.
        try:
            remove(task_id(ev))
        except Exception as e:  # don't let one failed delete stop the rest of the plan
            log.error("could not remove skipped task %s: %s", task_id(ev), e)
        result.skipped.append(task_id(ev))
    for ev in fire:
        tid = task_id(ev)
        if enqueue(tid, urls[ev.timing], ev.at):
            result.queued.append(tid)
        else:
            result.already_queued.append(tid)
    return result


def cloud_tasks_enqueuer(queue: str) -> Enqueue:
    from google.api_core.exceptions import AlreadyExists
    from google.cloud import tasks_v2
    from google.protobuf import timestamp_pb2

    client = tasks_v2.CloudTasksClient()

    def enqueue(tid: str, url: str, at: datetime) -> bool:
        ts = timestamp_pb2.Timestamp()
        ts.FromDatetime(at.astimezone(timezone.utc).replace(tzinfo=None))
        task = tasks_v2.Task(
            name=f"{queue}/tasks/{tid}",
            http_request=tasks_v2.HttpRequest(http_method=tasks_v2.HttpMethod.GET, url=url),
            schedule_time=ts,
        )
        try:
            client.create_task(parent=queue, task=task)
            return True
        except AlreadyExists:
            return False

    return enqueue


def cloud_tasks_remover(queue: str) -> Remove:
    from google.api_core.exceptions import NotFound
    from google.cloud import tasks_v2

    client = tasks_v2.CloudTasksClient()

    def remove(tid: str) -> bool:
        try:
            client.delete_task(name=f"{queue}/tasks/{tid}")
            return True
        except NotFound:
            return False

    return remove


def plan_http(request=None):
    """HTTP entry point for Cloud Run functions (called by Cloud Scheduler)."""
    from .schedule import drik_getter

    logging.basicConfig(level=logging.INFO, force=True)
    tz = ZoneInfo(os.environ["TIMEZONE"])
    urls = {k: v.strip() for k, v in json.loads(os.environ["TRIGGER_URLS"]).items()}
    result = plan(
        datetime.now(tz),
        urls,
        drik_getter(os.environ["GEONAME_ID"], tz),
        cloud_tasks_enqueuer(os.environ["TASKS_QUEUE"]),
        cloud_tasks_remover(os.environ["TASKS_QUEUE"]),
    )
    summary = {"queued": result.queued, "already_queued": result.already_queued,
               "skipped": result.skipped}
    log.info("plan result: %s", summary)
    return json.dumps(summary), 200, {"Content-Type": "application/json"}
