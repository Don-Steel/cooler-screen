"""Main loop: read sensors + Claude usage, draw, send to the cooler screen; reconnect if USB drops."""
from __future__ import annotations

import argparse
import hashlib
import logging
import logging.handlers
import time
from pathlib import Path

from . import claude_usage
from .claude_usage import Usage, Window
from .device import Screen, ScreenError
from .render import render
from .sensors import Sensors, Stats

log = logging.getLogger("cooler")


def _setup_logging() -> None:
    claude_usage.DATA_DIR.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(claude_usage.DATA_DIR / "app.log", maxBytes=200_000, backupCount=2,
                                             encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[h, logging.StreamHandler()])


def demo_data(now: float) -> tuple[Stats, Usage]:
    stats = Stats(cpu_pct=42, cpu_hot_core=68, ram_pct=53, ram_used_gb=17.0, ram_total_gb=32,
                  gpu_pct=7, gpu_temp=43, gpu_watts=40)
    usage = Usage(Window(52, now + 2 * 3600 + 14 * 60), Window(79, now + 4 * 86400 + 6 * 3600), 30)
    return stats, usage


def run(preview: str | None, demo: bool) -> None:
    sensors = Sensors()
    if preview:
        now = time.time()
        time.sleep(0.5)
        stats, usage = demo_data(now) if demo else (sensors.read(), claude_usage.load())
        render(stats, usage, now).save(preview)
        print("saved", preview)
        return

    _setup_logging()
    screen, last_hash, last_sent, retry_at = Screen(), None, 0.0, 0.0
    log.info("cooler screen app started")
    while True:
        try:
            if not screen.connected:
                if time.monotonic() < retry_at:
                    time.sleep(0.5)
                    continue
                try:
                    screen.connect()
                    last_hash = None
                    log.info("connected: model code %s sub %s", screen.pm, screen.sub)
                except ScreenError as e:
                    log.warning("cannot connect: %s (retrying in 5 s)", e)
                    retry_at = time.monotonic() + 5
                    continue
            img = render(sensors.read(), claude_usage.load())
            digest = hashlib.md5(img.tobytes()).digest()
            if digest != last_hash or time.monotonic() - last_sent > 10:
                screen.show(img)
                last_hash, last_sent = digest, time.monotonic()
        except ScreenError as e:
            log.warning("lost the screen: %s", e)
            screen.close()
            retry_at = time.monotonic() + 2
        except Exception:
            log.exception("unexpected error (continuing)")
            time.sleep(2)
        time.sleep(1.0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", help="render one frame to this PNG instead of driving the screen")
    ap.add_argument("--demo", action="store_true", help="with --preview: use sample numbers")
    a = ap.parse_args()
    try:
        run(a.preview, a.demo)
    except KeyboardInterrupt:
        pass
