"""Places to listen: a satellite, a city walk, a snowy trail, a campfire and more. Each reacts to the music and to where the station is."""
from __future__ import annotations

import gzip
import json
import math
import random
import re
import subprocess
import zlib

import numpy as np
from scipy.ndimage import uniform_filter1d

from .audio import find_ffmpeg
from .geo import DATA, RAD, sun_position
from .gfx import SS, C, Px
from .radios import TAU, Radio, sky
from .term import fit, rgb


def seeded(cx, salt=""):
    return random.Random(zlib.crc32(((cx.place or "home") + salt).encode()))


_SPRITES = {}
DARK, SADDLE, GREY, SNOW, ICE = (43, 46, 57), (66, 69, 82), (122, 124, 136), (243, 245, 249), (118, 200, 255)


def husky(p, x, y, s=1.0, t=0.0, mode="run", light=1.0, face=1, phones=False, beat=0.0, blink=False):
    """Shea. (x, y) is the ground under the middle, s the size, t the phase of the stride. mode: run, stand, lie, sit.
    Every pose is drawn once and kept."""
    n = {"run": 20, "stand": 1}.get(mode, 12)
    i = int(t / TAU * n) % n
    key = (mode, round(s * SS), i, phones, blink, round(beat * 2))
    if key not in _SPRITES:
        if len(_SPRITES) > 90:
            _SPRITES.clear()
        _SPRITES[key] = _shea(max(round(s * SS), 1) / SS, i * TAU / n, mode, phones, round(beat * 2) / 2, blink)
    img, m, ox, oy = _SPRITES[key]
    if face < 0:
        img, m, ox = img[:, ::-1], m[:, ::-1], img.shape[1] / SS - ox
    p.paste(img * (0.30 + 0.70 * light), x - ox, y - oy, m)


def _shea(s, t, mode, phones, beat, blink):
    p = Px(int(46 * s) + 3, int(16 * s) + 2, DARK)
    p.m = np.zeros(p.a.shape[:2], np.float32)
    ox, oy = p.w * 0.5, p.h - 1.6 * s
    Q = lambda pts: [(ox + a * s, oy + b * s) for a, b in pts]  # noqa: E731
    far = lambda c: tuple(v * 0.62 for v in c)  # noqa: E731

    def tuft(pts, c, sh=0.7):
        p.curve(Q(pts), c, shade=sh, soft=0.9 * s)

    breath = math.sin(t) * 0.12
    if mode in ("run", "stand"):
        run = mode == "run"
        bob = abs(math.sin(t)) * 0.8 * run
        A = 4.4 * run
        wag = math.sin(t) * 0.5 * run

        def leg(x0, y0, ph, hind, shade):
            sw, lift = math.sin(t + ph) * A, max(math.cos(t + ph), 0) * 2.4 * run
            fx, fy = x0 + sw + (0.6 if hind else 0.2), -0.75 - lift
            upper, lower = (DARK if hind else SADDLE), SNOW
            up, lo = (upper, lower) if not shade else (far(upper), far(lower))
            if hind:
                knee, hock = (x0 + 1.5 + sw * 0.30, y0 + 3.4 - bob), (x0 - 1.0 + sw * 0.72, -3.2 - lift * 1.0)
                p.limb(Q([(x0, y0 - bob), knee, hock]), [5.4 * s, 3.3 * s, 1.7 * s], up, lo if shade else GREY, shade=0.6)
                p.limb(Q([hock, (fx, fy)]), [1.7 * s, 1.45 * s], lo, shade=0.4)
            else:
                elbow = (x0 - 0.2 + sw * 0.38, y0 + 4.3 - bob - lift * 0.35)
                p.limb(Q([(x0, y0 - bob), elbow]), [4.0 * s, 2.2 * s], up, lo if shade else GREY, shade=0.6)
                p.limb(Q([elbow, (elbow[0] * 0.4 + fx * 0.6 - 0.2, (elbow[1] + fy) / 2 - lift * 0.2), (fx, fy)]), [2.2 * s, 1.6 * s, 1.5 * s], lo, shade=0.4)
            p.limb(Q([(fx - 0.2, fy + 0.1), (fx + 1.2, fy + 0.2)]), [1.5 * s, 1.15 * s], lo, shade=0.5)

        leg(-6.4, -9.2, math.pi * 1.02, True, True)
        leg(5.4, -8.6, math.pi * 0.05, False, True)
        tail = [(-9.4, -11.6 - bob), (-11.6, -14.0 - bob), (-11.4 + wag, -17.4 - bob), (-8.6 + wag, -19.0 - bob), (-5.6 + wag, -17.6 - bob)]   # the plume, curled over the back
        p.limb(Q(tail), [2.4 * s, 3.9 * s, 4.7 * s, 4.4 * s, 1.7 * s], DARK, SADDLE, shade=1.0, soft=s)
        p.limb(Q([(a * 0.97 - 0.1, b + 1.1) for a, b in tail[2:]] + [(-4.7 + wag, -16.4 - bob)]), [1.2 * s, 2.7 * s, 2.6 * s, 0.8 * s], SNOW, shade=0.7, soft=s)
        up = [(-10.2, -10.6), (-8.6, -12.6), (-3.8, -13.5), (1.6, -13.2), (5.0, -14.4), (7.4, -17.2), (10.8, -16.4), (11.4, -12.2), (9.6, -7.6), (5.4, -6.0), (0, -6.7), (-4.8, -7.7), (-8.8, -7.0)]
        p.curve(Q([(a, b - bob) for a, b in up]), DARK, GREY, shade=0.9, soft=1.2 * s)
        p.curve(Q([(a, b - bob) for a, b in ((-7.8, -12.3), (-3.6, -13.2), (1.6, -12.9), (4.8, -13.6), (3.6, -11.4), (-2, -11.0), (-7, -10.8))]), DARK, alpha=0.75)
        p.curve(Q([(a, b - bob) for a, b in ((10.7, -14.6), (11.6, -12.0), (10.0, -7.6), (5.6, -5.9), (0, -6.5), (-4.6, -7.5), (-2.6, -8.8), (2.4, -8.5), (6.4, -10.2), (8.4, -13.2))]), SNOW, (214, 219, 230), shade=0.8, soft=s)
        leg(-7.2, -9.4, 0.0, True, False)
        leg(6.2, -8.8, math.pi * 1.0, False, False)
        hx, hy, tilt = 11.2, -17.6 - bob + math.sin(t * 2) * 0.25 * run, 0.0
    elif mode == "lie":
        p.limb(Q([(-8.6, -2.0), (-12.6, -2.9), (-15.6, -1.9), (-15.4, -0.9)]), [2.4 * s, 3.4 * s, 3.2 * s, 1.4 * s], DARK, SADDLE, shade=0.8, soft=s)
        p.limb(Q([(-13.8, -1.6), (-16.2, -1.2)]), [1.6 * s, 1.6 * s], SNOW, shade=0.5)
        b = breath * 2
        p.curve(Q([(-10.6, -2.6), (-9.6, -6.2 - b), (-5.0, -8.0 - b), (0.6, -7.6 - b), (4.8, -8.2), (8.0, -6.8), (8.8, -2.6), (4.0, -0.5), (-4.0, -0.4), (-9.6, -0.5)]), DARK, GREY, shade=0.9, soft=1.3 * s)
        p.curve(Q([(-10.0, -1.6), (-8.2, -5.0), (-4.6, -4.6), (-3.0, -1.6), (-4.2, -0.2), (-8.6, -0.1)]), SADDLE, GREY, shade=0.9, soft=s)
        p.curve(Q([(2.0, -2.0), (5.0, -4.6), (8.6, -4.8), (9.0, -1.6), (5.0, -0.4)]), SNOW, shade=0.7, soft=s)
        p.limb(Q([(-6.0, -0.9), (-2.4, -0.8)]), [1.7 * s, 1.5 * s], SNOW, shade=0.5)
        p.limb(Q([(5.0, -1.3), (10.0, -1.0), (13.2, -0.9)]), [2.5 * s, 1.9 * s, 1.7 * s], SNOW, shade=0.5)
        hx, hy, tilt = 9.6, -5.4 + breath, 0.10
    else:                                                                    # sitting up straight
        p.limb(Q([(-6.0, -1.3), (-9.6, -1.5), (-11.8, -3.0)]), [2.6 * s, 3.4 * s, 1.6 * s], DARK, GREY, shade=0.8, soft=s)
        p.limb(Q([(-10.4, -2.0), (-12.0, -3.4)]), [1.8 * s, 1.1 * s], SNOW, shade=0.5)
        p.curve(Q([(-6.8, -1.0), (-7.4, -4.8), (-5.6, -9.0), (-2.6, -13.2), (-0.6, -16.8), (3.8, -17.0), (5.0, -13.4), (4.6, -8.0), (3.6, -2.4), (0.4, -0.4), (-4.0, -0.2)]), DARK, GREY, shade=0.9, soft=1.3 * s)
        p.curve(Q([(-6.4, -1.2), (-6.4, -4.6), (-3.4, -6.4), (-0.6, -4.8), (-0.4, -1.4), (-3.0, -0.2)]), SADDLE, GREY, shade=1.0, soft=s)
        p.limb(Q([(-3.8, -0.8), (0.6, -0.7)]), [1.9 * s, 1.6 * s], SNOW, shade=0.5)
        p.limb(Q([(1.4, -8.0), (1.2, -4.0), (1.6, -0.9), (2.4, -0.7)]), [2.6 * s, 1.8 * s, 1.6 * s, 1.5 * s], far(SNOW), shade=0.4)
        b = breath * 1.5
        p.curve(Q([(1.0, -14.6), (4.6, -15.0), (5.7 + b, -12.0), (5.0 + b, -8.4), (3.2, -6.2), (1.2, -8.0), (0.4, -11.6)]), SNOW, (218, 222, 232), shade=0.9, soft=s)
        for q in range(4):                                                     # a few licks of chest fur
            p.limb(Q([(1.8 + q * 0.8, -12.6 + q * 0.9), (2.0 + q * 0.8, -10.8 + q * 0.9)]), [0.34 * s, 0.1 * s], (188, 194, 208), alpha=0.8)
        p.limb(Q([(3.0, -8.4), (3.2, -4.4), (3.0, -0.9), (4.0, -0.7)]), [2.9 * s, 2.0 * s, 1.7 * s, 1.6 * s], SNOW, shade=0.5)
        hx, hy, tilt = 3.4, -18.4 + beat * 0.5, 0.0

    ct, st = math.cos(tilt), math.sin(tilt)
    F = lambda pts: Q([(hx + a * ct - b * st, hy + a * st + b * ct) for a, b in pts])  # noqa: E731
    hollow = (214, 168, 164)
    p.curve(F([(0.6, -1.8), (1.4, -4.4), (2.2, -6.0), (3.0, -4.2), (3.4, -1.6)]), far(DARK), shade=0.4)                 # far ear
    p.curve(F([(-2.9, 1.8), (-3.1, -0.6), (-1.9, -2.6), (0.6, -3.3), (2.8, -2.5), (4.0, -1.2), (4.4, 0.6), (2.0, 2.8), (-0.8, 3.4)]), DARK, SADDLE, shade=0.8, soft=0.9 * s)
    p.curve(F([(-1.5, 3.0), (-1.7, 0.6), (-0.6, -0.5), (0.9, -0.2), (1.9, -1.7), (3.1, -1.4), (3.9, -0.5), (6.2, 0.3), (7.9, 0.7), (8.4, 1.5), (7.8, 2.5), (5.2, 2.9), (3.0, 3.6), (0.4, 4.2)]), SNOW, (222, 226, 235), shade=0.8, soft=0.8 * s)
    p.curve(F([(2.6, -2.2), (4.2, -0.9), (6.8, 0.1), (7.6, 0.6), (6.4, 0.75), (4.0, 0.2), (2.6, -0.9)]), GREY, (170, 172, 182), alpha=0.75)        # the stripe down the muzzle
    p.curve(F([(-2.6, -1.6), (-2.3, -4.6), (-1.6, -6.9), (-0.4, -5.2), (0.9, -2.5), (-0.8, -1.6)]), DARK, shade=0.6, soft=0.5 * s)      # near ear
    p.curve(F([(-1.7, -2.3), (-1.7, -4.3), (-1.35, -5.5), (-0.5, -4.2), (0.1, -2.6)]), hollow, (150, 112, 112))
    p.curve(F([(7.4, 0.35), (8.5, 0.35), (8.9, 0.95), (8.3, 1.6), (7.6, 1.35)]), (20, 20, 25), shade=0.5)                  # nose
    p.limb(F([(7.9, 1.7), (7.0, 2.35), (5.4, 2.2), (4.3, 1.95)]), [0.22 * s, 0.34 * s, 0.3 * s, 0.1 * s], (70, 62, 70))      # half a smile
    if mode == "run" and math.sin(t) > -0.3:
        p.curve(F([(5.0, 2.2), (6.4, 2.3), (6.5, 3.6), (5.7, 4.3), (5.1, 3.4)]), (238, 124, 136), (206, 92, 108))
    e = F([(2.75, 0.05)])[0]
    if blink or mode == "lie" and t > 4.5:
        p.limb(F([(1.9, 0.1), (2.7, 0.35), (3.6, 0.2)]), [0.2 * s, 0.32 * s, 0.2 * s], (28, 28, 34))
    else:
        p.curve(F([(1.75, 0.15), (2.45, -0.72), (3.25, -0.62), (3.8, 0.2), (3.0, 0.78), (2.2, 0.72)]), (22, 23, 30))
        p.disc(e[0], e[1], 0.58 * s, (150, 214, 255), (206, 238, 255))
        p.ring(e[0], e[1], 0.55 * s, 0.12 * s, (58, 120, 176), alpha=0.8)
        p.disc(e[0] + 0.04 * s, e[1], 0.25 * s, (8, 12, 22))
        p.curve(F([(1.6, 0.05), (2.4, -0.95), (3.4, -0.80), (4.0, 0.15), (3.1, -0.28), (2.4, -0.30)]), (22, 23, 30))         # a soft upper lid
        p.disc(e[0] + 0.22 * s, e[1] - 0.12 * s, 0.13 * s, (255, 255, 255))
    if phones:
        p.limb(F([(-1.5, 1.2), (-1.9, -1.6), (-0.6, -4.3), (1.0, -4.4)]), [0.8 * s, 0.8 * s, 0.8 * s, 0.6 * s], (206, 210, 220), (120, 124, 136), shade=0.5)
        c = F([(-1.4, 1.5)])[0]
        p.disc(c[0], c[1], 2.0 * s, (238, 78, 66), (140, 28, 30), bevel=True)
        p.disc(c[0], c[1], 1.05 * s, (255, 222, 170), (214, 150, 96), bevel=True)
    rng = np.random.default_rng(4)                                               # fur: fine streaks that lie along the coat
    fur = uniform_filter1d(rng.normal(0, 1, p.m.shape).astype(np.float32), max(int(1.3 * s * SS), 2), axis=1)
    fur = uniform_filter1d(fur, max(int(0.16 * s * SS), 1), axis=0)
    p.a = np.clip(p.a * (1 + fur / (fur.std() + 1e-6) * 0.055)[..., None], 0, 255)
    return p.a, p.m, ox, oy


