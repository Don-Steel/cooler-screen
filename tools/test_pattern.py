"""Send an orientation test pattern: if upright you read 'TOP LEFT' top-left and 'BOTTOM RIGHT' bottom-right."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from PIL import Image, ImageDraw, ImageFont
from cooler.device import Screen

img = Image.new("RGB", (320, 240), (10, 10, 14))
d = ImageDraw.Draw(img)
f = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 22)
d.rectangle([0, 0, 319, 239], outline=(255, 255, 255), width=3)
d.rectangle([3, 3, 60, 60], fill=(255, 0, 0))        # red   top-left
d.rectangle([259, 3, 316, 60], fill=(0, 255, 0))     # green top-right
d.rectangle([3, 179, 60, 236], fill=(0, 0, 255))     # blue  bottom-left
d.rectangle([259, 179, 316, 236], fill=(255, 255, 0))# yellow bottom-right
d.text((70, 20), "TOP LEFT  ->", font=f, fill=(255, 255, 255))
d.text((70, 100), "320 x 240 test", font=f, fill=(200, 200, 200))
d.text((100, 200), "BOTTOM RIGHT", font=f, fill=(255, 255, 255))
img.save(pathlib.Path(__file__).with_name("test_pattern_preview.png"))

s = Screen(); s.connect()
print("connected: PM", s.pm, "SUB", s.sub)
s.show(img)
print("pattern sent")
