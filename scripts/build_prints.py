#!/usr/bin/env python3
"""Shea's prints: four posters and a wallpaper, made from the photos in assets/shea. Needs Pillow, numpy, cairocffi and opencv-python-headless.

  python scripts/build_prints.py        -> assets/art/*.jpg and shearadio/data/wall/*
"""
import gzip
import math
from pathlib import Path

import cairocffi as cairo
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC, ART, WALL = ROOT / "assets" / "shea", ROOT / "assets" / "art", ROOT / "shearadio" / "data" / "wall"
W, H = 2400, 3200
NIGHT, SNOW, ICE, LAMP = (9, 12, 19), (242, 246, 251), (126, 200, 255), (255, 176, 92)
FACE = [(186, 5), (215, 0), (255, 68), (335, 78), (385, 22), (404, 40), (405, 150), (408, 230), (395, 300), (385, 360), (300, 425), (235, 395), (190, 320), (160, 240), (158, 170), (178, 100)]
SIDE = [(0, 340), (20, 250), (100, 200), (190, 150), (215, 90), (240, 55), (285, 20), (302, 45), (322, 52), (330, 130), (375, 215), (405, 290), (450, 380), (528, 435), (520, 482), (430, 515), (330, 480), (280, 540), (240, 595), (0, 595)]


def cut(name, poly, size=1500):
    """The picture (RGB) and a soft mask of just her. poly: a rough outline, for a picture 595 wide."""
    im = cv2.imread(str(SRC / name))
    k = size / max(im.shape[:2])
    im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    a, m = np.zeros(im.shape[:2], np.uint8), np.full(im.shape[:2], cv2.GC_BGD, np.uint8)
    cv2.fillPoly(a, [(np.array(poly) * size / 595).astype(np.int32)], 1)
    r = size // 45
    m[cv2.dilate(a, np.ones((r, r))) > 0] = cv2.GC_PR_BGD
    m[a > 0] = cv2.GC_PR_FGD
    m[cv2.erode(a, np.ones((r * 3, r * 3))) > 0] = cv2.GC_FGD
    cv2.grabCut(im, m, None, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_MASK)
    g = ((m == 1) | (m == 3)).astype(np.uint8)
    _, lab, st, _ = cv2.connectedComponentsWithStats(g)
    g = cv2.morphologyEx((lab == 1 + st[1:, 4].argmax()).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB), cv2.GaussianBlur(g * 255, (0, 0), 1.6).astype(np.float32) / 255


class Sheet:
    def __init__(self, w, h, color=NIGHT):
        self.w, self.h = w, h
        self.s = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
        self.c = cairo.Context(self.s)
        self.ink(color)
        self.c.paint()

    def ink(self, rgb, a=1.0):
        self.c.set_source_rgba(*(v / 255 for v in rgb), a)

    def words(self, text, y, size, rgb, track=0.0, face="Inter Display", weight=cairo.FONT_WEIGHT_BOLD, x=None):
        c = self.c
        c.select_font_face(face, cairo.FONT_SLANT_NORMAL, weight)
        c.set_font_size(size)
        adv = [c.text_extents(ch)[4] + track * size for ch in text]
        x = (self.w - sum(adv) + track * size) / 2 if x is None else x
        self.ink(rgb)
        for ch, a in zip(text, adv):
            c.move_to(x, y)
            c.show_text(ch)
            x += a

    def paste(self, rgb, alpha, x, y):
        """rgb: uint8 h,w,3; alpha 0..1"""
        h, w = alpha.shape
        a = np.zeros((h, w, 4), np.uint8)
        a[..., 3] = np.clip(alpha * 255, 0, 255)
        for i in range(3):
            a[..., i] = np.clip(rgb[..., 2 - i] * alpha, 0, 255)
        st = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, w)
        buf = np.zeros((h, st), np.uint8)
        buf[:, : w * 4] = a.reshape(h, -1)
        self.c.set_source_surface(cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h, bytearray(buf.tobytes()), st), x, y)
        self.c.paint()

    def array(self):
        self.s.flush()
        return np.frombuffer(self.s.get_data(), np.uint8).reshape(self.h, -1, 4)[:, : self.w, 2::-1].copy()


def tone(im, mask):
    g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
    g = cv2.createCLAHE(2.0, (6, 6)).apply(g).astype(np.float32) / 255
    return cv2.GaussianBlur(g, (0, 0), 1.2) * mask


