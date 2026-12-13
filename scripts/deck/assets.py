"""Background images, icons and cropped photos for the pitch deck."""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(sys.argv[1])
REPO = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
ICON_FONT = "C:/Windows/Fonts/SegoeIcons.ttf"


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def gem_lines(cx, cy, s):
    """Side view of a brilliant-cut diamond: list of line segments."""
    g = [(-1, 0.3), (-0.5, 0.3), (0, 0.3), (0.5, 0.3), (1, 0.3)]
    t = [(-0.55, 0), (-0.18, 0), (0.18, 0), (0.55, 0)]
    culet = (0, 1.3)
    P = lambda p: (cx + p[0] * s, cy + p[1] * s)
    segs = [(g[0], g[-1]), (t[0], t[-1]), (g[0], t[0]), (t[-1], g[-1])]
    zig = [g[0], t[0], g[1], t[1], g[2], t[2], g[3], t[3], g[4]]
    segs += list(zip(zig, zig[1:]))
    segs += [(p, culet) for p in g]
    return [(P(a), P(b)) for a, b in segs]


def sparkle(d, x, y, r, fill):
    pts = []
    for k in range(8):
        ang = k * math.pi / 4 - math.pi / 2
        rad = r if k % 2 == 0 else r * 0.22
        pts.append((x + rad * math.cos(ang), y + rad * math.sin(ang)))
    d.polygon(pts, fill=fill)


def background(name, gem=True):
    W, H = 1920, 1080
    yy, xx = np.mgrid[0:H, 0:W]
    cx, cy = 1380, 500
    dist = np.sqrt(((xx - cx) / 1.15) ** 2 + (yy - cy) ** 2) / 1250
    dist = np.clip(dist, 0, 1) ** 0.9
    inner, outer = np.array(hexrgb("3E3022")), np.array(hexrgb("15100B"))
    img = (inner[None, None, :] * (1 - dist[..., None]) + outer[None, None, :] * dist[..., None]).astype(np.uint8)
    base = Image.fromarray(img, "RGB").convert("RGBA")
    if gem:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((1080, 300, 1780, 900), fill=(201, 162, 74, 46))
        base = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(120)))
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for a, b in gem_lines(1430, 330, 330):
            d.line([a, b], fill=(214, 178, 98, 150), width=3)
        for (x, y, r) in [(1180, 300, 22), (1745, 420, 16), (1640, 255, 11), (1765, 865, 10)]:
            sparkle(d, x, y, r, (236, 210, 140, 220))
        base = Image.alpha_composite(base, layer.filter(ImageFilter.GaussianBlur(0.6)))
    base.convert("RGB").save(OUT / name, quality=95)


def icon(cp, color, name):
    S = 256
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(ICON_FONT, 196)
    ch = chr(cp)
    x0, y0, x1, y1 = d.textbbox((0, 0), ch, font=f)
    d.text(((S - (x1 - x0)) / 2 - x0, (S - (y1 - y0)) / 2 - y0), ch, font=f, fill=hexrgb(color) + (255,))
    img.save(OUT / name)


background("bg_dark.jpg")

ICONS = {
    "lang": 0xF2B7, "camera": 0xE722, "chat": 0xE8BD, "calc": 0xE8EF, "people": 0xE716,
    "lock": 0xE72E, "shield": 0xEA18, "person": 0xE77B, "robot": 0xE99A, "doc": 0xE8A5,
    "clock": 0xE823, "key": 0xE8D7, "bug": 0xEBE8, "list": 0xF0E3, "mic": 0xE720,
    "phone": 0xE717, "bank": 0xE825, "flag": 0xE7C1, "play": 0xE768, "sync": 0xE895,
    "link": 0xE71B, "code": 0xE943, "warn": 0xE7BA, "check": 0xE73E, "books": 0xE8F1,
}
for key, cp in ICONS.items():
    icon(cp, "8A6519", f"i_{key}_bronze.png")
    icon(cp, "E2C77D", f"i_{key}_gold.png")
    icon(cp, "8A7A62", f"i_{key}_muted.png")

# Photos: the scale as is; the slip cropped to the written part, same aspect as the scale photo.
scale = Image.open(REPO / "evidence/test_images/img_03.jpg").convert("RGB")
scale.save(OUT / "photo_scale.jpg", quality=92)
slip = Image.open(REPO / "evidence/test_images/img_10.jpg").convert("RGB")
w = slip.width
h = round(w * scale.height / scale.width)
slip.crop((0, 0, w, h)).save(OUT / "photo_slip.jpg", quality=92)
print("assets ok", len(list(OUT.iterdir())))
