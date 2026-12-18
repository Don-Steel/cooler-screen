"""Claude Code hook (stdlib only, fast): records whether this session is waiting for you.

Wired up by scripts/install_claude_hooks.py for these events:
  Notification  (permission prompt / question / idle prompt) -> waiting
  PreToolUse    (only AskUserQuestion / ExitPlanMode)         -> waiting
  Stop          (Claude finished its turn)                    -> finished
  UserPromptSubmit / PostToolUse                              -> working (you answered / it carried on)
  SessionEnd                                                  -> removes the session
One small file per session in %LOCALAPPDATA%\\cooler-screen\\attention\\ so parallel sessions never collide.
"""
import json, os, sys, time
from pathlib import Path

try:
    p = json.load(sys.stdin)
except Exception:
    sys.exit(0)
if not isinstance(p, dict):
    sys.exit(0)

ev = p.get("hook_event_name", "")
sid = "".join(c for c in str(p.get("session_id") or "unknown") if c.isalnum() or c in "-_")[:64] or "unknown"
d = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "cooler-screen" / "attention"
d.mkdir(parents=True, exist_ok=True)
f = d / f"{sid}.json"

state, kind = None, ""
if ev == "Notification":
    kind = str(p.get("notification_type") or "notification")
    if kind not in ("auth_success",):
        state = "waiting"
elif ev == "PreToolUse":
    if p.get("tool_name") in ("AskUserQuestion", "ExitPlanMode"):
        state, kind = "waiting", "question"
elif ev == "Stop":
    state = "finished"
elif ev in ("UserPromptSubmit", "PostToolUse"):
    state = "working"
elif ev == "SessionEnd":
    f.unlink(missing_ok=True)
    sys.exit(0)

if state is None:
    sys.exit(0)

if state != "working":                       # small event log (kept short) so you can see what Claude Code sent
    lg = d.parent / "hook_events.log"
    try:
        lines = lg.read_text(encoding="utf-8").splitlines()[-199:] if lg.exists() else []
        lines.append(f"{time.strftime('%H:%M:%S')} {ev} {kind} {state} session={sid[:8]}")
        lg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass

if state == "working":                       # PostToolUse fires constantly: skip the write if nothing changes
    try:
        if json.loads(f.read_text(encoding="utf-8")).get("state") == "working":
            sys.exit(0)
    except Exception:
        pass

tmp = f.with_suffix(".tmp")
tmp.write_text(json.dumps({"state": state, "kind": kind, "at": time.time(), "event": ev}), encoding="utf-8")
os.replace(tmp, f)
