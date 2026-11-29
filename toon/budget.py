"""Shared daily cap on AI calls (writing, fact-checking and frame review), and the paid-service limit."""
from __future__ import annotations

import datetime as dt
import threading

from . import paths

_lock = threading.Lock()


def calls_today() -> int:
    b = paths.read_json(paths.DATA / "budget.json", {}) or {}
    return int(b.get("calls", 0)) if b.get("date") == dt.date.today().isoformat() else 0


def take(cfg: dict | None = None) -> bool:
    """Use one call if today's cap allows it. Returns False when the cap is reached."""
    cfg = cfg or paths.config()
    cap = int(cfg["writer"].get("max_calls_per_day", 8))
    with _lock:
        today = dt.date.today().isoformat()
        b = paths.read_json(paths.DATA / "budget.json", {}) or {}
        if b.get("date") != today:
            b = {"date": today, "calls": 0}
        if b["calls"] >= cap:
            return False
        b["calls"] += 1
        paths.write_json(paths.DATA / "budget.json", b)
        return True


def paid_allowed(cfg: dict, cost_usd: float) -> bool:
    """No paid service is used by default. If one is ever enabled it must fit under the monthly limit."""
    p = cfg.get("paid_services", {})
    if not p.get("enabled"):
        return False
    month = dt.date.today().strftime("%Y-%m")
    s = paths.read_json(paths.DATA / "spend.json", {}) or {}
    spent = float(s.get(month, 0.0))
    return spent + cost_usd <= float(p.get("monthly_limit_usd", 0))
