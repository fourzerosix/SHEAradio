"""The artist lives in a process of their own, so a detailed picture can never hold up the music, the meters or the keyboard.

The interface sends what is going on (a small dict), the painter sends back a finished picture: either screen cells, or real
pixels wrapped in the kitty graphics protocol. If this process dies, the interface draws the pictures itself, a little slower.
"""
from __future__ import annotations

import base64
import os
import pickle
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path
from types import SimpleNamespace

BEHIND = -1073741825                                       # below the text, and below cells that have a background color


def kitty(img, cols, rows, ident, how, name, z=BEHIND) -> str:
    """Escape sequence that shows an RGB picture over cols by rows cells at the cursor, under the text."""
    h, w = img.shape[:2]
    head = f"a=T,q=2,f=24,s={w},v={h},i={ident},p=1,c={cols},r={rows},C=1,z={z}"
    if how == "file":                                      # same machine: hand over a file, the terminal deletes it
        with open(name, "wb") as f:
            f.write(img.tobytes())
        return f"\x1b_G{head},t=t;{base64.standard_b64encode(name.encode()).decode()}\x1b\\"
    d = base64.standard_b64encode(zlib.compress(img.tobytes(), 1)).decode()
    parts = [d[i:i + 4096] for i in range(0, len(d), 4096)]
    return "".join(f"\x1b_G{head + ',o=z,' if i == 0 else 'q=2,'}m={int(i < len(parts) - 1)};{p}\x1b\\" for i, p in enumerate(parts))


def drop(ident) -> str:
    return f"\x1b_Ga=d,d=I,i={ident},q=2\x1b\\"


def shared() -> str:
    """A folder the terminal can read, in memory if possible. Terminals only accept files with this phrase in the name."""
    return next((d for d in ("/dev/shm", tempfile.gettempdir()) if os.path.isdir(d) and os.access(d, os.W_OK)), "/tmp")


class Studio:
    """Turns one message into one picture. Used by the painter process, and directly when there is none."""

    def __init__(self, world=None):
        from . import radios, rack, scenes
        extra = scenes.make_all()
        if world is None:
            from .geo import World
            world = World()
        scenes.Satellite.world = world
        self.stages = extra[:1] + radios.make_all() + extra[1:]
        self.extra = {"rack": rack.Rack(), "splash": scenes.Splash()}
        self.colors, self.key, self.t = None, None, 0.0

    def paint(self, m, scr, y=0, x=0):
        from . import gfx
        from .radios import RCtx
        from .themes import Colors
        if self.key != m["theme"]:
            self.key, self.colors = m["theme"], Colors(*m["theme"])
        gfx.MODE = m["mode"]
        cx = RCtx()
        for k, v in m["cx"].items():
            setattr(cx, k, v)
        if isinstance(cx.station, dict):
            cx.station = SimpleNamespace(**cx.station)
        cx.scr, cx.colors, cx.y, cx.x = scr, self.colors, y, x
        cx.dt, self.t = max(min(cx.t - self.t, 0.25), 0.0), cx.t
        r = self.extra.get(m["stage"]) or self.stages[m["stage"]]
        if m.get("poke") and hasattr(r, "poke"):
            r.poke(m["poke"])
        r.draw(cx)
        return cx.hot


def _read(f):
    n = f.read(4)
    if len(n) < 4:
        raise EOFError
    d = f.read(struct.unpack(">I", n)[0])
    return pickle.loads(d)


def _write(f, obj):
    d = pickle.dumps(obj, 4)
    f.write(struct.pack(">I", len(d)) + d)
    f.flush()


class Painter:
    """The interface's side: ask for a picture when the painter is free, pick up the newest finished one."""

    def __init__(self, scale=4):
        env = dict(os.environ, SHEA_SS=str(scale), PYTHONPATH=os.pathsep.join([str(Path(__file__).resolve().parent.parent)] + ([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])),
                   OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        self.p = subprocess.Popen([sys.executable, "-m", "shearadio.painter"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, start_new_session=True)
        self.scale, self.busy, self.done, self.ms, self.frames = scale, False, None, 0.0, 0
        self.alive, self.sent = True, 0.0
        threading.Thread(target=self._listen, name="painter", daemon=True).start()

    def _listen(self):
        try:
            while True:
                self.done = _read(self.p.stdout)
                self.frames += 1
                self.ms += (self.done["ms"] - self.ms) * 0.1
                self.busy = False
        except (EOFError, OSError, pickle.UnpicklingError, ValueError):
            self.alive = False

    def ask(self, m) -> bool:
        if self.busy and time.monotonic() - self.sent > 20:
            self.alive = False
        if self.busy or not self.alive:
            return False
        self.busy, self.sent = True, time.monotonic()
        try:
            _write(self.p.stdin, m)
        except (OSError, ValueError):
            self.alive = False
        return self.alive

    def close(self):
        self.alive = False
        try:
            self.p.stdin.close()
            self.p.wait(1)
        except (OSError, subprocess.TimeoutExpired):
            self.p.kill()


def main():
    try:
        os.nice(4)                                              # the music comes first
    except OSError:
        pass
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr
    from . import term
    studio, scr, known, n = Studio(), None, 1, 0
    base = os.path.join(shared(), f"shearadio-tty-graphics-protocol-{os.getpid()}-")
    try:
        while True:
            m = _read(inp)
            t0 = time.perf_counter()
            h, w = m["cx"]["h"], m["cx"]["w"]
            if scr is None or (scr.h, scr.w) != (h, w):
                scr = term.Screen(w, h)
            scr.clear()
            scr.image = None
            r = {"key": m["key"], "img": None, "hot": [], "err": ""}
            try:
                r["hot"] = studio.paint(m, scr)
                if scr.image is not None:
                    n += 1
                    y, x, ih, iw, a = scr.image
                    r["img"], r["id"], r["at"] = kitty(a, iw, ih, 7100 + n % 2, m["how"], f"{base}{n % 4}"), 7100 + n % 2, (y, x)
            except Exception as e:  # noqa: BLE001 - a bad frame is not the end of the show
                r["err"] = f"{type(e).__name__}: {e}"
            r.update(ch=scr.ch, fg=scr.fg, bg=scr.bg, clusters=term._clusters[known:], first=known, ms=(time.perf_counter() - t0) * 1000)
            known = len(term._clusters)
            _write(out, r)
    except (EOFError, OSError, KeyboardInterrupt):
        pass
    finally:
        for i in range(4):
            try:
                os.unlink(f"{base}{i}")
            except OSError:
                pass


if __name__ == "__main__":
    main()
