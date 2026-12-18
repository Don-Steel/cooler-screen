"""Read-only: enumerate the screen's HID interfaces and try the Type-2 handshake."""
import hid, sys, time
for d in hid.enumerate(0x0416, 0x5302):
    print({k: d[k] for k in ("interface_number", "usage_page", "usage", "product_string", "serial_number")}, d["path"][-40:])
devs = [d for d in hid.enumerate(0x0416, 0x5302)]
if not devs:
    sys.exit("no HID interface found")
init = bytes([0xDA,0xDB,0xDC,0xDD]) + b"\0"*8 + b"\x01\0\0\0" + b"\0"*4
init = init.ljust(512, b"\0")
for d in devs:
    print("\ntrying", d["interface_number"], d["path"][-30:])
    h = hid.device()
    try:
        h.open_path(d["path"])
    except Exception as e:
        print("  open failed:", e); continue
    try:
        n = h.write(b"\x00" + init)          # leading 0 = report id on Windows
        print("  wrote", n)
        resp = bytes(h.read(512, 2000))
        print("  reply", len(resp), "bytes:", resp[:24].hex())
        if resp[:4] == bytes([0xDA,0xDB,0xDC,0xDD]):
            print("  HANDSHAKE OK  sub=%d pm=%d" % (resp[4], resp[5]))
    except Exception as e:
        print("  error:", e)
    finally:
        h.close()
