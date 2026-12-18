"""v2 scene: matrix rain, glowing Claude rings (session + week), CPU/GPU/RAM tiles with live graphs."""
from __future__ import annotations

import math
import time
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .rain import Rain
from .render import countdown, level_colour, reset_text   # shared helpers from v1

W, H = 320, 240
RING = 108                 # ring diameter in px
GLOW_PAD = 8
WHITE, GREY, DIM = (240, 244, 248), (150, 160, 175), (90, 98, 112)
ORANGE, GREEN, AMBER, RED = (217, 119, 87), (80, 205, 125), (242, 183, 60), (236, 84, 84)
FONT_DIR = r"C:\Windows\Fonts"
CARD = (6, 9, 14, 150)
TILE_COLOURS = {"cpu": (90, 200, 255), "gpu": (120, 230, 130), "vram": (255, 120, 170), "ram": (190, 140, 255)}
TILE_X, TILE_W = (3, 82, 161, 240), 76


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(f"{FONT_DIR}\\{'segoeuib' if bold else 'segoeui'}.ttf", size)


@lru_cache(maxsize=600)
def ring_image(q: int, colour: tuple, pulse: int) -> Image.Image:
    """Ring at quantised value q (0..400 = 0..100 %), with glow. RGBA, (RING+2*GLOW_PAD) square."""
    S = 4
    N = RING * S
    thick = 11 * S
    pad = thick // 2 + 2 * S
    bbox = [pad, pad, N - pad, N - pad]
    value = q / 400
    track = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(track).arc(bbox, 0, 360, fill=(46, 52, 66, 235), width=thick)
    fill = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    if value > 0.004:
        fd = ImageDraw.Draw(fill)
        start, end = -90, -90 + 360 * min(value, 0.9999)
        fd.arc(bbox, start, end, fill=colour + (255,), width=thick)
        r, c = (N - 2 * pad) / 2, N / 2
        for ang in (start, end):                       # round caps
            x, y = c + r * math.cos(math.radians(ang)), c + r * math.sin(math.radians(ang))
            fd.ellipse([x - thick / 2, y - thick / 2, x + thick / 2, y + thick / 2], fill=colour + (255,))
    track = track.resize((RING, RING), Image.LANCZOS)
    fill = fill.resize((RING, RING), Image.LANCZOS)
    size = RING + 2 * GLOW_PAD
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow.paste(fill, (GLOW_PAD, GLOW_PAD))
    glow = glow.filter(ImageFilter.GaussianBlur(5))
    strength = (0.55, 0.8, 1.05, 1.3)[pulse]
    a = glow.getchannel("A").point(lambda v: min(255, int(v * strength)))
    glow.putalpha(a)
    out = Image.alpha_composite(out, glow)
    out.alpha_composite(track, (GLOW_PAD, GLOW_PAD))
    out.alpha_composite(fill, (GLOW_PAD, GLOW_PAD))
    return out


def _shadow_text(d: ImageDraw.ImageDraw, xy, text, f, fill, anchor="la") -> None:
    x, y = xy
    d.text((x + 1, y + 1), text, font=f, fill=(0, 0, 0), anchor=anchor)
    d.text((x, y), text, font=f, fill=fill, anchor=anchor)


