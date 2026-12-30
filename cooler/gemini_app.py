"""Gemini app usage, handed over by the add-on in browser-addon/ (Google has no official way for a program to read it).

A tiny listener on 127.0.0.1 only. It accepts two percentages and two "Resets ..." texts, from a browser extension only.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .claude_usage import DATA_DIR

log = logging.getLogger("cooler.gemini")
PORT = 8777
GEMINI_APP_FILE = DATA_DIR / "gemini_app_usage.json"
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DAYS = "mon tue wed thu fri sat sun".split()


def parse_reset(text: str, now: datetime | None = None) -> float | None:
    """'Resets at 9:50 PM', 'Resets 26 May at 10:50', 'Resets tomorrow at 14:00', 'Resets in 3 hours' -> epoch."""
    now = now or datetime.now()
    t = text.lower()
    units = {"d": 86400, "h": 3600, "m": 60}
    if re.search(r"\bin\s+\d", t):
        return now.timestamp() + sum(int(n) * units[u] for n, u in re.findall(r"(\d+)\s*(d|h|m)", t))
    clock = re.search(r"(\d{1,2})[:.](\d{2})\s*([ap])?\.?m?|\b(\d{1,2})\s*([ap])\.?m", t)
    if not clock:
        return None
    hour, minute = int(clock[1] or clock[4]), int(clock[2] or 0)
    half = clock[3] or clock[5]
    if half:
        hour = hour % 12 + (12 if half == "p" else 0)
    try:
        when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        rest = t.replace(clock[0], " ")
        month = re.search(r"\b(" + "|".join(_MONTHS) + r")[a-z]*\b", rest)
        day = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\b", rest)
        weekday = re.search(r"\b(" + "|".join(_DAYS) + r")[a-z]*\b", rest)
        if month and day:
            when = when.replace(month=_MONTHS.index(month[1]) + 1, day=int(day[1]))
            if when < now - timedelta(days=2):
                when = when.replace(year=now.year + 1)
        elif "tomorrow" in rest:
            when += timedelta(days=1)
        elif weekday:
            when += timedelta(days=(_DAYS.index(weekday[1]) - now.weekday()) % 7)
            if when <= now:
                when += timedelta(days=7)
        elif when <= now:
            when += timedelta(days=1)
    except ValueError:
        return None
    return when.timestamp()


def to_limits(data: dict, now: datetime | None = None) -> dict | None:
    out = {}
    for src, key in (("current", "five_hour"), ("weekly", "seven_day")):
        w = data.get(src)
        if not isinstance(w, dict):
            continue
        used, reset = w.get("used"), w.get("reset")
        if isinstance(used, (int, float)) and not isinstance(used, bool) and 0 <= used <= 100:
            text = reset[:80] if isinstance(reset, str) else ""
            out[key] = {"used_percentage": float(used), "resets_at": parse_reset(text, now)}
            if out[key]["resets_at"] is None:
                log.warning("gemini app: could not understand the reset time %r", text)
    return out or None


class _Handler(BaseHTTPRequestHandler):
    timeout = 5

    def do_POST(self) -> None:
        # Web pages cannot fake Origin, so an ordinary website cannot write here.
        ok = (self.path == "/gemini-app" and self.headers.get("X-Cooler-Screen") == "1"
              and self.headers.get("Origin", "").startswith("chrome-extension://"))
        try:
            size = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(max(0, min(size, 2000)))      # read it even when refusing, or Windows cuts the connection
            data = json.loads(body) if ok and 0 < size <= 2000 else None
            limits = to_limits(data) if isinstance(data, dict) else None
        except ValueError:
            limits = None
        if limits:
            from .claude_probe import write_usage
            write_usage(limits, GEMINI_APP_FILE)
        self.send_response(204 if limits else 403 if not ok else 400)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args) -> None:
        pass


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False      # on Windows, reuse would let two programs share the port
    daemon_threads = True


def start_listener(port: int = PORT) -> ThreadingHTTPServer | None:
    try:
        server = _Server(("127.0.0.1", port), _Handler)
    except OSError as e:
        log.warning("gemini app listener could not start on port %s: %s", port, e)
        return None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("gemini app listener on 127.0.0.1:%s", port)
    return server
