"""Old-CRT alert effect: bursts of tinted static, tearing, vertical-hold jumps, a rolling bar and RGB split.

Used while a Claude session is waiting for you. Waiting = a burst every few seconds plus scanlines
and glitch lines in between. A finished turn = a single softer burst.
`strength` scales how violent it is (1.0 = default, 0.5 = gentle, 2.0 = brutal).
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
    def __init__(self, palette: str = "fallout", strength: float = 1.0, seed: int | None = None) -> None:
        self.colour = np.array(PALETTES.get(palette, PALETTES["fallout"]), np.float32)
        self.k = max(0.2, min(3.0, strength))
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
            self._start_burst(now, 1.0 if level == "waiting" else 0.65)
        elif level == "waiting" and now >= self.next_burst and not self.bursting:
            self._start_burst(now, 1.0)

    def _start_burst(self, now: float, scale: float) -> None:
        r = self.rng
        self.burst_start, self.burst_scale = now, scale
        self.burst_len = float(r.uniform(1.3, 2.2)) * (1.0 if scale >= 1 else 0.8)
        self.next_burst = now + self.burst_len + float(r.uniform(4.0, 7.0)) / self.k
        self.frame_in_burst = 0

    # ---- drawing -----------------------------------------------------------------
    def _scanlines(self, h: int, depth: float) -> np.ndarray:
        m = np.ones((h, 1, 1), np.float32)
        m[::2] = depth
        return m

    def _grain(self, h: int, w: int) -> np.ndarray:
        n = self.rng.random((h // 2, w // 2), dtype=np.float32)
        return np.repeat(np.repeat(n, 2, 0), 2, 1)[:h, :w]

    def apply(self, img: Image.Image, now: float | None = None) -> Image.Image:
        if self.level is None:
            return img
        now = time.monotonic() if now is None else now
        a = np.asarray(img, dtype=np.float32).copy()
        h, w, _ = a.shape
        r, col, k = self.rng, self.colour, self.k

        if now < self.burst_start + self.burst_len:                       # ---- burst ----
            t = (now - self.burst_start) / self.burst_len
            i = (1 - t) ** 1.3
            if r.random() < 0.4:                                          # crackle: sudden re-flares
                i = min(1.0, i + float(r.uniform(0.25, 0.6)))
            if self.frame_in_burst < 3:                                   # the opening flash
                i = 1.0
            i = min(1.0, i * self.burst_scale + (0.2 if self.burst_scale < 1 else 0))
            self.frame_in_burst += 1

            if i > 0.82 and r.random() < 0.55:                            # full-screen static frame
                noise = self._grain(h, w)
                hot = 1.45 if self.frame_in_burst <= 3 else 1.2           # opening frames burn brighter
                a = (noise ** 1.2)[..., None] * col * hot + (noise > 0.93)[..., None] * 70.0 + a * 0.1
            else:
                lum = a.mean(axis=2, keepdims=True)                       # phosphor-mono blend
                m = min(1.0, i * 1.4)
                a = a * (1 - m) + (lum / 255.0) * col * 1.45 * m
                if i > 0.45 and r.random() < 0.35 * k:                    # vertical-hold jump
                    a = np.roll(a, int(r.integers(-70, 71)), axis=0)
                for _ in range(int((3 + 10 * i) * k)):                    # horizontal tearing
                    y0 = int(r.integers(0, h - 4))
                    bh = int(r.integers(3, 42))
                    dx = int(r.integers(-110, 111) * min(1.0, i * 1.2) * min(1.5, k))
                    a[y0:y0 + bh] = np.roll(a[y0:y0 + bh], dx, axis=1)
                for _ in range(int(r.integers(1, 5) * k)):                # bright dropout lines
                    y = int(r.integers(0, h))
                    a[y:y + 1] = col * float(r.uniform(0.9, 1.6))
                yb = int((t * 2.0 + float(r.random())) * h) % h           # rolling bright bar
                bar = np.clip(1 - np.abs(np.arange(h) - yb) / 28.0, 0, 1)[:, None, None]
                a += bar * col * 0.7 * i
                al = min(0.92, (0.2 + 0.7 * i) * min(1.4, k))             # heavy grain
                a = a * (1 - al) + (self._grain(h, w) ** 2)[..., None] * col * 1.6 * al
                sh = int(round(6 * i * min(1.5, k)))                      # RGB split
                if sh:
                    a[..., 0] = np.roll(a[..., 0], sh, axis=1)
                    a[..., 2] = np.roll(a[..., 2], -sh, axis=1)
            a *= 1 + float(r.uniform(-0.45, 0.5)) * i                     # brightness flicker
            a *= self._scanlines(h, 0.78)
        elif self.level == "waiting":                                     # ---- ambient between bursts ----
            a *= self._scanlines(h, 0.82)
            if now >= self.next_glitch:
                self.glitch_until = now + float(r.uniform(0.1, 0.3))
                self.next_glitch = now + float(r.uniform(0.3, 1.2)) / k
            if now < self.glitch_until:
                for _ in range(int(r.integers(1, 3))):
                    y0, bh = int(r.integers(0, h - 16)), int(r.integers(3, 16))
                    a[y0:y0 + bh] = np.roll(a[y0:y0 + bh], int(r.integers(-45, 46)), axis=1) * 1.2
                    a[y0:y0 + bh] = a[y0:y0 + bh] * 0.65 + col * 0.4
                a[..., 0] = np.roll(a[..., 0], 2, axis=1)
            a[..., 1] *= 1.04
        else:
            return img
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
