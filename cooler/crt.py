"""Old-CRT alert effect: bursts of tinted static, tearing, a rolling bar and RGB split.

Used while a Claude session is waiting for you. Waiting = a burst every few seconds plus faint scanlines
and the odd glitch line in between. A finished turn = a single softer burst.
"""
from __future__ import annotations

import time

import numpy as np
from PIL import Image

PALETTES = {
    "matrix": (0, 255, 65),       # Matrix green
    "fallout": (26, 255, 128),    # Pip-Boy green (#1AFF80)
    "amber": (255, 182, 82),      # New Vegas / Pip-Boy amber
}


class CrtAlert:
    def __init__(self, palette: str = "fallout", seed: int | None = None) -> None:
        self.colour = np.array(PALETTES.get(palette, PALETTES["fallout"]), np.float32)
        self.rng = np.random.default_rng(seed)
        self.level: str | None = None
        self.episode = 0.0
        self.burst_start = 0.0
        self.burst_len = 0.0
        self.burst_scale = 1.0
        self.next_burst = 0.0
        self.glitch_until = 0.0
        self.next_glitch = 0.0
        self.frame_in_burst = 0
        self._scan = None

    # ---- state -------------------------------------------------------------------
    @property
    def bursting(self) -> bool:
        return self.level is not None and time.monotonic() < self.burst_start + self.burst_len

    @property
    def active(self) -> bool:
        return self.level is not None

    def update(self, level: str | None, episode: float, now: float | None = None) -> None:
        """Tell the effect what Claude is doing; call once per frame."""
        now = time.monotonic() if now is None else now
        if level is None:
            self.level = None
            self.episode = 0.0
            return
        if level != self.level or episode != self.episode:        # a new waiting/finished episode
            self.level, self.episode = level, episode
            self._start_burst(now, 1.0 if level == "waiting" else 0.6)
        elif level == "waiting" and now >= self.next_burst and not self.bursting:
            self._start_burst(now, 1.0)

    def _start_burst(self, now: float, scale: float) -> None:
        r = self.rng
        self.burst_start, self.burst_scale = now, scale
        self.burst_len = float(r.uniform(1.0, 1.8)) * (1.0 if scale >= 1 else 0.8)
        self.next_burst = now + self.burst_len + float(r.uniform(5.0, 9.0))
        self.frame_in_burst = 0

    # ---- drawing -----------------------------------------------------------------
    def _scanlines(self, h: int) -> np.ndarray:
        if self._scan is None or self._scan.shape[0] != h:
            m = np.ones((h, 1, 1), np.float32)
            m[::2] = 0.84
            self._scan = m
        return self._scan

    def apply(self, img: Image.Image, now: float | None = None) -> Image.Image:
        if self.level is None:
            return img
        now = time.monotonic() if now is None else now
        a = np.asarray(img, dtype=np.float32).copy()
        h, w, _ = a.shape
        r, col = self.rng, self.colour

        if now < self.burst_start + self.burst_len:                       # ---- burst ----
            t = (now - self.burst_start) / self.burst_len
            i = (1 - t) ** 1.5
            if r.random() < 0.3:                                          # crackle: sudden re-flares
                i = min(1.0, i + float(r.uniform(0.25, 0.6)))
            if self.frame_in_burst < 2:                                   # the opening flash
                i = 1.0
            i = min(1.0, i * self.burst_scale + (0.15 if self.burst_scale < 1 else 0))
            self.frame_in_burst += 1

            if i > 0.85 and r.random() < 0.55:                            # full-screen static frame
                noise = np.repeat(np.repeat(r.random((h // 2, w // 2), dtype=np.float32), 2, 0), 2, 1)[:h, :w]
                a = (noise ** 1.6)[..., None] * col * 1.15 + a * 0.12
            else:
                lum = a.mean(axis=2, keepdims=True)                       # phosphor-mono blend
                m = min(1.0, i * 1.3)
                a = a * (1 - m) + (lum / 255.0) * col * 1.35 * m
                for _ in range(int(2 + 7 * i)):                           # horizontal tearing
                    y0 = int(r.integers(0, h - 4))
                    bh = int(r.integers(3, 30))
                    dx = int(r.integers(-70, 71) * i)
                    a[y0:y0 + bh] = np.roll(a[y0:y0 + bh], dx, axis=1)
                yb = int((t * 1.8 + 0.2) * h) % h                         # rolling bright bar
                ys = np.arange(h)
                bar = np.clip(1 - np.abs(ys - yb) / 22.0, 0, 1)[:, None, None]
                a += bar * col * 0.55 * i
                noise = np.repeat(np.repeat(r.random((h // 2, w // 2), dtype=np.float32), 2, 0), 2, 1)[:h, :w]
                al = 0.12 + 0.6 * i                                       # grain
                a = a * (1 - al) + (noise ** 2)[..., None] * col * 1.4 * al
                sh = int(round(3 * i))                                    # RGB split
                if sh:
                    a[..., 0] = np.roll(a[..., 0], sh, axis=1)
                    a[..., 2] = np.roll(a[..., 2], -sh, axis=1)
            a *= 1 + float(r.uniform(-0.35, 0.35)) * i                    # brightness flicker
            a *= self._scanlines(h)
        elif self.level == "waiting":                                     # ---- ambient between bursts ----
            a *= self._scanlines(h)
            if now >= self.next_glitch:
                self.glitch_until = now + float(r.uniform(0.08, 0.25))
                self.next_glitch = now + float(r.uniform(0.6, 2.2))
            if now < self.glitch_until:
                y0, bh = int(r.integers(0, h - 12)), int(r.integers(3, 12))
                a[y0:y0 + bh] = np.roll(a[y0:y0 + bh], int(r.integers(-25, 26)), axis=1) * 1.15
                a[y0:y0 + bh] = a[y0:y0 + bh] * 0.7 + col * 0.35
            a[..., 1] *= 1.04
        else:
            return img
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
