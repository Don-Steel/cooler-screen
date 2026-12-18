"""Draws the 320x240 screen: header, Claude usage panel, three PC tiles."""
from __future__ import annotations

import time
from datetime import datetime
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .claude_usage import Usage, Window
from .sensors import Stats

W, H = 320, 240
BG, SURFACE, TRACK = (12, 13, 18), (26, 28, 38), (48, 51, 66)
WHITE, GREY, DIM = (240, 241, 245), (145, 150, 168), (95, 99, 115)
ORANGE = (217, 119, 87)
GREEN, AMBER, RED = (80, 205, 125), (242, 183, 60), (236, 84, 84)
FONT_DIR = r"C:\Windows\Fonts"


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(f"{FONT_DIR}\\{'segoeuib' if bold else 'segoeui'}.ttf", size)


def level_colour(left: float | None) -> tuple[int, int, int]:
    if left is None:
        return DIM
    return GREEN if left > 40 else AMBER if left > 15 else RED


def countdown(resets_at: float | None, now: float) -> str:
    if resets_at is None:
        return "--"
    s = int(resets_at - now)
    if s <= 0:
        return "now"
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m:02d}m"
    return f"{m}m" if m else "<1m"


def reset_text(resets_at: float | None, now: float) -> str:
    if resets_at is None:
        return ""
    t, n = datetime.fromtimestamp(resets_at), datetime.fromtimestamp(now)
    days = (t.date() - n.date()).days
    if days == 0:
        return f"resets today {t:%H:%M}"
    if days == 1:
        return f"resets tomorrow {t:%H:%M}"
    return f"resets {t:%a %H:%M}"


def _right(d: ImageDraw.ImageDraw, x: int, y: int, text: str, f, fill) -> None:
    d.text((x - d.textlength(text, font=f), y), text, font=f, fill=fill)


def _usage_row(d: ImageDraw.ImageDraw, y: int, name: str, w: Window, now: float) -> None:
    left = w.left_pct
    col = level_colour(left)
    d.text((14, y), name, font=font(15, True), fill=WHITE)
    lab = "--" if left is None else f"{left:.0f}% left"
    d.text((14 + d.textlength(name, font=font(15, True)) + 10, y), lab, font=font(15, True), fill=col)
    _right(d, 306, y, "reset" if w.reset_passed else countdown(w.resets_at, now), font(15, True), WHITE)
    by = y + 23
    d.rounded_rectangle([14, by, 306, by + 9], radius=4, fill=TRACK)
    if left:
        d.rounded_rectangle([14, by, 14 + max(8, int(292 * left / 100)), by + 9], radius=4, fill=col)
    d.text((14, by + 11), "back to full" if w.reset_passed else reset_text(w.resets_at, now),
           font=font(11), fill=GREY)


def _tile(d: ImageDraw.ImageDraw, x: int, label: str, value: str, sub: str, col) -> None:
    y = 166
    d.rounded_rectangle([x, y, x + 100, y + 70], radius=8, fill=SURFACE)
    d.text((x + 10, y + 5), label, font=font(12, True), fill=GREY)
    d.text((x + 10, y + 19), value, font=font(27, True), fill=col)
    d.text((x + 10, y + 51), sub, font=font(12), fill=GREY)


def render(stats: Stats, usage: Usage, now: float | None = None) -> Image.Image:
    now = time.time() if now is None else now
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    dt = datetime.fromtimestamp(now)
    d.text((10, 1), f"{dt:%H:%M}", font=font(30, True), fill=WHITE)
    _right(d, 310, 12, f"{dt:%a %d %b}", font(15), GREY)

    d.rounded_rectangle([6, 40, 314, 160], radius=8, fill=SURFACE)
    d.text((14, 43), "CLAUDE", font=font(12, True), fill=ORANGE)
    if usage.age_s is None:
        _right(d, 306, 43, "no data yet - use Claude Code", font(11), AMBER)
    elif usage.age_s > 1800:
        _right(d, 306, 43, f"last update {int(usage.age_s // 3600)}h {int(usage.age_s % 3600 // 60)}m ago", font(11), DIM)
    _usage_row(d, 58, "Session", usage.session, now)
    _usage_row(d, 107, "Week", usage.week, now)

    hot = lambda v, lo, hi: RED if v >= hi else AMBER if v >= lo else WHITE
    _tile(d, 6, "CPU", f"{stats.cpu_pct:.0f}%", f"busiest core {stats.cpu_hot_core:.0f}%", hot(stats.cpu_pct, 70, 90))
    if stats.gpu_pct is None:
        _tile(d, 110, "GPU", "--", "no reading", DIM)
    else:
        _tile(d, 110, "GPU", f"{stats.gpu_pct:.0f}%", f"{stats.gpu_temp:.0f}\u00b0C  {stats.gpu_watts:.0f}W",
              hot(stats.gpu_temp, 70, 83))
    _tile(d, 214, "RAM", f"{stats.ram_pct:.0f}%", f"{stats.ram_used_gb:.1f} / {stats.ram_total_gb:.0f} GB",
          hot(stats.ram_pct, 80, 92))
    return img
