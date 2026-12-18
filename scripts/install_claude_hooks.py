"""Adds (or removes) the cooler-screen hooks in your Claude Code user settings (~/.claude/settings.json).

    python scripts/install_claude_hooks.py            # install / update
    python scripts/install_claude_hooks.py --remove   # take them out again

Safe to re-run. Only entries that run tools/claude_hook.py are added or removed; your other hooks are untouched.
A one-time backup is kept next to the file as settings.json.cooler-screen.bak.
Claude Code reads hooks when a session starts, so restart open sessions afterwards (or review with /hooks).
"""
import json
import shutil
import sys
from pathlib import Path

SETTINGS = Path.home() / ".claude" / "settings.json"
HOOK = (Path(__file__).resolve().parent.parent / "tools" / "claude_hook.py").as_posix()
PY = Path(sys.executable).as_posix()
MARK = "claude_hook.py"
# event -> matcher ("" = every occurrence)
EVENTS = {"Notification": "", "Stop": "", "UserPromptSubmit": "", "PostToolUse": "",
          "PreToolUse": "AskUserQuestion|ExitPlanMode", "SessionEnd": ""}


def ours(group: dict) -> bool:
    return any(MARK in h.get("command", "") for h in group.get("hooks", []))


def main() -> None:
    remove = "--remove" in sys.argv
    data = json.loads(SETTINGS.read_text(encoding="utf-8"))
    backup = SETTINGS.with_name(SETTINGS.name + ".cooler-screen.bak")
    if not backup.exists():
        shutil.copy2(SETTINGS, backup)
    hooks = data.setdefault("hooks", {})
    for ev, matcher in EVENTS.items():
        groups = [g for g in hooks.get(ev, []) if not ours(g)]
        if not remove:
            groups.append({"matcher": matcher, "hooks": [
                {"type": "command", "command": f'"{PY}" -I "{HOOK}"', "timeout": 5, "async": True}]})
        if groups:
            hooks[ev] = groups
        else:
            hooks.pop(ev, None)
    if not hooks:
        data.pop("hooks", None)
    SETTINGS.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(("Removed" if remove else "Installed") + f" cooler-screen hooks in {SETTINGS}")


if __name__ == "__main__":
    main()
