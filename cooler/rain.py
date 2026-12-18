"""Matrix-style falling glyphs, dimmed to sit behind the UI; speed follows CPU load.

Glyphs are rendered once into small bitmaps at a few brightness levels; each frame is then built by
slicing those bitmaps into a numpy canvas (about 10x cheaper than drawing text every frame).
"""
from __future__ import annotations

import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

GLYPHS = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ0123456789"
CELL_W, CELL_H = 10, 11
LEVELS = 12                      # brightness steps for the fading tail


class Rain:
    def __init__(self, w: int, h: int, seed: int = 7) -> None:
        self.w, self.h = w, h
        self.cols, self.rows = w // CELL_W, h // CELL_H + 2
        self.rng = random.Random(seed)
        try:
            font = ImageFont.truetype(r"C:\Windows\Fonts\msgothic.ttc", 10)
        except OSError:
            font = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 10)
        # sprites[g] = uint8 array (LEVELS, CELL_H, CELL_W): glyph g at brightness 1/LEVELS .. 1
        self.sprites = []
        for ch in GLYPHS:
            im = Image.new("L", (CELL_W, CELL_H), 0)
            ImageDraw.Draw(im).text((1, -1), ch, font=font, fill=255)
            a = np.asarray(im, dtype=np.uint16)
            self.sprites.append(np.stack([(a * (i + 1) // LEVELS).astype(np.uint8) for i in range(LEVELS)]))
        self.drops = [self._new_drop(initial=True) for _ in range(self.cols)]
        self.tick = 0

    def _new_drop(self, initial: bool = False) -> dict:
        r = self.rng
        return {"head": r.uniform(-4, self.rows) if initial else -r.uniform(0, 14),
                "speed": r.uniform(4.0, 10.0), "len": r.randint(5, 11), "seed": r.randint(0, 999)}

    def step(self, dt: float, speed_scale: float) -> None:
        self.tick += 1
        for i, d in enumerate(self.drops):
            d["head"] += d["speed"] * dt * speed_scale
            if d["head"] - d["len"] > self.rows:
                self.drops[i] = self._new_drop()

    def draw(self, dim: float = 0.85) -> Image.Image:
        tail = np.zeros((self.h, self.w), np.uint8)
        head = np.zeros((self.h, self.w), np.uint8)
        n = len(GLYPHS)
        for c, d in enumerate(self.drops):
            x = c * CELL_W
            h0 = int(d["head"])
            for i in range(d["len"]):
                row = h0 - i
                if row < 0 or row >= self.rows:
                    continue
                y = row * CELL_H - 2
                y0, y1 = max(0, y), min(self.h, y + CELL_H)
                if y1 <= y0:
                    continue
                g = (d["seed"] + row * 13 + c * 7 + (self.tick // 5) * (1 if i < 3 else 0)) % n
                k = 1 - i / d["len"]
                lvl = int(k * k * (LEVELS - 1)) if i else LEVELS - 1
                sp = self.sprites[g][lvl][y0 - y:y1 - y]
                target = head if i == 0 else tail
                region = target[y0:y1, x:x + CELL_W]
                np.maximum(region, sp, out=region)
        t, hd = tail.astype(np.float32) * dim, head.astype(np.float32) * dim
        rgb = np.empty((self.h, self.w, 3), np.uint8)
        rgb[..., 0] = np.clip(hd * 0.75 + 3, 0, 255)
        rgb[..., 1] = np.clip(np.maximum(t * 0.86, hd) + 6, 0, 255)
        rgb[..., 2] = np.clip(t * 0.12 + hd * 0.78 + 5, 0, 255)
        return Image.fromarray(rgb, "RGB")
