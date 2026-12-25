"""A small truecolor terminal layer: cell buffer with diffed output, plus keyboard and mouse input.

Why not curses: the radios and the globe want 24-bit color and a separate foreground and background in every
cell, and Python's curses can only address 256 color pairs. This needs nothing but termios and an
xterm-style terminal, and falls back to 256 colors where truecolor is missing.
"""
from __future__ import annotations

import base64
import os
import re
import select
import signal
import struct
import sys
import time
import unicodedata

import numpy as np

try:
    import termios
    import tty
except ImportError:                                  # Windows: the headless commands still work
    termios = tty = None

HAS, BOLD, DIM, REV = 1 << 24, 1 << 25, 1 << 26, 1 << 27
RGB = 0xFFFFFF
STYLE = BOLD | DIM | REV
CONT = 0                                             # second half of a double-width character

_clusters = [""]
_cluster_ids = {}
CLUSTER0 = 0x110000


def cluster(txt: str) -> int:
    """Number of a character that takes several code points."""
    if txt not in _cluster_ids:
        _cluster_ids[txt] = len(_clusters)
        _clusters.append(txt)
    return _cluster_ids[txt]


def rgb(r, g=None, b=None) -> int:
    """Pack a color. Styles (BOLD, DIM, REV) can be OR-ed on."""
    if g is None:
        r, g, b = r
    return HAS | (int(max(0, min(255, r))) << 16) | (int(max(0, min(255, g))) << 8) | int(max(0, min(255, b)))


def unrgb(c: int):
    return (c >> 16) & 255, (c >> 8) & 255, c & 255


def mix(a: int, b: int, f: float) -> int:
    x, y = unrgb(a), unrgb(b)
    return rgb(*(x[i] + (y[i] - x[i]) * f for i in range(3)))


def pack(arr: np.ndarray) -> np.ndarray:
    """(..., 3) float or int colors to packed ints."""
    a = np.clip(arr, 0, 255).astype(np.int64)
    return HAS | (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]


def char_width(ch: str) -> int:
    o = ord(ch)
    if o < 0x300:
        return 1
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in "WF" else 1


def text_width(s: str) -> int:
    return len(s) if s.isascii() else sum(char_width(c) for c in s)


def fit(s: str, w: int, pad: bool = True) -> str:
    """Cut (with a trailing ~) and optionally pad to an exact display width."""
    if w <= 0:
        return ""
    n = text_width(s)
    if n > w:
        out, used = [], 0
        for c in s:
            cw = char_width(c)
            if used + cw > w - 1:
                break
            out.append(c)
            used += cw
        s, n = "".join(out) + "~", used + 1
    return s + " " * (w - n) if pad else s


_BAD = re.compile("[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\u200b-\u200f\u2028\u2029\ufeff]+")


def clean(s, limit: int = 300) -> str:
    """Station names and song titles come from strangers: drop control characters and bidi overrides."""
    return " ".join(_BAD.sub(" ", str(s or "")).split())[:limit]


