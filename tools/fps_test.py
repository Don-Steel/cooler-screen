import sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from PIL import Image
from cooler.device import Screen
s = Screen(); s.connect()
imgs = [Image.new("RGB", (320, 240), c) for c in [(255,0,0),(0,255,0),(0,0,255)]]
t = time.perf_counter(); s.build_packet(imgs[0]); print("encode ms: %.1f" % ((time.perf_counter()-t)*1000))
n = 30; t = time.perf_counter()
for i in range(n): s.show(imgs[i % 3])
dt = time.perf_counter() - t
print("%d frames in %.2fs = %.1f fps (%.0f ms/frame)" % (n, dt, n/dt, dt/n*1000))
