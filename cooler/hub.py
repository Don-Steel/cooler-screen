"""Background data thread: PC stats every second (with history for graphs) + Claude usage file every 5 s."""
from __future__ import annotations

import threading
import time
from collections import deque

from . import ai_usage, claude_usage, gemini_app
from .claude_usage import Usage, Window
from .sensors import Sensors, Stats

HISTORY = 100


class Hub(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True)
        self._sensors = Sensors()
        self.stats = Stats()
        self.usage = Usage(Window(None, None), Window(None, None), None)
        self.chatgpt = self.gemini = self.antigravity = self.usage
        self.hist = {k: deque([0.0] * HISTORY, maxlen=HISTORY) for k in ("cpu", "gpu", "ram", "vram")}
        self._stop = threading.Event()

    def run(self) -> None:
        tick = 0
        while not self._stop.is_set():
            try:
                s = self._sensors.read()
                self.stats = s
                self.hist["cpu"].append(s.cpu_pct)
                self.hist["gpu"].append(s.gpu_pct or 0.0)
                self.hist["ram"].append(s.ram_pct)
                self.hist["vram"].append(s.vram_pct or 0.0)
                if tick % 5 == 0:
                    self.usage = claude_usage.load()
                    self.chatgpt = claude_usage.load(path=ai_usage.CHATGPT_FILE)
                    self.antigravity = claude_usage.load(path=ai_usage.ANTIGRAVITY_FILE)
                    self.gemini = claude_usage.load(path=gemini_app.GEMINI_APP_FILE)
            except Exception:
                pass
            tick += 1
            self._stop.wait(1.0)

    def stop(self) -> None:
        self._stop.set()


class DemoHub:
    """Fixed sample data for previews."""
    def __init__(self, now: float) -> None:
        import math
        self.stats = Stats(cpu_pct=42, cpu_hot_core=68, ram_pct=53, ram_used_gb=17.0, ram_total_gb=32,
                           gpu_pct=7, gpu_temp=43, gpu_watts=40,
                           vram_pct=38, vram_used_gb=3.1, vram_total_gb=8.0)
        self.usage = Usage(Window(52, now + 2 * 3600 + 14 * 60), Window(79, now + 4 * 86400 + 6 * 3600), 30)
        self.chatgpt = Usage(Window(34, now + 3600 + 5 * 60), Window(93, now + 6 * 86400 + 3600), 30)
        self.gemini = Usage(Window(84, now + 3 * 3600 + 20 * 60), Window(88, now + 3 * 86400 + 2 * 3600), 30)
        self.antigravity = Usage(Window(None, None), Window(12, now + 5 * 86400 + 9 * 3600), 30)
        self.hist = {
            "cpu": deque([35 + 25 * math.sin(i / 7) + 8 * math.sin(i / 2.3) for i in range(HISTORY)], maxlen=HISTORY),
            "gpu": deque([max(0, 12 + 10 * math.sin(i / 11)) for i in range(HISTORY)], maxlen=HISTORY),
            "ram": deque([50 + 4 * math.sin(i / 20) for i in range(HISTORY)], maxlen=HISTORY),
            "vram": deque([36 + 3 * math.sin(i / 15) for i in range(HISTORY)], maxlen=HISTORY),
        }
