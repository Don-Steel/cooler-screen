"""Claude Code status-line command (stdlib only).

Claude Code runs this after each response and pipes a JSON blob to stdin. We keep just the
rate-limit part (5-hour session + 7-day week) in %LOCALAPPDATA%\\cooler-screen\\claude_usage.json
for the cooler screen, and print a short line for Claude Code's own status bar.
"""
import json, os, sys, time
from pathlib import Path

try:
    payload = json.load(sys.stdin)
except Exception:
    payload = {}

d = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "cooler-screen"
d.mkdir(parents=True, exist_ok=True)
(d / "statusline_last_call.json").write_text(json.dumps({      # proof the status line ran, and what it carried
    "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    "keys": sorted(payload.keys()) if isinstance(payload, dict) else None,
    "has_rate_limits": bool(isinstance(payload, dict) and payload.get("rate_limits")),
}), encoding="utf-8")

rl = payload.get("rate_limits") if isinstance(payload, dict) else None
five = (rl or {}).get("five_hour") or {}
week = (rl or {}).get("seven_day") or {}

if rl:
    tmp = d / "claude_usage.json.tmp"
    tmp.write_text(json.dumps({
        "written_at": time.time(),
        "rate_limits": {"five_hour": five, "seven_day": week},
        "payload_keys": sorted(payload.keys()),     # lets us check the shape later
    }), encoding="utf-8")
    os.replace(tmp, d / "claude_usage.json")

def pct(w):
    v = w.get("used_percentage")
    return f"{v:.0f}%" if isinstance(v, (int, float)) else "-"

print(f"5h {pct(five)} | 7d {pct(week)}")
