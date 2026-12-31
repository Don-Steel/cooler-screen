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


def _make_renderer(style: str, rain: bool, alert: str | None, strength: float = 1.0, ai: bool = False, gemini_app: bool = False):
    """Returns (hub, frame_fn, scene). frame_fn(hub) -> PIL image; scene is None for v1."""
    from .hub import Hub
    hub = Hub()
    if style == "v1":
        from .render import render
        return hub, (lambda h: render(h.stats, h.usage)), None
    from .render2 import Scene
    scene = Scene(rain=rain, alert=alert if style == "v3" else None, alert_strength=strength,
                  claude=style != "plain", ai=ai, gemini_app=gemini_app)
    return hub, scene.render, scene


def idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input (Windows)."""
    import ctypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return max(0.0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0)


def preview(path: str, style: str, demo: bool, rain: bool, alert: str | None = None, sheet: str | None = None,
            strength: float = 1.0, ai: bool = False, gemini_app: bool = False) -> None:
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
        scene = Scene(rain=rain, alert=alert if style == "v3" else None, alert_strength=strength,
                      claude=style != "plain", ai=ai, gemini_app=gemini_app)
        scene.warmup(hub, 80)
        scene.last = time.monotonic()
        if sheet and scene.alert is not None:               # contact sheet of a waiting burst, frame by frame
            from .attention import Attention
            scene.att, scene._att_at = Attention("waiting", sheet.split(":")[1] if ":" in sheet else "permission_prompt", 1.0), time.monotonic() + 1e9
            sheet = sheet.split(":")[0]
            frames = []
            for _ in range(12):
                time.sleep(0.14)
                frames.append(scene.render(hub, now))
            from PIL import Image
            grid = Image.new("RGB", (4 * 320, 3 * 240))
            for k, f in enumerate(frames):
                grid.paste(f, ((k % 4) * 320, (k // 4) * 240))
            grid.save(sheet)
            print("saved", sheet)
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


def run(style: str, fps: float, rain: bool, usage_every: float, idle_after: float, idle_fps: float,
        sleep_after: float, alert: str | None, strength: float = 1.0, ai: bool = False, gemini_app: bool = False,
        cyd: str | None = None) -> None:
    lock = _single_instance()
    if lock is None:
        print("another copy is already running - exiting")
        return
    _setup_logging()
    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)   # never compete with real work
    except Exception:
        pass
    hub, frame, scene = _make_renderer(style, rain, alert, strength, ai, gemini_app)
    hub.start()
    if usage_every > 0:
        from .claude_probe import UsagePoller
        UsagePoller(usage_every).start()
        if ai:
            from .ai_usage import start_pollers
            start_pollers(usage_every)
    if gemini_app:
        from .gemini_app import start_listener
        start_listener()
    if cyd:
        from .cyd import CydFeeder
        CydFeeder(hub, scene.cols, cyd).start()
    screen, retry_at = Screen(), 0.0
    last_hash, last_sent = None, 0.0
    period, calm_checked = 1.0 / fps, 0.0
    log.info("cooler screen app started (style %s, %.0f fps, rain %s, idle after %.0f s, alert %s)", style, fps, rain, idle_after, alert)
    while True:
        t0 = time.monotonic()
        if idle_after > 0 and t0 - calm_checked > 5:          # idle levels: active -> calm -> sleep
            calm_checked = t0
            idle = idle_seconds()
            sleeping = sleep_after > 0 and idle > sleep_after
            calm = idle > idle_after
            period = 1.0 / (1.0 if sleeping else idle_fps if calm else fps)
            if scene is not None and (scene.calm, scene.paused) != (calm, sleeping):
                scene.calm, scene.paused = calm, sleeping
                log.info("mode: %s", "sleep (rain paused)" if sleeping else "calm" if calm else "active")
        try:
            if not screen.connected:
                if time.monotonic() < retry_at:
                    time.sleep(0.5)
                    continue
                try:
                    screen.connect()
                    last_hash = None
                    log.info("connected: model code %s sub %s", screen.pm, screen.sub)
                    if screen.untested:
                        log.warning("model code %s is untested: this app assumes a 320x240 panel; "
                                    "the picture may be the wrong size or orientation", screen.pm)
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
        hint = scene.fps_hint() if scene is not None else None       # CRT alert wants a higher rate while it flashes
        time.sleep(max(0.0, (1.0 / hint if hint else period) - (time.monotonic() - t0)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--claude", action="store_true",
                    help="Claude edition: usage rings, CRT alert when Claude waits for you (v3). Default is the plain edition")
    ap.add_argument("--ai", action="store_true",
                    help="Claude edition with three columns: Claude, ChatGPT (via Codex) and Antigravity")
    ap.add_argument("--gemini-app", action="store_true",
                    help="--ai plus a fourth column for the Gemini app (needs the add-on in browser-addon/)")
    ap.add_argument("--cyd", nargs="?", const="auto", metavar="COMx",
                    help="--ai plus a Cheap Yellow Display on USB showing the same allowances (see cyd/)")
    ap.add_argument("--style", choices=("plain", "v1", "v2", "v3"), default=None,
                    help="plain (default) | v1 | v2 | v3 (v3 = Claude edition, same as --claude)")
    ap.add_argument("--fps", type=float, default=8.0, help="frames per second while you are at the PC (screen max is about 12)")
    ap.add_argument("--idle-after", type=float, default=120.0, help="seconds without input before idle mode (0 = never)")
    ap.add_argument("--sleep-after", type=float, default=0.0, help="seconds without input before the rain pauses (0 = never, the default)")
    ap.add_argument("--idle-fps", type=float, default=3.0, help="frames per second in idle mode")
    ap.add_argument("--usage-every", type=float, default=300.0,
                    help="seconds between Claude usage checks via the CLI (0 = off, e.g. if you use the status-line feed)")
    ap.add_argument("--alert-colour", choices=("fallout", "matrix", "amber"), default="fallout",
                    help="colour of the CRT static alert")
    ap.add_argument("--alert-strength", type=float, default=1.0, help="how violent the static is (0.5 gentle .. 2.0 brutal)")
    ap.add_argument("--no-alert", action="store_true", help="v3 without the CRT alert effect")
    ap.add_argument("--alert-sheet", help="with --preview --demo: save a 12-frame contact sheet of an alert burst (PATH[:kind])")
    ap.add_argument("--no-rain", action="store_true", help="v2 without the matrix-rain background")
    ap.add_argument("--preview", help="render one frame to this PNG instead of driving the screen")
    ap.add_argument("--demo", action="store_true", help="with --preview: use sample numbers")
    a = ap.parse_args()
    a.ai = a.ai or a.gemini_app or bool(a.cyd)
    if a.ai and a.style not in (None, "v3"):
        ap.error("--ai cannot be combined with --style " + a.style)
    style = a.style or ("v3" if a.claude or a.ai else "plain")
    if style == "v3":
        a.claude = True                      # the Claude edition needs its usage checks and alert
    usage_every = a.usage_every if a.claude else 0
    alert = None if (a.no_alert or style != "v3") else a.alert_colour
    try:
        if a.preview:
            preview(a.preview, style, a.demo, not a.no_rain, alert, a.alert_sheet, a.alert_strength, a.ai, a.gemini_app)
        else:
            run(style, a.fps, not a.no_rain, usage_every, a.idle_after, a.idle_fps, a.sleep_after,
                alert, a.alert_strength, a.ai, a.gemini_app, a.cyd)
    except KeyboardInterrupt:
        pass
