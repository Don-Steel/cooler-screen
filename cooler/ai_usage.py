"""ChatGPT (Codex) and Antigravity usage, read through each vendor's own command-line tool.

Neither check sends a prompt, so neither spends any allowance, and this app never reads a login token:
- Codex:       `codex app-server`, request account/rateLimits/read   -> 5-hour + weekly windows
- Antigravity: `agy usage --json`                                    -> weekly window for "Gemini Models"
Results are saved in the same format as claude_usage.json. Account ids and emails are never saved.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path

from .claude_usage import DATA_DIR

log = logging.getLogger("cooler.ai")
_NO_WINDOW = 0x08000000
CHATGPT_FILE = DATA_DIR / "chatgpt_usage.json"
ANTIGRAVITY_FILE = DATA_DIR / "antigravity_usage.json"


def _find(env_name: str, command: str, fallback: Path | None = None) -> str | None:
    env = os.environ.get(env_name)
    if env and Path(env).exists():
        return env
    found = shutil.which(command)
    if found:
        return found
    return str(fallback) if fallback and fallback.exists() else None


def find_codex() -> str | None:
    return _find("COOLER_CODEX", "codex")


def find_agy() -> str | None:
    return _find("COOLER_AGY", "agy", Path.home() / ".gemini" / "bin" / "agy.exe")


def parse_codex(result: dict) -> dict | None:
    """Sort the windows by length: some plans have only a weekly one."""
    limits = result.get("rateLimits") or {}
    out = {}
    for w in (limits.get("primary"), limits.get("secondary")):
        if w and w.get("usedPercent") is not None:
            key = "seven_day" if (w.get("windowDurationMins") or 0) > 1440 else "five_hour"
            out[key] = {"used_percentage": float(w["usedPercent"]), "resets_at": w.get("resetsAt")}
    return out or None


def parse_agy(reply: dict) -> dict | None:
    for group in ((reply.get("command") or {}).get("data") or {}).get("groups") or []:
        if "gemini" not in group.get("name", "").lower():
            continue
        out = {}
        for b in group.get("buckets") or []:
            if b.get("remaining_fraction") is not None:
                key = "seven_day" if b.get("window") == "weekly" else "five_hour"
                out[key] = {"used_percentage": round(100 - float(b["remaining_fraction"]) * 100, 1),
                            "resets_at": b.get("reset_time")}
        return out or None
    return None


def _kill_tree(p: subprocess.Popen) -> None:
    """codex is a .cmd wrapper, so its child processes have to be stopped too."""
    if p.poll() is None:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=_NO_WINDOW)


def probe_codex(exe: str, timeout: int = 60) -> dict | None:
    try:
        p = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="ignore",
                             creationflags=_NO_WINDOW)
    except OSError as e:
        log.warning("codex check failed to run: %s", e)
        return None
    timer = threading.Timer(timeout, _kill_tree, [p])
    timer.start()

    def send(msg: dict) -> None:
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()

    limits = None
    try:
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "cooler-screen", "version": "1"}}})
        for line in p.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == 1:
                send({"method": "initialized"})
                send({"id": 2, "method": "account/rateLimits/read"})
            elif msg.get("id") == 2:
                limits = parse_codex(msg.get("result") or {})
                break
    except OSError as e:
        log.warning("codex check failed: %s", e)
    finally:
        timer.cancel()
        try:
            p.stdin.close()              # end of input: the server exits by itself
            p.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            _kill_tree(p)
        p.stdout.close()
    if not limits:
        log.warning("codex gave no rate-limit data (signed in?)")
    return limits


def probe_agy(exe: str, timeout: int = 60) -> dict | None:
    try:
        out = subprocess.run([exe, "usage", "--json"], capture_output=True, text=True, encoding="utf-8",
                             errors="ignore", timeout=timeout, stdin=subprocess.DEVNULL, cwd=DATA_DIR,
                             creationflags=_NO_WINDOW).stdout
        limits = parse_agy(json.loads(out))
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        log.warning("antigravity check failed: %s", type(e).__name__)
        return None
    if not limits:
        log.warning("antigravity gave no Gemini quota data (signed in?)")
    return limits


def start_pollers(every: float) -> None:
    from .claude_probe import UsagePoller
    UsagePoller(every, "codex", find_codex, probe_codex, CHATGPT_FILE).start()
    UsagePoller(every, "agy", find_agy, probe_agy, ANTIGRAVITY_FILE).start()
