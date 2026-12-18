"""Driver for the Thermalright cooler LCD (USB 0416:5302, "HID Type 2", model code 51 = 320x240).

Protocol (from the open-source trcc-linux project, which reverse-engineered TRCC's USBLCDNEW.dll):
  handshake : 512-byte report  DA DB DC DD + 8 zeros + 01 00 00 00, zero padded; reply starts DA DB DC DD,
              byte 4 = SUB, byte 5 = PM (model code).
  frame     : 20-byte header + RGB565 pixels, padded to 512, written as 512-byte reports.
              header = DA DB DC DD | 02 00 | 01 00 | 240,320 (u16 LE) | 02 00 00 00 | payload length (u32 LE)
  On Windows hidapi wants a leading report-id byte (0) on every write, so each write is 513 bytes.
The panel is mounted portrait: we compose 320x240 landscape, rotate 90 deg clockwise, send 240x320.
"""
from __future__ import annotations

import struct
import time

import hid
import numpy as np
from PIL import Image

VID, PID = 0x0416, 0x5302
MAGIC = bytes([0xDA, 0xDB, 0xDC, 0xDD])
CHUNK = 512
WIDTH, HEIGHT = 320, 240
TESTED_PM = {51}          # model codes verified on real hardware (Frozen Warframe 320x240)


class ScreenError(Exception):
    pass


def to_rgb565_le(img: Image.Image) -> bytes:
    """RGB image -> little-endian RGB565 bytes."""
    a = np.asarray(img.convert("RGB"), dtype=np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype("<u2").tobytes()


class Screen:
    def __init__(self) -> None:
        self._h: hid.device | None = None
        self.pm = self.sub = None
        self.untested = False

    # -- connection -------------------------------------------------------
    def connect(self) -> None:
        self.close()
        info = hid.enumerate(VID, PID)
        if not info:
            raise ScreenError("cooler screen not found on USB")
        h = hid.device()
        try:
            h.open_path(info[0]["path"])
            init = (MAGIC + b"\0" * 8 + b"\x01\0\0\0" + b"\0" * 4).ljust(512, b"\0")
            if h.write(b"\x00" + init) < 512:
                raise ScreenError("handshake write was short")
            resp = bytes(h.read(512, 2000))
        except OSError as e:
            h.close()
            raise ScreenError(f"USB error during handshake: {e}") from e
        if resp[:4] != MAGIC:
            h.close()
            raise ScreenError(f"unexpected handshake reply: {resp[:8].hex()!r}")
        self.sub, self.pm = resp[4], resp[5]
        self.untested = self.pm not in TESTED_PM   # other 0416:5302 coolers may use a different size/orientation
        self._h = h

    def close(self) -> None:
        if self._h is not None:
            try:
                self._h.close()
            except Exception:
                pass
            self._h = None

    @property
    def connected(self) -> bool:
        return self._h is not None

    # -- drawing ----------------------------------------------------------
    def build_packet(self, img: Image.Image) -> bytes:
        if img.size != (WIDTH, HEIGHT):
            raise ValueError(f"image must be {WIDTH}x{HEIGHT}, got {img.size}")
        # 90 deg clockwise: PIL rotate() is counter-clockwise, so -90 (= ROTATE_270 transpose).
        wire = img.transpose(Image.Transpose.ROTATE_270)          # 240 x 320
        data = to_rgb565_le(wire)
        header = MAGIC + b"\x02\x00" + b"\x01\x00" + struct.pack("<HH", 240, 320) \
            + b"\x02\x00\x00\x00" + struct.pack("<I", len(data))
        raw = header + data
        return raw.ljust((len(raw) + CHUNK - 1) // CHUNK * CHUNK, b"\0")

    def show(self, img: Image.Image) -> None:
        if self._h is None:
            raise ScreenError("not connected")
        packet = self.build_packet(img)
        try:
            for off in range(0, len(packet), CHUNK):
                if self._h.write(b"\x00" + packet[off:off + CHUNK]) < CHUNK:
                    raise ScreenError("short write")
            time.sleep(0.001)
        except OSError as e:
            self.close()
            raise ScreenError(f"USB write failed: {e}") from e
