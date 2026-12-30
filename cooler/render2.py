"""v2 scene: matrix rain, glowing Claude rings (session + week), CPU/GPU/RAM tiles with live graphs."""
from __future__ import annotations

import math
import time
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import attention
from .crt import CrtAlert, PALETTES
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
AI_COLS = (("CLAUDE", ORANGE, "usage"), ("CHATGPT", (60, 205, 170), "chatgpt"),
           ("GEMINI", (110, 165, 255), "gemini"), ("ANTIGRAVITY", (190, 140, 255), "antigravity"))
# --ai layout by number of columns: centres, half card width, ring size, fonts (name, number, label, timer, last line)
AI_LAYOUT = {3: ((54, 160, 266), 51, 80, (13, 22, 9, 17, 13)),
             4: ((41, 120, 199, 278), 38, 68, (10, 18, 8, 15, 11))}
STALE_S = 3600             # older than this: the check is failing, so say so


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(f"{FONT_DIR}\\{'segoeuib' if bold else 'segoeui'}.ttf", size)


@lru_cache(maxsize=600)
def ring_image(q: int, colour: tuple, pulse: int, dia: int = RING) -> Image.Image:
    """Ring at quantised value q (0..400 = 0..100 %), with glow. RGBA, (dia+2*GLOW_PAD) square."""
    S = 4
    N = dia * S
    thick = (11 if dia == RING else 8) * S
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
    track = track.resize((dia, dia), Image.LANCZOS)
    fill = fill.resize((dia, dia), Image.LANCZOS)
    size = dia + 2 * GLOW_PAD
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
    GRAPH_KEYS = ("cpu", "gpu", "vram", "ram")

    def __init__(self, rain: bool = True, alert: str | None = None, alert_strength: float = 1.0,
                 claude: bool = True, ai: bool = False, gemini_app: bool = False) -> None:
        self.claude = claude
        self.ai = ai                                   # one column per assistant; Gemini needs the browser add-on
        self.cols = [c for c in AI_COLS if gemini_app or c[2] != "gemini"]
        self.ai_x, self.ai_half, self.ai_ring, self.ai_fonts = AI_LAYOUT[len(self.cols)]
        self.rain = Rain(W, H) if rain else None
        self.alert = CrtAlert(alert, alert_strength) if alert else None   # None = v2 behaviour (no alert effect)
        self.att = attention.NONE
        self._att_at = 0.0
        self.disp = {"session": 0.0, "week": 0.0}      # eased display values, 0..100
        self.disp.update({src: 0.0 for _, _, src in AI_COLS})
        self.last = time.monotonic()
        self.calm = False                              # idle mode: slower rain (set by the app)
        self.paused = False                            # deep idle: rain frozen, steady colon (frames identical)
        self._layers: dict[str, tuple] = {}
        self._cards = self._build_cards([(x, self.ai_half) for x in self.ai_x] if ai else None)

    # ---- static + cached layers -------------------------------------------------
    @staticmethod
    def _build_cards(ai: list | None = None) -> Image.Image:
        cards = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cards)
        main = [[cx - half, 40, cx + half, 178] for cx, half in ai] if ai else [[4, 40, 158, 178], [162, 40, 316, 178]]
        for box in [[4, 2, 100, 36], [108, 2, 212, 36], [220, 2, 316, 36]] + main:   # clock, status, date; then rings
            cd.rounded_rectangle(box, radius=12 if box[1] == 40 else 10, fill=CARD)
        for x in TILE_X:
            cd.rounded_rectangle([x, 182, x + TILE_W, 237], radius=10, fill=CARD)
        return cards

    def _layer(self, name: str, key, build) -> Image.Image:
        """A transparent full-frame layer, redrawn only when `key` changes."""
        ent = self._layers.get(name)
        if ent is not None and ent[0] == key:
            return ent[1]
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        build(ImageDraw.Draw(layer))
        self._layers[name] = (key, layer)
        return layer

    def warmup(self, hub, frames: int = 60) -> None:
        """Advance animation without drawing (used by previews)."""
        for _ in range(frames):
            self._advance(hub, 0.1)

    @property
    def alerting(self) -> bool:
        return self.alert is not None and self.alert.active

    def fps_hint(self) -> float | None:
        """Frame rate the alert wants right now (None = no preference)."""
        if not self.alerting:
            return None
        return 12.0 if self.alert.bursting else 5.0

    def _advance(self, hub, dt: float) -> None:
        paused, calm = self.paused and not self.alerting, self.calm and not self.alerting
        if self.rain and not paused:
            scale = 0.6 + hub.stats.cpu_pct / 100 * 1.6
            self.rain.step(dt, scale * (0.45 if calm else 1.0))
        k = 1 - math.exp(-dt * 4.0)
        u = hub.usage
        targets = [("session", u.session.left_pct), ("week", u.week.left_pct)]
        if self.ai:
            targets += [(src, self._main_window(getattr(hub, src))[1].left_pct) for _, _, src in self.cols]
        for key, target in targets:
            self.disp[key] += ((target or 0.0) - self.disp[key]) * k

    # ---- drawing ------------------------------------------------------------------
    def render(self, hub, now: float | None = None) -> Image.Image:
        now = time.time() if now is None else now
        mono = time.monotonic()
        self._advance(hub, min(0.5, mono - self.last))
        self.last = mono
        u, st = hub.usage, hub.stats
        if not self.claude:
            return self._render_plain(hub, now, mono)
        if self.alert is not None:
            if mono - self._att_at > 0.5:
                self.att, self._att_at = attention.read(), mono
            self.alert.update(self.att.level, self.att.since, mono)

        base = (self.rain.draw() if self.rain else Image.new("RGB", (W, H), (4, 7, 6))).convert("RGBA")
        base.alpha_composite(self._cards)

        gkey = tuple(round(sum(hub.hist[k]), 1) for k in self.GRAPH_KEYS)
        base.alpha_composite(self._layer("graphs", gkey, lambda d: self._draw_graphs(d, hub)))

        pulse_phase = math.sin(mono * 5) * 0.5 + 0.5
        if self.ai:
            rings = [(cx, 97, src, self._main_window(getattr(hub, src))[1]) for cx, (_, _, src) in zip(self.ai_x, self.cols)]
        else:
            rings = [(81, 90, "session", u.session), (239, 90, "week", u.week)]
        for cx, cy, key, win in rings:
            colour = level_colour(win.left_pct) if win.left_pct is not None else (70, 78, 92)
            low = win.left_pct is not None and win.left_pct <= 15
            ring = ring_image(int(round(self.disp[key] * 4)), colour, int(pulse_phase * 3.99) if low else 1,
                              self.ai_ring if self.ai else RING)
            base.alpha_composite(ring, (cx - ring.width // 2, cy - ring.height // 2))

        dt = datetime.fromtimestamp(now)
        blink = int(now) % 2 == 0 or (self.paused and not self.alerting)
        if self.alerting and self.att.level == "waiting":
            status = {"permission_prompt": "NEEDS YOUR OK", "question": "QUESTION FOR YOU"}.get(self.att.kind, "WAITING FOR YOU")
            scol = tuple(int(c) for c in self.alert.colour) if int(mono * 2.5) % 2 == 0 else WHITE
        elif self.alerting and self.att.level == "finished":
            status, scol = "FINISHED", tuple(int(c) for c in self.alert.colour)
        elif self.ai:
            status, scol = "allowance left", GREY
        elif u.age_s is None:
            status, scol = "no data yet", AMBER
        else:
            mins = int(u.age_s // 60)
            status = "live" if mins < 2 else f"updated {mins}m ago" if mins < 90 else f"updated {mins // 60}h ago"
            scol = GREEN if mins < 2 else DIM
        title = "CLAUDE" if self.alerting or not self.ai else "AI USAGE"
        base.alpha_composite(self._layer("header", (f"{dt:%H%M %a %d %b}", blink, title, status, scol),
                                         lambda d: self._draw_header(d, dt, blink, status, scol, title)))

        if self.ai:
            cols = [self._ai_column(name, col, src, getattr(hub, src), now) for name, col, src in self.cols]
            base.alpha_composite(self._layer("rings", tuple(cols), lambda d: self._draw_ai_text(d, cols)))
        else:
            base.alpha_composite(self._ring_text_layer(u, now))

        tiles = self._tile_values(st)
        base.alpha_composite(self._layer("tiles", tuple(tiles), lambda d: self._draw_tiles(d, tiles)))
        out = base.convert("RGB")
        return self.alert.apply(out, mono) if self.alert is not None else out

    def _ring_text_layer(self, u, now: float) -> Image.Image:
        rkey = tuple((round(self.disp[k]), w.left_pct, w.reset_passed,
                      "ready" if w.reset_passed else countdown(w.resets_at, now), reset_text(w.resets_at, now))
                     for k, w in (("session", u.session), ("week", u.week)))
        return self._layer("rings", rkey, lambda d: self._draw_ring_text(d, u, now))

    # ---- --ai layout: one column per assistant --------------------------------------
    @staticmethod
    def _main_window(u) -> tuple:
        """(label, window) for the big ring: the 5-hour window, or the weekly one if that is all there is."""
        if u.session.left_pct is None and u.week.left_pct is not None:
            return "WEEK", u.week
        return "5 HOURS", u.session

    def _ai_column(self, name: str, col: tuple, src: str, u, now: float) -> tuple:
        label, win = self._main_window(u)
        big = "--" if win.left_pct is None else f"{round(self.disp[src])}"
        timer = "ready" if win.reset_passed else countdown(win.resets_at, now)
        if u.age_s is None:
            sub, scol = "no data yet", AMBER
        elif u.age_s > STALE_S:
            sub, scol = f"{int(u.age_s // 3600)}h old", AMBER
        elif label == "WEEK":
            sub, scol = "weekly limit", GREY
        elif u.week.left_pct is None:
            sub, scol = "", GREY
        else:
            sub, scol = f"week {u.week.left_pct:.0f}%", level_colour(u.week.left_pct)
        return name, col, label, big, timer, sub, scol

    def _draw_ai_text(self, d: ImageDraw.ImageDraw, cols) -> None:
        f_name, f_big, f_label, f_timer, f_sub = self.ai_fonts
        for cx, (name, col, label, big, timer, sub, scol) in zip(self.ai_x, cols):
            d.text((cx, 49), name, font=font(f_name, True), fill=col, anchor="mm")
            _shadow_text(d, (cx, 93), big if big == "--" else big + "%", font(f_big, True), WHITE, anchor="mm")
            if len(cols) == 4 and label == "5 HOURS":
                label = "5 HRS"                        # the smaller ring has less room
            d.text((cx, 111), label, font=font(f_label, True), fill=GREY, anchor="mm")
            _shadow_text(d, (cx, 148), timer, font(f_timer, True), WHITE, anchor="mm")
            d.text((cx, 167), sub, font=font(f_sub, True), fill=scol, anchor="mm")

    @staticmethod
    def _draw_graphs(gd: ImageDraw.ImageDraw, hub) -> None:
        for x, key in zip(TILE_X, Scene.GRAPH_KEYS):
            col = TILE_COLOURS[key]
            pts = list(hub.hist[key])[-(TILE_W - 4):]
            n = len(pts)
            xs = [x + 2 + i * (TILE_W - 4) / max(1, n - 1) for i in range(n)]
            ys = [234 - 24 * max(0.0, min(100.0, v)) / 100 for v in pts]
            gd.polygon(list(zip(xs, ys)) + [(xs[-1], 234), (xs[0], 234)], fill=col + (60,))
            gd.line(list(zip(xs, ys)), fill=col + (210,), width=1)

    @staticmethod
    def _draw_header(d: ImageDraw.ImageDraw, dt: datetime, blink: bool, status: str, scol, title: str = "CLAUDE") -> None:
        _shadow_text(d, (12, 1), f"{dt:%H}", font(29, True), WHITE)
        hx = 12 + d.textlength(f"{dt:%H}", font=font(29, True))
        _shadow_text(d, (hx + 1, 0), ":", font(29, True), WHITE if blink else DIM)
        _shadow_text(d, (hx + 11, 1), f"{dt:%M}", font(29, True), WHITE)
        d.text((268, 19), f"{dt:%a %d %b}", font=font(15), fill=GREY, anchor="mm")
        d.text((160, 12), title, font=font(13, True), fill=ORANGE if title == "CLAUDE" else WHITE, anchor="mm")
        d.text((160, 26), status, font=font(10), fill=scol, anchor="mm")

    def _draw_ring_text(self, d: ImageDraw.ImageDraw, u, now: float) -> None:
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

    @staticmethod
    def _tile_values(st) -> list[tuple]:
        hot = lambda v, lo, hi: RED if v >= hi else AMBER if v >= lo else WHITE
        vr = st.vram_pct
        free_pct = 100 - vr if vr is not None else 100
        return [
            ("CPU", f"{st.cpu_pct:.0f}%", f"peak {st.cpu_hot_core:.0f}%", hot(st.cpu_pct, 70, 90), "cpu"),
            ("GPU", "--" if st.gpu_pct is None else f"{st.gpu_pct:.0f}%",
             "" if st.gpu_pct is None else f"{st.gpu_temp:.0f}\u00b0C {st.gpu_watts:.0f}W",
             WHITE if st.gpu_temp is None else hot(st.gpu_temp, 70, 83), "gpu"),
            ("VRAM FREE", "--" if vr is None else f"{st.vram_total_gb - st.vram_used_gb:.1f}G",
             "" if vr is None else f"of {st.vram_total_gb:.0f}G",
             WHITE if vr is None else RED if free_pct < 8 else AMBER if free_pct < 25 else WHITE, "vram"),
            ("RAM", f"{st.ram_pct:.0f}%", f"{st.ram_used_gb:.0f}/{st.ram_total_gb:.0f}G", hot(st.ram_pct, 80, 92), "ram"),
        ]

    @staticmethod
    def _draw_tiles(d: ImageDraw.ImageDraw, tiles) -> None:
        for x, (label, val, sub, vcol, key) in zip(TILE_X, tiles):
            d.text((x + 8, 185), label, font=font(11, True), fill=TILE_COLOURS[key])
            _shadow_text(d, (x + 8, 196), val, font(23, True), vcol)
            _shadow_text(d, (x + 8, 222), sub, font(10), (200, 208, 220))

    # ---- plain edition: no Claude, just the PC -----------------------------------
    PLAIN_TILES = [(4, 42), (162, 42), (4, 140), (162, 140)]   # 154x94 cards, 2x2

    def _render_plain(self, hub, now: float, mono: float) -> Image.Image:
        st = hub.stats
        base = (self.rain.draw() if self.rain else Image.new("RGB", (W, H), (4, 7, 6))).convert("RGBA")
        cards = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cards)
        cd.rounded_rectangle([4, 2, 316, 36], radius=10, fill=CARD)            # header bar
        for x, y in self.PLAIN_TILES:
            cd.rounded_rectangle([x, y, x + 154, y + 94], radius=12, fill=CARD)
        base.alpha_composite(cards)

        keys = ("cpu", "gpu", "vram", "ram")
        graphs = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(graphs)
        for (x, y), key in zip(self.PLAIN_TILES, keys):
            col = TILE_COLOURS[key]
            pts = list(hub.hist[key])[-148:]
            n = len(pts)
            xs = [x + 3 + i * 148 / max(1, n - 1) for i in range(n)]
            ys = [y + 92 - 26 * max(0.0, min(100.0, v)) / 100 for v in pts]
            gd.polygon(list(zip(xs, ys)) + [(xs[-1], y + 92), (xs[0], y + 92)], fill=col + (55,))
            gd.line(list(zip(xs, ys)), fill=col + (200,), width=1)
        base = Image.alpha_composite(base, graphs)
        img = base.convert("RGB")
        d = ImageDraw.Draw(img)

        dt = datetime.fromtimestamp(now)
        blink = int(now) % 2 == 0 or (self.paused and not self.alerting)
        _shadow_text(d, (12, 1), f"{dt:%H}", font(29, True), WHITE)
        hx = 12 + d.textlength(f"{dt:%H}", font=font(29, True))
        _shadow_text(d, (hx + 1, 0), ":", font(29, True), WHITE if blink else DIM)
        _shadow_text(d, (hx + 11, 1), f"{dt:%M}", font(29, True), WHITE)
        d.text((308, 19), f"{dt:%a %d %b}", font=font(15), fill=GREY, anchor="rm")

        hot = lambda v, lo, hi: RED if v >= hi else AMBER if v >= lo else WHITE
        vr = st.vram_pct
        free_gb = None if vr is None else st.vram_total_gb - st.vram_used_gb
        tiles = [
            ("CPU", f"{st.cpu_pct:.0f}%", f"peak core {st.cpu_hot_core:.0f}%", hot(st.cpu_pct, 70, 90)),
            ("GPU", "--" if st.gpu_pct is None else f"{st.gpu_pct:.0f}%",
             "no reading" if st.gpu_temp is None else f"{st.gpu_temp:.0f}\u00b0C  {st.gpu_watts:.0f} W",
             WHITE if st.gpu_temp is None else hot(st.gpu_temp, 70, 83)),
            ("VRAM FREE", "--" if free_gb is None else f"{free_gb:.1f} GB",
             "" if free_gb is None else f"of {st.vram_total_gb:.0f} GB",
             WHITE if free_gb is None else RED if 100 - vr < 8 else AMBER if 100 - vr < 25 else WHITE),
            ("RAM", f"{st.ram_pct:.0f}%", f"{st.ram_used_gb:.1f} / {st.ram_total_gb:.0f} GB",
             hot(st.ram_pct, 80, 92)),
        ]
        for (x, y), key, (label, val, sub, vcol) in zip(self.PLAIN_TILES, keys, tiles):
            d.text((x + 10, y + 7), label, font=font(12, True), fill=TILE_COLOURS[key])
            _shadow_text(d, (x + 10, y + 26), val, font(34, True), vcol)
            _shadow_text(d, (x + 10, y + 68), sub, font(12), (200, 208, 220))
        return img

