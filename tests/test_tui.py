"""Drives the real program in a pseudo-terminal and reads the screen with pyte."""
import json
import os
import signal
import subprocess
import sys
import time

import pytest

pyte = pytest.importorskip("pyte")
pty, fcntl, termios, select, struct = (pytest.importorskip(m) for m in ("pty", "fcntl", "termios", "select", "struct"))
KEYS = {"RIGHT": b"\x1b[C", "LEFT": b"\x1b[D", "UP": b"\x1b[A", "DOWN": b"\x1b[B", "ESC": b"\x1b", "ENTER": b"\r", "TAB": b"\t"}


class Tui:
    def __init__(self, args, tmp, cols=140, rows=42, env=None):
        self.screen = pyte.Screen(cols, rows)
        self.stream = pyte.ByteStream(self.screen)
        self.env = dict(os.environ, TERM="xterm-256color", COLORTERM="truecolor", LANG="C.UTF-8", HOME=str(tmp), XDG_CONFIG_HOME=str(tmp / "cfg"),
                        XDG_DATA_HOME=str(tmp / "data"), XDG_RUNTIME_DIR=str(tmp), **(env or {}))
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            time.sleep(0.2)
            os.execvpe(sys.executable, [sys.executable, "-m", "shearadio", "--output", "none", "--no-splash", *args], self.env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.raw, self.code = b"", None

    def pump(self, secs):
        end = time.time() + secs
        while time.time() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                try:
                    d = os.read(self.fd, 1 << 16)
                except OSError:
                    return
                self.raw = (self.raw + d)[-400000:]
                self.stream.feed(d.replace(b"\x1b[?2026h", b"").replace(b"\x1b[?2026l", b""))

    def text(self):
        return "\n".join(self.screen.display)

    def until(self, true, secs=40):
        """Keep reading the screen until something is true. Slow machines draw late, so never look just once."""
        end = time.time() + secs
        while not true():
            if time.time() > end:
                return False
            self.pump(0.2)
        return True

    def wait_for(self, *words, secs=40):
        """All of these on the screen at the same time."""
        return self.until(lambda: all(w in self.text() for w in words), secs)

    def send(self, *keys):
        for k in keys:
            os.write(self.fd, KEYS.get(k, k.encode() if isinstance(k, str) else k))
            self.pump(0.25)

    def ctl(self, *a):
        return subprocess.run([sys.executable, "-m", "shearadio", "ctl", *a], env=self.env, capture_output=True, text=True)

    def close(self):
        try:
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)
        except OSError:
            pass


@pytest.fixture
def tui(tmp_path):
    made = []

    def start(args, **kw):
        made.append(Tui(args, tmp_path, **kw))
        return made[-1]
    yield start
    for t in made:
        t.close()


def test_globe_search_play_and_quit(tui, tmp_path):
    t = tui(["--demo"])
    assert t.wait_for("Where to?"), t.text()
    assert t.wait_for("Globe", "Near Find Lands"), t.text()
    t.send("/", *"country:japan", "ENTER", "ENTER")
    assert t.wait_for("on the air"), t.text()
    assert t.wait_for("Japan", "LIVE"), t.text()
    t.send(" ")
    assert t.wait_for("paused"), t.text()
    t.send(" ", "v")
    assert t.wait_for("Shea"), t.text()
    t.send("v")
    assert t.wait_for("Car dash", "TUNE"), t.text()
    t.send("P", "1", "ESC")
    assert t.wait_for("Even out station loudness"), t.text()
    t.send("ESC")
    t.pump(0.3)
    t.send("i")
    assert t.wait_for("Station details"), t.text()
    t.send("i", "q")
    assert t.until(lambda: b"\x1b[?1049l" in t.raw)                   # the terminal is given back clean
    cfg = tmp_path / "cfg" / "shearadio" / "config.json"
    assert t.until(lambda: cfg.exists() and '"Car dash"' in cfg.read_text())
    assert json.loads(cfg.read_text())["stage"] == "Car dash"


def test_every_stage_every_size(tui):
    for cols, rows in ((140, 42), (80, 24), (52, 17), (230, 64)):
        t = tui(["--demo"], cols=cols, rows=rows)
        assert t.wait_for("4,000 st"), (cols, rows, t.text())
        t.send("r")
        for _ in range(16):
            t.send("v", "f")
        t.send("?", "ESC", "w", "TAB")
        assert os.waitpid(t.pid, os.WNOHANG) == (0, 0), (cols, rows, t.raw[-2000:])
        t.close()


def test_spinning_the_globe_tunes_in(tui):
    t = tui(["--demo"])
    assert t.wait_for("Where to?")
    t.send("g", *"paris", "ENTER")
    assert t.wait_for("on the air", "France"), t.text()
    t.send("RIGHT", "RIGHT", "RIGHT", "RIGHT")
    assert t.until(lambda: "Paris" not in t.text().split("Now playing")[-1]), t.text()


def test_mouse_and_remote_control(tui):
    t = tui(["--demo"])
    assert t.wait_for("Where to?")
    t.send(b"\x1b[<0;100;8M", b"\x1b[<0;100;8m", b"\x1b[<0;100;8M", b"\x1b[<0;100;8m")      # double click a row
    assert t.wait_for("on the air")
    assert t.ctl("vol", "33").returncode == 0
    st = json.loads(t.ctl("status", "--json").stdout)
    assert st["status"] == "playing" and st["station"]
    assert t.wait_for("33%"), t.text()
    t.ctl("off")
    assert t.wait_for("Now playing  off"), t.text()


def test_first_run_downloads_the_directory_and_plays_a_real_stream(tui, town):
    t = tui([], env={"SHEA_API": town.url})
    assert t.wait_for("book is up to date", secs=60), t.text()
    clicks = len(town.clicks)
    t.send("/", *"src:rb cc:jp", "ENTER", "ENTER")
    assert t.wait_for("on the air"), t.text()
    assert t.wait_for("Artist - Song")
    t.pump(0.5)
    assert len(town.clicks) == clicks + 1


def test_hunt_finds_who_is_playing_it(tui, town):
    t = tui([], env={"SHEA_API": town.url})
    assert t.wait_for("book is up to date", secs=60), t.text()
    t.send("/", *"src:rb smooth", "ENTER", "H", *"song 0", "ENTER")
    assert t.wait_for("Artist - Song 0"), t.text()


def test_dj_booth_and_effects(tui):
    t = tui(["--demo", "--stage", "on air"])
    assert t.wait_for("standing by"), t.text()
    t.send("r")
    assert t.wait_for("on the air")
    t.send("J")
    assert t.wait_for("Shea: \""), t.text()
    t.send("x")
    assert t.wait_for("Turntable", "Reverb"), t.text()


def test_256_color_fallback(tui):
    t = tui(["--demo", "--color", "256"])
    assert t.wait_for("Where to?")
    assert b"38;5;" in t.raw and b"38;2;" not in t.raw
