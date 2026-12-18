"""Reads the per-session files written by tools/claude_hook.py: is any Claude session waiting for you?"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from .claude_usage import DATA_DIR

ATTN_DIR = DATA_DIR / "attention"
WAIT_EXPIRE = 30 * 60        # stop flashing after 30 min of unanswered waiting
FINISHED_WINDOW = 12         # "finished" is a one-off burst: report it for this many seconds
FORGET_AFTER = 12 * 3600


@dataclass(frozen=True)
class Attention:
    level: str | None        # "waiting", "finished" or None
    kind: str = ""           # permission_prompt / idle_prompt / elicitation_dialog / question
    since: float = 0.0       # epoch seconds, identifies one waiting episode


NONE = Attention(None)
_RANK = {"waiting": 2, "finished": 1}


def read(now: float | None = None) -> Attention:
    now = time.time() if now is None else now
    best = NONE
    try:
        files = list(ATTN_DIR.glob("*.json"))
    except OSError:
        return NONE
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        age = now - float(d.get("at", 0))
        if age > FORGET_AFTER:
            try:
                f.unlink()
            except OSError:
                pass
            continue
        state = d.get("state")
        if state == "waiting" and age < WAIT_EXPIRE:
            cand = Attention("waiting", str(d.get("kind", "")), float(d["at"]))
        elif state == "finished" and age < FINISHED_WINDOW:
            cand = Attention("finished", "", float(d["at"]))
        else:
            continue
        if _RANK[cand.level] > _RANK.get(best.level, 0) or (cand.level == best.level and cand.since > best.since):
            best = cand
    return best
