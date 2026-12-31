"""Feeds a second screen: a Cheap Yellow Display on a USB cable running cyd/ (same numbers as the --ai columns)."""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime

log = logging.getLogger("cooler.cyd")
SEND_EVERY = 5.0
USB_CHIPS = {(0x1A86, 0x7523), (0x1A86, 0x55D4), (0x10C4, 0xEA60)}      # USB chips used on CYD boards


def _rgb(c: tuple) -> int:
    return (c[0] << 16) | (c[1] << 8) | c[2]


def build_message(hub, cols, now: float) -> dict:
    """The same choices as the cooler screen: 5-hour window first, weekly on the last line."""
    from .render2 import AMBER, GREY, STALE_S, Scene, level_colour
    cards = []
    for name, colour, src in cols:
        u = getattr(hub, src)
        label, win = Scene._main_window(u)
        if u.age_s is None:
            sub, sub_col = "no data yet", AMBER
        elif u.age_s > STALE_S:
            sub, sub_col = f"{int(u.age_s // 3600)}h old", AMBER
        elif label == "WEEK":
            sub, sub_col = "weekly limit", GREY
        elif u.week.left_pct is None:
            sub, sub_col = "", GREY
        else:
            sub, sub_col = f"week {u.week.left_pct:.0f}%", level_colour(u.week.left_pct)
        reset = 0 if win.reset_passed else -1 if win.resets_at is None else max(0, int(win.resets_at - now))
        cards.append({"n": name, "c": _rgb(colour), "p": -1 if win.left_pct is None else round(win.left_pct),
                      "l": label, "r": reset, "s": sub, "sc": _rgb(sub_col)})
    return {"clock": f"{datetime.fromtimestamp(now):%H:%M}", "cards": cards}


class CydFeeder(threading.Thread):
    def __init__(self, hub, cols, port: str = "auto") -> None:
        super().__init__(daemon=True)
        self.hub, self.cols, self.port = hub, cols, port
        self.link = None

    def _ask(self, link, msg: dict, want: str, wait: float) -> dict | None:
        link.write((json.dumps(msg, separators=(",", ":")) + "\n").encode())
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                reply = json.loads(link.readline() or b"null")
            except ValueError:
                continue                                   # boot messages, half lines
            if isinstance(reply, dict) and want in reply:
                return reply
        return None

    def _connect(self):
        """Only ever talks on after the device says it is ours, so other USB gadgets are left alone."""
        import serial
        from serial.tools import list_ports
        ports = [self.port] if self.port != "auto" else [p.device for p in list_ports.comports()
                                                          if (p.vid, p.pid) in USB_CHIPS]
        for name in ports:
            link = serial.Serial()
            link.port, link.baudrate, link.timeout, link.write_timeout = name, 115200, 0.3, 2
            link.dtr = link.rts = False                     # do not reset the board
            try:
                link.open()
                for _ in range(3):
                    hello = self._ask(link, {"hello": 1}, "device", 1.5)
                    if hello and hello["device"] == "cooler-cyd":
                        log.info("CYD connected on %s: %s", name, hello)
                        return link
            except (OSError, serial.SerialException):
                pass
            link.close()
        return None

    def run(self) -> None:
        import serial
        told = False
        while True:
            if self.link is None:
                self.link = self._connect()
                if self.link is None:
                    if not told:
                        log.info("CYD not found, will keep looking")
                        told = True
                    time.sleep(15)
                    continue
                told, missed = False, 0
            try:
                self.link.reset_input_buffer()
                ok = self._ask(self.link, build_message(self.hub, self.cols, time.time()), "ok", 2)
                missed = 0 if ok else missed + 1
                if missed >= 3:
                    raise OSError("no answer")
            except (OSError, serial.SerialException) as e:
                log.warning("CYD lost: %s", e)
                self.link.close()
                self.link = None
                continue
            time.sleep(SEND_EVERY)