def blueness(im):
    x = im.astype(np.float32)
    return np.clip((x[..., 2] - x[..., 0] - 26) / 50, 0, 1)


def carrier(sheet, im, mask, x0, y0, scale, rows, period, y1):
    """Draw a picture the way AM radio would send it: every line is a carrier wave, louder where the picture is brighter."""
    t, eyes = tone(im, mask), np.zeros(mask.shape, np.float32)
    for ex, ey in ((241, 182), (331, 186)):
        cv2.circle(eyes, (int(ex * im.shape[1] / 595), int(ey * im.shape[1] / 595)), int(19 * im.shape[1] / 595), 1.0, -1)
    b = cv2.GaussianBlur(blueness(im) * mask, (0, 0), 3) * eyes
    c, gap = sheet.c, (y1) / rows
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for r in range(rows):
        y = (r + 0.5) * gap
        xs = np.arange(0, sheet.w + 1, period / 14)
        sx, sy = ((xs - x0) / scale), (y - y0) / scale
        ok = (sx >= 0) & (sx < t.shape[1] - 1) & (0 <= sy < t.shape[0] - 1)
        v, bl = np.zeros(len(xs)), np.zeros(len(xs))
        if ok.any():
            v[ok] = t[int(sy), sx[ok].astype(int)]
            bl[ok] = b[int(sy), sx[ok].astype(int)]
        amp = np.where(bl > 0.12, 0.85, 0.02 + 0.98 * np.clip(v, 0, 1) ** 1.5) * gap * 0.62
        ys = y + amp * np.sin(xs / period * 2 * math.pi + r * 2.39)
        kind = np.where(bl > 0.12, 5, np.digitize(v, (0.10, 0.28, 0.48, 0.68)))
        for q, (rgb, a, wd) in enumerate(((ICE, 0.17, 0.05), (ICE, 0.34, 0.06), (SNOW, 0.62, 0.09), (SNOW, 0.86, 0.125), (SNOW, 1.0, 0.165), (ICE, 1.0, 0.20))):
            on = kind == q
            if not on.any():
                continue
            on[1:] |= on[:-1].copy()                                        # reach over to the next piece, so the line stays whole
            c.new_path()
            pen = False
            for px, py, o in zip(xs, ys, on):
                if o:
                    c.line_to(px, py) if pen else c.move_to(px, py)
                pen = bool(o)
            sheet.ink(rgb, a)
            c.set_line_width(gap * wd)
            c.stroke()


def print_carrier():
    im, m = cut("shea-05-blue-eyes.jpg", FACE)
    s = Sheet(W, H)
    k = 3.05
    carrier(s, im, m, W / 2 - 715 * k, 210 - 40, k, 104, 23, 2790)
    s.words("SHEA FM", 3010, 150, SNOW, 0.10)
    s.words("BROADCASTING FROM 46.6 N 112.0 W", 3085, 40, ICE, 0.16, weight=cairo.FONT_WEIGHT_NORMAL)
    return s.array()


def inks(im, mask, steps, colors):
    """Flat areas of a few inks, like a screen print."""
    g = tone(cv2.bilateralFilter(im, 9, 50, 9), np.ones_like(mask))
    g = cv2.medianBlur((g * 255).astype(np.uint8), 7).astype(np.float32) / 255
    out = np.zeros(g.shape + (3,), np.float32) + colors[0]
    for t, col in zip(steps, colors[1:]):
        a = np.clip((g - t) * 14 + 0.5, 0, 1)[..., None]
        out = out * (1 - a) + np.array(col, np.float32) * a
    return out


def ridge(s, y, rough, seed, color, step=6):
    r = np.random.default_rng(seed)
    x = np.arange(0, s.w + step, step)
    h = sum(np.interp(x, np.linspace(0, s.w, n), r.uniform(-1, 1, n)) / f for n, f in ((7, 1), (15, 2), (33, 5), (90, 14)))
    s.c.move_to(0, s.h)
    for a, b in zip(x, y + h * rough):
        s.c.line_to(a, b)
    s.c.line_to(s.w, s.h)
    s.ink(color)
    s.c.fill()
    return x, y + h * rough


