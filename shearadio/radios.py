"""The radios. Each one is a working front panel: same station, same knobs, different decade.

draw(cx) paints into cx.y, cx.x, cx.h, cx.w of cx.scr. Clickable spots are appended to cx.hot as
(y0, x0, y1, x1, action) in screen cells. Actions: vol, tune, preset-N, power, scan, random, band.
"""
from __future__ import annotations

import math
import random
import zlib

import numpy as np

from .gfx import SS, C, Px, seven_seg
from .term import BOLD, fit, mix, rgb, text_width

TAU = 2 * math.pi


class RCtx:
    """What a radio needs to know. The interface fills this in every frame."""
    scr = colors = station = local = None
    y = x = h = w = 0
    t = dt = 0.0
    lvl = None                       # spectrum, 0..1
    left = right = bass = mid = high = 0.0
    beat = 0.0                       # jumps to 1 on a drum hit, then fades
    volume = 0.7
    muted = False
    dial = 0.5                       # needle position 0..1
    noise = 0.0                      # static level: 0 locked, up to about 0.55 while tuning
    on = False
    title = name = place = clock = freq = quality = speaker = ""
    presets = ()                     # nine short names
    preset_on = -1
    sun = 10.0                       # sun altitude at the station, degrees
    pop = 0
    stereo = None
    avg = None
    sky, temp = -1, ""               # WMO weather code at the station, and words for it
    talking = 0.0                    # the DJ's voice level right now
    tuned = None                     # (kHz, mode, dBm) when a real receiver is on

    def __init__(self):
        self.hot = []

    def click(self, x0, y0, x1, y1, action):
        """Register a hot spot given in pixels of the drawing."""
        self.hot.append((self.y + int(y0) // 2, self.x + int(x0), self.y + int(math.ceil(y1)) // 2, self.x + int(math.ceil(x1)), action))

    def text(self, px_x, px_y, s, color, center=False, bold=False):
        """Text at a pixel position, on the average color of what is there."""
        n = text_width(s)
        r, k = int(px_y) // 2, int(px_x) - (n // 2 if center else 0)
        if not 0 <= r < self.h or k >= self.w or k < 0:
            return
        s = fit(s, self.w - k, pad=False) if n > self.w - k else s
        self.scr.put(self.y + r, self.x + k, s, color | (BOLD if bold else 0))
        if self.scr.image is not None:                                  # over real pixels: quiet the picture down where it would fight the words
            y0, x0, _, _, a = self.scr.image
            q, r0, k0 = SS, self.y + r - y0, self.x + k - x0
            t = a[r0 * 2 * q:(r0 + 1) * 2 * q, max(k0 * q - q // 2, 0):(k0 + text_width(s)) * q + q // 2]
            ink = float(C(color) @ np.array([.3, .59, .11]))
            if t.size and abs(ink - float(t.mean())) < 135:
                t[:] = (t * (0.38 if ink > 128 else 0.55) + (0 if ink > 128 else 110)).astype(np.uint8)
        if self.avg is not None:
            a = self.avg[r, k:k + text_width(s)]
            self.scr.bg[self.y + r, self.x + k:self.x + k + len(a)] = a


def vol_angle(v):
    return (-135 + 270 * v) * math.pi / 180


def sky(alt):
    """Top and horizon color for a sun altitude in degrees: night, dawn, day and everything between."""
    stops = [(-18, (4, 5, 18), (14, 16, 44)), (-8, (14, 16, 56), (92, 44, 104)), (-2, (40, 42, 104), (240, 116, 82)), (5, (74, 118, 188), (255, 196, 128)),
             (18, (46, 124, 214), (176, 220, 244))]
    if alt <= stops[0][0]:
        return stops[0][1:]
    for (a, t0, h0), (b, t1, h1) in zip(stops, stops[1:]):
        if alt <= b:
            f = (alt - a) / (b - a)
            return tuple(C(t0) + (C(t1) - C(t0)) * f), tuple(C(h0) + (C(h1) - C(h0)) * f)
    return stops[-1][1:]


class Radio:
    name = "?"
    speaker = "Hi-Fi"

    def __init__(self):
        self.key = self.base = None

    def cached(self, cx, make, *extra):
        k = (cx.w, cx.h) + extra
        if self.key != k:
            self.base = Px(cx.w, cx.h)
            make(self.base, cx)
            self.key = k
        return self.base.copy()


# ---- 1. The dashboard ---------------------------------------------------------------------------------------------
class Dash(Radio):
    name, speaker = "Car dash", "Car dash"
    PAINT = [((58, 158, 158), (22, 84, 92)), ((176, 58, 48), (92, 20, 22)), ((222, 204, 164), (150, 126, 88)), ((74, 96, 140), (28, 40, 74)), ((96, 138, 84), (38, 66, 42))]

    def __init__(self):
        super().__init__()
        self.pos = 0.0
        self.sign = 0.0

    def panel(self, p, cx):
        w, h = p.w, p.h
        top = self.top
        a, b = self.PAINT[self.paint % len(self.PAINT)]
        p.rect(0, top, w, h, a, b)
        p.rect(0, top - 2, w, top + 1.5, (30, 28, 30), (86, 80, 80))             # padded edge
        p.rect(0, top + 1.6, w, top + 3, (244, 246, 248), (120, 124, 130))        # chrome strip
        p.rect(0, h - 3, w, h, b, tuple(int(v * 0.5) for v in b))
        x0, x1, y0, y1 = self.box
        p.rect(x0 - 2, y0 - 2, x1 + 2, y1 + 2, (250, 250, 250), (92, 96, 104), r=3)
        p.rect(x0 - 0.6, y0 - 0.6, x1 + 0.6, y1 + 0.6, (34, 34, 38), (70, 72, 78), r=2)
        for gx, lab in ((self.gl, 0), (self.gr, 1)):
            if gx:
                p.disc(gx, self.gy, self.gR + 1.6, (248, 248, 250), (84, 88, 96))
                p.disc(gx, self.gy, self.gR, (18, 20, 24), (40, 44, 50))

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        self.paint = zlib.crc32((cx.station.cc if cx.station else "US").encode()) if cx.station else 0
        self.top = top = int(h * 0.47)
        ph = h - top
        cxm = w / 2
        rad = min(ph * 0.17, w * 0.055, 7.5)
        half = min(w * 0.33, 46)
        self.box = (cxm - half, cxm + half, top + ph * 0.17, h - ph * 0.12)
        x0, x1, y0, y1 = self.box
        self.gR = min((x0 - 4) / 2.3, ph * 0.33)
        self.gl, self.gr = (x0 / 2 - 1, w - x0 / 2 + 1) if self.gR >= 5 else (0, 0)
        self.gy = top + ph * 0.52
        p = self.cached(cx, self.panel, self.paint % len(self.PAINT))
        self.road(p, cx, top)
        self.radio(p, cx, rad)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        self.words(cx, rad)

    def road(self, p, cx, top):
        w = p.w
        hz = int(top * 0.58)
        t0, h0 = sky(cx.sun)
        p.rect(0, 0, w, hz + 1, t0, h0)
        rnd = random.Random(zlib.crc32((cx.place or "road").encode()))
        if cx.sun < -4:
            n = w
            xs, ys, z = (np.array([rnd.random() for _ in range(n)]) for _ in range(3))
            p.dots(xs * w, ys * hz * 0.9, (170, 176, 190), z * (0.6 + 0.4 * np.sin(cx.t * (1 + z * 3) + xs * 99)) * min((-4 - cx.sun) / 8, 1))
            p.disc(w * 0.80, hz * 0.32, max(hz * 0.14, 1.6), (240, 238, 220))
            p.disc(w * 0.80 + hz * 0.06, hz * 0.28, max(hz * 0.12, 1.3), t0)
        elif cx.sun < 40:
            sy = hz - (cx.sun + 3) / 40 * hz
            p.glow(w * 0.5, sy, hz * 1.1, (255, 170, 90), 0.5)
            p.disc(w * 0.5, sy, max(hz * 0.15, 2), (255, 244, 200), (255, 170, 90))
        far = C(h0) * 0.42 + C((20, 24, 44)) * 0.4
        ph = [rnd.random() * TAU for _ in range(4)]
        xs = p.cols
        ridge = hz * (0.20 + 0.10 * np.sin(xs * 0.05 + ph[0]) + 0.07 * np.sin(xs * 0.13 + ph[1]) + 0.03 * np.sin(xs * 0.37 + ph[2]))
        p.ridge(hz - ridge, hz + 0.5, far)
        if cx.pop > 250000:                                                     # a skyline, taller for bigger cities
            big = min(math.log10(cx.pop / 250000) / 2.0, 1.0)
            x = int(w * 0.16)
            while x < w * 0.84:
                bw = rnd.randint(2, 5)
                bh = hz * (0.10 + (0.20 + 0.42 * big) * rnd.random() * math.exp(-((x - w * 0.5) / (w * 0.24)) ** 2))
                p.rect(x, hz - bh, x + bw, hz, far * 0.6)
                if cx.sun < 4:
                    wx = [(xx + 0.3, y_ + 0.3) for y_ in np.arange(hz - bh + 1, hz - 1, 1.5) for xx in np.arange(x, min(x + bw, w) - 0.5, 1.0) if rnd.random() < 0.34]
                    if wx:
                        p.dots([q[0] for q in wx], [q[1] for q in wx], (235, 190, 110))
                x += bw + rnd.randint(0, 2)
        lit = min(max((cx.sun + 8) / 22, 0.10), 1)
        g0, g1 = C((92, 104, 66)) * lit, C((58, 70, 42)) * lit
        p.rect(0, hz, w, top, g0, g1)
        self.pos += cx.dt * (0.5 + 2.2 * cx.bass) * (1.0 if cx.on else 0.0)
        d = (np.arange((top - hz - 1) * SS)[:, None] + 0.6) / SS + 0.2             # rows below the horizon
        z = 1.0 / d * 9
        X = np.abs(xs[None, :] - w / 2)
        half = d * w / (top - hz) * 0.36
        road = X < half
        sl = p.a[hz * SS:hz * SS + len(d)]
        sl[road] = C((58, 58, 66)) * (0.35 + 0.65 * lit)
        phase = (z * 3.2 + self.pos * 3.2) % 2 < 1
        sl[(X > half * 0.93) & road & phase] = C((236, 232, 220)) * (0.45 + 0.55 * lit)
        sl[(X < np.maximum(half * 0.030, 0.6)) & ((z * 1.6 + self.pos * 1.6) % 1 < 0.5)] = (250, 204, 70)
        if lit < 0.5:                                                           # headlights
            beam = np.clip(1 - X / (half * 1.5 + 1), 0, 1) * np.clip(d / (top - hz), 0, 1)
            sl += beam[..., None] * C((120, 112, 84)) * 0.9
        from .scenes import outside
        outside(p, cx, 0, 0, w, top - 2)
        p.line(w * 0.03, top, w * 0.10, 0, (30, 30, 34), 2.5)                    # windshield pillars
        p.line(w * 0.97, top, w * 0.90, 0, (30, 30, 34), 2.5)
        self.hz, self.lit = hz, lit

    def radio(self, p, cx, rad):
        x0, x1, y0, y1 = self.box
        bh = y1 - y0
        kr = min(rad, (x1 - x0) * 0.10)
        ky = y0 + bh * 0.46
        self.kl, self.kr_, self.ky, self.kR = x0 + kr + 3, x1 - kr - 3, ky, kr
        p.knob(self.kl, ky, kr, vol_angle(0 if cx.muted else cx.volume), ridges=18)
        p.knob(self.kr_, ky, kr, cx.dial * TAU * 6, ridges=18)
        cx.click(self.kl - kr, ky - kr, self.kl + kr, ky + kr, "vol")
        cx.click(self.kr_ - kr, ky - kr, self.kr_ + kr, ky + kr, "tune")
        a, b = self.kl + kr + 3, self.kr_ - kr - 3                                # the glowing dial
        d0, d1 = y0 + 2, y0 + bh * 0.62
        warm = 1.0 if cx.on else 0.25
        warm *= 1 - 0.35 * cx.noise * (0.5 + 0.5 * math.sin(cx.t * 31))
        p.rect(a, d0, b, d1, C((255, 196, 104)) * warm, C((206, 120, 40)) * warm, r=1.5)
        p.rect(a, d0, b, d0 + 1, C((120, 70, 26)) * warm)
        m = (d0 + d1) / 2
        for i in range(41):
            x = a + 2 + (b - a - 4) * i / 40
            p.line(x, m - (2.2 if i % 5 == 0 else 1.0), x, m + 0.6, C((70, 30, 10)), 0.7, 0.8)
        nx = a + 2 + (b - a - 4) * cx.dial
        p.glow(nx, m, 6, (255, 80, 30), 0.5 * warm)
        p.line(nx, d0 + 0.6, nx, d1 - 0.6, (220, 24, 16), 1.3)
        self.dialbox = (a, b, d0, d1)
        cx.click(a, d0, b, d1, "band")
        n = 5
        by0, by1 = y0 + bh * 0.70, y1 - 1.5
        bw = (b - a + 4) / n
        self.btn = []
        for i in range(n):
            bx = a - 2 + i * bw
            on = cx.preset_on == i + 1
            p.rect(bx + 0.8, by0 + (1 if on else 0), bx + bw - 0.8, by1, (252, 252, 252) if not on else (255, 226, 160), (120, 124, 132) if not on else (170, 110, 50), r=1)
            self.btn.append((bx + bw / 2, by0, by1))
            cx.click(bx, by0, bx + bw, by1, f"preset-{i + 1}")
        if self.gl:                                                              # clock on the left, signal on the right
            R = self.gR
            for i in range(12):
                an = i * TAU / 12
                p.line(self.gl + R * 0.80 * math.sin(an), self.gy - R * 0.80 * math.cos(an), self.gl + R * 0.94 * math.sin(an), self.gy - R * 0.94 * math.cos(an), (230, 236, 220), 0.9)
            if cx.local:
                hh, mm = cx.local.hour % 12 + cx.local.minute / 60, cx.local.minute
                for an, ln, wd in ((hh * TAU / 12, 0.50, 1.6), (mm * TAU / 60, 0.76, 1.1)):
                    p.line(self.gl, self.gy, self.gl + R * ln * math.sin(an), self.gy - R * ln * math.cos(an), (244, 244, 236), wd)
                an = cx.local.second * TAU / 60
                p.line(self.gl, self.gy, self.gl + R * 0.8 * math.sin(an), self.gy - R * 0.8 * math.cos(an), (255, 80, 50), 0.7)
            p.disc(self.gl, self.gy, 1.2, (255, 90, 60))
            lv = min(max((20 * math.log10(max(cx.left, cx.right, 1e-4)) + 42) / 36, 0), 1)
            for i in range(9):
                an = (-120 + 30 * i) * math.pi / 180
                p.line(self.gr + R * 0.80 * math.sin(an), self.gy - R * 0.80 * math.cos(an), self.gr + R * 0.94 * math.sin(an), self.gy - R * 0.94 * math.cos(an),
                       (255, 80, 60) if i > 6 else (230, 236, 220), 0.9)
            an = (-120 + 240 * lv) * math.pi / 180
            p.line(self.gr - R * 0.15 * math.sin(an), self.gy + R * 0.15 * math.cos(an), self.gr + R * 0.78 * math.sin(an), self.gy - R * 0.78 * math.cos(an), (255, 90, 50), 1.2)
            p.disc(self.gr, self.gy, 1.4, (200, 204, 210))

    def words(self, cx, rad):
        a, b, d0, d1 = self.dialbox
        ink = rgb(66, 26, 8)
        for i, f in enumerate((88, 92, 96, 100, 104, 108)):
            cx.text(a + 2 + (b - a - 4) * i / 5 + (0 if i < 5 else -1), d0 + 2.2, str(f), ink, center=True, bold=True)
        wide = int(b - a - 2)
        # the station name scrolls along the bottom of the dial like a paper strip
        s = cx.name if cx.on else "off"
        cx.text((a + b) / 2, d1 - 2.2, fit(s, wide, pad=False), ink, center=True, bold=True)
        for i, (x, y0, y1) in enumerate(self.btn):
            cx.text(x, (y0 + y1) / 2, str(i + 1), rgb(40, 40, 46), center=True, bold=True)
        if self.gl and self.gR > 7:
            cx.text(self.gl, self.gy + self.gR * 0.45, cx.clock[:8], rgb(150, 160, 150), center=True)
            cx.text(self.gr, self.gy + self.gR * 0.45, "SIGNAL", rgb(150, 160, 150), center=True)
        cx.text(self.kl, self.ky + self.kR + 2.4, "VOL", rgb(170, 172, 178), center=True)
        cx.text(self.kr_, self.ky + self.kR + 2.4, "TUNE", rgb(170, 172, 178), center=True)
        if cx.on and cx.place and cx.h > 24 and cx.w > 60:                        # the town sign by the road
            town = fit(cx.place.split(",")[0].upper(), 20, pad=False)
            n = text_width(town) + 4
            sx, sy = cx.x + int(cx.w * 0.70), cx.y + max(self.hz // 2 - 1, 1)
            if sx + n < cx.x + cx.w - 5:
                g = mix(rgb(8, 40, 22), rgb(16, 118, 66), 0.35 + 0.65 * self.lit)
                fg = mix(rgb(120, 130, 120), rgb(246, 250, 246), 0.4 + 0.6 * self.lit)
                cx.scr.put(sy, sx, " " * n, fg, g)
                cx.scr.put(sy + 1, sx, "  " + town + "  ", fg | BOLD, g)
                cx.scr.put(sy + 2, sx, " " * n, fg, g)
                for r in range(3, 3 + max((self.top - self.hz) // 6, 1)):
                    cx.scr.put(sy + r, sx + 2, "\u2588", rgb(110, 112, 116))
                    cx.scr.put(sy + r, sx + n - 3, "\u2588", rgb(110, 112, 116))


# ---- 2. The cathedral ----------------------------------------------------------------------------------------------
class Cathedral(Radio):
    name, speaker = "Cathedral", "Cathedral"

    def __init__(self):
        super().__init__()
        self.eye = 0.0

    def cabinet(self, p, cx):
        w, h = p.w, p.h
        p.rect(0, 0, w, h, (58, 40, 40), (30, 20, 24))                            # wallpaper, table
        for x in range(0, w, 8):
            p.rect(x, 0, x + 3.5, h, (74, 50, 46), (38, 26, 28))
        for y in range(4, int(h * 0.88), 9):
            for x in range(2 + (y // 9 % 2) * 4, w, 8):
                p.disc(x, y, 1.0, (112, 78, 58))
        p.rect(0, h * 0.88, w, h, (104, 60, 30), (44, 24, 14))
        p.rect(0, h * 0.88, w, h * 0.88 + 1, (150, 92, 50))
        c, b, W = self.c, self.b, self.W
        p.rect(c - W - 3, b - 1, c + W + 5, b + 3, (0, 0, 0), alpha=0.4, r=2)
        for k, (g, c0, c1) in enumerate(((0, (78, 38, 16), (54, 24, 10)), (1.6, (168, 94, 42), (104, 50, 20)), (4.0, (134, 70, 30), (86, 40, 16)))):
            self.arch(p, c, b - (0 if k == 0 else 1), W - g, self.H - g, c0, c1)
        grain = np.random.default_rng(5).normal(0, 7, (1, w * SS, 1)).astype(np.float32) + np.random.default_rng(6).normal(0, 2, (h * SS, w * SS, 1))
        m = np.abs(p.a - C((150, 82, 36))).sum(2) < 170                              # only on the wood
        p.a[m] += np.broadcast_to(grain, p.a.shape)[m]
        p.rect(c - W - 1, b - 3.4, c + W + 1, b + 1, (112, 58, 24), (58, 26, 10), r=1)
        s = self.sp                                                               # speaker opening: three gothic windows
        p.disc(c, s[1], s[2] + 1.4, (70, 34, 14), (196, 116, 56))
        p.disc(c, s[1], s[2], (150, 116, 64), (96, 68, 34))
        bx = p._box(c - s[2], s[1] - s[2], c + s[2], s[1] + s[2])                      # woven speaker cloth
        if bx:
            sl, xx, yy = bx
            weave = ((np.floor(xx * SS) + np.floor(yy * SS)) % 2 > 0) & (np.hypot(xx - c, yy - s[1]) < s[2] - 0.4)
            p.a[sl][weave] *= 0.84
        for off in (-0.42, 0.0, 0.42):
            x = c + s[2] * off
            p.rect(x + s[2] * 0.17, s[1] - s[2], x + s[2] * 0.25, s[1] + s[2] * 0.96, (112, 58, 26), (78, 38, 16)) if off < 0.4 else None
            p.ring(x, s[1] - s[2] * 0.30, s[2] * 0.24, 1.2, (142, 78, 36), a0=math.pi, a1=TAU)

    @staticmethod
    def arch(p, c, b, W, H, c0, c1):
        top = b - H
        p.disc(c, top + W * 1.05, W, c0, c1, sy=1.05)
        p.rect(c - W, top + W * 1.05, c + W, b, C(c0) * 0.45 + C(c1) * 0.55, c1)

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        self.b = h * 0.92
        self.H = min(self.b * 0.94, w * 1.05)
        self.W = min(self.H * 0.42, w * 0.44)
        self.c = c = w / 2
        top = self.b - self.H
        self.sp = (c, top + self.H * 0.33, min(self.W * 0.68, self.H * 0.23))
        p = self.cached(cx, self.cabinet)
        k = cx.bass if cx.on else 0
        p.glow(c, self.sp[1], self.sp[2], (90, 60, 26), 0.25 * k)
        dy, dR = self.b - self.H * 0.225, min(self.W * 0.56, self.H * 0.24)         # half moon dial
        warm = (1.0 if cx.on else 0.18) * (1 - 0.3 * cx.noise)
        p.ring(c, dy, dR + 0.8, 1.8, (214, 170, 92), (112, 74, 30), a0=math.pi, a1=TAU)
        b = p._box(c - dR, dy - dR, c + dR, dy)
        if b:
            sl, xx, yy = b
            r = np.hypot(xx - c, yy - dy)
            col = C((255, 214, 130)) - np.clip(r / dR, 0, 1)[..., None] * C((60, 90, 70))
            p._lay(sl, np.where(yy <= dy, dR - r, -9), col * warm)
        for i in range(21):
            an = math.pi + math.pi * (0.04 + 0.92 * i / 20)
            p.line(c + dR * (0.72 if i % 4 else 0.62) * math.cos(an), dy + dR * (0.72 if i % 4 else 0.62) * math.sin(an), c + dR * 0.84 * math.cos(an), dy + dR * 0.84 * math.sin(an), (80, 40, 16), 0.8)
        an = math.pi + math.pi * (0.04 + 0.92 * cx.dial)
        p.line(c, dy, c + dR * 0.92 * math.cos(an), dy + dR * 0.92 * math.sin(an), (150, 20, 12), 1.2)
        p.disc(c, dy, 1.8, (200, 160, 90), (90, 60, 26))
        p.glow(c, dy - dR * 0.4, dR * 1.7, (120, 74, 24), 0.35 * warm)
        cx.click(c - dR, dy - dR, c + dR, dy, "band")
        ey, eR = top + self.H * 0.065 + 1, max(self.W * 0.13, 2.4)                 # magic eye: the shadow closes on a strong signal
        sig = 0 if not cx.on else min(0.25 + 1.5 * max(cx.left, cx.right) ** 0.5, 1) * (1 - 1.4 * cx.noise)
        self.eye += (max(sig, 0) - self.eye) * min(cx.dt * 9, 1)
        p.disc(c, ey, eR + 1.2, (212, 168, 90), (96, 62, 26))
        p.disc(c, ey, eR, (6, 22, 12))
        if cx.on:
            b = p._box(c - eR, ey - eR, c + eR, ey + eR)
            if b:
                sl, xx, yy = b
                r, a = np.hypot(xx - c, yy - ey), np.abs((np.arctan2(xx - c, yy - ey)))
                shade = np.clip((a - (1 - self.eye) * 1.35) * 5, 0, 1)
                p._lay(sl, np.where(shade > 0.05, np.minimum(eR - r, r - eR * 0.34), -9), C((70, 255, 130)), shade.mean() * 0 + 1)
            p.glow(c, ey, eR * 3, (20, 110, 50), 0.5)
        ky, kr = self.b - self.H * 0.115, max(self.W * 0.105, 2.2)
        for off, ang, act in ((-0.52, vol_angle(0 if cx.muted else cx.volume), "vol"), (0, cx.dial * TAU * 6, "tune"), (0.52, 0.6, "tone")):
            x = c + self.W * off
            p.knob(x, ky, kr * (1.25 if off == 0 else 1), ang, (132, 72, 34), (40, 18, 8), (250, 214, 140))
            cx.click(x - kr, ky - kr, x + kr, ky + kr, act)
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        ink = rgb(74, 34, 12)
        for i, f in enumerate(("55", "70", "90", "120", "160")):
            an = math.pi + math.pi * (0.08 + 0.84 * i / 4)
            cx.text(c + dR * 0.46 * math.cos(an), dy + dR * 0.50 * math.sin(an), f, ink, center=True, bold=True)
        s = fit(cx.name if cx.on else "warming up", int(self.W * 2 - 4), pad=False)
        cx.text(c, self.b - 1.5, s, rgb(250, 214, 140), center=True, bold=True)
        if cx.title and cx.on:
            cx.text(c, h - 2, fit(cx.title, cx.w - 4, pad=False), rgb(214, 180, 140), center=True)
        side = (cx.w - self.W * 2) / 2
        if side > 16:                                                             # a framed postcard and a wall clock
            cx.text(side / 2, h * 0.30, fit(cx.place, int(side - 4), pad=False), rgb(222, 190, 150), center=True)
            cx.text(side / 2, h * 0.30 + 2, cx.clock, rgb(180, 146, 112), center=True)


# ---- 3. The boombox ------------------------------------------------------------------------------------------------
class Boombox(Radio):
    name, speaker = "Boombox", "Boombox"

    def __init__(self):
        super().__init__()
        self.reel = 0.0
        self.vu = [0.0, 0.0]

    def case(self, p, cx):
        w, h = p.w, p.h
        p.rect(0, 0, w, h, (28, 22, 46), (14, 10, 24))
        rnd = random.Random(1986)
        for _ in range(w * h // 260):                                              # wallpaper from 1986
            x, y, k, col = rnd.randrange(w), rnd.randrange(h), rnd.randrange(3), rnd.choice(((230, 70, 150), (60, 200, 210), (240, 210, 70)))
            if k == 0:
                p.line(x, y, x + 3, y + 2.5, col, 1, 0.45)
            elif k == 1:
                p.ring(x, y, 1.8, 0.9, col, alpha=0.45)
            else:
                p.disc(x, y, 0.9, col, alpha=0.45)
        x0, y0, x1, y1 = self.b
        p.line(x0 + 10, y0 + 1, x0 + 10, y0 - self.hh, (150, 154, 162), 2.4)
        p.line(x1 - 10, y0 + 1, x1 - 10, y0 - self.hh, (150, 154, 162), 2.4)
        p.rect(x0 + 8, y0 - self.hh - 1.5, x1 - 8, y0 - self.hh + 1.5, (90, 92, 100), (34, 34, 40), r=1.5)
        p.line(x1 - 6, y0, min(x1 + 8, w - 2), max(y0 - self.hh * 2.4, 1), (220, 224, 230), 0.9)
        p.rect(x0 + 1.5, y0 + 2, x1 + 1.5, y1 + 2, (0, 0, 0), r=3, alpha=0.5)
        p.rect(x0, y0, x1, y1, (214, 218, 224), (112, 116, 126), r=3)
        p.rect(x0 + 1.4, y0 + 1.4, x1 - 1.4, y1 - 1.4, (176, 180, 188), (132, 136, 146), r=2)
        p.rect(x0 + 2, y0 + 2, x1 - 2, self.ty, (40, 42, 50), (24, 26, 32), r=1)
        for sx in self.sx:
            p.disc(sx, self.sy, self.R + 1.6, (240, 242, 246), (74, 78, 88))
            p.disc(sx, self.sy, self.R + 0.2, (22, 22, 26))

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        self.hh = max(h * 0.08, 3)
        bw = min(w - 4, h * 1.95)
        bh = min(bw * 0.50, h * 0.80)
        x0, y0 = (w - bw) / 2, (h - bh) / 2 + self.hh * 0.6
        self.b = (x0, y0, x0 + bw, y0 + bh)
        self.ty = y0 + bh * 0.27
        self.R = min(bh * 0.325, bw * 0.128)
        self.sy = self.ty + (y0 + bh - self.ty) / 2 + 0.3
        self.sx = (x0 + self.R + 5, x0 + bw - self.R - 5)
        p = self.cached(cx, self.case)
        thump = cx.bass * (1 if cx.on else 0)
        for sx in self.sx:                                                          # cones move with the bass
            R = self.R * (0.90 + 0.05 * thump)
            p.disc(sx, self.sy, R, (66, 66, 74), (34, 34, 40))
            for k in (0.92, 0.80, 0.68):
                p.ring(sx, self.sy, R * k, 0.8, (24, 24, 28), (92, 92, 102), alpha=0.8)
            r2 = R * (0.40 + 0.10 * thump)
            p.disc(sx, self.sy, r2, (150, 154, 164), (62, 64, 74))
            p.disc(sx - r2 * 0.25, self.sy - r2 * 0.3, r2 * 0.35, (228, 232, 240), alpha=0.5)
            for a in range(4):
                an = a * TAU / 4 + 0.785
                p.disc(sx + (self.R + 0.9) * math.cos(an), self.sy + (self.R + 0.9) * math.sin(an), 0.8, (60, 62, 70))
        a, b = self.sx[0] + self.R + 4, self.sx[1] - self.R - 4                      # cassette well
        c0, c1 = self.ty + 2.5, self.b[3] - bh * 0.15
        p.rect(a, c0, b, c1, (30, 30, 36), (14, 14, 18), r=1.5)
        t0, t1 = c0 + 1.5, c1 - 1.5
        p.rect(a + 2, t0, b - 2, t1, (56, 58, 66), (38, 40, 48), r=1)
        lab = t0 + (t1 - t0) * 0.42
        p.rect(a + 3.5, t0 + 1, b - 3.5, lab, (250, 240, 214), (232, 214, 176))
        p.rect(a + 3.5, lab - 1, b - 3.5, lab, (226, 70, 60))
        m = (a + b) / 2
        ry = lab + (t1 - lab) * 0.52
        rr = max(min((t1 - lab) * 0.40, (b - a) * 0.12), 1.6)
        self.reel += cx.dt * 2.4 * (1 if cx.on and cx.noise < 0.2 else 0)
        dx = (b - a) * 0.20
        p.rect(m - dx - rr - 1, ry - rr - 0.8, m + dx + rr + 1, ry + rr + 0.8, (18, 16, 18), r=rr)
        for sx, tape in ((m - dx, 1.5), (m + dx, 1.15)):
            p.disc(sx, ry, rr * tape, (62, 40, 30))
            p.disc(sx, ry, rr * 0.8, (236, 238, 240), (176, 180, 188))
            p.disc(sx, ry, rr * 0.42, (20, 20, 24))
            for k in range(3):
                an = self.reel + k * TAU / 3
                p.line(sx + rr * 0.3 * math.cos(an), ry + rr * 0.3 * math.sin(an), sx + rr * 0.75 * math.cos(an), ry + rr * 0.75 * math.sin(an), (60, 62, 70), 0.9)
        x0, y0, x1, y1 = self.b
        kr = min((self.ty - y0) * 0.30, 4.5)
        ky = (y0 + 2 + self.ty) / 2
        self.kx = (x0 + 5 + kr, x1 - 5 - kr)
        p.knob(self.kx[0], ky, kr, vol_angle(0 if cx.muted else cx.volume), (226, 228, 234), (70, 74, 84))
        p.knob(self.kx[1], ky, kr, cx.dial * TAU * 6, (226, 228, 234), (70, 74, 84))
        cx.click(self.kx[0] - kr, ky - kr, self.kx[0] + kr, ky + kr, "vol")
        cx.click(self.kx[1] - kr, ky - kr, self.kx[1] + kr, ky + kr, "tune")
        d0, d1 = self.kx[0] + kr + 5, self.kx[1] - kr - 5                              # dial strip and level lights
        warm = 1.0 if cx.on else 0.3
        dy = y0 + 3.2
        dh = (self.ty - y0) * 0.44
        p.rect(d0, dy, d1, dy + dh, C((24, 60, 70)) * warm + 6, C((14, 34, 46)) * warm + 6)
        for i in range(int(d1 - d0) // 3):
            x = d0 + 1.5 + i * 3
            p.line(x, dy + dh * 0.62, x, dy + dh - 0.6, C((90, 210, 220)) * warm, 0.6)
        nx = d0 + 1 + (d1 - d0 - 2) * cx.dial
        p.line(nx, dy, nx, dy + dh, (255, 70, 50), 1.1)
        cx.click(d0, dy, d1, dy + dh, "band")
        ly = dy + dh + 1.4
        for ch, v in enumerate((cx.left, cx.right)):
            lv = min(max((20 * math.log10(max(v, 1e-4)) + 40) / 36, 0), 1) if cx.on else 0
            self.vu[ch] = max(lv, self.vu[ch] - cx.dt * 1.4)
            n = int((d1 - d0) / 2.4)
            for i in range(n):
                f = i / max(n - 1, 1)
                col = C((255, 60, 50) if f > 0.82 else (255, 200, 60) if f > 0.62 else (70, 240, 110))
                p.rect(d0 + i * 2.4, ly + ch * 2.0, d0 + i * 2.4 + 1.5, ly + ch * 2.0 + 1.1, col * (1.0 if f < self.vu[ch] else 0.16))
        n = 6                                                                         # the big satisfying keys
        ky0, ky1 = c1 + 1.5, y1 - 2
        for i in range(n):
            bx = a + (b - a) * i / n
            p.rect(bx + 0.4, ky0, bx + (b - a) / n - 0.4, ky1, (72, 74, 84) if i else (190, 50, 46), (30, 30, 38) if i else (100, 20, 20), r=0.8)
            cx.click(bx, ky0, bx + (b - a) / n, ky1, ("record", "pause", "rewind", "live", "scan", "random")[i])
        self.keys = [(a + (b - a) * (i + 0.5) / n, (ky0 + ky1) / 2) for i in range(n)]
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        wd = int(b - a - 9)
        cx.text(m, t0 + 2, fit(cx.name if cx.on else "insert station", wd, pad=False), rgb(40, 34, 60), center=True, bold=True)
        if lab - t0 > 5:
            cx.text(m, t0 + 4.2, fit(cx.title or cx.place, wd, pad=False), rgb(150, 50, 50), center=True)
        if (b - a) / n >= 5:
            for (x, y), s in zip(self.keys, ("REC", "II", "<<", "LIVE", "SCAN", "DICE")):
                cx.text(x, y, s, rgb(236, 238, 242), center=True, bold=True)


# ---- 4. The shortwave receiver ---------------------------------------------------------------------------------------
class Shortwave(Radio):
    name, speaker = "Shortwave", "Shortwave"

    def __init__(self):
        super().__init__()
        self.fall = None
        self.acc = 0.0
        self.rng = np.random.default_rng(7)

    def rack(self, p, cx):
        w, h = p.w, p.h
        p.rect(0, 0, w, h, (74, 80, 78), (44, 48, 48))
        p.noise(2.2)
        p.rect(0, 0, w, 1, (130, 138, 134))
        for x in (3, w - 4):
            for y in (3, h - 4):
                p.disc(x, y, 1.5, (190, 194, 190), (70, 74, 72))
                p.line(x - 1, y - 0.5, x + 1, y + 0.5, (40, 40, 40), 0.7)
        x0, y0, x1, y1 = self.win
        p.rect(x0 - 1.5, y0 - 1.5, x1 + 1.5, y1 + 1.5, (22, 24, 24), (120, 126, 122), r=1)
        a, b, c, d = self.vfd
        p.rect(a - 1.5, b - 1.5, c + 1.5, d + 1.5, (22, 24, 24), (120, 126, 122), r=1)

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        top = max(int(h * 0.30) // 2 * 2, 12)
        self.vfd = (6, 4, w * 0.56, top - 4)
        self.win = (6, top, w - 6, h - max(h * 0.18, 8))
        p = self.cached(cx, self.rack)
        a, b, c, d = self.vfd
        c0 = cx.colors
        on = C(c0.curve) if cx.on else C(c0.curve) * 0.2
        p.rect(a, b, c, d, (4, 12, 14))
        kh = d - b
        dw = min(kh * 0.42, (c - a) / 9.5)
        freq = cx.freq or "-----"
        end = seven_seg(p, a + 3, b + kh * 0.22, dw, kh * 0.52, freq, on, C(c0.curve) * 0.07 + 3, max(kh * 0.09, 1.1))
        sx0, sx1 = w * 0.60, w - 7                                                      # S meter
        p.rect(sx0, b, sx1, d, (250, 236, 196), (226, 198, 140), r=1)
        px, py, R = (sx0 + sx1) / 2, d + kh * 0.55, kh * 1.30
        for i in range(13):
            an = (-48 + 8 * i) * math.pi / 180
            p.line(px + R * 0.92 * math.sin(an), py - R * 0.92 * math.cos(an), px + R * math.sin(an), py - R * math.cos(an), (200, 40, 30) if i > 8 else (40, 36, 30), 0.8)
        sig = min(max((20 * math.log10(max(cx.left, cx.right, 1e-4)) + 45) / 40, 0), 1) if cx.on else 0
        if cx.tuned and cx.on:                                                            # a real signal report
            sig = min(max((cx.tuned[2] + 121) / 78, 0), 1)
        self.sig = getattr(self, "sig", 0) + (sig - getattr(self, "sig", 0)) * min(cx.dt * 6, 1)
        an = (-48 + 96 * self.sig) * math.pi / 180
        p.line(px + R * 0.45 * math.sin(an), py - R * 0.45 * math.cos(an), px + R * 0.98 * math.sin(an), py - R * 0.98 * math.cos(an), (170, 20, 16), 1.0)
        x0, y0, x1, y1 = (int(v) for v in self.win)
        W, H = (x1 - x0) * SS, (y1 - y0) * SS
        if self.fall is None or self.fall.shape != (H, W):
            self.fall = np.zeros((H, W), np.float32)
        self.acc += cx.dt
        while self.acc > 1 / 30:                                                         # waterfall, mirrored like a real sideband pair
            self.acc = min(self.acc - 1 / 30, 0.1)
            half = W // 2
            v = np.interp(np.linspace(0, len(cx.lvl) - 1, half), np.arange(len(cx.lvl)), cx.lvl) if cx.on else np.zeros(half)
            row = np.concatenate((v[::-1], v, v[-1:]))[:W] * 1.05
            row = row + np.abs(self.rng.normal(0, 0.05 + 0.55 * cx.noise, W))
            row[W // 2 - 1:W // 2 + 1] = 0.8 if cx.on else 0
            self.fall = np.roll(self.fall, 1, axis=0)
            self.fall[0] = np.clip(row, 0, 1)
        lut = np.array([C(c0.solid_bg) * 0.6 + (C(c0.at(max(i / 63 - 0.06, 0))) - C(c0.solid_bg) * 0.6) * min(i / 16, 1) for i in range(64)], np.float32)
        p.a[y0 * SS:y1 * SS, x0 * SS:x1 * SS] = lut[(self.fall * 63).astype(int)]
        ky, kr = (y1 + 2 + h) / 2, max((h - y1) * 0.34, 2.5)
        for f, ang, act in ((0.10, vol_angle(0 if cx.muted else cx.volume), "vol"), (0.90, cx.dial * TAU * 8, "tune")):
            p.knob(w * f, ky, kr, ang, (60, 62, 64), (14, 14, 16), (240, 240, 230), ridges=16)
            cx.click(w * f - kr, ky - kr, w * f + kr, ky + kr, act)
        cx.click(x0, y0, x1, y1, "band")
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        ink = c0.curve if cx.on else c0.dim
        cx.text(end + 1, d - 4, "MHz", ink, bold=True)
        cx.text(end + 1, b + 2, cx.tuned[1].upper() if cx.tuned else "FM", c0.accent, bold=True)
        cx.text(sx0 + 2, d - 2, "S 1  3  5  7  9 +20", rgb(60, 50, 36)) if sx1 - sx0 > 24 else None
        s = fit(cx.name if cx.on else "no signal", int(w * 0.62), pad=False)
        cx.text(w / 2, ky - 2, s, rgb(236, 240, 232), center=True, bold=True)
        cx.text(w / 2, ky, fit(cx.title or cx.place, int(w * 0.62), pad=False), rgb(170, 180, 172), center=True)
        if h - y1 > 10:
            cx.text(w / 2, ky + 2, fit(f"{cx.place}   {cx.clock}   {cx.quality}", int(w * 0.62), pad=False), rgb(140, 150, 142), center=True)


# ---- 5. The laboratory --------------------------------------------------------------------------------------------------
class Lab(Radio):
    name, speaker = "Laboratory", "Hi-Fi"

    def __init__(self):
        super().__init__()
        self.rnd = random.Random(1818)
        self.bolts, self.flash, self.ladder = [], 0.0, 0.0

    def room(self, p, cx):
        w, h = p.w, p.h
        p.rect(0, 0, w, h, (34, 40, 46), (16, 20, 24))
        rnd = random.Random(3)
        for r, y in enumerate(range(0, int(h * 0.8), 6)):                                  # stone wall
            x = -(r % 2) * 6
            while x < w:
                bw = rnd.randint(9, 15)
                k = rnd.uniform(0.85, 1.2)
                p.rect(x + 0.6, y + 0.6, x + bw - 0.6, y + 5.4, C((44, 52, 58)) * k, C((26, 31, 36)) * k, r=1)
                x += bw
        p.rect(0, h * 0.80, w, h, (46, 40, 36), (20, 17, 16))
        p.rect(0, h * 0.80, w, h * 0.80 + 1, (80, 72, 64))
        ax, ay, aR = w / 2, h * 0.21, min(h * 0.17, w * 0.11)                               # arched window with a stormy moon
        p.disc(ax, ay, aR + 1.5, (70, 78, 84))
        p.rect(ax - aR - 1.5, ay, ax + aR + 1.5, ay + aR * 1.1, (70, 78, 84))
        p.disc(ax, ay, aR, (30, 34, 70), (60, 52, 96))
        p.rect(ax - aR, ay, ax + aR, ay + aR * 1.1 - 1, (46, 44, 84), (74, 60, 104))
        p.disc(ax + aR * 0.35, ay - aR * 0.2, aR * 0.32, (236, 236, 208))
        for k in (-0.33, 0.33):
            p.line(ax + aR * k, ay - aR, ax + aR * k, ay + aR * 1.1, (40, 44, 50), 0.9)
        for x in self.coil:                                                                   # Tesla coils
            b, t = h * 0.86, self.cy
            p.rect(x - self.cw * 1.9, b - 3, x + self.cw * 1.9, b + 2, (92, 62, 40), (46, 28, 18), r=1)
            p.rect(x - self.cw, t, x + self.cw, b - 3, (120, 66, 34), (92, 46, 24), horiz=True)
            for y in range(int(t), int(b - 3), 2):
                p.line(x - self.cw, y, x + self.cw, y + 0.6, (232, 146, 84), 0.8, 0.8)
            p.disc(x, t - self.cw * 0.6, self.cw * 2.1, (226, 230, 236), (84, 90, 104), sy=0.42)
        x0, y0, x1, y1 = self.rb                                                                # the radio on the bench, wired to both coils
        p.rect(x0 - 7, y1, x1 + 7, y1 + 2.5, (120, 126, 130), (58, 62, 66), r=1)
        p.line(x0, y1 + 2, x0 - 3, h * 0.95, (90, 94, 98), 1.6)
        p.line(x1, y1 + 2, x1 + 3, h * 0.95, (90, 94, 98), 1.6)
        for sx, d in ((x0, -1), (x1, 1)):
            p.rect(min(sx, sx + d * 3.5), (y0 + y1) / 2 - 1, max(sx, sx + d * 3.5), (y0 + y1) / 2 + 1, (210, 214, 220), (100, 104, 112))
            p.rect(sx + d * 3.5 - 0.9, (y0 + y1) / 2 - 2, sx + d * 3.5 + 0.9, (y0 + y1) / 2 + 2, (190, 194, 200), (90, 94, 102))
        p.rect(x0, y0, x1, y1, (96, 140, 84), (50, 84, 52), r=2.5)

    def draw(self, cx):
        w, h = cx.w, cx.h * 2
        self.cw = max(min(w * 0.028, 4), 1.6)
        self.coil = (w * 0.13, w * 0.87)
        self.cy = h * 0.36
        rw, rh = min(w * (0.30 if w > 70 else 0.42), 52), min(h * 0.24, 20)
        self.rb = (w / 2 - rw / 2, h * 0.74 - rh, w / 2 + rw / 2, h * 0.74)
        p = self.cached(cx, self.room)
        x0, y0, x1, y1 = self.rb
        self.flash = max(self.flash - cx.dt * 5, 0)
        if cx.on and (cx.beat > 0.9 or (cx.noise > 0.2 and self.rnd.random() < 0.3)) and len(self.bolts) < 5:
            self.flash = 1.0
            a, b = self.coil[0], self.coil[1]
            tip = self.cy - self.cw * 0.8
            ends = self.rnd.choice(((a, tip, b, tip), (a, tip, x0 - 3, (y0 + y1) / 2), (b, tip, x1 + 3, (y0 + y1) / 2), (a, tip, a + w * 0.12, 1), (b, tip, b - w * 0.12, 1)))
            self.bolts.append([0.20, self.strike(*ends)])
        for x in self.coil:
            p.glow(x, self.cy - self.cw, self.cw * 6, (90, 70, 210), 0.25 + 0.8 * cx.bass * (1 if cx.on else 0))
        if self.flash:
            p.a *= 1 + 0.35 * self.flash
        if w > 70:                                                                                  # Jacob's ladder climbing with the treble
            jx, jb, jt = w * 0.255, h * 0.86, h * 0.50
            p.rect(jx - 4, jb - 1, jx + 4, jb + 1.5, (70, 60, 54))
            p.line(jx - 1.2, jb, jx - 4.5, jt, (190, 196, 204), 0.8)
            p.line(jx + 1.2, jb, jx + 4.5, jt, (190, 196, 204), 0.8)
            if cx.on:
                self.ladder = (self.ladder + cx.dt * (0.5 + cx.high * 1.6)) % 1.0
                f = self.ladder
                yy, hw = jb + (jt - jb) * f, 1.2 + 3.3 * f
                pts = [(jx - hw + 2 * hw * i / 5, yy - math.sin(i / 5 * math.pi) * 2 + (self.rnd.uniform(-1, 1) if 0 < i < 5 else 0)) for i in range(6)]
                for (a, b), (c, d) in zip(pts, pts[1:]):
                    p.line(a, b, c, d, (210, 220, 255), 0.9)
                p.glow(jx, yy, 8, (100, 110, 255), 0.7)
            ox, oy, oR = w * 0.745, h * 0.66, min(h * 0.11, w * 0.06)                                   # round oscilloscope
            p.rect(ox - oR - 2, oy - oR - 2, ox + oR + 2, oy + oR + 6, (70, 74, 78), (36, 38, 42), r=1.5)
            p.rect(ox - 1, oy + oR + 6, ox + 1, h * 0.86, (50, 52, 56))
            p.disc(ox, oy, oR, (6, 26, 14))
            if cx.on and cx.stereo is not None and len(cx.stereo) > 600:
                s = cx.stereo[-600:, 0]
                g = 0.8 / max(float(np.abs(s).max()), 0.05)
                n = int(oR * 2)
                pts = [(ox - oR + i + 0.5, oy - float(s[int(i * 599 / n)]) * g * oR * 0.8) for i in range(n)]
                for (a, b), (c, d) in zip(pts, pts[1:]):
                    if math.hypot(a - ox, b - oy) < oR and math.hypot(c - ox, d - oy) < oR:
                        p.line(a, b, c, d, (110, 255, 140), 0.9)
            p.glow(ox, oy, oR * 1.6, (20, 90, 40), 0.4 if cx.on else 0.05)
        warm = 1.0 if cx.on else 0.25
        kr = min(rh * 0.18, 4.2)
        ky = y0 + rh * 0.76
        a, b = x0 + 5, x1 - 5
        p.rect(a, y0 + rh * 0.24, b, y0 + rh * 0.60, C((224, 255, 170)) * warm, C((130, 200, 70)) * warm, r=1)                      # dial, eyes for knobs
        nx = a + 1 + (b - a - 2) * cx.dial
        p.line(nx, y0 + rh * 0.24, nx, y0 + rh * 0.60, (190, 30, 30), 1.2)
        cx.click(a, y0 + rh * 0.24, b, y0 + rh * 0.60, "band")
        ga, gb = x0 + kr * 2 + 4, x1 - kr * 2 - 4
        n = max(int((gb - ga) / 2.2), 3)
        for i in range(n):                                                                                                       # the grille is its grin
            v = cx.lvl[int(i / n * (len(cx.lvl) - 1))] if cx.on and len(cx.lvl) else 0
            c = y0 + rh * 0.80
            p.line(ga + 1 + i * 2.2, c - 1 - v * rh * 0.10, ga + 1 + i * 2.2, c + 1 + v * rh * 0.10, C((24, 40, 26)) + C((160, 255, 120)) * v, 1.1)
        for x, ang, act in ((x0 + kr + 2.5, vol_angle(0 if cx.muted else cx.volume), "vol"), (x1 - kr - 2.5, cx.dial * TAU * 6, "tune")):
            p.knob(x, ky, kr, ang, (232, 224, 190), (90, 80, 50), (40, 60, 40))
            cx.click(x - kr, ky - kr, x + kr, ky + kr, act)
        keep = []
        for bolt in self.bolts:
            bolt[0] -= cx.dt
            if bolt[0] > 0:
                keep.append(bolt)
                f = bolt[0] / 0.20
                for a_, b_, c_, d_, wd in bolt[1]:
                    p.line(a_, b_, c_, d_, (120, 100, 255), wd + 1.6, 0.35 * f)
                for a_, b_, c_, d_, wd in bolt[1]:
                    p.line(a_, b_, c_, d_, (236, 232, 255), wd, min(f * 1.4, 1))
        self.bolts = keep
        p.finish()
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        cx.text((a + b) / 2, y0 + rh * 0.42, fit(cx.freq if cx.on else "- - -", int(b - a), pad=False), rgb(24, 50, 20), center=True, bold=True)
        cx.text(w / 2, h * 0.86, fit(cx.name if cx.on else "coils charged, dial ready", int(w * 0.5), pad=False), rgb(200, 255, 170), center=True, bold=True)
        cx.text(w / 2, h * 0.86 + 2, fit(cx.title if cx.on else "", int(w * 0.6), pad=False), rgb(214, 224, 210), center=True)
        cx.text(w / 2, h * 0.86 + 4, fit(f"{cx.place}  {cx.clock}", int(w * 0.5), pad=False), rgb(140, 156, 146), center=True)

    def strike(self, x0, y0, x1, y1, width=1.3, depth=0):
        segs, pts = [], [(x0, y0), (x1, y1)]
        amp = math.hypot(x1 - x0, y1 - y0) * 0.16
        for _ in range(4):
            new = [pts[0]]
            for (a, b), (c, d) in zip(pts, pts[1:]):
                new += [((a + c) / 2 + self.rnd.uniform(-amp, amp) * 0.6, (b + d) / 2 + self.rnd.uniform(-amp, amp)), (c, d)]
            pts, amp = new, amp * 0.55
        for (a, b), (c, d) in zip(pts, pts[1:]):
            segs.append((a, b, c, d, width))
        if depth == 0:
            for _ in range(2):
                a, b = pts[self.rnd.randrange(3, len(pts) - 3)]
                segs += self.strike(a, b, a + self.rnd.uniform(-14, 14), b + self.rnd.uniform(4, 16), 0.7, 1)
        return segs


def make_all():
    return [Dash(), Cathedral(), Boombox(), Shortwave(), Lab()]