def stars(p, cx, h, n=None, seed=9, k=1.0):
    rng = np.random.default_rng(seed)
    n = n or int(p.w * h / 16)
    x, y, z = rng.random(n) * p.w, rng.random(n) ** 1.2 * h, rng.random(n)
    p.dots(x, y, (196, 206, 230), (0.25 + 0.75 * z ** 3) * (0.7 + 0.3 * np.sin(cx.t * (1 + 2 * z) + z * 60)) * k)


def aurora(p, cx, base, height, k=1.0):
    """Curtains of light whose folds are the spectrum."""
    xs = p.cols
    for j, (col, sp) in enumerate((((40, 220, 130), 0.06), ((70, 150, 255), 0.045), ((180, 80, 240), 0.035))):
        v = np.interp(xs / p.w * (len(cx.lvl) - 1), np.arange(len(cx.lvl)), np.convolve(cx.lvl, np.ones(9) / 9, "same")) if cx.on else np.zeros(len(xs))
        y = base - height * (0.10 * j) + height * 0.16 * np.sin(xs * sp + cx.t * (0.25 + 0.1 * j) + j * 2) + height * 0.06 * np.sin(xs * sp * 2.7 - cx.t * 0.4)
        ray = 0.55 + 0.45 * np.sin(xs * 0.55 + 3 * np.sin(xs * 0.07 + cx.t * 0.3)) ** 2
        ln = height * (0.35 + 0.75 * v)
        yy = (np.arange(0, int(base + height * 0.4) * SS)[:, None] + 0.5) / SS
        d = y[None, :] - yy
        a = np.where(d > 0, np.exp(-d / np.maximum(ln, 1)[None, :]), np.exp(d * 1.2)) * ray[None, :] * (0.22 + 0.55 * v[None, :]) * k
        p.a[: len(yy)] += a[..., None] * C(col)


def pine(p, x, y, h, c, snow=None):
    p.rect(x - h * 0.04, y - h * 0.15, x + h * 0.04, y, C(c) * 0.6)
    for i in range(4):
        b, w = y - h * (0.10 + 0.21 * i), h * (0.27 - 0.055 * i)
        p.poly([(x - w, b), (x, b - h * 0.36), (x + w, b)], C(c) * (0.8 + 0.1 * i))
        if snow is not None:
            p.poly([(x - w * 0.62, b - h * 0.11), (x, b - h * 0.36), (x + w * 0.2, b - h * 0.20)], snow, alpha=0.85)


def outside(p, cx, x0=0, y0=0, x1=None, y1=None):
    """If it is raining or snowing where the station is, it does so here too."""
    from .weather import FOG, RAIN, SNOW
    k = getattr(cx, "sky", -1)
    x1, y1 = x1 or p.w, y1 or p.h
    w, h = x1 - x0, y1 - y0
    if k in RAIN or k in SNOW:
        n = int(w * h / (30 if k in (65, 75, 82, 86, 95, 96, 99) else 55))
        r = np.random.default_rng(11)
        a, b, z = r.random(n), r.random(n), r.random(n)
        if k in SNOW:
            p.dots(x0 + (a * w + 3 * np.sin(cx.t * .7 + z * 30)) % w, y0 + (b * h + cx.t * (4 + 9 * z)) % h, (225, 233, 250), .35 + .6 * z)
        else:
            for q, v, f in zip((a * w - cx.t * 7) % w, (b * h + cx.t * (60 + 50 * z)) % h, z):
                p.line(x0 + q, y0 + v, x0 + q - .5 - .4 * f, min(y0 + v + 2.5 + 2 * f, y1), (170, 190, 220), .22, .22 + .3 * f)
            if k >= 95 and math.sin(cx.t * 1.7) * math.sin(cx.t * 0.53) > .93:
                p.a *= 1.8
    elif k in FOG:
        p.rect(x0, y0 + h * .3, x1, y1, (150, 158, 170), alpha=.28)


def caption(cx, y, dim=False):
    """Station, song and place in the middle of the picture."""
    if not cx.on:
        cx.text(cx.w / 2, y, "pick a station", rgb(210, 214, 220), center=True)
        return
    cx.text(cx.w / 2, y, fit(cx.name, cx.w - 8, pad=False), rgb(255, 255, 255), center=True, bold=True)
    if cx.title:
        cx.text(cx.w / 2, y + 2, fit(cx.title, cx.w - 8, pad=False), rgb(206, 214, 226), center=True)
    if not dim:
        cx.text(cx.w / 2, y + 4, fit(f"{cx.place}   {cx.clock}", cx.w - 8, pad=False), rgb(150, 160, 176), center=True)


# ---- Shea ---------------------------------------------------------------------------------------------------------------------
_album = {}
PHOTOS = 7


def album(i=0):
    """Photo number i as an array: the sharp one through ffmpeg, or the small one that needs nothing."""
    i %= PHOTOS
    if i not in _album:
        got, ff = None, find_ffmpeg()
        if ff and SS > 2:
            try:
                r = subprocess.run([ff, "-nostdin", "-v", "error", "-i", str(DATA / "shea" / f"{i}.jpg"), "-f", "image2pipe", "-c:v", "ppm", "-"], capture_output=True, timeout=10).stdout
                m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", r)
                got = np.frombuffer(r, np.uint8, offset=m.end()).reshape(int(m[2]), int(m[1]), 3).astype(np.float32)
            except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
                got = None
        _album[i] = got if got is not None else _small(i)
    return _album[i]


def _small(i):
    b = gzip.decompress((DATA / "shea.bin.gz").read_bytes())
    n = int.from_bytes(b[:4], "big")
    meta, off = json.loads(b[4:4 + n]), 4 + n
    for _, w, h in meta[:i]:
        off += w * h * 3
    _, w, h = meta[i]
    return np.cumsum(np.frombuffer(b, np.uint8, w * h * 3, off).reshape(h, w, 3), axis=1, dtype=np.uint8).astype(np.float32)


def photo(p, img, zoom=1.0, px=0.5, py=0.4, dim=1.0):
    """Fill the picture with a photo, cropped to fit, zoomed and panned."""
    H, W = p.a.shape[:2]
    h, w = img.shape[:2]
    k = min(w / W, h / H) / zoom
    x = (w - W * k) * px + (np.arange(W) + 0.5) * k
    y = (h - H * k) * py + (np.arange(H) + 0.5) * k
    if k > 1.05:                                                    # shrinking: average a few samples, no shimmer
        out = sum(img[np.clip(y + a * k, 0, h - 1).astype(int)][:, np.clip(x + b * k, 0, w - 1).astype(int)] for a in (-.25, .25) for b in (-.25, .25)) / 4
    else:
        xi, yi = np.clip(x - 0.5, 0, w - 1.001), np.clip(y - 0.5, 0, h - 1.001)
        x0, y0 = xi.astype(int), yi.astype(int)
        fx, fy = (xi - x0)[None, :, None], (yi - y0)[:, None, None]
        a, b = img[y0], img[y0 + 1]
        out = (a[:, x0] * (1 - fx) + a[:, x0 + 1] * fx) * (1 - fy) + (b[:, x0] * (1 - fx) + b[:, x0 + 1] * fx) * fy
    p.a[:] = out * dim


