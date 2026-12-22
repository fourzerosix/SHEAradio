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

    def wait_for(self, s, secs=20):
        end = time.time() + secs
        while time.time() < end:
            self.pump(0.2)
            if s in self.text():
                return True
        return False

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
    assert "Globe" in t.text() and "Near Find Lands" in t.text()
    t.send("/", *"country:japan", "ENTER", "ENTER")
    assert t.wait_for("on the air"), t.text()
    assert "Japan" in t.text() and "LIVE" in t.text()
    t.send(" ")
    assert "paused" in t.text()
    t.send(" ", "v")
    assert "Shea" in t.text()
    t.send("v")
    assert "Car dash" in t.text() and "TUNE" in t.text()
    t.send("P", "1", "ESC")
    assert "Even out station loudness" in t.text()
    t.send("ESC")
    t.pump(0.3)
    t.send("i")
    assert "Station details" in t.text()
    t.send("i", "q")
    t.pump(1.5)
    assert b"\x1b[?1049l" in t.raw                                   # the terminal is given back clean
    cfg = json.loads((tmp_path / "cfg" / "shearadio" / "config.json").read_text())
    assert cfg["stage"] == "Car dash"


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
    assert t.wait_for("on the air") and "France" in t.text(), t.text()
    t.send("RIGHT", "RIGHT", "RIGHT", "RIGHT")
    t.pump(3)
    assert "Paris" not in t.text().split("Now playing")[1]


def test_mouse_and_remote_control(tui):
    t = tui(["--demo"])
    assert t.wait_for("Where to?")
    t.send(b"\x1b[<0;100;8M", b"\x1b[<0;100;8m", b"\x1b[<0;100;8M", b"\x1b[<0;100;8m")      # double click a row
    assert t.wait_for("on the air")
    assert t.ctl("vol", "33").returncode == 0
    st = json.loads(t.ctl("status", "--json").stdout)
    assert st["status"] == "playing" and st["station"]
    t.pump(0.4)
    assert "33%" in t.text()
    t.ctl("off")
    t.pump(0.4)
    assert "Now playing  off" in t.text()


def test_first_run_downloads_the_directory_and_plays_a_real_stream(tui, town):
    t = tui([], env={"SHEA_API": town.url})
    assert t.wait_for("book is up to date", 40), t.text()
    clicks = len(town.clicks)
    t.send("/", *"src:rb cc:jp", "ENTER", "ENTER")
    assert t.wait_for("on the air"), t.text()
    assert t.wait_for("Artist - Song")
    t.pump(0.5)
    assert len(town.clicks) == clicks + 1


def test_hunt_finds_who_is_playing_it(tui, town):
    t = tui([], env={"SHEA_API": town.url})
    assert t.wait_for("book is up to date", 40), t.text()
    t.send("/", *"src:rb smooth", "ENTER", "H", *"song 0", "ENTER")
    assert t.wait_for("Artist - Song 0"), t.text()


def test_dj_booth_and_effects(tui):
    t = tui(["--demo", "--stage", "on air"])
    assert t.wait_for("standing by"), t.text()
    t.send("r")
    assert t.wait_for("on the air")
    t.send("J")
    assert t.wait_for("Shea: \"", 10), t.text()
    t.send("x")
    assert "Turntable" in t.text() and "Reverb" in t.text()


def test_256_color_fallback(tui):
    t = tui(["--demo", "--color", "256"])
    assert t.wait_for("Where to?")
    assert b"38;5;" in t.raw and b"38;2;" not in t.raw
