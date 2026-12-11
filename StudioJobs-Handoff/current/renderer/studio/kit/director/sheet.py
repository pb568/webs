"""sheet.py <frames_dir> <out.jpg> [cols] [width]: labelled contact sheet of f####.jpg frames (time in seconds)"""
import sys, glob, os
from PIL import Image, ImageDraw
d, out = sys.argv[1], sys.argv[2]; cols = int(sys.argv[3]) if len(sys.argv) > 3 else 6; W = int(sys.argv[4]) if len(sys.argv) > 4 else 220
fs = sorted(glob.glob(os.path.join(d, "f*.jpg")))
if not fs: sys.exit("no frames")
im0 = Image.open(fs[0]); H = int(W * im0.size[1] / im0.size[0]); rows = (len(fs) + cols - 1) // cols
S = Image.new("RGB", (W * cols, H * rows), (0, 0, 0)); dr = ImageDraw.Draw(S)
for i, f in enumerate(fs):
    x, y = (i % cols) * W, (i // cols) * H; S.paste(Image.open(f).convert("RGB").resize((W, H)), (x, y))
    dr.text((x + 4, y + 3), "%.2f s" % (int(os.path.basename(f)[1:5]) / 30), fill=(255, 255, 0))
S.save(out, quality=85); print(out, S.size)
