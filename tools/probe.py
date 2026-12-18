"""Read-only probe: list the cooler screen's USB interfaces/endpoints and try the handshake."""
import sys
import usb.core, usb.util, usb.backend.libusb1
import libusb_package

backend = usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)
dev = usb.core.find(idVendor=0x0416, idProduct=0x5302, backend=backend)
if dev is None:
    sys.exit("screen not found (is TRCC still running and holding it?)")
print("found", hex(dev.idVendor), hex(dev.idProduct), "bcdDevice", hex(dev.bcdDevice))
for cfg in dev:
    for intf in cfg:
        print(f" interface {intf.bInterfaceNumber} class={intf.bInterfaceClass:#x} endpoints=",
              [hex(e.bEndpointAddress) for e in intf])
