"""Draws the IMI Inspector launcher icon (FSA style) and writes the Android mipmap PNGs.

Teal #007890 rounded square, white bold "IMI" in Poppins Bold, and under it a short three-part slanted stripe
(light teal / logo red #EC343C / grey #6D6D6D) echoing the stripes of the FSA logo. Deliberately unlike Veritas's icon so the
two apps are not confused on one tablet.

Run from the imi-flutter folder:  python tool/make_launcher_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / 'assets' / 'fonts' / 'Poppins-Bold.ttf'
RES = ROOT / 'android' / 'app' / 'src' / 'main' / 'res'
SIZES = {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}

TEAL = (0, 120, 144, 255)
TEAL_LIGHT = (124, 205, 220, 255)
RED = (236, 52, 60, 255)
GREY = (109, 109, 109, 255)
WHITE = (255, 255, 255, 255)


def draw(size=1024):
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = int(size * 0.04)
    d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=int(size * 0.22), fill=TEAL)

    font = ImageFont.truetype(str(FONT), int(size * 0.36))
    text = 'IMI'
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    tw, th = r - l, b - t
    x = (size - tw) / 2 - l
    y = size * 0.43 - th / 2 - t
    d.text((x, y), text, font=font, fill=WHITE)

    # Three slanted stripes under the word, as on the FSA logo.
    stripe_h = size * 0.055
    top = size * 0.43 + th / 2 + size * 0.085
    total = tw * 1.0
    gap = size * 0.025
    seg = (total - 2 * gap) / 3
    slant = stripe_h * 0.6
    x0 = (size - total) / 2
    for i, col in enumerate([TEAL_LIGHT, RED, GREY]):
        sx = x0 + i * (seg + gap)
        d.polygon([(sx + slant, top), (sx + seg + slant, top), (sx + seg, top + stripe_h), (sx, top + stripe_h)], fill=col)
    return im


def main():
    big = draw()
    for folder, px in SIZES.items():
        out = RES / f'mipmap-{folder}' / 'ic_launcher.png'
        big.resize((px, px), Image.LANCZOS).save(out)
        print(out, px)
    preview = ROOT / 'build' / 'launcher_icon_preview.png'
    preview.parent.mkdir(exist_ok=True)
    big.resize((512, 512), Image.LANCZOS).save(preview)


if __name__ == '__main__':
    main()