def print_on_air(w=W, h=H, words=True):
    s = Sheet(w, h, (16, 27, 52))
    u = w / W if words else h / 2300
    cx, cy = (w * 0.66, h * 0.33) if words else (w * 0.60, h * 0.42)
    for i in range(26, -1, -1):                                             # the sun, sending
        r = (330 + i * 118) * u
        a = max(0.0, 1 - i / 25)
        s.c.arc(cx, cy, r, 0, 2 * math.pi)
        if i:
            s.ink((255, 140 + int(a * 40), 84), 0.10 + a * 0.55)
            s.c.set_line_width((5 + a * 16) * u)
            s.c.stroke()
        else:
            s.ink(LAMP)
            s.c.fill()
    base = h * (0.60 if words else 0.72)
    ridge(s, base, 190 * u, 4, (58, 76, 118))
    x, y = ridge(s, base + 190 * u, 210 * u, 11, (34, 48, 82))
    ridge(s, base + 420 * u, 120 * u, 21, (22, 32, 58))
    im, m = cut("shea-01-profile.jpg", SIDE)
    k = (1.50 if words else 1.42) * u
    out = inks(im, m, (0.20, 0.42, 0.63), [(12, 16, 30), (52, 62, 96), (196, 170, 176), (250, 243, 236)])
    b = np.zeros(m.shape, np.float32)
    b[790:870, 900:1010] = np.clip(tone(im, m)[790:870, 900:1010] * 2.2 - 0.55, 0, 1)      # her eye
    yy, xx = np.ogrid[:m.shape[0], :m.shape[1]]
    b *= ((xx - 925) / 34.0) ** 2 + ((yy - 806) / 26.0) ** 2 < 1
    out = out * (1 - b[..., None]) + np.array(ICE, np.float32) * b[..., None]
    size = (int(m.shape[1] * k), int(m.shape[0] * k))
    top = h - size[1] - (int(330 * u) if words else -int(20 * u))
    s.paste(cv2.resize(out, size, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC), cv2.resize(m, size), 0, top)
    if words:
        s.c.rectangle(0, h - 331, w, 331)
        s.ink((12, 16, 30))
        s.c.fill()
        s.words("ALL THE WORLD, ON ONE DIAL", h - 165, 118, (250, 243, 236), 0.03)
        s.words("SHEARADIO   MONTANA AND EVERYWHERE ELSE", h - 85, 42, LAMP, 0.16, weight=cairo.FONT_WEIGHT_NORMAL)
    return s.array()


def print_lights():
    """Every light is a station: thousands of little lamps, and the two brightest are her eyes."""
    im = cv2.cvtColor(cv2.imread(str(SRC / "PicsArt_07-22-12.31.51.jpg")), cv2.COLOR_BGR2RGB)
    im = im[60:1717, 130:1717]
    g = cv2.createCLAHE(1.6, (5, 5)).apply(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)).astype(np.float32) / 255
    sat = (im.max(2).astype(np.float32) - im.min(2)) / 255
    eye = np.zeros_like(g)
    for ex, ey, r in ((806, 714, 64), (322, 657, 56)):
        yy, xx = np.ogrid[:g.shape[0], :g.shape[1]]
        eye = np.maximum(eye, np.clip(1.5 - np.hypot(xx - ex, yy - ey) / r, 0, 1))
    keep = np.clip(1 - np.clip(sat - 0.16, 0, 1) * 7, 0, 1) * (1 - eye) + eye                # leave the blanket in the dark
    yy, xx = np.mgrid[:g.shape[0], :g.shape[1]]
    keep *= np.clip(1.25 - (np.hypot((xx - 680) / 820, (yy - 800) / 900)) ** 4, 0, 1)
    out = np.zeros_like(g)
    cv2.fillPoly(out, [np.array([(395, 0), (1175, 0), (1175, 175), (1010, 335), (700, 330), (500, 170)], np.int32)], 1.0)
    keep *= 1 - cv2.GaussianBlur(out, (0, 0), 14)                                            # and the pillow
    p = (g * np.clip(keep, 0, 1)) ** 2.1
    p *= 1 - 0.72 * eye
    s, k, rng = Sheet(W, H, (5, 7, 12)), W / p.shape[1], np.random.default_rng(18)
    n = 92000
    i = rng.choice(p.size, n, p=(p / p.sum()).ravel())
    ys, xs = np.divmod(i, p.shape[1])
    v = p.ravel()[i]
    e = eye.ravel()[i]
    for x, y, a, q, r in zip((xs + rng.random(n)) * k, (ys + rng.random(n)) * k + 60, v, e, rng.random(n)):
        blue = q > 0.45
        a = min(a * 2.6, 1) if blue else a
        s.ink(ICE if blue else LAMP if r < 0.72 else SNOW, 0.42 + 0.5 * a)
        s.c.arc(x, y, 1.5 + 2.7 * a * (0.6 + r), 0, 6.3)
        s.c.fill()
    for x, y, r in zip(rng.random(700) * W, rng.random(700) * H, rng.random(700)):          # and the ones farther out
        s.ink(LAMP, 0.15 + 0.4 * r)
        s.c.arc(x, y, 1.3 + r * 1.4, 0, 6.3)
        s.c.fill()
    s.words("Every light is a station.", 2935, 118, SNOW, 0.0)
    s.words("SHEARADIO", 3065, 46, LAMP, 0.34, weight=cairo.FONT_WEIGHT_NORMAL)
    return s.array()