class Shea(Radio):
    """The dog this radio is named after."""
    name = "Shea"

    def __init__(self):
        super().__init__()
        self.i, self.age, self.p = 0, 0.0, None

    def poke(self, what):
        self.age = 99

    def draw(self, cx):
        self.age += cx.dt
        if self.age > 14:
            self.i, self.age = (self.i + 1) % PHOTOS, 0.0
        p = Px(cx.w, cx.h)
        f = self.age / 14
        photo(p, album(self.i), 1.0 + 0.10 * f, 0.5 + 0.12 * math.sin(self.i * 2.1) * f, 0.35 + 0.1 * f)
        if self.age < 1.2 and self.p is not None and self.p.shape == p.a.shape:
            p.a += (self.p - p.a) * (1 - self.age / 1.2)
        elif self.age > 12:
            self.p = p.a.copy()
        h = p.h
        yy = np.linspace(0, 1, h * SS)[:, None, None]
        p.a *= 1 - 0.75 * np.clip((yy - 0.72) / 0.28, 0, 1)
        if cx.on:                                                    # the music as a soft line of light at the bottom
            n = cx.w
            v = np.interp(np.linspace(0, len(cx.lvl) - 1, n), np.arange(len(cx.lvl)), cx.lvl)
            for i in range(n):
                p.rect(i + 0.15, h - 1 - v[i] * h * 0.16, i + 0.85, h, (150, 210, 255), (60, 110, 190), alpha=0.75)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        cx.text(2, 1, "Shea", rgb(255, 255, 255), bold=True)
        caption(cx, h - 8, dim=True)
        cx.click(0, 0, cx.w, h, "photo")


class Splash(Radio):
    """The first thing you see."""

    def draw(self, cx):
        p = Px(cx.w, cx.h)
        left, h = cx.left, p.h
        photo(p, album(0), 1.0 + 0.05 * (2.2 - left), 0.5, 0.3, max(min((2.3 - left) * 2.5, 1, left * 3 + 0.15), 0))
        p.rect(0, h * 0.80, cx.w, h, (0, 0, 0), alpha=0.62)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        cx.text(cx.w / 2, h * 0.86, "S H E A r a d i o", rgb(255, 255, 255), center=True, bold=True)
        cx.text(cx.w / 2, h * 0.86 + 3, "All the world, on one dial", rgb(150, 206, 250), center=True)


# ---- In orbit ---------------------------------------------------------------------------------------------------------------------
class Satellite(Radio):
    name = "Satellite"
    world = None                                                       # set by the interface

    def __init__(self):
        super().__init__()
        self.lat, self.lon, self.age, self.earth, self.k = 20.0, 0.0, 9.0, None, None
        self.rings = []

    def planet(self, w, h):
        """The Earth filling the lower half: real coastlines, real daylight, real city lights."""
        W, H = w * SS, h * SS
        R, cx, cy = w * 0.80, w / 2, h * 0.52 + w * 0.80
        X, Y = np.meshgrid((np.arange(W) + 0.5) / SS, (np.arange(H) + 0.5) / SS)
        dx, dy = (X - cx) / R, (cy - Y) / R
        q = dx * dx + dy * dy
        z = np.sqrt(np.clip(1 - q, 0, None))
        la, lo = (self.lat - 42) * RAD, self.lon * RAD                       # tip the ball so the station sits near the horizon
        f = np.array((math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)))
        r = np.array((math.cos(lo), 0, -math.sin(lo)))
        u = np.cross(f, r)
        v = dx[..., None] * r + dy[..., None] * u + z[..., None] * f
        lat, lon = np.arcsin(np.clip(v[..., 1], -1, 1)), np.arctan2(v[..., 0], v[..., 2])
        g = self.world.grid
        gy = np.clip(((0.5 - lat / math.pi) * self.world.gh).astype(int), 0, self.world.gh - 1)
        gx = ((lon / TAU + 0.5) * self.world.gw).astype(int) % self.world.gw
        land = g[gy, gx] > 0
        sl, so = sun_position()
        s = np.array((math.cos(sl * RAD) * math.sin(so * RAD), math.sin(sl * RAD), math.cos(sl * RAD) * math.cos(so * RAD)))
        day = np.clip((v @ s) * 3.5 + 0.35, 0, 1)[..., None]
        ice = np.clip((np.abs(lat) / RAD - 62) / 14, 0, 1)[..., None]
        dry = np.clip(1 - np.abs(np.abs(lat) / RAD - 24) / 13, 0, 1)[..., None]
        ground = C((66, 110, 58)) * (1 - dry) + C((176, 146, 92)) * dry
        ground = ground * (1 - ice) + C((232, 238, 244)) * ice
        sea = C((18, 62, 124)) * (1 - ice * 0.6) + C((190, 210, 224)) * ice * 0.6
        rgb_ = np.where(land[..., None], ground, sea)
        cloud = np.clip(np.sin(lat * 9 + 2 * np.sin(lon * 5)) * np.sin(lon * 7 + 3 * np.sin(lat * 6)) * 1.6 - 0.55, 0, 0.7)[..., None]
        rgb_ = rgb_ * (1 - cloud) + 236 * cloud
        night = np.where(land[..., None], C((10, 14, 24)), C((3, 7, 20)))
        img = rgb_ * day + night * (1 - day)
        rim = np.clip(1 - z * 3.2, 0, 1)[..., None]
        img = img + C((90, 160, 255)) * rim * (0.12 + 0.75 * day)
        disc = (q < 1)[..., None]
        out = np.exp(-np.clip(np.sqrt(q) - 1, 0, None) * 38)[..., None] * C((80, 150, 255)) * (0.25 + 0.6 * np.clip(day, 0.15, 1))
        img = np.where(disc, img, out)
        n = 1500                                                              # cities after dark
        cla, clo = self.world.city_lat[:n] * RAD, self.world.city_lon[:n] * RAD
        cv = np.stack((np.cos(cla) * np.sin(clo), np.sin(cla), np.cos(cla) * np.cos(clo)), 1)
        dark = np.clip(0.5 - (cv @ s) * 4, 0, 1)
        vis = (cv @ f > 0.05) & (dark > 0)
        ix, iy = ((cx + cv @ r * R) * SS).astype(int), ((cy - cv @ u * R) * SS).astype(int)
        vis &= (ix >= 0) & (ix < W) & (iy >= 0) & (iy < H)
        np.add.at(img, (iy[vis], ix[vis]), C((255, 190, 100)) * dark[vis][:, None] * 0.9)
        me = np.array((math.cos(self.lat * RAD) * math.sin(lo), math.sin(self.lat * RAD), math.cos(self.lat * RAD) * math.cos(lo)))
        self.spot = (cx + me @ r * R, cy - me @ u * R)
        return img.astype(np.float32), disc[..., 0]

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        if cx.station is not None and cx.station.lat is not None:
            self.lat += (cx.station.lat - self.lat) * min(cx.dt * 1.5, 1)
            self.lon += ((cx.station.lon - self.lon + 180) % 360 - 180) * min(cx.dt * 1.5, 1)
            off = abs(cx.station.lat - self.lat) + abs((cx.station.lon - self.lon + 180) % 360 - 180)
        else:
            self.lon, off = self.lon + cx.dt * 3, 1
        self.age += cx.dt
        if self.earth is None or self.k != (w, h) or self.age > (0.12 if off > 0.3 else 20):
            self.earth, self.k, self.age = self.planet(w, h), (w, h), 0.0
        p = Px(cx.w, cx.h, (3, 4, 12))
        stars(p, cx, h * 0.8, seed=4)
        img, disc = self.earth
        p.a = np.where(disc[..., None], img, p.a + img)
        sx, sy = self.spot
        x, y = w * 0.5 + math.sin(cx.t * 0.17) * w * 0.05, h * 0.24 + math.sin(cx.t * 0.31) * 1.2
        if cx.on:
            if cx.beat > 0.95 and (not self.rings or self.rings[-1] > 0.12):
                self.rings.append(0.0)
            self.rings = [a + cx.dt * 0.9 for a in self.rings if a + cx.dt * 0.9 < 1]
            for a in self.rings:                                              # the signal going up
                px, py = sx + (x - sx) * a, sy + (y + 5 - sy) * a
                p.ring(px, py + 3, 3 + 5 * (1 - a), 0.8, (150, 230, 255), alpha=0.9 * (1 - a * 0.6), a0=math.pi * 1.2, a1=math.pi * 1.8)
            p.line(sx, sy, x, y + 5, (90, 190, 255), 0.6, 0.20 + 0.3 * cx.bass)
            p.glow(sx, sy, 5 + 6 * cx.bass, (255, 150, 90), 0.9)
            p.disc(sx, sy, 1.0, (255, 236, 200))
        s, tilt = max(min(w / 100, h / 64), 0.6), math.sin(cx.t * 0.23) * 0.10
        ca, sa = math.cos(tilt), math.sin(tilt)
        P = lambda a, b: (x + (a * ca - b * sa) * s, y + (a * sa + b * ca) * s)  # noqa: E731
        for d in (-1, 1):                                                     # solar panels
            p.path([P(3 * d, 0), P(7 * d, 0)], (170, 176, 186), 0.9 * s)
            p.poly([P(7 * d, -4.2), P(25 * d, -4.2), P(25 * d, 4.2), P(7 * d, 4.2)], (52, 82, 170), (20, 34, 92))
            for i in range(1, 6):
                a = (7 + 3 * i) * d
                p.path([P(a, -4.2), P(a, 4.2)], (130, 160, 224), 0.35 * s, 0.8)
            p.path([P(7 * d, 0), P(25 * d, 0)], (130, 160, 224), 0.35 * s, 0.8)
            g = (cx.t * 0.12 + 0.3 * d) % 1.6
            if g < 1:
                p.path([P((7 + 18 * g) * d, -4), P((7 + 18 * g) * d - 1.5, 4)], (220, 236, 255), 1.0 * s, 0.35)
        p.poly([P(-3.6, -5), P(3.6, -5), P(3.6, 5), P(-3.6, 5)], (246, 206, 110), (150, 96, 34))
        p.path([P(-3.6, -1.6), P(3.6, -1.2)], (255, 240, 190), 0.5 * s, 0.8)
        p.path([P(-3.6, 2), P(3.6, 2.4)], (110, 70, 26), 0.5 * s, 0.8)
        a, b = P(0, 7.4)
        p.disc(a, b, 4.2 * s, (236, 240, 246), (130, 138, 150), sy=.5)
        p.disc(a, b + 0.3 * s, 3.0 * s, (120, 128, 142), (206, 212, 222), sy=.42)
        p.path([P(0, 7), P(0, 10.6)], (200, 206, 214), 0.6 * s)
        p.path([P(0, -5), P(0, -9)], (190, 196, 204), 0.5 * s)
        a, b = P(0, -9.4)
        if cx.t % 1.2 < 0.25:
            p.glow(a, b, 4 * s, (255, 60, 50), 1.0)
        p.disc(a, b, 0.8 * s, (255, 90, 80))
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        caption(cx, h - 8)
        if cx.w > 70:
            cx.text(2, 1, "ALT 35,786 km", rgb(130, 170, 210))
            cx.text(2, 3, f"FOOTPRINT {self.lat:+.1f} {self.lon:+.1f}", rgb(90, 124, 160))


