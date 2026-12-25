"""Pictures. Everything is drawn as smooth shapes at SS samples per pixel, then shown in the best way the terminal allows:

  pixels   the picture itself, through the kitty graphics protocol (kitty, Ghostty, WezTerm, Konsole)
  dots     braille, two by four dots per cell in two colors: works everywhere, looks like a wall of tiny lamps
  mosaic   sextant blocks, two by three per cell: crisp solids, for terminals that draw them themselves
  blocks   quadrant blocks: the safest
"""
from __future__ import annotations

import math
import os

import numpy as np
from scipy.ndimage import uniform_filter

from .term import pack, unrgb

SS = max(2, min(int(os.environ.get("SHEA_SS", "4")) // 2 * 2, 12))   # samples per pixel, both ways (fixed when the program starts)
MODES = ("pixels", "dots", "mosaic", "blocks")
MODE = "dots"
_BIT = np.array([0x01, 0x08, 0x02, 0x10, 0x04, 0x20, 0x40, 0x80], np.uint32)   # braille bit of each of the 2x4 samples
_SEXT = np.array([32 if i == 0 else 0x258C if i == 21 else 0x2590 if i == 42 else 0x2588 if i == 63 else 0x1FB00 + i - 1 - (i > 21) - (i > 42) for i in range(64)], np.uint32)

# every way a cell can be cut in two with ordinary block characters: (glyph, samples in the ink color)
_CUTS = (("\u2580", "11110000"), ("\u258c", "10101010"), ("\u2598", "10100000"), ("\u259d", "01010000"), ("\u2596", "00001010"),
         ("\u2597", "00000101"), ("\u259a", "10100101"), ("\u2582", "00000011"), ("\u2586", "00111111"))
_GLYPH = np.array([ord(g) for g, _ in _CUTS], np.uint32)
_MASK = np.array([[int(k) for k in m] for _, m in _CUTS], np.float32)
_N1 = _MASK.sum(1)


def C(c):
    return np.array(unrgb(c) if isinstance(c, (int, np.integer)) else c, np.float32)


class Px:
    """An image for w by h cells. Coordinates are pixels, w across and 2h down, y pointing down, fractions welcome."""

    def __init__(self, w, h, color=(0, 0, 0)):
        self.w, self.h = w, h * 2
        self.a = np.empty((self.h * SS, w * SS, 3), np.float32)
        self.a[:] = C(color)
        self.m = None                                              # coverage, only for sprites

    def copy(self):
        p = Px.__new__(Px)
        p.w, p.h, p.a, p.m = self.w, self.h, self.a.copy(), None
        return p

    def _box(self, x0, y0, x1, y1):
        x0, y0 = max(int(math.floor(x0 * SS)), 0), max(int(math.floor(y0 * SS)), 0)
        x1, y1 = min(int(math.ceil(x1 * SS)) + 1, self.w * SS), min(int(math.ceil(y1 * SS)) + 1, self.h * SS)
        if x1 <= x0 or y1 <= y0:
            return None
        xx = (np.arange(x0, x1, dtype=np.float32) + 0.5) / SS
        yy = (np.arange(y0, y1, dtype=np.float32)[:, None] + 0.5) / SS
        return (slice(y0, y1), slice(x0, x1)), xx, yy

    def _lay(self, sl, d, color, alpha=1.0, top=1.0):
        """Blend color in. d is the signed distance in pixels, positive inside."""
        cov = np.clip(d * SS + 0.5, 0, top)[..., None] * alpha
        t = self.a[sl]
        t += (color - t) * cov
        if self.m is not None:
            self.m[sl] += (1 - self.m[sl]) * cov[..., 0]

    @staticmethod
    def _bevel(d, color, r, k=0.45):
        """Light from the upper left: a bright and a dark edge just inside a shape whose signed distance is d."""
        if min(d.shape) < 3 or SS < 4:
            return color
        gy, gx = np.gradient(d)
        f = ((gx * 0.55 + gy * 0.83) * SS * np.clip(1 - d / min(max(r * 0.10, 0.28), 0.9), 0, 1) * k)[..., None]
        return color + np.maximum(f, 0) * (255 - color) + np.minimum(f, 0) * color

    def _grad(self, c0, c1, t):
        c0 = C(c0)
        return c0 if c1 is None else c0 + (C(c1) - c0) * np.clip(t, 0, 1)[..., None]

    def rect(self, x0, y0, x1, y1, c, c2=None, r=0.0, alpha=1.0, horiz=False, bevel=None):
        """Filled (rounded) rectangle, optionally shaded from c to c2."""
        b = self._box(x0, y0, x1, y1)
        if b:
            sl, xx, yy = b
            hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
            r = max(min(r, hx, hy), 0)
            dx, dy = np.abs(xx - (x0 + hx)) - (hx - r), np.abs(yy - (y0 + hy)) - (hy - r)
            d = (np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) if r else 0) + np.minimum(np.maximum(dx, dy), 0 if r else 1e9) - r
            col = self._grad(c, c2, (xx - x0) / max(x1 - x0, 1) if horiz else (yy - y0) / max(y1 - y0, 1))
            m = min(hx, hy)
            if bevel or (bevel is None and r and 0.9 < m < 40 and alpha == 1):
                col = self._bevel(-d, col, m)
            self._lay(sl, -d, col, alpha)

    def disc(self, cx, cy, r, c, c2=None, alpha=1.0, sy=1.0, rot=0.0, bevel=False):
        """Filled circle, or an ellipse with sy (height over width) and rot, shaded from top (c) to bottom (c2)."""
        m = r * max(sy, 1.0) if rot else r
        b = self._box(cx - m, cy - (m if rot else r * sy), cx + m, cy + (m if rot else r * sy))
        if b:
            sl, xx, yy = b
            dx, dy = xx - cx, yy - cy
            if rot:
                k, s = math.cos(rot), math.sin(rot)
                dx, dy = dx * k + dy * s, dy * k - dx * s
            q = np.hypot(dx, dy / sy)
            d, col = (r - q) * min(sy, 1), self._grad(c, c2, (yy - cy + r * sy) / (2 * r * sy + 1e-6))
            self._lay(sl, d, self._bevel(d, col, r) if bevel else col, alpha)

    def ring(self, cx, cy, r, width, c, c2=None, alpha=1.0, a0=None, a1=None, sy=1.0):
        b = self._box(cx - r - width, cy - (r + width) * max(sy, .01), cx + r + width, cy + (r + width) * max(sy, .01))
        if b:
            sl, xx, yy = b
            d = width / 2 - np.abs(np.hypot(xx - cx, (yy - cy) / sy) - r)
            if a0 is not None:
                d = np.where((np.arctan2((yy - cy) / sy, xx - cx) - a0) % (2 * math.pi) <= a1 - a0, d, -9)
            self._lay(sl, d, self._grad(c, c2, (yy - cy + r) / (2 * r + 1e-6)), alpha, min(width * SS, 1.0))

    def line(self, x0, y0, x1, y1, c, width=1.0, alpha=1.0):
        m = width / 2 + 0.5
        b = self._box(min(x0, x1) - m, min(y0, y1) - m, max(x0, x1) + m, max(y0, y1) + m)
        if b:
            sl, xx, yy = b
            dx, dy = x1 - x0, y1 - y0
            t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / (dx * dx + dy * dy + 1e-6), 0, 1)
            self._lay(sl, width / 2 - np.hypot(xx - x0 - t * dx, yy - y0 - t * dy), C(c), alpha, min(width * SS, 1.0))

    def path(self, pts, c, width=1.0, alpha=1.0):
        for (a, b), (d, e) in zip(pts, pts[1:]):
            self.line(a, b, d, e, c, width, alpha)

    def glow(self, cx, cy, r, c, k=1.0, sy=1.0):
        """Added light, fading out to radius r."""
        b = self._box(cx - r, cy - r * sy, cx + r, cy + r * sy)
        if b:
            sl, xx, yy = b
            f = np.clip(1 - np.hypot(xx - cx, (yy - cy) / sy) / r, 0, 1) ** 2
            self.a[sl] += C(c) * (f * k)[..., None]

    def poly(self, pts, c, c2=None, alpha=1.0):
        """Filled convex polygon."""
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        b = self._box(min(xs), min(ys), max(xs), max(ys))
        if b:
            sl, xx, yy = b
            area = sum(xs[i] * ys[(i + 1) % len(pts)] - xs[(i + 1) % len(pts)] * ys[i] for i in range(len(pts)))
            sg = 1 if area > 0 else -1
            d = np.full((yy.shape[0], xx.shape[0]), 1e3, np.float32)
            for i in range(len(pts)):
                (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
                ln = math.hypot(x1 - x0, y1 - y0) or 1
                d = np.minimum(d, sg * ((x1 - x0) * (yy - y0) - (y1 - y0) * (xx - x0)) / ln)
            self._lay(sl, d, self._grad(c, c2, (yy - min(ys)) / max(max(ys) - min(ys), 1)), alpha)

    def fill(self, loops, c, c2=None, alpha=1.0, shade=0.0, soft=1.0):
        """Fill any outline, curved or not. loops: arrays of points. shade adds soft light from above, as on fur or cloth."""
        loops = [np.asarray(q, np.float32) for q in loops]
        al = np.concatenate(loops)
        b = self._box(al[:, 0].min() - 1, al[:, 1].min() - 1, al[:, 0].max() + 1, al[:, 1].max() + 1)
        if not b:
            return
        sl, _, yy = b
        V = 4                                                              # scan lines per sample row
        y0, x0, H, W = sl[0].start, sl[1].start, sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        cov = np.zeros((H, W), np.float32)
        for q in loops:
            p1 = np.roll(q, -1, 0)
            ya, yb, xa, xb = q[:, 1] * SS * V - y0 * V, p1[:, 1] * SS * V - y0 * V, q[:, 0] * SS - x0, p1[:, 0] * SS - x0
            up = yb > ya
            lo, hi = np.ceil(np.minimum(ya, yb) - 0.5).astype(int), np.ceil(np.maximum(ya, yb) - 0.5).astype(int)
            n = np.maximum(hi - lo, 0)
            e = np.repeat(np.arange(len(q)), n)
            if not len(e):
                continue
            row = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n) + lo[e]
            x = xa[e] + (row + 0.5 - ya[e]) / (yb[e] - ya[e]) * (xb[e] - xa[e])
            ok = (row >= 0) & (row < H * V)
            row, x, sg = row[ok], np.clip(x[ok], 0, W - 1.001), np.where(up[e][ok], 1.0, -1.0)
            k = x.astype(int)
            acc = np.bincount(row * (W + 1) + k, sg * (1 - (x - k)), (W + 1) * H * V) + np.bincount(row * (W + 1) + k + 1, sg * (x - k), (W + 1) * H * V)
            got = np.clip(np.abs(np.cumsum(acc.reshape(H * V, W + 1), 1)[:, :W]), 0, 1).reshape(H, V, W).mean(1)
            cov = np.maximum(cov, got)
        t = (yy - al[:, 1].min()) / max(al[:, 1].max() - al[:, 1].min(), 1e-3)
        col = self._grad(c, c2, np.broadcast_to(t, (H, W)))
        if shade and min(H, W) > 2:
            k = max(int(soft * SS), 1)
            blur = uniform_filter(uniform_filter(cov.astype(np.float32), 2 * k + 1), 2 * k + 1)
            gy, gx = np.gradient(blur)
            f = np.clip((gy * 0.9 + gx * 0.4) * k * 1.9 * shade, -0.45, 0.32)[..., None]
            col = col + np.maximum(f, 0) * (255 - col) + np.minimum(f, 0) * col
        a = self.a[sl]
        a += (col - a) * (cov[..., None] * alpha)
        if self.m is not None:
            self.m[sl] += (1 - self.m[sl]) * cov * alpha

    def curve(self, pts, c, c2=None, alpha=1.0, shade=0.0, soft=1.0):
        """Fill a smooth closed curve through the points."""
        self.fill([smooth(pts)], c, c2, alpha, shade, soft)

    def limb(self, pts, widths, c, c2=None, shade=0.0, alpha=1.0, soft=0.6):
        """A tapering stroke with round ends through the points: legs, tails, sleeves."""
        p, w = smooth(pts, False), np.interp(np.linspace(0, len(widths) - 1, (len(pts) - 1) * 8 + 1), np.arange(len(widths)), widths) / 2
        d = np.gradient(p, axis=0)
        n = np.stack((-d[:, 1], d[:, 0]), 1) / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-6)
        body = np.concatenate((p + n * w[:, None], (p - n * w[:, None])[::-1]))
        a = np.linspace(0, 2 * math.pi, 18, endpoint=False)
        ring = np.stack((np.cos(a), np.sin(a)), 1)
        self.fill([body] + [q + ring * r for q, r in zip(p[::4], w[::4])], c, c2, alpha, shade, soft)

    def ridge(self, tops, bottom, c, c2=None, alpha=1.0):
        """Fill below a skyline. tops: one height (y) per sample column."""
        y0 = max(int(tops.min() * SS), 0)
        y1 = min(int(bottom * SS), self.h * SS)
        if y1 > y0:
            yy = (np.arange(y0, y1)[:, None] + 0.5) / SS
            self._lay((slice(y0, y1), slice(None)), yy - tops[None, :], self._grad(c, c2, (yy - tops.min()) / max(bottom - tops.min(), 1)), alpha)

    @property
    def cols(self):
        """Pixel x of every sample column."""
        return (np.arange(self.w * SS) + 0.5) / SS

    def dots(self, xs, ys, c, alpha=1.0):
        """Single samples: stars, snow, sparks. c is one color or one per dot, alpha likewise. Light is added."""
        x, y = (np.asarray(xs) * SS).astype(int), (np.asarray(ys) * SS).astype(int)
        m = (x >= 0) & (x < self.w * SS) & (y >= 0) & (y < self.h * SS)
        col = np.broadcast_to(np.asarray(c, np.float32), (len(x), 3)) * np.broadcast_to(np.asarray(alpha, np.float32), (len(x),))[:, None]
        k = max(int(SS * 0.4 + 0.5), 1)                                # a lamp stays the same size however fine the picture is
        for i in range(k):
            for j in range(k):
                np.add.at(self.a, (np.minimum(y[m] + i, self.h * SS - 1), np.minimum(x[m] + j, self.w * SS - 1)), col[m])

    def paste(self, img, x, y, alpha=None):
        """Copy an array of samples in at a pixel position."""
        x, y = int(x * SS), int(y * SS)
        h, w = img.shape[:2]
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, self.w * SS), min(y + h, self.h * SS)
        if x1 > x0 and y1 > y0:
            src = img[y0 - y:y1 - y, x0 - x:x1 - x]
            if alpha is None:
                self.a[y0:y1, x0:x1] = src
            else:
                k = alpha[y0 - y:y1 - y, x0 - x:x1 - x, None] if isinstance(alpha, np.ndarray) else alpha
                self.a[y0:y1, x0:x1] += (src - self.a[y0:y1, x0:x1]) * k

    def noise(self, amt, seed=1):
        self.a += np.random.default_rng(seed).normal(0, amt, (self.h * SS, self.w * SS, 1)).astype(np.float32)

    def knob(self, cx, cy, r, ang, body=(196, 200, 204), dark=(58, 60, 66), mark=(255, 90, 60), ridges=0):
        """A turned metal knob with a pointer at angle ang (0 is up, clockwise)."""
        self.disc(cx + r * 0.12, cy + r * 0.2, r * 1.08, (0, 0, 0), alpha=0.45)
        self.disc(cx, cy, r, body, dark, bevel=True)
        for i in range(ridges):
            a = ang + i * 2 * math.pi / ridges
            self.line(cx + r * 0.84 * math.sin(a), cy - r * 0.84 * math.cos(a), cx + r * math.sin(a), cy - r * math.cos(a), dark, 0.5, 0.8)
        self.disc(cx, cy, r * 0.74, dark, body)
        self.disc(cx, cy, r * 0.62, body, tuple(int(v * 0.6) for v in body), bevel=True)
        self.disc(cx - r * 0.2, cy - r * 0.26, r * 0.26, (255, 255, 255), alpha=0.16, sy=0.7)
        self.line(cx + r * 0.2 * math.sin(ang), cy - r * 0.2 * math.cos(ang), cx + r * 0.74 * math.sin(ang), cy - r * 0.74 * math.cos(ang), mark, max(r * 0.15, 0.8))

    def finish(self, amount=0.30):
        """Darker corners, like a lens."""
        yy, xx = np.linspace(-1, 1, self.a.shape[0], dtype=np.float32)[:, None], np.linspace(-1, 1, self.a.shape[1], dtype=np.float32)
        self.a *= (1 - amount * np.clip(xx * xx * 0.55 + yy * yy * 0.55 - 0.25, 0, 1))[..., None]

    def show(self, scr, y0, x0, mode=""):
        """Paint onto the screen. Returns the average color of every cell, for putting text on top (None when text can float over real pixels)."""
        h, w = min(self.h // 2, scr.h - y0), min(self.w, scr.w - x0)
        if h <= 0 or w <= 0:
            return np.zeros((1, 1), np.int64)
        ys, xs = slice(y0, y0 + h), slice(x0, x0 + w)
        a, how = self.a[: h * 2 * SS, : w * SS], mode or MODE
        if how == "pixels":
            scr.image = (y0, x0, h, w, np.clip(a, 0, 255).astype(np.uint8))
            scr.ch[ys, xs], scr.fg[ys, xs], scr.bg[ys, xs] = 32, 0, 0
            return None
        k = SS // 2
        g = np.clip(a, 0, 252).reshape(h * 4, k, w * 2, k, 3).mean((1, 3)) if k > 1 else np.clip(a, 0, 252)
        if how != "blocks":                                                  # sharpen: every dot has to count
            g = np.clip(g + 0.75 * (g - uniform_filter(g, (3, 3, 1), mode="nearest")), 0, 252)
        px = g.reshape(h, 4, w, 2, 3).transpose(0, 2, 1, 3, 4).reshape(h * w, 8, 3)
        mean = px.mean(1)
        q = 0xFC
        if how == "blocks":
            total = px.sum(1)
            ink = np.einsum("km,nmc->nkc", _MASK, px, optimize=True)         # sum of the ink samples for every way to cut
            rest = total[:, None] - ink
            score = (ink * ink).sum(2) / _N1 + (rest * rest).sum(2) / (8 - _N1)
            best = score.argmax(1)
            n = np.arange(h * w)
            flat = score[n, best] - (total * total).sum(1) / 8 < 24          # how much two colors beat one
            fg, bg = ink[n, best] / _N1[best][:, None], rest[n, best] / (8 - _N1[best])[:, None]
            bg[flat] = mean[flat]
            ch = np.where(flat, 32, _GLYPH[best])
        else:
            if how == "mosaic":                                               # four sample rows to three block rows
                t = px.reshape(h * w, 4, 2, 3)
                px = np.stack((t[:, 0] * .75 + t[:, 1] * .25, (t[:, 1] + t[:, 2]) / 2, t[:, 2] * .25 + t[:, 3] * .75), 1).reshape(h * w, 6, 3)
            on, fg, bg, gain = split(px)
            flat = gain < (24 if how == "mosaic" else 170)
            if how == "mosaic":
                ch = np.where(flat, 32, _SEXT[(on * (1 << np.arange(6))).sum(1)])
                bg[flat] = mean[flat]
            else:                                                             # lamps on a slightly darker wall
                ch = 0x2800 + np.where(flat, 0xFF, (on * _BIT).sum(1))
                fg[flat], bg[flat] = mean[flat], mean[flat] * 0.90
                fg, bg = np.minimum(fg * 1.20 + 7, 255), bg * 0.80
        scr.ch[ys, xs] = ch.reshape(h, w)
        scr.fg[ys, xs] = pack(fg.astype(np.uint8) & q).reshape(h, w)
        scr.bg[ys, xs] = pack(bg.astype(np.uint8) & q).reshape(h, w)
        return pack(mean * (0.72 if how == "dots" else 1)).reshape(h, w)


def split(px):
    """Divide every cell's samples into a bright and a dark group, wherever the cut loses least. Returns mask, bright, dark, gain."""
    n, k, _ = px.shape
    order = (px @ np.array([.3, .59, .11], np.float32)).argsort(1)
    c = np.cumsum(np.take_along_axis(px, order[..., None], 1), 1)
    j = np.arange(1, k, dtype=np.float32)[None, :, None]
    lo, hi = c[:, :-1] / j, (c[:, -1:] - c[:, :-1]) / (k - j)
    score = (lo * lo * j + hi * hi * (k - j)).sum(2)
    b, r = score.argmax(1), np.arange(n)
    return order.argsort(1) > b[:, None], hi[r, b], lo[r, b], score[r, b] - (c[:, -1] ** 2).sum(1) / k


def smooth(pts, closed=True, n=8):
    """Catmull-Rom curve through the points."""
    p = np.asarray(pts, np.float32)
    q = np.concatenate((p[-1:], p, p[:2])) if closed else np.concatenate((2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]))
    t = np.linspace(0, 1, n, endpoint=False, dtype=np.float32)[:, None]
    a, b, c, d = (q[i:len(q) - 3 + i, None] for i in range(4))
    out = (0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)).reshape(-1, 2)
    return out if closed else np.concatenate((out, p[-1:]))


SEG = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g", " ": ""}


def seven_seg(px, x, y, w, h, text, on, off=None, thick=1.2):
    """Glowing display digits, right where you want them. Returns the x after the last one."""
    for ch in text:
        if ch in ".:":
            if ch == ".":
                px.disc(x + 0.4, y + h, thick * 0.7, on)
            else:
                px.disc(x + 0.4, y + h * 0.3, thick * 0.6, on)
                px.disc(x + 0.4, y + h * 0.7, thick * 0.6, on)
            x += thick + 2.2
            continue
        m = h / 2
        S = {"a": (0, 0, w, 0), "b": (w, 0, w, m), "c": (w, m, w, h), "d": (0, h, w, h), "e": (0, m, 0, h), "f": (0, 0, 0, m), "g": (0, m, w, m)}
        for k, (a, b, c, d) in S.items():
            lit = k in SEG.get(ch, "")
            if lit or off is not None:
                g = 0.6
                ax, bx = (a + g, c - g) if b == d else (a, c)
                ay, by = (b, d) if b == d else (b + g, d - g)
                px.line(x + ax, y + ay, x + bx, y + by, on if lit else off, thick)
        x += w + thick + 1.8
    return x