def print_ocean():
    im = cv2.imread(str(SRC / "PicsArt_05-10-07.13.13.png"))[:, :, :3]
    k = 2330 / im.shape[0]
    im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
    x0 = int(im.shape[1] * 0.475) - W // 2
    im = im[:, x0:x0 + W]
    fine = im.copy()
    for _ in range(4):
        im = cv2.bilateralFilter(im, 15, 38, 15)
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(5)
    _, l, c = cv2.kmeans(lab[::97], 11, None, (3, 60, 0.4), 4, cv2.KMEANS_PP_CENTERS)
    d = np.stack([((lab - q) ** 2).sum(1) for q in c], 1).argmin(1).astype(np.uint8).reshape(im.shape[:2])
    d = cv2.medianBlur(d, 9)
    c = c.copy()
    c[:, 1:] = 128 + (c[:, 1:] - 128) * 1.35
    flat = cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8)[d], cv2.COLOR_LAB2BGR)
    flat = cv2.GaussianBlur(flat, (0, 0), 1.1)
    g = cv2.cvtColor(fine, cv2.COLOR_BGR2GRAY).astype(np.float32)                            # the two of them, crisp and dark
    who = np.zeros(g.shape, np.float32)
    who[1000:1400, W // 2 - 420:W // 2 + 330] = 1
    who = cv2.GaussianBlur(who, (0, 0), 30) * np.clip((62 - g) / 26, 0, 1)
    flat = (flat * (1 - who[..., None]) + np.array((30, 18, 14)) * who[..., None]).astype(np.uint8)
    paper = (244, 236, 220)
    s = Sheet(W, H, paper)
    m = 110
    s.paste(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB)[:2330, m:W - m], np.ones((flat.shape[0], W - 2 * m), np.float32), m, m)
    s.words("The long way home", 2710, 176, (24, 36, 66), -0.01)
    s.words("SHEA AND MOMMA ON THE OCEAN", 2840, 54, (176, 98, 40), 0.16)
    s.words("THERE IS MUSIC IN EVERY DIRECTION", 3030, 38, (92, 100, 122), 0.24, weight=cairo.FONT_WEIGHT_NORMAL)
    return s.array()


def wall(name, a):
    im = Image.fromarray(a).resize((1920, 1080), Image.LANCZOS)
    im.save(WALL / f"{name}.jpg", quality=86, optimize=True)
    q = np.asarray(im.resize((320, 180), Image.LANCZOS), np.uint8) & 0xFC
    x = np.diff(q.astype(np.int16), axis=1, prepend=0).astype(np.uint8)
    with open(WALL / f"{name}.bin.gz", "wb") as f, gzip.GzipFile("", "wb", 9, f, mtime=0) as z:
        z.write((320).to_bytes(2, "big") + (180).to_bytes(2, "big") + x.tobytes())


def main():
    ART.mkdir(parents=True, exist_ok=True)
    for name, fn in (("carrier-wave", print_carrier), ("on-the-air", print_on_air), ("every-light", print_lights), ("the-long-way-home", print_ocean)):
        Image.fromarray(fn()).save(ART / f"{name}.jpg", quality=88, optimize=True, dpi=(200, 200))
        print(name, (ART / f"{name}.jpg").stat().st_size)
    wall("sunrise", print_on_air(2560, 1440, False))


if __name__ == "__main__":
    main()
