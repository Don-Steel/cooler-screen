"""Matrix-style falling glyphs, dimmed to sit behind the UI; speed follows CPU load."""
from __future__ import annotations

import random

from PIL import Image, ImageDraw, ImageFont

GLYPHS = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ0123456789"
CELL_W, CELL_H = 10, 11


class Rain:
    def __init__(self, w: int, h: int, seed: int = 7) -> None:
        self.w, self.h = w, h
        self.cols, self.rows = w // CELL_W, h // CELL_H + 2
        self.rng = random.Random(seed)
        try:
            self.font = ImageFont.truetype(r"C:\Windows\Fonts\msgothic.ttc", 10)
        except OSError:
            self.font = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 10)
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
        img = Image.new("RGB", (self.w, self.h), (3, 6, 5))
        dr = ImageDraw.Draw(img)
        n = len(GLYPHS)
        for c, d in enumerate(self.drops):
            x = c * CELL_W + 1
            head = int(d["head"])
            for i in range(d["len"]):
                row = head - i
                if row < 0 or row >= self.rows:
                    continue
                k = 1 - i / d["len"]
                if i == 0:
                    col = (int(190 * dim), int(255 * dim), int(200 * dim))
                else:
                    col = (0, int((40 + 215 * k * k) * dim), int(30 * k * dim))
                ch = GLYPHS[(d["seed"] + row * 13 + c * 7 + (self.tick // 5) * (1 if i < 3 else 0)) % n]
                dr.text((x, row * CELL_H - 2), ch, font=self.font, fill=col)
        return img
