"""Generates the app icon in every format the installers need (needs: pip install pillow)."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "assets"


def make(size=1024):
    S = size
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # diagonal indigo -> violet -> pink gradient
    g = Image.new("RGBA", (S, S))
    px = g.load()
    stops = [(0.0, (99, 102, 241)), (0.55, (139, 92, 246)), (1.0, (236, 72, 153))]
    for y in range(S):
        for x in range(S):
            t = (x + y) / (2 * S - 2)
            for (a, ca), (b, cb) in zip(stops, stops[1:]):
                if a <= t <= b:
                    k = (t - a) / (b - a)
                    px[x, y] = tuple(int(ca[i] + (cb[i] - ca[i]) * k) for i in range(3)) + (255,)
                    break
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.22), fill=255)
    img.paste(g, (0, 0), mask)
    d = ImageDraw.Draw(img)
    c, r, w = S / 2, S * 0.30, S * 0.075  # white four-point sparkle
    d.polygon([(c, c - r), (c + w, c - w), (c + r, c), (c + w, c + w), (c, c + r), (c - w, c + w), (c - r, c), (c - w, c - w)], fill="white")
    s2 = S * 0.11
    cx, cy = S * 0.72, S * 0.27
    d.polygon([(cx, cy - s2), (cx + s2 * .3, cy - s2 * .3), (cx + s2, cy), (cx + s2 * .3, cy + s2 * .3), (cx, cy + s2), (cx - s2 * .3, cy + s2 * .3), (cx - s2, cy), (cx - s2 * .3, cy - s2 * .3)], fill=(255, 255, 255, 235))
    return img


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    big = make(1024)
    big.resize((512, 512), Image.LANCZOS).save(OUT / "icon.png")
    big.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    try:
        big.save(OUT / "icon.icns")
    except Exception as e:  # ICNS writing needs a recent Pillow
        print("icns skipped:", e)
    print("icons written to", OUT)
