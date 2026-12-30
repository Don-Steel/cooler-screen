"""Claude usage (5-hour session + weekly) as written by tools/statusline.py from Claude Code's status line."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "cooler-screen"
USAGE_FILE = DATA_DIR / "claude_usage.json"


@dataclass
class Window:
    left_pct: float | None      # percent of the allowance still available, None = unknown
    resets_at: float | None     # epoch seconds, None = unknown
    reset_passed: bool = False  # the window reset since we last heard: usage is back to 0


@dataclass
class Usage:
    session: Window
    week: Window
    age_s: float | None         # seconds since Claude Code last reported, None = never


def _epoch(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) / 1000 if v > 1e11 else float(v)   # tolerate milliseconds
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except ValueError:
        return None


def _window(d: dict | None, now: float) -> Window:
    if not isinstance(d, dict):
        return Window(None, None)
    used = d.get("used_percentage")
    resets = _epoch(d.get("resets_at"))
    if resets is not None and now >= resets:
        return Window(100.0, None, reset_passed=True)
    if not isinstance(used, (int, float)):
        return Window(None, resets)
    return Window(max(0.0, min(100.0, 100.0 - float(used))), resets)


def load(now: float | None = None, path: Path = USAGE_FILE) -> Usage:
    now = time.time() if now is None else now
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Usage(Window(None, None), Window(None, None), None)
    rl = data.get("rate_limits") or {}
    return Usage(
        session=_window(rl.get("five_hour"), now),
        week=_window(rl.get("seven_day"), now),
        age_s=max(0.0, now - float(data.get("written_at", now))),
    )
