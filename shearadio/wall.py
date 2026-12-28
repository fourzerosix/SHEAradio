"""Wallpaper: a photograph behind the whole interface, turned down far enough to read in front of.

Terminals with real pixels get the photo itself, under everything. The others get it in the same dots or blocks as the
stages, wherever nothing is written, and its average color behind the words. It is prepared once per window size, in a thread.
"""
from __future__ import annotations

import gzip
import os
import re
import subprocess
import threading
from pathlib import Path

import numpy as np

from . import gfx
from .painter import BEHIND, kitty, shared
from .audio import find_ffmpeg
from .term import HAS, REV, Screen, pack, unrgb

DATA = Path(__file__).resolve().parent / "data" / "wall"
WALLS = {"ocean": "Shea and Momma on the ocean", "ocean-bw": "Shea and Momma, black and white", "sunrise": "Shea at sunrise, a print"}
LIGHT = {"faint": 46.0, "soft": 92.0, "bright": 135.0}                  # how light the lightest part may get
_photo = {}


def photo(name):
    """The picture as an array: the sharp one through ffmpeg, or the small one that needs nothing."""
    if name not in _photo:
        base, got, ff = name.replace("-bw", ""), None, find_ffmpeg()
        if ff:
            try:
                r = subprocess.run([ff, "-nostdin", "-v", "error", "-i", str(DATA / f"{base}.jpg"), "-f", "image2pipe", "-c:v", "ppm", "-"], capture_output=True, timeout=10).stdout
                m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", r)
                got = np.frombuffer(r, np.uint8, offset=m.end()).reshape(int(m[2]), int(m[1]), 3)
            except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
                got = None
        if got is None:
            b = gzip.decompress((DATA / f"{base}.bin.gz").read_bytes())
            w, h = int.from_bytes(b[:2], "big"), int.from_bytes(b[2:4], "big")
            got = np.cumsum(np.frombuffer(b, np.uint8, offset=4).reshape(h, w, 3), axis=1, dtype=np.uint8)
        got = got.astype(np.float32)
        if name.endswith("-bw"):
            got = np.repeat(got @ np.array([[.3], [.59], [.11]], np.float32), 3, 2)
        _photo[name] = got
    return _photo[name]


def fitted(name, light, back, H, W):
    """The photo filling W by H samples, no lighter than asked, leaning a little toward the theme's own background."""
    from .scenes import photo as lay
    p = gfx.Px.__new__(gfx.Px)
    p.a = np.empty((H, W, 3), np.float32)
    lay(p, photo(name), px=0.5, py=0.55)
    top = LIGHT[light]
    lum = p.a @ np.array([.3, .59, .11], np.float32) / 255
    k = top * lum ** 0.85 / np.maximum(lum * 255, 1)                    # one gain per sample keeps the colors
    return np.clip(p.a * k[..., None] + np.array(unrgb(back), np.float32) * 0.35, 0, 255)


class Wall:
    def __init__(self, name="", light="soft"):
        self.name, self.light = name if name in WALLS else "", light if light in LIGHT else "soft"
        self.key = self.busy = self.got = None
        self.n, self.file = 0, ""

    def build(self, key):
        """Prepare one size of one picture. key: (name, light, background, columns, rows, how to draw, how pictures travel)."""
        name, light, back, w, h, mode, how = key
        if mode == "pixels":
            W = min(w * 10, 1920)
            a = fitted(name, light, back, max(round(W * h * 2 / w), 2), W).astype(np.uint8)
            self.n += 1
            self.drop()
            self.file = os.path.join(shared(), f"shearadio-tty-graphics-protocol-{os.getpid()}-wall{self.n}") if how == "file" else ""
            ident = 7200 + self.n % 2
            return "pixels", (kitty(a, w, h, ident, how, self.file, BEHIND - 1), ident, 0, 0)
        px, scr = gfx.Px(1, 1), Screen(w, h)
        px.w, px.h = w, h * 2
        px.a = fitted(name, light, back, h * 2 * gfx.SS, w * gfx.SS)
        mean = px.a.reshape(h, 2 * gfx.SS, w, gfx.SS, 3).mean((1, 3))
        px.show(scr, 0, 0, mode)
        lum = mean @ np.array([.3, .59, .11], np.float32)
        return "cells", (scr.ch, scr.fg, scr.bg, pack(mean * np.minimum(1, 62 / np.maximum(lum, 1))[..., None]))

    def ready(self, key):
        """The finished picture for this key, or None while it is still being made."""
        if self.key == key:
            return self.got
        if self.busy is None:
            self.busy = key

            def work():
                try:
                    got = self.build(key)
                except Exception:  # noqa: BLE001 - no wallpaper is better than no radio
                    got = None
                self.got, self.key, self.busy = got, key, None
            threading.Thread(target=work, name="wallpaper", daemon=True).start()
        return None

    def drop(self):
        if self.file:
            try:
                os.unlink(self.file)                                    # the terminal has usually taken it already
            except OSError:
                pass
            self.file = ""

    def hang(self, scr, c, mode, how="", keep=()):
        """Put the wallpaper wherever the screen shows only the theme's background. keep: (y, x, h, w) areas to leave alone.
        Returns the picture for the terminal when it can show real pixels."""
        if not self.name:
            return None
        got = self.ready((self.name, self.light, c.solid_bg, scr.w, scr.h, mode, how if mode == "pixels" else ""))
        if not got:
            return None
        bare = (scr.bg == c.solid_bg) | (scr.bg & HAS == 0)
        for y, x, h, w in keep:
            bare[max(y, 0):y + h, max(x, 0):x + w] = False
        ch = scr.ch
        blank = (ch == 32) | (ch == 0x2800)
        blank &= scr.fg & REV == 0
        word = bare & ~blank & ~((ch >= 0x2500) & (ch < 0x2600)) & ~((ch >= 0x2800) & (ch < 0x2900))
        if word.any():                                                  # quiet words get a little louder, to stay readable
            f = scr.fg[word]
            v = np.stack(((f >> 16) & 255, (f >> 8) & 255, f & 255), 1).astype(np.float32)
            low = np.clip((150 - v @ np.array([.3, .59, .11], np.float32)) / 150, 0, 1)[:, None]
            scr.fg[word] = np.where(f & HAS, pack(v + (255 - v) * low * 0.75) | (f & ~np.int64(0x1FFFFFF)), f)
        kind, pic = got
        if kind == "pixels":
            scr.bg[bare] = 0
            return pic
        g, fg, bg, mean = pic
        open_ = bare & blank                                            # dots only where there is room: not between two words
        wide = open_.copy()
        wide[:, 1:] &= open_[:, :-1]
        wide[:, :-1] &= open_[:, 1:]
        ch[wide], scr.fg[wide], scr.bg[wide] = g[wide], fg[wide], bg[wide]
        rest = bare & ~wide
        scr.bg[rest] = mean[rest]
        return None
