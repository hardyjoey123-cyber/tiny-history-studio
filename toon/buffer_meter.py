"""Buffer allowance meter (2026-12-03, Joey: "Yes, build all 3").

Buffer's free plan allows 3000 API calls per 30 days for the WHOLE account: Pin Agent, Stream Clipper and the cartoon
studio share it (about 100 a day). On 2026-12-03 it ran out (view-count checks ate it) and Buffer blocked everything
for 9 days. This file is copied unchanged into each agent (pinagent/pinagent, clipper/streamclips, cartoons/toon).

  m = Meter("pins", Path(".../stats/buffer-pins.json"), cap=60, siblings=[other meter files])
  m.check(extra=False)    # before a call: raises Refused if Buffer blocked us or today's allowance is used
  m.record(status, headers)   # after every answer (also errors): counts it and keeps Buffer's own numbers

Rules: each agent has a daily allowance (cap). "extra" calls (view counts, stats) may use only half of it, so posting
always has room. When Buffer answers 429, its Retry-After is saved as blocked_until and no agent calls until then.
The dashboard reads these files to show how many calls are left.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from pathlib import Path

EXTRA_SHARE = 0.5          # stats/view counts may use at most this share of the daily allowance
KEEP_DAYS = 35


class Refused(Exception):
    """Not sent: Buffer is blocked or today's allowance is used. `until` = when it may be tried again."""

    def __init__(self, message: str, until: float):
        super().__init__(message)
        self.until = until


def _next_midnight(now: float) -> float:
    d = dt.datetime.fromtimestamp(now).date() + dt.timedelta(days=1)
    return dt.datetime.combine(d, dt.time()).timestamp()


def _read(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


class Meter:
    def __init__(self, agent: str, path: Path, cap: int, siblings: list | tuple = ()):
        self.agent, self.path, self.cap = agent, Path(path), int(cap)
        self.siblings = [Path(p) for p in siblings if Path(p) != Path(path)]

    def load(self) -> dict:
        d = _read(self.path)
        d.setdefault("agent", self.agent)
        d.setdefault("days", {})
        d["cap"] = self.cap
        return d

    def _save(self, d: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def blocked_until(self) -> float:
        return max([float(_read(p).get("blocked_until") or 0) for p in [self.path, *self.siblings]] + [0.0])

    def used_today(self, now: float | None = None) -> int:
        day = dt.datetime.fromtimestamp(now or time.time()).date().isoformat()
        return int(self.load()["days"].get(day, 0))

    def check(self, extra: bool = False, now: float | None = None) -> None:
        now = now or time.time()
        b = self.blocked_until()
        if b > now:
            raise Refused(f"Buffer has blocked API calls until {dt.datetime.fromtimestamp(b):%a %d %b %H:%M} "
                          f"(the shared monthly allowance ran out)", b)
        used, limit = self.used_today(now), self.cap * (EXTRA_SHARE if extra else 1)
        if used >= limit:
            what = "for view counts" if extra else ""
            raise Refused(f"today's Buffer allowance {what} for {self.agent} is used ({used} of {self.cap}); "
                          f"trying again tomorrow".replace("  ", " "), _next_midnight(now))

    def record(self, status: int, headers=None, now: float | None = None) -> None:
        now = now or time.time()
        d = self.load()
        day = dt.datetime.fromtimestamp(now).date().isoformat()
        d["days"][day] = int(d["days"].get(day, 0)) + 1
        for old in sorted(d["days"])[:-KEEP_DAYS]:
            del d["days"][old]
        h = {str(k).lower(): str(v) for k, v in dict(headers or {}).items()}
        if "x-ratelimit-remaining" in h:
            try:
                d["remaining"] = int(h["x-ratelimit-remaining"])
                d["limit"] = int(h.get("x-ratelimit-limit") or 0) or d.get("limit")
                d["reset_ts"] = float(h.get("x-ratelimit-reset") or 0) or d.get("reset_ts")
                m = re.search(r'"(\w+)"', h.get("ratelimit-policy") or h.get("ratelimit") or "")
                d["window"] = m.group(1) if m else d.get("window", "")
                d["seen_at"] = now
            except ValueError:
                pass
        if int(status) == 429:
            try:
                wait = float(h.get("retry-after") or 900)
            except ValueError:
                wait = 900.0
            d["blocked_until"] = now + max(60.0, wait)
            d["remaining"] = 0
            d["seen_at"] = now
        elif d.get("blocked_until") and d["blocked_until"] < now:
            d["blocked_until"] = 0
        d["updated"] = now
        self._save(d)