def _to256(c: np.ndarray) -> np.ndarray:
    r, g, b = (c >> 16) & 255, (c >> 8) & 255, c & 255
    cube = np.array((0, 95, 135, 175, 215, 255))

    def lv(v):
        return np.where(v < 48, 0, np.where(v < 115, 1, np.minimum(5, (v - 35) // 40)))

    ri, gi, bi = lv(r), lv(g), lv(b)
    cd = (cube[ri] - r) ** 2 + (cube[gi] - g) ** 2 + (cube[bi] - b) ** 2
    k = np.clip((r + g + b) // 3 - 3, 0, 235) // 10
    k = np.minimum(k, 23)
    gv = 8 + 10 * k
    gd = (gv - r) ** 2 + (gv - g) ** 2 + (gv - b) ** 2
    return np.where(gd < cd, 232 + k, 16 + 36 * ri + 6 * gi + bi)


class Screen:
    """The cell buffer. put() is the only way text gets in; flush() returns the bytes that changed."""

    def __init__(self, w: int, h: int, color: str = "truecolor"):
        self.image = None                                       # real pixels, when the terminal can show them
        self.color = color
        self.resize(w, h)

    def resize(self, w, h):
        self.w, self.h = max(w, 1), max(h, 1)
        self.ch = np.full((self.h, self.w), 32, np.uint32)
        self.fg = np.zeros((self.h, self.w), np.int64)
        self.bg = np.zeros((self.h, self.w), np.int64)
        self.prev = None

    def clear(self, bg: int = 0, fg: int = 0):
        self.ch[:] = 32
        self.fg[:] = fg
        self.bg[:] = bg

    def fill(self, y, x, h, w, bg: int):
        y0, x0 = max(y, 0), max(x, 0)
        s = (slice(y0, max(y + h, y0)), slice(x0, max(x + w, x0)))
        self.ch[s], self.bg[s] = 32, bg

    def put(self, y, x, s, attr=0, bg=None):
        y, x = int(y), int(x)
        if not s or not 0 <= y < self.h or x >= self.w:
            return
        codes = np.frombuffer(s.encode("utf-32-le", "replace"), dtype="<u4")
        if ((codes < 0x300) | ((codes >= 0x2010) & (codes < 0x2E80))).all():
            if x < 0:
                codes, x = codes[-x:], 0
            codes = codes[: self.w - x]
            n = len(codes)
            if not n:
                return
            self._unsplit(y, x, x + n)
            self.ch[y, x:x + n] = codes
            self.fg[y, x:x + n] = attr
            if bg is not None:
                self.bg[y, x:x + n] = bg
            return
        cells = []
        for c in s:
            cw = char_width(c)
            if cw == 0:
                if cells and cells[-1] != CONT or len(cells) > 1:
                    i = len(cells) - (1 if cells[-1] != CONT else 2)
                    base = cells[i]
                    txt = (_clusters[base - CLUSTER0] if base >= CLUSTER0 else chr(base)) + c
                    if len(txt) <= 6:
                        cells[i] = CLUSTER0 + cluster(txt)
                continue
            cells.append(ord(c))
            if cw == 2:
                cells.append(CONT)
        if x < 0:
            cells, x = cells[-x:], 0
            if cells and cells[0] == CONT:
                cells[0] = 32
        cells = cells[: self.w - x]
        if cells and cells[-1] != CONT and x + len(cells) == self.w and cells[-1] < CLUSTER0 and char_width(chr(cells[-1])) == 2:
            cells[-1] = 32
        n = len(cells)
        if n:
            self._unsplit(y, x, x + n)
            self.ch[y, x:x + n] = cells
            self.fg[y, x:x + n] = attr
            if bg is not None:
                self.bg[y, x:x + n] = bg

    def _unsplit(self, y, x0, x1):
        """Never leave half of a double-width character behind when something is drawn over it."""
        row = self.ch[y]
        if x0 > 0 and row[x0] == CONT:
            row[x0 - 1] = 32
        if x1 < self.w and row[x1] == CONT:
            row[x1] = 32

    def text(self) -> str:
        out = []
        for row in self.ch.tolist():
            out.append("".join("" if c == CONT else _clusters[c - CLUSTER0] if c >= CLUSTER0 else chr(c) for c in row))
        return "\n".join(out)

    def _sgr(self, fg, bg):
        p = ["0"]
        if fg & BOLD:
            p.append("1")
        if fg & DIM:
            p.append("2")
        if fg & REV:
            p.append("7")
        if self.color == "truecolor":
            if fg & HAS:
                p.append("38;2;%d;%d;%d" % unrgb(fg))
            if bg & HAS:
                p.append("48;2;%d;%d;%d" % unrgb(bg))
        else:
            if fg & HAS:
                p.append("38;5;%d" % (fg & 255))
            if bg & HAS:
                p.append("48;5;%d" % (bg & 255))
        return "\x1b[" + ";".join(p) + "m"

    def flush(self) -> str:
        fg, bg = self.fg, self.bg
        if self.color != "truecolor":
            fg = np.where(fg & HAS, (fg & ~np.int64(RGB)) | _to256(fg), fg)
            bg = np.where(bg & HAS, HAS | _to256(bg), 0)
        else:
            fg, bg = fg.copy(), bg.copy()
        # the color of a blank does not matter: ignoring it saves a lot of bytes
        blank = (self.ch == 32) & ((fg & REV) == 0)
        fg[blank] = 0
        ch = self.ch.copy()
        if self.prev is None:
            changed = np.ones_like(ch, dtype=bool)
        else:
            pc, pf, pb = self.prev
            changed = (pc != ch) | (pf != fg) | (pb != bg)
            cont = ch == CONT
            changed[:, :-1] |= changed[:, 1:] & cont[:, 1:]
            changed[:, 1:] |= changed[:, :-1] & cont[:, 1:]
        self.prev = (ch, fg, bg)
        out = []
        last = None
        for y in np.nonzero(changed.any(axis=1))[0].tolist():
            idx = np.nonzero(changed[y])[0]
            cuts = np.nonzero(np.diff(idx) > 4)[0]
            starts = idx[np.concatenate(([0], cuts + 1))].tolist()
            ends = (idx[np.concatenate((cuts, [len(idx) - 1]))] + 1).tolist()
            for a, b in zip(starts, ends):
                out.append("\x1b[%d;%dH" % (y + 1, a + 1))
                f, g, c = fg[y, a:b], bg[y, a:b], ch[y, a:b]
                br = np.nonzero((f[1:] != f[:-1]) | (g[1:] != g[:-1]))[0] + 1
                edges = [0] + br.tolist() + [b - a]
                fl, gl = f[edges[:-1]].tolist(), g[edges[:-1]].tolist()
                for i in range(len(edges) - 1):
                    st = (fl[i], gl[i])
                    if st != last:
                        out.append(self._sgr(*st))
                        last = st
                    seg = c[edges[i]:edges[i + 1]]
                    if seg.max() < CLUSTER0 and seg.min() > 0:
                        out.append(seg.astype("<u4").tobytes().decode("utf-32-le", "replace"))
                    else:
                        out.append("".join("" if k == CONT else _clusters[k - CLUSTER0] if k >= CLUSTER0 else chr(k)
                                           for k in seg.tolist()))
        return "".join(out)


def detect_color(pref: str = "auto") -> str:
    if pref in ("truecolor", "256"):
        return pref
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return "truecolor"
    t = os.environ.get("TERM", "")
    if any(k in t for k in ("kitty", "alacritty", "foot", "ghostty", "wezterm", "direct", "contour")):
        return "truecolor"
    return "256"


KEYS = {
    "[A": "up", "[B": "down", "[C": "right", "[D": "left", "OA": "up", "OB": "down", "OC": "right", "OD": "left",
    "[H": "home", "[F": "end", "OH": "home", "OF": "end", "[1~": "home", "[4~": "end", "[7~": "home", "[8~": "end",
    "[5~": "pgup", "[6~": "pgdn", "[2~": "ins", "[3~": "del", "[Z": "btab",
    "OP": "f1", "OQ": "f2", "OR": "f3", "OS": "f4", "[11~": "f1", "[12~": "f2", "[13~": "f3", "[14~": "f4",
    "[15~": "f5", "[17~": "f6", "[18~": "f7", "[19~": "f8", "[20~": "f9", "[21~": "f10",
    "[1;2A": "S-up", "[1;2B": "S-down", "[1;2C": "S-right", "[1;2D": "S-left",
    "[1;5A": "S-up", "[1;5B": "S-down", "[1;5C": "S-right", "[1;5D": "S-left",
}
_MOUSE = re.compile(r"\[<(\d+);(\d+);(\d+)([Mm])")
_SEQ = re.compile(r"\[[0-9;?<>=]*[ -/]*[@-~]|O[A-Za-z]")


class Parser:
    """Turns raw input bytes into events: ("key", name), ("text", str) or ("mouse", kind, y, x)."""

    def __init__(self):
        self.buf, self.stamp, self.paste = b"", 0.0, None

    def feed(self, data: bytes):
        self.buf += data
        self.stamp = time.monotonic()

    def events(self):
        out = []
        try:
            s = self.buf.decode("utf-8")
            tail = b""
        except UnicodeDecodeError as e:
            if e.end == len(self.buf) and len(self.buf) - e.start < 4:
                s, tail = self.buf[: e.start].decode("utf-8", "ignore"), self.buf[e.start:]
            else:
                s, tail = self.buf.decode("utf-8", "ignore"), b""
        i, n = 0, len(s)
        while i < n:
            c = s[i]
            if self.paste is not None:
                j = s.find("\x1b[201~", i)
                if j < 0:
                    self.paste += s[i:]
                    i = n
                    break
                out.append(("text", clean(self.paste + s[i:j])))
                self.paste, i = None, j + 6
                continue
            if c == "\x1b":
                if i + 1 >= n:
                    if time.monotonic() - self.stamp < 0.04:
                        break                        # maybe the start of a sequence: wait a moment
                    out.append(("key", "esc"))
                    i += 1
                    continue
                rest = s[i + 1:i + 40]
                m = _MOUSE.match(rest)
                if m:
                    out.extend(self._mouse(int(m[1]), int(m[2]) - 1, int(m[3]) - 1, m[4]))
                    i += 1 + m.end()
                    continue
                if rest[0] in "[O":
                    m = _SEQ.match(rest)
                    if not m:
                        if time.monotonic() - self.stamp < 0.04:
                            break
                        out.append(("key", "esc"))
                        i += 1
                        continue
                    if m[0] == "[200~":
                        self.paste = ""
                    elif m[0] in KEYS:
                        out.append(("key", KEYS[m[0]]))
                    i += 1 + m.end()
                    continue
                if rest[0] == "\x1b":
                    out.append(("key", "esc"))
                    i += 1
                    continue
                out.append(("key", "M-" + rest[0]))
                i += 2
                continue
            i += 1
            if c in "\r\n":
                out.append(("key", "enter"))
            elif c == "\t":
                out.append(("key", "tab"))
            elif c in "\x7f\x08":
                out.append(("key", "backspace"))
            elif c < " ":
                out.append(("key", "C-" + chr(ord(c) + 96)))
            else:
                out.append(("key", c))
        self.buf = s[i:].encode() + tail
        return out

    @staticmethod
    def _mouse(b, x, y, end):
        if b & 64:
            return [("mouse", "wheelup" if b & 1 == 0 else "wheeldown", y, x)] if b & 3 < 2 else []
        if end == "m":
            return [("mouse", "up", y, x)]
        if b & 32:
            return [("mouse", "drag", y, x)] if b & 3 != 3 else []
        return [("mouse", {0: "down", 1: "middle", 2: "right"}.get(b & 3, "down"), y, x)]


class Terminal:
    ON = "\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[?2004h\x1b[2J"
    OFF = "\x1b[0m\x1b[?2004l\x1b[?7h\x1b[?25h\x1b[?1049l"
    MOUSE_ON, MOUSE_OFF = "\x1b[?1000h\x1b[?1002h\x1b[?1006h", "\x1b[?1006l\x1b[?1002l\x1b[?1000l"

    def __init__(self, color="auto", mouse=True):
        if termios is None:
            raise RuntimeError("the full-screen interface needs Linux or macOS (or WSL on Windows)")
        self.fd_in, self.fd_out = sys.stdin.fileno(), sys.stdout.fileno()
        self.mouse = mouse
        self.parser = Parser()
        self.closed = False
        self.graphics = ""                                   # how pictures can travel: file, direct or not at all
        self.shown, self.pic = [], None
        self.wall, self.hung = None, None                    # the wallpaper wanted, and the one on the wall
        self.screen = Screen(*self.size(), detect_color(color))

    def cell(self) -> int:
        """Samples per pixel that make sense for real pictures: about one per dot of the screen."""
        try:
            import fcntl
            rows, cols, px, py = struct.unpack("HHHH", fcntl.ioctl(self.fd_out, termios.TIOCGWINSZ, b"\0" * 8))
            return max(4, min(int(px / cols) // 2 * 2, 8)) if px and cols else 6
        except (OSError, ImportError):
            return 6

    def size(self):
        try:
            s = os.get_terminal_size(self.fd_out)
            return (s.columns or 80), (s.lines or 24)
        except OSError:
            return 80, 24

    def __enter__(self):
        self.saved = termios.tcgetattr(self.fd_in)
        tty.setraw(self.fd_in)
        self.write(self.ON + (self.MOUSE_ON if self.mouse else ""))
        self.graphics = self._ask()
        for s in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, self._die)
        return self

    def _ask(self) -> str:
        """Can this terminal show real pixels? Ask it, and give up as soon as it answers anything else."""
        if os.environ.get("TMUX") or os.environ.get("STY") or os.environ.get("TERM", "").startswith(("screen", "tmux", "linux")):
            return ""
        from .painter import shared
        name = os.path.join(shared(), f"shearadio-tty-graphics-protocol-{os.getpid()}-ask")
        try:
            with open(name, "wb") as f:
                f.write(b"\0\0\0")
            q = base64.standard_b64encode(name.encode()).decode()
            self.write(f"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\\x1b_Gi=32,s=1,v=1,a=q,t=t,f=24;{q}\x1b\\\x1b[c")
            got, end = b"", time.monotonic() + 1.0
            while time.monotonic() < end and not re.search(rb"\x1b\[\?[\d;]*c", got):
                if select.select([self.fd_in], [], [], 0.05)[0]:
                    got += os.read(self.fd_in, 4096)
        except OSError:
            return ""
        finally:
            try:
                os.unlink(name)
            except OSError:
                pass
        rest = re.sub(rb"\x1b_G.*?\x1b\\|\x1b\[\?[\d;]*c", b"", got, flags=re.S)
        if rest:
            self.parser.feed(rest)                              # somebody was already typing
        ok = [re.search(rb"\x1b_G[^;]*i=" + i + rb"[^;]*;OK", got) for i in (b"32", b"31")]
        return "file" if ok[0] else "direct" if ok[1] else ""

    def picture(self, pic, wall=None):
        """Show a finished picture (escape sequence, id, row, column) under the text, or None for no picture. Same for the wallpaper below it."""
        self.pic, self.wall = pic, wall

    def _wallpaper(self) -> str:
        old, new = self.hung, self.wall
        if new is old:
            return ""
        self.hung = new
        out = f"\x1b[1;1H{new[0]}" if new else ""
        return out + (f"\x1b_Ga=d,d=I,i={old[1]},q=2\x1b\\" if old and (not new or new[1] != old[1]) else "")

    def _pictures(self) -> str:
        if self.pic is None:
            out = "".join(f"\x1b_Ga=d,d=I,i={i},q=2\x1b\\" for i in self.shown)
            self.shown = []
            return out
        seq, ident, y, x = self.pic
        if self.shown == [ident] and seq is self._last:
            return ""
        old = [i for i in self.shown if i != ident]
        self.shown, self._last = [ident], seq
        return f"\x1b[{y + 1};{x + 1}H{seq}" + "".join(f"\x1b_Ga=d,d=I,i={i},q=2\x1b\\" for i in old)

    _last = None

    def _die(self, *_):
        raise SystemExit(0)

    def __exit__(self, *_):
        try:
            self.pic = self.wall = None
            self.write(self._pictures() + self._wallpaper() + self.MOUSE_OFF + self.OFF)
            termios.tcsetattr(self.fd_in, termios.TCSADRAIN, self.saved)
        except (OSError, termios.error):
            pass

    def write(self, s: str):
        data = memoryview(s.encode("utf-8", "replace"))
        while data:
            try:
                data = data[os.write(self.fd_out, data):]
            except BlockingIOError:
                select.select([], [self.fd_out], [], 0.2)

    def sync_size(self) -> bool:
        w, h = self.size()
        if (w, h) != (self.screen.w, self.screen.h):
            self.screen.resize(w, h)
            self.write("\x1b[0m\x1b[2J")
            self._last = self.hung = None
            return True
        return False

    def draw(self) -> int:
        s = self.screen.flush() + self._wallpaper() + self._pictures()
        if s:
            self.write("\x1b[?2026h" + s + "\x1b[?2026l")
        return len(s)

    def poll(self, timeout: float):
        r, _, _ = select.select([self.fd_in], [], [], max(timeout, 0))
        if r:
            data = os.read(self.fd_in, 65536)
            if not data:
                raise SystemExit(0)
            self.parser.feed(data)
        return self.parser.events() if self.parser.buf or r else []
