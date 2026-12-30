"""Claude usage via Claude Code's own CLI (works with the VS Code panel, the desktop app, or a terminal).

Every few minutes we run one tiny headless request (`claude -p`, Haiku, no tools, no MCP connectors, no
settings/hooks: ~1,000 tokens). The CLI's stream-json output includes a `rate_limit_event` carrying the
5-hour and 7-day utilisation and reset times. We never read your login token; the CLI uses its own login.
The result is written to claude_usage.json, the same file the status-line feed writes.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .claude_usage import DATA_DIR, USAGE_FILE

log = logging.getLogger("cooler.probe")
_NO_WINDOW = 0x08000000


def find_claude() -> str | None:
    env = os.environ.get("COOLER_CLAUDE")
    if env and Path(env).exists():
        return env
    found = shutil.which("claude")
    if found:
        return found
    ext = glob.glob(str(Path.home() / ".vscode" / "extensions" / "anthropic.claude-code-*" / "resources" /
                        "native-binary" / "claude.exe"))
    return sorted(ext)[-1] if ext else None


def probe(claude: str, timeout: int = 120) -> dict | None:
    """Run one probe; returns {"five_hour": {...}, "seven_day": {...}} in status-line format, or None."""
    cwd = DATA_DIR / "probe-cwd"
    cwd.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, ENABLE_CLAUDEAI_MCP_SERVERS="false")
    cmd = [claude, "-p", "ok", "--output-format", "stream-json", "--verbose", "--model", "haiku",
           "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
           "--disable-slash-commands", "--system-prompt", "Reply with the single word ok."]
    try:
        out = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                             errors="ignore", timeout=timeout, stdin=subprocess.DEVNULL,
                             creationflags=_NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        log.warning("probe failed to run: %s", e)
        return None
    for line in out.splitlines():
        if '"rate_limit_event"' not in line:
            continue
        try:
            info = json.loads(line)["rate_limit_info"]
        except (ValueError, KeyError):
            continue
        wins = info.get("unifiedWindows") or {}
        result = {}
        for key in ("five_hour", "seven_day"):
            w = wins.get(key)
            if w and w.get("utilization") is not None:
                result[key] = {"used_percentage": round(float(w["utilization"]) * 100, 1),
                               "resets_at": w.get("resetsAt")}
        if result:
            return result
    log.warning("probe ran but returned no rate-limit data")
    return None


def write_usage(limits: dict, path: Path = USAGE_FILE) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"written_at": time.time(), "source": "cli-probe",
                               "rate_limits": limits}), encoding="utf-8")
    os.replace(tmp, path)


class UsagePoller(threading.Thread):
    """Background thread: probe now, then every `every` seconds (backs off up to 30 min after failures)."""

    def __init__(self, every: float = 300.0, tool: str = "claude", find=find_claude, probe=probe,
                 path: Path = USAGE_FILE) -> None:
        super().__init__(daemon=True)
        self.tool, self.find, self.probe, self.path = tool, find, probe, path
        self.every = every
        self._stop_ev = threading.Event()

    def run(self) -> None:
        exe = self.find()
        if not exe:
            log.warning("%s CLI not found - its usage check is off (set COOLER_%s to its path)", self.tool, self.tool.upper())
            return
        log.info("usage probe using %s every %.0f s", exe, self.every)
        delay, wait = self.every, 0.0
        while not self._stop_ev.wait(wait):
            limits = self.probe(exe)
            if limits:
                write_usage(limits, self.path)
                delay = self.every
            else:
                delay = min(delay * 2, 1800.0)
            wait = delay

    def stop(self) -> None:
        self._stop_ev.set()