class Scene:
    def __init__(self, rain: bool = True) -> None:
        self.rain = Rain(W, H) if rain else None
        self.disp = {"session": 0.0, "week": 0.0}      # eased display values, 0..100
        self.last = time.monotonic()

    def warmup(self, hub, frames: int = 60) -> None:
        """Advance animation without drawing (used by previews)."""
        for _ in range(frames):
            self._advance(hub, 0.1)

    def _targets(self, hub) -> dict[str, float | None]:
        u = hub.usage
        return {"session": u.session.left_pct, "week": u.week.left_pct}

    def _advance(self, hub, dt: float) -> None:
        if self.rain:
            self.rain.step(dt, 0.6 + hub.stats.cpu_pct / 100 * 1.6)
        k = 1 - math.exp(-dt * 4.0)
        for key, target in self._targets(hub).items():
            self.disp[key] += ((target or 0.0) - self.disp[key]) * k

    def render(self, hub, now: float | None = None) -> Image.Image:
        now = time.time() if now is None else now
        mono = time.monotonic()
        self._advance(hub, min(0.25, mono - self.last))
        self.last = mono

        base = (self.rain.draw() if self.rain else Image.new("RGB", (W, H), (4, 7, 6))).convert("RGBA")
        cards = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cards)
        cd.rounded_rectangle([4, 2, 100, 36], radius=10, fill=CARD)              # clock pill
        cd.rounded_rectangle([108, 2, 212, 36], radius=10, fill=CARD)            # status pill
        cd.rounded_rectangle([220, 2, 316, 36], radius=10, fill=CARD)            # date pill
        cd.rounded_rectangle([4, 40, 158, 178], radius=12, fill=CARD)            # session card
        cd.rounded_rectangle([162, 40, 316, 178], radius=12, fill=CARD)          # week card
        tile_x = TILE_X
        for x in tile_x:
            cd.rounded_rectangle([x, 182, x + TILE_W, 237], radius=10, fill=CARD)
        base = Image.alpha_composite(base, cards)

        # tile graphs (translucent area charts)
        graphs = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(graphs)
        for x, key in zip(tile_x, ("cpu", "gpu", "vram", "ram")):
            col = TILE_COLOURS[key]
            pts = list(hub.hist[key])[-(TILE_W - 4):]
            n = len(pts)
            xs = [x + 2 + i * (TILE_W - 4) / max(1, n - 1) for i in range(n)]
            ys = [234 - 24 * max(0.0, min(100.0, v)) / 100 for v in pts]
            gd.polygon(list(zip(xs, ys)) + [(xs[-1], 234), (xs[0], 234)], fill=col + (60,))
            gd.line(list(zip(xs, ys)), fill=col + (210,), width=1)
        base = Image.alpha_composite(base, graphs)

        # rings
        u = hub.usage
        pulse_phase = (math.sin(mono * 5) * 0.5 + 0.5)
        for cx, key, win in ((81, "session", u.session), (239, "week", u.week)):
            shown = self.disp[key]
            colour = level_colour(win.left_pct if win.left_pct is not None else None)
            if win.left_pct is None:
                colour = (70, 78, 92)
            low = win.left_pct is not None and win.left_pct <= 15
            ring = ring_image(int(round(shown * 4)), colour, int(pulse_phase * 3.99) if low else 1)
            base.alpha_composite(ring, (cx - ring.width // 2, 90 - ring.height // 2))

        img = base.convert("RGB")
        d = ImageDraw.Draw(img)

        # header
        dt = datetime.fromtimestamp(now)
        blink = int(now) % 2 == 0
        _shadow_text(d, (12, 1), f"{dt:%H}", font(29, True), WHITE)
        hx = 12 + d.textlength(f"{dt:%H}", font=font(29, True))
        _shadow_text(d, (hx + 1, 0), ":", font(29, True), WHITE if blink else DIM)
        _shadow_text(d, (hx + 11, 1), f"{dt:%M}", font(29, True), WHITE)
        d.text((268, 19), f"{dt:%a %d %b}", font=font(15), fill=GREY, anchor="mm")
        d.text((160, 12), "CLAUDE", font=font(13, True), fill=ORANGE, anchor="mm")
        if u.age_s is None:
            d.text((160, 26), "no data - use terminal", font=font(10), fill=AMBER, anchor="mm")
        else:
            mins = int(u.age_s // 60)
            txt = "live" if mins < 2 else f"updated {mins}m ago" if mins < 90 else f"updated {mins // 60}h ago"
            d.text((160, 26), txt, font=font(10), fill=GREEN if mins < 2 else DIM, anchor="mm")

        # ring centres + captions
        for cx, key, label, win in ((81, "session", "SESSION", u.session), (239, "week", "WEEK", u.week)):
            left = win.left_pct
            colour = level_colour(left) if left is not None else DIM
            d.text((cx, 90 - 25), label, font=font(10, True), fill=GREY, anchor="mm")
            big = "--" if left is None else f"{round(self.disp[key])}"
            d.text((cx - (0 if left is None else 5), 90 - 3), big, font=font(30, True), fill=WHITE, anchor="mm")
            if left is not None:
                d.text((cx + d.textlength(big, font=font(30, True)) / 2 - 3, 90 + 6), "%", font=font(13, True),
                       fill=colour, anchor="lm")
                d.text((cx, 90 + 24), "left", font=font(11), fill=GREY, anchor="mm")
            cd_text = "ready" if win.reset_passed else countdown(win.resets_at, now)
            _shadow_text(d, (cx, 156), cd_text, font(19, True), WHITE, anchor="mm")
            sub = "back to full" if win.reset_passed else reset_text(win.resets_at, now)
            d.text((cx, 172), sub, font=font(10), fill=GREY, anchor="mm")

        # tiles
        st = hub.stats
        hot = lambda v, lo, hi: RED if v >= hi else AMBER if v >= lo else WHITE
        vr = st.vram_pct
        tiles = [
            ("CPU", f"{st.cpu_pct:.0f}%", f"peak {st.cpu_hot_core:.0f}%", hot(st.cpu_pct, 70, 90), "cpu"),
            ("GPU", "--" if st.gpu_pct is None else f"{st.gpu_pct:.0f}%",
             "" if st.gpu_pct is None else f"{st.gpu_temp:.0f}\u00b0C {st.gpu_watts:.0f}W",
             WHITE if st.gpu_temp is None else hot(st.gpu_temp, 70, 83), "gpu"),
            ("VRAM", "--" if vr is None else f"{vr:.0f}%",
             "" if vr is None else f"{st.vram_used_gb:.1f}/{st.vram_total_gb:.0f}G", WHITE if vr is None else hot(vr, 75, 92), "vram"),
            ("RAM", f"{st.ram_pct:.0f}%", f"{st.ram_used_gb:.0f}/{st.ram_total_gb:.0f}G", hot(st.ram_pct, 80, 92), "ram"),
        ]
        for x, (label, val, sub, vcol, key) in zip(tile_x, tiles):
            d.text((x + 8, 185), label, font=font(11, True), fill=TILE_COLOURS[key])
            _shadow_text(d, (x + 8, 196), val, font(23, True), vcol)
            _shadow_text(d, (x + 8, 222), sub, font(10), (200, 208, 220))
        return img