# ---- Walking through the city ----------------------------------------------------------------------------------------------------------
class CityWalk(Radio):
    name, speaker = "City walk", "Boombox"
    SIGNS = ("DINER", "RECORDS", "HOTEL", "JAZZ", "LIQUOR", "PAWN", "CAFE", "ARCADE", "BOOKS", "CINEMA", "NOODLES", "BAR", "TAPES", "PIZZA")

    def __init__(self):
        super().__init__()
        self.x = 0.0

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = Px(cx.w, cx.h)
        go = (6 + 10 * cx.bass) if cx.on else 1.5
        self.x += cx.dt * go
        t0, h0 = sky(cx.sun)
        lit = min(max((cx.sun + 8) / 20, 0), 1)
        ground = h * 0.80
        p.rect(0, 0, w, ground, t0, h0)
        if cx.sun < -4:
            stars(p, cx, h * 0.4, k=0.7)
            p.disc(w * 0.82, h * 0.13, h * 0.055, (244, 240, 220))
        elif cx.sun < 45:
            p.glow(w * 0.3, h * 0.5 - cx.sun * h / 100, h * 0.5, (255, 180, 100), 0.4)
            p.disc(w * 0.3, h * 0.5 - cx.sun * h / 100, h * 0.05, (255, 244, 210))
        tall = 0.55 + 0.45 * min(math.log10(max(cx.pop, 2e4) / 2e4) / 2.7, 1)
        for depth, sp, lo, hi, col in ((0, .10, .34, .62, 0.55), (1, .28, .26, .50, 0.34)):              # two rows of towers
            c = (C(h0) * 0.55 + C((24, 28, 48)) * 0.6) * col + C((16, 18, 30)) * (0.5 + 0.5 * lit)
            step = 13 if depth else 9
            o = self.x * sp
            for i in range(int(o // step) - 1, int((o + w) // step) + 2):
                r = random.Random(i * 7919 + depth * 31 + zlib.crc32((cx.place or "").encode()) % 1000)
                bw, bh = step * r.uniform(.8, 1.15), h * r.uniform(lo, hi) * tall
                x = i * step - o
                p.rect(x, ground - bh, x + bw, ground, c * r.uniform(.85, 1.15))
                if r.random() < .3:
                    p.line(x + bw / 2, ground - bh, x + bw / 2, ground - bh - 5, c, .5)
                if lit < .7:
                    n = int(bw * bh / 7)
                    wx, wy = [], []
                    for _ in range(n):
                        if r.random() < .5:
                            wx.append(x + 1 + int(r.random() * (bw - 2)))
                            wy.append(ground - bh + 1.5 + 1.5 * int(r.random() * (bh - 3) / 1.5))
                    if wx:
                        p.dots(wx, wy, (240, 196, 110), (1 - lit) * (.75 if depth else .45))
        shop, o = 26, self.x * 1.0                                                                       # shop fronts at street level
        top = ground - h * .25
        labels = []
        for i in range(int(o // shop) - 1, int((o + w) // shop) + 2):
            r = random.Random(i * 104729)
            x = i * shop - o
            wall = C(r.choice(((120, 60, 52), (70, 84, 110), (110, 98, 74), (66, 92, 80), (104, 72, 104)))) * (.35 + .55 * lit)
            p.rect(x, top, x + shop, ground, wall, wall * .7)
            p.rect(x, top, x + shop, top + 1, wall * 1.4)
            glass = C((255, 214, 140)) * (1 - .45 * lit) + C((120, 150, 170)) * .35 * lit
            p.rect(x + 2, ground - h * .135, x + 15, ground - 1.5, glass, glass * .6)
            p.rect(x + 18, ground - h * .145, x + 23.5, ground, wall * .45)
            aw = C(r.choice(((210, 60, 50), (40, 120, 150), (60, 140, 80), (220, 160, 50)))) * (.45 + .55 * lit)
            for j in range(7):
                p.rect(x + 1.2 + j * 2.1, ground - h * .165, x + 3.3 + j * 2.1, ground - h * .125, aw if j % 2 else C((236, 230, 214)) * (.45 + .55 * lit))
            neon = C(r.choice(((255, 70, 120), (80, 220, 255), (255, 180, 60), (120, 255, 140), (190, 120, 255))))
            on = 1 - lit * .5 if not (i % 5 == 0 and math.sin(cx.t * 23 + i) > .7) else .3
            p.glow(x + 9, ground - h * .20, 13, neon, .38 * on * (1 - .7 * lit))
            labels.append((x + 9, ground - h * .205, self.SIGNS[i % len(self.SIGNS)], neon * (.5 + .5 * on)))
        p.rect(0, ground, w, h, C((92, 92, 100)) * (.35 + .6 * lit), C((52, 52, 60)) * (.35 + .6 * lit))
        p.rect(0, ground, w, ground + .8, C((150, 150, 156)) * (.4 + .6 * lit))
        for i in range(int(o // 12), int((o + w) // 12) + 2):
            p.line(i * 12 - o, ground + .8, i * 12 - o - 5, h, C((60, 60, 68)) * (.35 + .6 * lit), .5)
        for i in range(int(o // 58) - 1, int((o + w) // 58) + 2):                                          # street lamps
            x = i * 58 - o + 10
            p.line(x, ground + 2, x, ground - h * .36, (34, 36, 42), 1.0)
            p.line(x, ground - h * .36, x + 5, ground - h * .37, (34, 36, 42), .9)
            if lit < .6:
                p.poly([(x + 4, ground - h * .36), (x + 6, ground - h * .36), (x + 15, ground + 5), (x - 5, ground + 5)], (255, 220, 150), alpha=.13 * (1 - lit))
                p.glow(x + 5, ground - h * .36, 7, (255, 210, 130), .9)
                p.disc(x + 5, ground - h * .36, 1.1, (255, 246, 214))
        s = h / 72
        L = .80 + .20 * lit
        gy = ground + h * .085
        for q, r in ((w * .50, 9), (w * .50 + 23 * s, 12)):
            p.disc(q, gy + 1.0, r * s, (0, 0, 0), alpha=.35, sy=.10)
        self.walker(p, w * .50, gy, s * 1.15, self.x * .42, cx, L)
        husky(p, w * .50 + 23 * s, gy + .6, s * .95, self.x * .84, "run", L)
        p.limb([(w * .50 + 5.2 * s, gy - 15.5 * s), (w * .50 + 16 * s, gy - 9.5 * s), (w * .50 + 30.5 * s, gy - 13.4 * s)], [.45, .45, .45], (224, 64, 58))   # the leash
        outside(p, cx)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        for x, y, t, col in labels:
            if 4 < x < w - len(t) / 2 - 2:
                cx.text(x, y, t, rgb(*np.clip(col, 0, 255)), center=True, bold=True)
        cx.text(w / 2, h - 5, fit(cx.name if cx.on else "pick a station", w - 6, pad=False), rgb(255, 255, 255), center=True, bold=True)
        cx.text(w / 2, h - 3, fit(cx.title or cx.place, w - 6, pad=False), rgb(200, 204, 214), center=True)

    @staticmethod
    def walker(p, x, y, s, t, cx, L):
        """Somebody with good taste and a big radio."""
        k = lambda c: C(c) * L  # noqa: E731
        jeans, coat, skin, shoe = k((64, 88, 146)), k((214, 80, 52)), k((172, 118, 86)), k((244, 244, 246))
        bob = abs(math.sin(t)) * .8 * s
        hip = (x, y - 13 * s - bob)
        for ph, c, sh in ((math.pi, jeans * .62, shoe * .7), (0, jeans, shoe)):
            sw = math.sin(t + ph)
            kx, ky = hip[0] + sw * 3.2 * s + .5 * s, hip[1] + 6.2 * s
            fx, fy = hip[0] + sw * 5.6 * s - max(-math.cos(t + ph), 0) * 1.6 * s, y - max(math.cos(t + ph), 0) * 2.2 * s
            p.limb([hip, (kx, ky), (fx, fy - 1 * s)], [4.2 * s, 3.3 * s, 2.7 * s], c, c * .8, shade=.7)
            p.curve([(fx - 1.3 * s, fy - 1.5 * s), (fx + .8 * s, fy - 1.5 * s), (fx + 3.0 * s, fy - .7 * s), (fx + 3.0 * s, fy + .2 * s), (fx - 1.4 * s, fy + .2 * s)], sh, sh * .7)
        sx, sy = x + .6 * s, hip[1] - 10.5 * s
        p.curve([(hip[0] - 3.4 * s, hip[1] + 1.2 * s), (hip[0] - 3.5 * s, hip[1] - 4 * s), (sx - 3.6 * s, sy + 1.2 * s), (sx - 1.6 * s, sy - 1.2 * s), (sx + 1.8 * s, sy - .9 * s),
                 (sx + 3.6 * s, sy + 2.2 * s), (hip[0] + 3.5 * s, hip[1] - 3 * s), (hip[0] + 3.3 * s, hip[1] + 1.2 * s)], coat, coat * .74, shade=1.0, soft=1.2 * s)
        p.limb([(hip[0] - 3 * s, hip[1] + .9 * s), (hip[0] + 3 * s, hip[1] + .9 * s)], [1.5 * s, 1.5 * s], coat * .62)
        a = math.sin(t) * 3.0 * s                                                                             # free arm holds the leash
        p.disc(sx + 5.4 * s, sy + 8.3 * s, 1.1 * s, skin)
        p.limb([(sx + .6 * s, sy + 1.6 * s), (sx + 2.2 * s + a * .4, sy + 6 * s), (sx + 4.9 * s, sy + 8 * s)], [3.2 * s, 2.7 * s, 2.1 * s], coat * .90, coat * .72, shade=.9)
        hx, hy = sx + 1.0 * s, sy - 4.4 * s + math.sin(t * 2) * .3 * s
        p.limb([(hx - .6 * s, hy + 2 * s), (sx, sy)], [2.4 * s, 2.8 * s], skin * .8)
        p.curve([(hx - 2.6 * s, hy - .6 * s), (hx, hy - 3 * s), (hx + 2.7 * s, hy - 1.4 * s), (hx + 3.3 * s, hy + .5 * s), (hx + 2.6 * s, hy + 2.6 * s), (hx, hy + 3 * s), (hx - 2.2 * s, hy + 1.8 * s)], skin, skin * .8, shade=.6)
        p.curve([(hx - 3.1 * s, hy + .8 * s), (hx - 3.2 * s, hy - 1.8 * s), (hx - .6 * s, hy - 3.9 * s), (hx + 2.6 * s, hy - 2.7 * s), (hx + 2.9 * s, hy - 1.3 * s), (hx - .6 * s, hy - 1.0 * s), (hx - 1.6 * s, hy + 1.2 * s)], k((46, 70, 126)), k((30, 44, 84)), shade=.8)
        p.limb([(hx + 1.6 * s, hy - 1.5 * s), (hx + 5.2 * s, hy - 1.0 * s)], [1.2 * s, .8 * s], k((38, 58, 108)))
        p.limb([(hx + 1.2 * s, hy - .1 * s), (hx + 3.2 * s, hy - .1 * s)], [1.3 * s, 1.1 * s], (16, 16, 22))
        p.limb([(hx + 1.6 * s, hy + 1.7 * s), (hx + 2.7 * s, hy + 1.5 * s)], [.3 * s, .3 * s], skin * .5)
        bx, by = sx - 4.6 * s, sy - 4.2 * s                                                                      # the box, on the far shoulder
        p.rect(bx - 6.4 * s, by - 3.8 * s, bx + 4.6 * s, by + 3.6 * s, k((206, 210, 218)), k((116, 120, 132)), r=.8 * s)
        p.rect(bx - 5.8 * s, by - 3.2 * s, bx + 4.0 * s, by - 1.7 * s, k((40, 46, 58)))
        for i in range(8):
            v = cx.lvl[i * 14] if cx.on else 0
            p.rect(bx - 5.4 * s + i * 1.16 * s, by - 1.9 * s - v * 1.2 * s, bx - 4.6 * s + i * 1.16 * s, by - 1.8 * s, (90, 255, 140))
        for q in (-3.7, 1.9):
            p.disc(bx + q * s, by + 1.0 * s, 2.1 * s, k((30, 30, 36)))
            p.disc(bx + q * s, by + 1.0 * s, (1.1 + .6 * cx.bass * cx.on) * s, k((150, 156, 168)))
        p.limb([(sx - 1 * s, sy + 1.4 * s), (bx + 3.6 * s, by + 5.6 * s), (bx + 1.0 * s, by + 4.2 * s)], [3.2 * s, 2.7 * s, 2.0 * s], coat, coat * .8, shade=.8)
        p.disc(bx + .6 * s, by + 3.7 * s, 1.1 * s, skin)
        p.line(bx + 4 * s, by - 3.6 * s, bx + 9 * s, by - 9 * s, k((220, 224, 230)), .5)
        if cx.on:                                                                                                  # music in the air
            for i in range(4):
                f = (cx.t * .35 + i / 4) % 1
                nx, ny = bx - 7 * s - f * 15 * s, by - 3 * s - f * 9 * s + math.sin(cx.t * 2 + i * 2) * 1.5
                c = C(((255, 120, 170), (120, 220, 255), (255, 210, 100), (160, 255, 160))[i])
                p.disc(nx, ny, 1.0 * s, c, alpha=1 - f, sy=.8)
                p.line(nx + .9 * s, ny, nx + .9 * s, ny - 3.2 * s, c, .5 * s, 1 - f)


# ---- Shea's trail ---------------------------------------------------------------------------------------------------------------------------
class Trail(Radio):
    name = "Shea's trail"

    def __init__(self):
        super().__init__()
        self.x = 0.0

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = Px(cx.w, cx.h)
        self.x += cx.dt * ((9 + 16 * cx.bass) if cx.on else 3)
        p.rect(0, 0, w, h * .7, (6, 9, 30), (30, 40, 84))
        stars(p, cx, h * .55, seed=7)
        aurora(p, cx, h * .36, h * .32)
        p.disc(w * .16, h * .14, h * .05, (246, 246, 232))
        p.glow(w * .16, h * .14, h * .2, (120, 130, 160), .5)
        xs = p.cols

        def hill(o, amp, f, base):
            q = xs + o
            return base - amp * (np.sin(q * f) + .5 * np.sin(q * f * 2.3 + 1) + .25 * np.sin(q * f * 5.1 + 2))
        p.ridge(hill(self.x * .05, h * .07, .035, h * .52), h, (58, 74, 122), (88, 106, 156))
        back = hill(self.x * .25, h * .025, .05, h * .62)
        for depth, sp, step, size, base, col in ((0, .25, 6.5, .15, back, (22, 46, 62)), (1, .6, 17, .30, None, (14, 34, 44))):
            o = self.x * sp
            if depth:
                mid = hill(o, h * .02, .045, h * .72)
                p.ridge(mid, h, (150, 170, 212), (120, 142, 190))
                base = mid
            else:
                p.ridge(base, h, (104, 126, 176), (120, 142, 190))
            for i in range(int(o // step) - 1, int((o + w) // step) + 2):
                r = random.Random(i * 31 + depth)
                x = i * step - o + r.uniform(-.3, .3) * step
                if -8 < x < w + 8 and r.random() < .8:
                    y = float(np.interp(x, xs, base)) + 1
                    pine(p, x, y, h * size * r.uniform(.8, 1.3), col, C((170, 190, 226)) if depth else C((130, 150, 196)))
        gy = h * .86
        p.ridge(hill(self.x, h * .008, .08, gy - 1), h, (226, 234, 250), (164, 184, 222))
        s = h / 62
        phase = self.x * .55
        for i in range(9):                                                          # paw prints behind
            q = (self.x % 5) + i * 5
            p.disc(w * .5 - 12 * s - q, gy + 1.5 + (i % 2) * 1.2, .8, (140, 162, 206), sy=.6)
        p.disc(w * .5, gy + 1, 11 * s, (120, 140, 186), sy=.10, alpha=.7)
        husky(p, w * .5, gy + .8, s * 1.25, phase, "run", 1.0)
        rng = np.random.default_rng(5)
        if cx.on:
            k = 14
            f = (rng.random(k) + cx.t * 1.6) % 1
            p.dots(w * .5 - 7 * s - f * 14 * s, gy - f * (1 - f) * 22 * s * (.4 + rng.random(k)), (240, 246, 255), 1 - f)
        n = int(w * h / 26)
        z = rng.random(n)
        fx = (rng.random(n) * w - self.x * (.3 + z) + 3 * np.sin(cx.t * .7 + z * 30)) % w
        fy = (rng.random(n) * h + cx.t * (3 + 9 * z)) % h
        p.dots(fx, fy, (220, 230, 250), .25 + .6 * z)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        cx.text(w / 2, h - 5, fit(cx.name if cx.on else "pick a station", w - 6, pad=False), rgb(24, 34, 70), center=True, bold=True)
        cx.text(w / 2, h - 3, fit(cx.title or cx.place, w - 6, pad=False), rgb(56, 72, 120), center=True)


# ---- Campfire ----------------------------------------------------------------------------------------------------------------------------------
class Campfire(Radio):
    name, speaker = "Campfire", "Transistor"

    def __init__(self):
        super().__init__()
        self.rng = np.random.default_rng(12)
        n = 150
        self.f = np.stack((self.rng.random(n), self.rng.random(n), self.rng.random(n)), 1)

    def land(self, p, cx):
        w, h = p.w, p.h
        xs = p.cols
        p.rect(0, 0, w, h * .66, (5, 7, 24), (26, 30, 66))
        q = np.random.default_rng(3)
        n = int(w * 9)                                                                 # the Milky Way
        u, v = q.random(n), q.normal(0, .09, n)
        p.dots(u * w, (.08 + .42 * u + v) * h * .66, (130, 140, 190), q.random(n) ** 3 * .6)
        p.ridge(h * .50 - h * .20 * np.abs(np.sin(xs * .045 + 1)) - h * .05 * np.abs(np.sin(xs * .17)), h * .67, (30, 36, 70), (20, 26, 52))
        p.ridge(h * .60 - h * .08 * np.abs(np.sin(xs * .08 + 2)), h * .67, (18, 24, 44))
        p.rect(0, h * .66, w, h * .74, (28, 36, 74), (12, 16, 38))                          # the lake
        for i in range(int(w / 5)):
            pine(p, i * 5 + random.Random(i).uniform(0, 3), h * .67, h * random.Random(i + 9).uniform(.07, .13), (9, 16, 26))
        p.ridge(h * .74 + h * .01 * np.sin(xs * .1), h, (30, 32, 30), (12, 13, 14))
        for x, k in ((w * .03, .62), (w * .10, .46), (w * .97, .66), (w * .90, .42)):
            pine(p, x, h * .82, h * k, (10, 18, 22))

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = self.cached(cx, self.land)
        stars(p, cx, h * .5, seed=3)
        ref = np.random.default_rng(int(cx.t * 3))
        p.dots(ref.random(24) * w, h * (.67 + .06 * ref.random(24)), (120, 130, 180), ref.random(24) * .5)
        fx, gy, s = w * .5, h * .88, h / 64
        heat = .55 + .45 * cx.bass * cx.on + .08 * math.sin(cx.t * 9) + .05 * math.sin(cx.t * 23)
        p.glow(fx, gy - 3 * s, 46 * s, (190, 90, 30), .55 * heat, sy=.7)
        tx, ty = w * .5 - 45 * s, gy - 1 * s                                                   # the tent, lit from inside
        p.poly([(tx - 13 * s, ty), (tx, ty - 17 * s), (tx + 14 * s, ty)], C((214, 120, 50)) * (.45 + .3 * heat), C((130, 56, 26)) * (.45 + .3 * heat))
        p.poly([(tx - 13 * s, ty), (tx, ty - 17 * s), (tx - 4 * s, ty)], C((120, 58, 32)) * .6)
        p.poly([(tx + 1 * s, ty), (tx + .6 * s, ty - 10 * s), (tx + 6 * s, ty)], (24, 14, 12))
        lx = w * .5 + 24 * s                                                                          # a log with a pocket radio on it
        p.line(lx - 9 * s, gy - .5 * s, lx + 9 * s, gy - .5 * s, C((112, 70, 44)) * (.5 + .4 * heat), 4.4 * s)
        p.disc(lx + 9.4 * s, gy - .5 * s, 2.2 * s, C((190, 140, 96)) * (.5 + .4 * heat))
        rx, ry = lx + 1 * s, gy - 2.8 * s
        p.rect(rx - 5 * s, ry - 7.4 * s, rx + 5 * s, ry, C((70, 180, 176)) * (.55 + .4 * heat), C((30, 96, 100)) * (.55 + .4 * heat), r=1 * s)
        p.disc(rx - 1.8 * s, ry - 3.4 * s, 2.6 * s, (24, 34, 36))
        p.disc(rx - 1.8 * s, ry - 3.4 * s, (1.2 + .7 * cx.bass * cx.on) * s, (110, 130, 130))
        p.rect(rx + 1.4 * s, ry - 6.4 * s, rx + 4.2 * s, ry - 4.4 * s, (255, 220, 140) if cx.on else (80, 70, 50))
        p.disc(rx + 2.8 * s, ry - 2.2 * s, 1.1 * s, (240, 236, 220))
        p.line(rx + 4 * s, ry - 7 * s, rx + 9 * s, ry - 15 * s, (200, 206, 212), .5)
        husky(p, w * .5 - 31 * s, gy + 3.6 * s, s * 1.15, cx.t, "lie", .55 + .35 * heat)
        for i in range(5):                                                                              # stones and sticks
            p.disc(fx + (i - 2) * 3.0 * s, gy + 1.0 * s, 1.6 * s, C((120, 112, 108)) * (.5 + .3 * heat), (40, 36, 36), sy=.7)
        p.line(fx - 5 * s, gy, fx + 4 * s, gy - 2 * s, (76, 42, 24), 1.5 * s)
        p.line(fx + 5 * s, gy, fx - 4 * s, gy - 2 * s, (90, 50, 28), 1.5 * s)
        f = self.f
        f[:, 1] += cx.dt * (.7 + f[:, 2]) * (.8 + .8 * cx.bass * cx.on)
        new = f[:, 1] > 1
        f[new, 0], f[new, 1] = self.rng.random(new.sum()), 0
        for a, b, c in f[:90]:                                                                            # flames
            r = (1 - b) ** .8
            x = fx + (a - .5) * 9 * s * r + math.sin(cx.t * 5 + a * 9 + b * 4) * 1.1 * s * b
            y = gy - 1.5 * s - b * (15 + 9 * c) * s * heat
            col = C((255, 244, 170)) * (1 - b) + C((240, 70, 20)) * b
            p.disc(x, y, (2.3 * r + .3) * s, col, alpha=.55 * (1 - b * .7), sy=1.35)
        e = f[90:]
        ey = gy - 8 * s - (e[:, 1] * 50) * s
        p.dots(fx + (e[:, 0] - .5) * 20 * s * (.3 + e[:, 1]) + np.sin(cx.t * 2 + e[:, 2] * 9) * 2 * s, ey, (255, 150, 60), (1 - e[:, 1]) * .9)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        caption(cx, 2)
        cx.click(rx - 5 * s, ry - 8 * s, rx + 5 * s, ry, "tune")


# ---- Jukebox -----------------------------------------------------------------------------------------------------------------------------------------
class Jukebox(Radio):
    name, speaker = "Jukebox", "Cathedral"

    def __init__(self):
        super().__init__()
        self.a = 0.0

    def room(self, p, cx):
        w, h = p.w, p.h
        p.rect(0, 0, w, h * .8, (62, 22, 40), (34, 12, 26))
        for x in range(0, w, 6):
            p.rect(x, 0, x + 1, h * .8, (74, 28, 48))
        n = 9
        for r in range(6):                                                                    # diner floor
            y0, y1 = h * (.8 + .2 * (r / 6) ** 1.4), h * (.8 + .2 * ((r + 1) / 6) ** 1.4)
            k0, k1 = .75 + r * .22, .75 + (r + 1) * .22
            for i in range(-n, n):
                if (i + r) % 2:
                    u = w / n / 1.4
                    p.poly([(w / 2 + i * u * k0, y0), (w / 2 + (i + 1) * u * k0, y0), (w / 2 + (i + 1) * u * k1, y1), (w / 2 + i * u * k1, y1)], (206, 196, 190))
                else:
                    pass
        p.rect(0, h * .8, w, h, (0, 0, 0), alpha=.45)

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = self.cached(cx, self.room)
        c, b = w / 2, h * .93
        H = h * .88
        W = min(H * .33, w * .40)
        top = b - H
        t, on = cx.t, 1.0 if cx.on else .25
        pal = [C(k) for k in ((255, 90, 60), (255, 190, 50), (90, 230, 120), (70, 170, 255), (210, 90, 255))]

        def hue(f):
            f = f % 1 * len(pal)
            i = int(f)
            return pal[i] + (pal[(i + 1) % len(pal)] - pal[i]) * (f - i)
        for d in (-1, 1):
            p.glow(c + d * W, b - H * .5, W * 1.3, hue(t * .06 + d * .2), .35 * on * (.7 + .6 * cx.bass), sy=1.5)

        def arch(g, c0, c1=None):
            p.disc(c, top + W, W - g, c0, None)
            p.rect(c - W + g, top + W, c + W - g, b, c0, c1)
        arch(-1.2, (60, 30, 18))
        arch(0, (150, 84, 40), (92, 44, 20))
        for q in range(26):                                                                       # the light tubes run up, over and down
            f = q / 26
            for d in (-1, 1):
                if f < .6:
                    x, y = c + d * (W - 3.2), b - 5 - (H - W - 5) * f / .6
                    x2, y2 = x, y - (H - W - 5) / 15.6 - .3
                else:
                    a, a2 = (f - .6) / .4 * math.pi / 2, (f + 1 / 26 - .6) / .4 * math.pi / 2
                    x, y, x2, y2 = (c + d * (W - 3.2) * math.cos(a), top + W - (W - 3.2) * math.sin(a), c + d * (W - 3.2) * math.cos(a2), top + W - (W - 3.2) * math.sin(a2))
                p.line(x, y, x2, y2, hue(f * .8 - t * .12) * on * (.75 + .35 * cx.lvl[int(f * 100)]), 3.4)
                p.line(x - d * .6, y, x2 - d * .6, y2, (255, 250, 230), .5, .5 * on)
        for d in (-1, 1):
            for i in range(9):                                                                     # bubbles
                f = (i / 9 + t * (.10 + .02 * (i % 3))) % 1
                p.disc(c + d * (W - 3.2) + math.sin(i * 5 + t) * .7, b - 5 - (H - W - 5) * f, .55, (255, 255, 255), alpha=.8 * on)
        g = 6.4
        p.disc(c, top + W, W - g, (34, 24, 34), (20, 14, 24))
        p.rect(c - W + g, top + W, c + W - g, b - H * .40, (20, 14, 24))
        self.a += cx.dt * 3.6 * (cx.on and cx.noise < .2)
        ry, R = top + W * 1.02, (W - g) * .80                                                        # the record, seen at an angle
        p.disc(c, ry + 1.5, R * 1.04, (90, 92, 100), (50, 52, 60), sy=.42)
        p.disc(c, ry, R, (24, 24, 28), (10, 10, 12), sy=.42)
        for k in (.9, .78, .66, .54):
            p.ring(c, ry, R * k, .35, (70, 70, 80), sy=.42)
        p.ring(c, ry, R * .75, R * .4, (150, 154, 170), alpha=.25, a0=self.a % TAU, a1=self.a % TAU + .5, sy=.42)
        p.ring(c, ry, R * .75, R * .4, (150, 154, 170), alpha=.25, a0=(self.a + math.pi) % TAU, a1=(self.a + math.pi) % TAU + .5, sy=.42)
        p.disc(c, ry, R * .36, (232, 60, 50), (190, 34, 40), sy=.42)
        p.disc(c + R * .22 * math.cos(self.a), ry + R * .22 * .42 * math.sin(self.a), R * .06, (255, 240, 210), sy=.6)
        p.disc(c, ry, R * .05, (230, 230, 230))
        p.line(c + R * 1.0, ry - R * .52, c + R * .52, ry + R * .10, (214, 218, 226), .9)
        cy0, cy1 = b - H * .385, b - H * .17                                                            # title cards
        p.rect(c - W + g - 1, cy0 - 1, c + W - g + 1, cy1 + 1, (214, 218, 226), (110, 114, 124), r=1)
        p.rect(c - W + g, cy0, c + W - g, cy1, (250, 240, 214), (236, 220, 184))
        p.rect(c - W + g, cy1 + 2.4, c + W - g, b - 2.5, (150, 100, 50), (90, 50, 24), r=1)                  # grille
        n = int((W - g) * 2 / 2)
        for i in range(n):
            v = cx.lvl[int(i / n * 110)] if cx.on else 0
            x = c - W + g + 1 + i * 2
            p.line(x, b - 3.4, x, cy1 + 3.4, C((60, 30, 16)) + hue(i / n + t * .1) * v * .9, 1.0)
        for d in (-1, 1):
            p.rect(c + d * (W - 1.6) - 1.6, b - 5, c + d * (W - 1.6) + 1.6, b + .4, (230, 234, 240), (100, 104, 114), r=.6)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        wide = int((W - g) * 2 - 1)
        rows = int((cy1 - cy0) / 2)
        cx.text(c, cy0 + .5, fit(cx.name if cx.on else "drop a coin", wide, pad=False), rgb(170, 30, 40), center=True, bold=True)
        if rows > 1:
            cx.text(c, cy0 + 2.5, fit(cx.title or cx.place, wide, pad=False), rgb(50, 40, 60), center=True)
        for i in range(min(rows - 3, 9)):                                                                   # your presets are on the cards
            if cx.presets and i < len(cx.presets) and cx.presets[i]:
                y = cy0 + 6.5 + i * 2
                cx.text(c - W + g + 1, y, fit(f"{i + 1} {cx.presets[i]}", wide - 1, pad=False), rgb(90, 70, 80) if cx.preset_on != i + 1 else rgb(200, 40, 40))
                cx.click(c - W + g, y, c + W - g, y + 1, f"preset-{i + 1}")
        cx.click(c - R, ry - R * .4, c + R, ry + R * .4, "random")


# ---- Radio tower -----------------------------------------------------------------------------------------------------------------------------------------
class Tower(Radio):
    name = "Radio tower"

    def __init__(self):
        super().__init__()
        self.rings, self.flash = [], 0.0

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = Px(cx.w, cx.h)
        t0, h0 = sky(cx.sun)
        p.rect(0, 0, w, h * .85, t0, h0)
        night = min(max((-2 - cx.sun) / 8, 0), 1)
        if night:
            stars(p, cx, h * .6, k=night)
        tx, base, tip = w * .5, h * .80, h * .10
        if cx.on and cx.beat > .95 and (not self.rings or self.rings[-1] > .10):
            self.rings.append(0.0)
        self.rings = [r + cx.dt * .55 for r in self.rings if r + cx.dt * .55 < 1]
        for r in self.rings:                                                                 # radio waves
            col = C(cx.colors.at(1 - r))
            p.ring(tx, tip, 3 + r * w * .55, 1.3 + r, col, alpha=.75 * (1 - r) ** 1.4)
        xs = p.cols
        sd = zlib.crc32((cx.place or "x").encode()) % 97
        lum = .30 + .70 * min(max((cx.sun + 6) / 20, 0), 1)
        far = (C(h0) * .5 + C((40, 50, 90)) * .5) * (.35 + .5 * lum)
        for i in range(3):                                                                         # drifting cloud banks
            q = np.sin(xs * .06 + i * 2 + cx.t * .03 * (i + 1)) + .6 * np.sin(xs * .13 - cx.t * .02 + i)
            y = h * (.34 + .11 * i) - q * h * .02
            yy = (np.arange(int(h * .8) * SS)[:, None] + .5) / SS
            a = np.exp(-((yy - y[None, :]) / (h * .022)) ** 2) * np.clip(q[None, :] * .5 + .3, 0, 1) * .35
            p.a[: len(yy)] += (C(h0) * .5 + 90 * lum - p.a[: len(yy)] * .3) * a[..., None]
        p.ridge(h * .60 - h * .16 * np.abs(np.sin(xs * .03 + sd)) - h * .04 * np.sin(xs * .14 + sd), h, far, far * .7)
        near = C((38, 54, 50)) * lum
        p.ridge(base + ((xs - tx) / w) ** 2 * h * .55 + h * .012 * np.sin(xs * .35 + sd), h, near * 1.15, near * .55)
        if night > .3:                                                                               # a town in the valley
            r = np.random.default_rng(sd)
            n = int(60 + 60 * min(max(cx.pop, 1) / 1e6, 2))
            side = np.where(r.random(n) < .5, .02 + .20 * r.random(n), .78 + .20 * r.random(n))
            p.dots(side * w, h * (.90 + .08 * r.random(n)), (255, 196, 110), .5 + .5 * r.random(n))
        for i in range(12):
            r = random.Random(i + sd)
            x = w * r.random()
            if abs(x - tx) > 9:
                pine(p, x, base + ((x - tx) / w) ** 2 * h * .55 + 2, h * r.uniform(.07, .14), near * .62)
        s = h / 72                                                                                      # the mast itself
        steel = C((190, 60, 50)) * (.45 + .55 * lum)
        pale = C((226, 226, 230)) * (.45 + .55 * lum)
        W = lambda y: (.6 + (y - tip) / (base - tip) * 6.2) * s  # noqa: E731
        ys = [tip + 6 * s + i * (base - tip - 6 * s) / 11 for i in range(12)]
        for i, (a, b) in enumerate(zip(ys, ys[1:])):
            c = steel if i % 4 < 2 else pale
            for d in (-1, 1):
                p.line(tx + d * W(a), a, tx + d * W(b), b, c, .9 * s)
                p.line(tx + d * W(a), a, tx - d * W(b), b, c * .85, .5 * s)
            p.line(tx - W(b), b, tx + W(b), b, c, .5 * s)
        p.line(tx, tip, tx, tip + 7 * s, pale, .8 * s)
        for d, y in ((-1, .30), (1, .40)):
            yy = tip + (base - tip) * y
            p.disc(tx + d * (W(yy) + 2.2 * s), yy, 2.6 * s, (230, 232, 236), (130, 134, 142))
            p.disc(tx + d * (W(yy) + 2.8 * s), yy, 1.6 * s, (150, 154, 162))
        for i, y in enumerate((tip, ys[4], ys[8])):
            k = max(math.sin(cx.t * 2.4 - i * .6), 0) ** 3
            p.glow(tx, y, (7 + 5 * k) * s, (255, 40, 30), .25 + .9 * k)
            p.disc(tx, y, .9 * s, C((120, 30, 26)) + C((135, 90, 80)) * k)
        hx = tx - 17 * s                                                                                   # the engineer's hut
        p.rect(hx - 6 * s, base - 6.5 * s, hx + 6 * s, base + 2 * s, C((128, 116, 104)) * (.4 + .5 * lum), C((80, 72, 64)) * (.4 + .5 * lum))
        p.poly([(hx - 7.5 * s, base - 6.3 * s), (hx, base - 11 * s), (hx + 7.5 * s, base - 6.3 * s)], C((80, 40, 36)) * (.5 + .5 * lum))
        p.rect(hx - 3.6 * s, base - 5 * s, hx - .4 * s, base - 2 * s, (255, 212, 130))
        p.glow(hx - 2 * s, base - 3.5 * s, 9 * s, (190, 130, 60), .5 * (1 - lum * .8))
        husky(p, tx + 17 * s, base + 2.6 * s, s * .62, cx.t, "sit", .4 + .6 * lum, face=-1)
        self.flash = max(self.flash - cx.dt * 5, 0)
        outside(p, cx)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        caption(cx, h - 7)


# ---- The booth ----------------------------------------------------------------------------------------------------------------------------------------------
class Booth(Radio):
    name = "On air"

    def __init__(self):
        super().__init__()
        self.a = 0.0

    def studio(self, p, cx):
        w, h = p.w, p.h
        p.rect(0, 0, w, h, (92, 58, 52), (54, 32, 34))
        for y in range(0, int(h * .7), 4):                                                         # acoustic tile
            for x in range((y // 4 % 2) * 4, w, 8):
                p.rect(x + .3, y + .3, x + 7.7, y + 3.7, (112, 72, 62), (84, 50, 48), r=.6)
        a, b = w * .28, h * .10                                                                         # window over the sleeping city
        p.rect(a - 2, b - 2, w - a + 2, h * .50 + 2, (150, 104, 62), (92, 58, 34), r=1)
        t0, h0 = sky(cx.sun)
        p.rect(a, b, w - a, h * .50, t0, h0)
        r = random.Random(zlib.crc32((cx.place or "").encode()))
        x = a
        dark = min(max((2 - cx.sun) / 10, 0), 1)
        while x < w - a:
            bw, bh = r.randint(3, 7), h * r.uniform(.05, .24)
            x1 = min(x + bw, w - a)
            p.rect(x, h * .50 - bh, x1, h * .50, C(h0) * .3 + C((16, 18, 30)))
            pts = [(xx + .3, yy) for yy in np.arange(h * .50 - bh + 1, h * .50 - .8, 1.6) for xx in np.arange(x + .5, x1 - .5, 1.2) if r.random() < .45]
            if pts and dark:
                p.dots([q[0] for q in pts], [q[1] for q in pts], (240, 190, 100), dark * .9)
            x += bw
        p.rect(w * .5 - .6, b, w * .5 + .6, h * .50, (120, 80, 46))
        p.rect(0, h * .74, w, h, (134, 88, 50), (62, 36, 22))
        p.rect(0, h * .74, w, h * .74 + 1.2, (190, 134, 80))

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = self.cached(cx, self.studio, cx.place, int(cx.sun / 3))
        s, desk = h / 72, h * .74
        live = cx.talking > .01
        sx, sy = w * .13, h * .16                                                                          # the sign
        p.rect(sx - 9.5, sy - 4, sx + 9.5, sy + 4, (60, 60, 66), (24, 24, 28), r=1)
        p.rect(sx - 8.6, sy - 3.1, sx + 8.6, sy + 3.1, (255, 60, 44) if live else (90, 24, 22), (200, 24, 20) if live else (60, 14, 14), r=.6)
        if live:
            p.glow(sx, sy, 22, (255, 60, 40), .5)
        kx, ky, kr = w * .87, h * .17, h * .085                                                                 # the clock says station time
        p.disc(kx, ky, kr + 1, (40, 34, 34))
        p.disc(kx, ky, kr, (246, 240, 226), (222, 212, 194))
        for i in range(12):
            q = i * TAU / 12
            p.line(kx + kr * .8 * math.sin(q), ky - kr * .8 * math.cos(q), kx + kr * .93 * math.sin(q), ky - kr * .93 * math.cos(q), (40, 34, 34), .6)
        if cx.local:
            for q, ln, wd in (((cx.local.hour % 12 + cx.local.minute / 60) / 12, .5, 1.1), (cx.local.minute / 60, .78, .7)):
                p.line(kx, ky, kx + kr * ln * math.sin(q * TAU), ky - kr * ln * math.cos(q * TAU), (30, 26, 28), wd)
            q = cx.local.second / 60 * TAU
            p.line(kx, ky, kx + kr * .8 * math.sin(q), ky - kr * .8 * math.cos(q), (210, 40, 30), .4)
        self.a += cx.dt * 3.5 * (cx.on and cx.noise < .2)
        for d in (-1, 1):                                                                                       # two turntables
            x, R = w * .5 + d * min(w * .31, 40 * s), 12 * s
            y = desk + 6.5 * s
            p.poly([(x - 15 * s, y + 6.5 * s), (x - 12.5 * s, y - 6 * s), (x + 12.5 * s, y - 6 * s), (x + 15 * s, y + 6.5 * s)], (206, 210, 216), (120, 124, 134))
            p.disc(x - 1 * s, y, R, (22, 22, 26), (10, 10, 12), sy=.44)
            for k in (.86, .7, .55):
                p.ring(x - 1 * s, y, R * k, .35, (64, 64, 74), sy=.44)
            p.disc(x - 1 * s, y, R * .34, (240, 190, 70) if d < 0 else (90, 170, 220), sy=.44)
            p.disc(x - 1 * s + R * .2 * math.cos(self.a), y + R * .2 * .44 * math.sin(self.a), .7 * s, (40, 30, 30))
            p.line(x + 11.5 * s, y - 4.5 * s, x + 4 * s, y + 1.2 * s, (240, 242, 246), .8 * s)
        husky(p, w * .5 - 4 * s, desk + 3.4 * s, s * 2.05, cx.t, "sit", 1.0, phones=True, beat=cx.beat if cx.on else 0, blink=cx.t % 5.2 < 0.16)
        p.rect(w * .5 - 26 * s, desk - .2, w * .5 + 26 * s, desk + 2.8 * s, (170, 116, 68), (120, 76, 42))                         # the desk hides the paws
        p.rect(w * .5 - 26 * s, desk + 2.8 * s, w * .5 + 26 * s, h, (104, 64, 36), (60, 34, 20))
        mx, my = w * .5 + 21 * s, desk - 19.5 * s                                                                   # the big ribbon microphone
        p.line(mx + 3 * s, my + 6 * s, mx + 6 * s, desk, (150, 154, 162), 1.1 * s)
        p.disc(mx + 6 * s, desk, 4.4 * s, (170, 174, 182), (90, 94, 102), sy=.35)
        g = .5 + .5 * min(cx.talking * 5, 1)
        p.rect(mx - 3.1 * s, my - 6.4 * s, mx + 3.1 * s, my + 5.6 * s, (236, 240, 246), (120, 124, 134), r=2.6 * s)
        for i in range(6):
            p.line(mx - 2.2 * s, my - 4.4 * s + i * 1.6 * s, mx + 2.2 * s, my - 4.4 * s + i * 1.6 * s, (60, 62, 70), .5 * s)
        p.rect(mx - 3.3 * s, my - .3 * s, mx + 3.3 * s, my + 1.3 * s, (210, 50, 44) if live else (110, 40, 40))
        if live:
            p.glow(mx, my, 13 * s, (255, 170, 120), .4 * g)
            for i in range(3):
                p.ring(mx - 1 * s, my, (6 + 3.5 * i + 5 * cx.talking) * s, .5, (255, 220, 180), alpha=.7 - .2 * i, a0=math.pi * .8, a1=math.pi * 1.2)
        n = 20                                                                                                          # level lights along the desk
        for ch, v in enumerate((cx.left, cx.right)):
            lv = min(max((20 * math.log10(max(v, 1e-4)) + 40) / 36, 0), 1) if cx.on else 0
            for i in range(n):
                f = i / (n - 1)
                col = C((255, 60, 50) if f > .82 else (255, 200, 60) if f > .62 else (70, 240, 110)) * (1 if f < lv else .18)
                x = w * .5 - 20 * s + i * 2 * s
                p.rect(x, desk + (5 + ch * 2.4) * s, x + 1.4 * s, desk + (6.6 + ch * 2.4) * s, col)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        cx.text(sx, sy, "ON THE AIR", rgb(255, 250, 230) if live else rgb(150, 90, 84), center=True, bold=True)
        cx.text(w / 2, h - 5, fit(cx.name if cx.on else "standing by", int(50 * s), pad=False), rgb(255, 230, 190), center=True, bold=True)
        cx.text(w / 2, h - 3, fit(cx.title or cx.place, int(50 * s), pad=False), rgb(220, 186, 150), center=True)
        cx.click(sx - 10, sy - 4, sx + 10, sy + 4, "dj")
        cx.click(mx - 4 * s, my - 7 * s, mx + 4 * s, my + 7 * s, "dj")


# ---- Scanner ------------------------------------------------------------------------------------------------------------------------------------------------------
class Scanner(Radio):
    name, speaker = "Scanner", "Transistor"

    def __init__(self):
        super().__init__()
        self.hist = np.zeros(80)
        self.acc = 0.0

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = Px(cx.w, cx.h, (10, 12, 18))
        a = cx.t * 5.5                                                                                 # somebody's lights through the blinds
        k = .5 if cx.on else .12
        p.glow(w * .05, h * .4, w * .55, (230, 30, 40), k * max(math.sin(a), 0) ** 2, sy=.8)
        p.glow(w * .95, h * .4, w * .55, (40, 70, 255), k * max(-math.sin(a), 0) ** 2, sy=.8)
        for y in range(0, h, 4):
            p.rect(0, y, w, y + 1.2, (4, 5, 8), alpha=.7)
        s = h / 72
        c, W, top = w / 2, min(26 * s, w * .36), h * .10
        p.line(c - W * .72, top + 2, c - W * .72, -4, (24, 26, 30), 2.6 * s)
        for x in (c + W * .35, c + W * .72):
            p.rect(x - 3 * s, top - 3.6 * s, x + 3 * s, top + 1, (60, 62, 70), (26, 28, 32), r=.8 * s)
            for i in range(4):
                p.line(x - 2.1 * s + i * 1.4 * s, top - 3.2 * s, x - 2.1 * s + i * 1.4 * s, top - .4 * s, (90, 92, 100), .4 * s)
        p.rect(c - W - 1 + 2, top + 2, c + W + 3, h + 6, (0, 0, 0), alpha=.5, r=4 * s)
        p.rect(c - W, top, c + W, h + 6, (74, 78, 86), (34, 36, 42), r=4 * s)
        p.rect(c - W + 1.2, top + 1.2, c + W - 1.2, h + 6, (48, 50, 58), (28, 30, 34), r=3.4 * s)
        n = 10                                                                                              # channel lights
        hot = int(cx.t * 9) % n if (not cx.on or max(cx.left, cx.right) < .02) else (zlib.crc32(cx.name.encode()) % n)
        for i in range(n):
            x, y = c - W + 5 * s + i * (2 * W - 10 * s) / (n - 1), top + 5 * s
            if i == hot:
                p.glow(x, y, 4 * s, (255, 60, 40), .8)
            p.disc(x, y, 1.1 * s, (255, 80, 50) if i == hot else (80, 24, 22))
        lx0, lx1, ly0, ly1 = c - W + 4 * s, c + W - 4 * s, top + 9 * s, top + 33 * s                             # the display
        amber = C((255, 176, 60)) if cx.on else C((120, 90, 50))
        p.rect(lx0 - 1, ly0 - 1, lx1 + 1, ly1 + 1, (16, 16, 18), r=1.2 * s)
        p.rect(lx0, ly0, lx1, ly1, amber, amber * .72, r=.6)
        self.acc += cx.dt
        while self.acc > .05:
            self.acc = min(self.acc - .05, .1)
            self.hist = np.roll(self.hist, -1)
            self.hist[-1] = min(max(cx.left, cx.right) * 5, 1) * cx.on
        m = int((lx1 - lx0 - 2) / .8)
        q = self.hist[-m:]
        for i, v in enumerate(q):
            x = lx0 + 1 + (m - len(q) + i) * .8
            p.line(x, ly1 - 1, x, ly1 - 1.2 - v * 7 * s, (70, 34, 6), .5)
        gy0 = ly1 + 4 * s                                                                                             # speaker slots
        for i in range(6):
            v = cx.lvl[10 + i * 16] if cx.on else 0
            p.line(c - W * .62, gy0 + i * 2.4 * s, c + W * .62, gy0 + i * 2.4 * s, (12, 13, 16), 1.1 * s)
            p.line(c - W * .62 * v, gy0 + i * 2.4 * s, c + W * .62 * v, gy0 + i * 2.4 * s, (255, 120, 60), .5 * s, .7)
        by = gy0 + 16.5 * s
        acts = ("prev", "scan", "next", "record", "random", "mute")
        for i, act in enumerate(acts):
            x = c - W * .62 + (i % 3) * W * .62
            y = by + (i // 3) * 6 * s
            p.rect(x - W * .24, y - 2 * s, x + W * .24, y + 2 * s, (104, 108, 118), (54, 56, 64), r=1 * s)
            cx.click(x - W * .24, y - 2 * s, x + W * .24, y + 2 * s, act)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        ink = rgb(58, 28, 6)
        wide = int(lx1 - lx0 - 2)
        cx.text(lx0 + 1.5, ly0 + 1, "SCANNING" + "." * (int(cx.t * 3) % 4) if not cx.on else "RECEIVING", ink, bold=True)
        cx.text(lx0 + 1.5, ly0 + 3.5, fit(cx.name if cx.on else "no traffic", wide, pad=False), ink, bold=True)
        cx.text(lx0 + 1.5, ly0 + 5.5, fit(cx.title or cx.place, wide, pad=False), ink)
        if ly1 - ly0 > 17:
            cx.text(lx0 + 1.5, ly0 + 7.5, fit(f"{cx.place}  {cx.clock}", wide, pad=False), ink)
        if W * .48 > 5:
            for i, act in enumerate(("PREV", "SCAN", "NEXT", "REC", "DICE", "MUTE")):
                cx.text(c - W * .62 + (i % 3) * W * .62, by + (i // 3) * 6 * s, act, rgb(236, 238, 242), center=True, bold=True)


# ---- Deep sea ------------------------------------------------------------------------------------------------------------------------------------------------------------
class DeepSea(Radio):
    name = "Deep sea"

    def __init__(self):
        super().__init__()
        self.ping = []

    def whale(self, p, x, y, s, t, k=1.0, face=1):
        Q = lambda pts: [(x + a * s * face, y + b * s) for a, b in pts]  # noqa: E731
        body, belly, dark = C((56, 92, 136)) * k, C((176, 202, 222)) * k, C((22, 42, 72)) * k
        f, a = math.sin(t) * 3, math.sin(t * .8) * 1.6
        p.curve(Q([(-31, f - 1.4), (-36, f * 1.2 - 6.6), (-42, f * 1.3 - 8.2), (-38.4, f * 1.1 - 1.4), (-41, f * 1.3 + 4.6), (-35, f * 1.2 + 3.2)]), dark, body, shade=.6, soft=s)
        p.curve(Q([(2, 4), (-2, 9 + a), (-7, 15 + a), (-9, 15.4 + a), (-7, 9 + a), (-4, 4)]), dark * .8, shade=.5)
        p.curve(Q([(19.6, -.4), (16, -4.6), (8, -7.6), (-2, -8.0), (-13, -5.6), (-23, f * .4 - 2.8), (-32, f - 1.9), (-32, f - .4), (-22, f * .4 + 2.4), (-12, 5.8), (0, 8.2), (10, 8.0), (17, 5.2), (20, 1.8)]), body, dark, shade=1.0, soft=2 * s)
        p.curve(Q([(19.8, .6), (20.0, 2.0), (17, 5.0), (10, 7.8), (0, 8.0), (-9, 6.4), (-3, 4.2), (6, 3.6), (13, 2.2)]), belly, belly * .72, shade=.6, soft=s)
        for i in range(6):                                                                       # throat pleats
            p.limb(Q([(-3 + i * 1.4, 5.0 + i * .30), (6, 4.6 + i * .52), (16.6 - i * .7, 2.6 + i * .62)]), [.1 * s, .3 * s, .1 * s], belly * .55)
        p.curve(Q([(5, 4.6), (2, 9 + a), (-3, 14.4 + a), (-5.4, 14.6 + a), (-3, 9 + a), (-.6, 5)]), dark, body * .8, shade=.7, soft=s)
        p.curve(Q([(-15, -4.8), (-18.4, -7.6), (-19.4, -7.0), (-19, -3.7)]), dark)
        p.limb(Q([(9.4, 3.0), (13, 2.0), (17, 1.6), (19.6, .4)]), [.2 * s, .4 * s, .4 * s, .15 * s], dark)
        c = Q([(11.6, .7)])[0]
        p.disc(c[0], c[1], .95 * s, dark)
        p.disc(c[0], c[1], .62 * s, (8, 12, 20))
        p.disc(c[0] + .2 * s, c[1] - .24 * s, .22 * s, (235, 245, 255))

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        p = Px(cx.w, cx.h)
        p.rect(0, 0, w, h, (22, 104, 140), (2, 10, 30))
        yy = (np.arange(h * SS)[:, None] + .5) / SS
        xs = p.cols[None, :]
        ray = np.clip(np.sin((xs - yy * .45) * .16 + cx.t * .15) * np.sin((xs - yy * .45) * .067 - cx.t * .1), 0, 1) * np.exp(-yy / h * 2.4)
        p.a += ray[..., None] * C((90, 160, 170)) * .7
        s = h / 72
        self.whale(p, (w * 1.3 - (cx.t * 1.6) % (w * 1.7)), h * .22, s * .42, cx.t * .9, .8, -1)
        x = w * .5 + math.sin(cx.t * .13) * w * .10
        y = h * .44 + math.sin(cx.t * .3) * 2
        if cx.on and cx.beat > .95 and (not self.ping or self.ping[-1] > .12):
            self.ping.append(0.0)
        self.ping = [q + cx.dt * .5 for q in self.ping if q + cx.dt * .5 < 1]
        for q in self.ping:
            p.ring(x + 19 * s, y, 3 + q * w * .5, 1.2, (150, 236, 240), alpha=.55 * (1 - q) ** 1.5)
        self.whale(p, x, y, s, cx.t * 1.1)
        hx = w * .84                                                                                     # the hydrophone
        sway = math.sin(cx.t * .5) * 1.5
        p.path([(hx, 0), (hx + sway * .4, h * .3), (hx + sway, h * .62)], (14, 24, 34), .7)
        p.rect(hx + sway - 1.7 * s, h * .62, hx + sway + 1.7 * s, h * .62 + 8 * s, (220, 176, 60), (130, 90, 24), r=1.2 * s)
        p.disc(hx + sway, h * .62 + 8 * s, 1.7 * s, (40, 44, 50))
        p.glow(hx + sway, h * .62 + 4 * s, 10 * s, (255, 200, 90), .25 + .6 * cx.bass * cx.on)
        r = np.random.default_rng(3)
        n = 60
        f = (r.random(n) + cx.t * (.03 + .05 * r.random(n))) % 1
        p.dots((.1 + .85 * r.random(n)) * w + np.sin(cx.t + r.random(n) * 9) * 1.5, h * (1 - f), (150, 210, 230), .25 + .45 * r.random(n))
        c = p.cols
        p.ridge(h * .90 - h * .02 * np.sin(c * .09) - h * .012 * np.sin(c * .31), h, (14, 44, 58), (6, 18, 30))
        for i in range(int(w / 6)):                                                                          # weed that dances to the spectrum
            q = random.Random(i)
            bx, ln = i * 6 + q.uniform(0, 4), h * q.uniform(.05, .16) * (1 + (cx.lvl[int(i * 6 / w * 120)] if cx.on else 0))
            pts = [(bx + math.sin(cx.t * 1.1 + i + j * .7) * j * .5, h * .91 - ln * j / 5) for j in range(6)]
            p.path(pts, C((20, 96, 80)) * q.uniform(.6, 1.2), .9)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        caption(cx, h - 7)


def make_all():
    return [Shea(), Satellite(), CityWalk(), Trail(), Campfire(), Jukebox(), Tower(), Booth(), Scanner(), DeepSea()]
