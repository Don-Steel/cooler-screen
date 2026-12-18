"""Main loop: read sensors + Claude usage, draw, send to the cooler screen; reconnect if USB drops.

Styles: v2 (default, animated matrix rain + rings) and v1 (static bars, the saved baseline).
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import logging.handlers
import time

from . import claude_usage
from .device import Screen, ScreenError

log = logging.getLogger("cooler")


def _setup_logging() -> None:
    claude_usage.DATA_DIR.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(claude_usage.DATA_DIR / "app.log", maxBytes=200_000, backupCount=2,
                                             encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[h, logging.StreamHandler()])


def _make_renderer(style: str, rain: bool):
    """Returns (hub, frame_fn). frame_fn(hub) -> PIL image."""
    from .hub import Hub
    hub = Hub()
    if style == "v1":
        from .render import render
        return hub, lambda h: render(h.stats, h.usage)
    from .render2 import Scene
    scene = Scene(rain=rain)
    return hub, scene.render


def preview(path: str, style: str, demo: bool, rain: bool) -> None:
    from .hub import DemoHub, Hub
    now = time.time()
    if demo:
        hub = DemoHub(now)
    else:
        hub = Hub()
        hub.start()
        time.sleep(1.5)
    if style == "v1":
        from .render import render
        img = render(hub.stats, hub.usage, now)
    else:
        from .render2 import Scene
        scene = Scene(rain=rain)
        scene.warmup(hub, 80)
        scene.last = time.monotonic()
        img = scene.render(hub, now)
    img.save(path)
    print("saved", path)


def _single_instance():
    """Hold an exclusive lock for the life of the process so only one copy drives the screen."""
    import msvcrt
    claude_usage.DATA_DIR.mkdir(parents=True, exist_ok=True)
    f = open(claude_usage.DATA_DIR / "app.lock", "w")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return None
    return f


def run(style: str, fps: float, rain: bool) -> None:
    lock = _single_instance()
    if lock is None:
        print("another copy is already running - exiting")
        return
    _setup_logging()
    hub, frame = _make_renderer(style, rain)
    hub.start()
    screen, retry_at = Screen(), 0.0
    last_hash, last_sent = None, 0.0
    period = 1.0 / fps
    log.info("cooler screen app started (style %s, %.0f fps, rain %s)", style, fps, rain)
    while True:
        t0 = time.monotonic()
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
            img = frame(hub)
            digest = hashlib.md5(img.tobytes()).digest()
            if digest != last_hash or time.monotonic() - last_sent > 10:   # skip identical frames
                screen.show(img)
                last_hash, last_sent = digest, time.monotonic()
        except ScreenError as e:
            log.warning("lost the screen: %s", e)
            screen.close()
            retry_at = time.monotonic() + 2
        except Exception:
            log.exception("unexpected error (continuing)")
            time.sleep(2)
        time.sleep(max(0.0, period - (time.monotonic() - t0)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", choices=("v1", "v2"), default="v2")
    ap.add_argument("--fps", type=float, default=10.0, help="target frames per second (screen max is about 12)")
    ap.add_argument("--no-rain", action="store_true", help="v2 without the matrix-rain background")
    ap.add_argument("--preview", help="render one frame to this PNG instead of driving the screen")
    ap.add_argument("--demo", action="store_true", help="with --preview: use sample numbers")
    a = ap.parse_args()
    try:
        if a.preview:
            preview(a.preview, a.style, a.demo, not a.no_rain)
        else:
            run(a.style, a.fps, not a.no_rain)
    except KeyboardInterrupt:
        pass
