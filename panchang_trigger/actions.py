"""What happens when an event fires.

MVP actions:
  * ``log``     - just log (dry run).
  * ``webhook`` - HTTP GET/POST a URL. Use this with a "URL Routine Trigger"
                  (virtualsmarthome.xyz): the URL fires an Alexa routine, and
                  the routine plays the Spotify song on the Echo Show.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass

import requests

from .schedule import Event

log = logging.getLogger(__name__)
_ENV_RE = re.compile(r"\$\{(\w+)\}")


def _expand_env(s: str) -> str:
    """Replace ${VAR} with the environment variable, so secrets stay out of config."""
    def sub(m: re.Match) -> str:
        if m.group(1) not in os.environ:
            raise KeyError(f"environment variable {m.group(1)} is not set")
        # Strip quotes that cmd keeps literally, e.g. set VAR='https://...'
        return os.environ[m.group(1)].strip().strip("'\"")
    return _ENV_RE.sub(sub, s)


class Action:
    def fire(self, event: Event) -> None:
        raise NotImplementedError


@dataclass
class LogAction(Action):
    message: str = ""

    def fire(self, event: Event) -> None:
        log.info("FIRE (log only) %s at %s %s", event.timing, event.at, self.message)


@dataclass
class WebhookAction(Action):
    url: str
    method: str = "GET"
    retries: int = 3

    def fire(self, event: Event) -> None:
        url = _expand_env(self.url)
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"webhook url for {event.timing} must start with http(s)://")
        last: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                r = requests.request(self.method, url, timeout=15)
                r.raise_for_status()
                log.info("FIRE webhook %s -> HTTP %s", event.timing, r.status_code)
                return
            except requests.RequestException as e:
                last = e
                log.warning("webhook attempt %d for %s failed: %s", attempt, event.timing, e)
        raise RuntimeError(f"webhook for {event.timing} failed: {last}")


def from_config(cfg: dict) -> Action:
    kind = cfg.get("type", "log")
    if kind == "log":
        return LogAction(cfg.get("message", ""))
    if kind == "webhook":
        return WebhookAction(cfg["url"], cfg.get("method", "GET"), cfg.get("retries", 3))
    raise ValueError(f"unknown action type {kind!r}")
