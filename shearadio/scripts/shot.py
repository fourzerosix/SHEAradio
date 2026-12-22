#!/usr/bin/env python3
"""Turn a Screen into a PNG (used for the README pictures and for eyeballing the interface)."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shearadio.term import BOLD, HAS, unrgb  # noqa: E402

CW, CH = 10, 20
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BRAILLE = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3)]
BLOCKS = {0x2580: (0, 0, 1, .5), 0x2584: (0, .5, 1, 1), 0x2588: (0, 0, 1, 1), 0x258C: (0, 0, .5, 1), 0x2590: (.5, 0, 1, 1)}
QUADS = {0x2598: "a", 0x259D: "b", 0x2596: "c", 0x2597: "d", 0x259A: "ad"}
QBOX = {"a": (0, 0, .5, .5), "b": (.5, 0, 1, .5), "c": (0, .5, .5, 1), "d": (.5, .5, 1, 1)}
BLOCKS.update({0x2580 + n: (0, 1 - n / 8, 1, 1) for n in range(1, 8)})


def render(scr, path, bgdef=(12, 12, 14)):
    im = Image.new("RGB", (scr.w * CW, scr.h * CH), bgdef)
    if scr.image is not None:                                      # real pixels, as kitty and friends would show them
        y0, x0, h, w, a = scr.image
        im.paste(Image.fromarray(a).resize((w * CW, h * CH), Image.LANCZOS), (x0 * CW, y0 * CH))
    d = ImageDraw.Draw(im)
    f, fb = ImageFont.truetype(FONT, 16), ImageFont.truetype(FONT.replace("Mono.ttf", "Mono-Bold.ttf"), 16)
    for y in range(scr.h):
        for x in range(scr.w):
            ch, fg, bg = int(scr.ch[y, x]), int(scr.fg[y, x]), int(scr.bg[y, x])
            X, Y = x * CW, y * CH
            if bg & HAS:
                d.rectangle((X, Y, X + CW - 1, Y + CH - 1), fill=unrgb(bg))
            col = unrgb(fg) if fg & HAS else (220, 220, 220)
            if ch in (32, 0):
                continue
            if 0x2800 <= ch < 0x2900:
                for b, (dx, dy) in enumerate(BRAILLE):
                    if (ch - 0x2800) >> b & 1:
                        cx, cy = X + 2.5 + dx * 5, Y + 2.5 + dy * 5
                        d.ellipse((cx - 1.6, cy - 1.6, cx + 1.6, cy + 1.6), fill=col)
            elif ch in BLOCKS:
                a, b, c, e = BLOCKS[ch]
                d.rectangle((X + a * CW, Y + b * CH, X + c * CW - 1, Y + e * CH - 1), fill=col)
            elif ch in QUADS:
                for q in QUADS[ch]:
                    a, b, c, e = QBOX[q]
                    d.rectangle((X + a * CW, Y + b * CH, X + c * CW - 1, Y + e * CH - 1), fill=col)
            elif ch < 0x110000:
                d.text((X, Y), chr(ch), font=fb if fg & BOLD else f, fill=col)
    im.save(path)
