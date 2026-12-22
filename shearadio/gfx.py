"""Pictures made of block characters. Everything is drawn at two by four samples per cell, then every cell gets
the block glyph and the two colors that match it best, so edges are twice as fine as plain half blocks."""
from __future__ import annotations

import math

import numpy as np

from .term import pack, unrgb

SS = 2                                                         # samples per pixel, both ways

# every way a cell can be cut in two with ordinary block characters: (glyph, samples in the ink color)
_CUTS = (("\u2580", "11110000"), ("\u258c", "10101010"), ("\u2598", "10100000"), ("\u259d", "01010000"), ("\u2596", "00001010"),
         ("\u2597", "00000101"), ("\u259a", "10100101"), ("\u2582", "00000011"), ("\u2586", "00111111"))
_GLYPH = np.array([ord(g) for g, _ in _CUTS], np.uint32)
_MASK = np.array([[int(k) for k in m] for _, m in _CUTS], np.float32)
_N1 = _MASK.sum(1)
MOSAIC = True                                                  # False: plain half blocks, for fonts with ugly quadrants


def C(c):
    return np.array(unrgb(c) if isinstance(c, (int, np.integer)) else c, np.float32)


class Px:
    """An image for w by h cells. Coordinates are pixels, w across and 2h down, y pointing down, fractions welcome."""

    def __init__(self, w, h, color=(0, 0, 0)):
        self.w, self.h = w, h * 2
        self.a = np.empty((self.h * SS, w * SS, 3), np.float32)
        self.a[:] = C(color)

    def copy(self):
        p = Px.__new__(Px)
        p.w, p.h, p.a = self.w, self.h, self.a.copy()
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

    def _grad(self, c0, c1, t):
        c0 = C(c0)
        return c0 if c1 is None else c0 + (C(c1) - c0) * np.clip(t, 0, 1)[..., None]

    def rect(self, x0, y0, x1, y1, c, c2=None, r=0.0, alpha=1.0, horiz=False):
        """Filled (rounded) rectangle, optionally shaded from c to c2."""
        b = self._box(x0, y0, x1, y1)
        if b:
            sl, xx, yy = b
            hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
            r = max(min(r, hx, hy), 0)
            dx, dy = np.abs(xx - (x0 + hx)) - (hx - r), np.abs(yy - (y0 + hy)) - (hy - r)
            d = (np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) if r else 0) + np.minimum(np.maximum(dx, dy), 0 if r else 1e9) - r
            self._lay(sl, -d, self._grad(c, c2, (xx - x0) / max(x1 - x0, 1) if horiz else (yy - y0) / max(y1 - y0, 1)), alpha)

    def disc(self, cx, cy, r, c, c2=None, alpha=1.0, sy=1.0, rot=0.0):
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
            self._lay(sl, (r - q) * min(sy, 1), self._grad(c, c2, (yy - cy + r * sy) / (2 * r * sy + 1e-6)), alpha)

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
        np.add.at(self.a, (y[m], x[m]), col[m])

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
        self.disc(cx, cy, r, body, dark)
        for i in range(ridges):
            a = ang + i * 2 * math.pi / ridges
            self.line(cx + r * 0.84 * math.sin(a), cy - r * 0.84 * math.cos(a), cx + r * math.sin(a), cy - r * math.cos(a), dark, 0.5, 0.8)
        self.disc(cx, cy, r * 0.74, dark, body)
        self.disc(cx, cy, r * 0.62, body, tuple(int(v * 0.6) for v in body))
        self.line(cx + r * 0.2 * math.sin(ang), cy - r * 0.2 * math.cos(ang), cx + r * 0.74 * math.sin(ang), cy - r * 0.74 * math.cos(ang), mark, max(r * 0.15, 0.8))

    def show(self, scr, y0, x0):
        """Paint onto the screen. Returns the average color of every cell, for putting text on top."""
        h, w = min(self.h // 2, scr.h - y0), min(self.w, scr.w - x0)
        if h <= 0 or w <= 0:
            return np.zeros((1, 1), np.int64)
        px = np.clip(self.a[: h * 4, : w * 2], 0, 252).reshape(h, 4, w, 2, 3).transpose(0, 2, 1, 3, 4).reshape(h * w, 8, 3)
        total = px.sum(1)
        ys, xs = slice(y0, y0 + h), slice(x0, x0 + w)
        k = len(_MASK) if MOSAIC else 1
        ink = np.einsum("km,nmc->nkc", _MASK[:k], px, optimize=True)     # sum of the ink samples for every way to cut
        rest = total[:, None] - ink
        score = (ink * ink).sum(2) / _N1[:k] + (rest * rest).sum(2) / (8 - _N1[:k])
        best = score.argmax(1)
        n = np.arange(h * w)
        gain = score[n, best] - (total * total).sum(1) / 8                 # how much two colors beat one
        flat = gain < 24
        fg, bg = ink[n, best] / _N1[best][:, None], rest[n, best] / (8 - _N1[best])[:, None]
        mean = total / 8
        bg[flat] = mean[flat]
        q = 0xFC
        scr.ch[ys, xs] = np.where(flat, 32, _GLYPH[best]).reshape(h, w)
        scr.fg[ys, xs] = pack(fg.astype(np.uint8) & q).reshape(h, w)
        scr.bg[ys, xs] = pack(bg.astype(np.uint8) & q).reshape(h, w)
        return pack(mean).reshape(h, w)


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
