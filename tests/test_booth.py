import json
import socket
import sys
import threading
import time
import urllib.request

import numpy as np
import pytest

from shearadio import jams
from shearadio.audio import find_ffmpeg
from shearadio.booth import FRAME, Booth, crate
from shearadio.dsp import RATE
from shearadio.stream import open_stream

HUM = [sys.executable, "-c", "import sys,math,struct,time\nn=0\nwhile 1:\n sys.stdout.buffer.write(b''.join(struct.pack('<h',int(16000*math.sin((n+i)*.13))) for i in range(1024)));sys.stdout.flush();n+=1024;time.sleep(.02)"]


def until(f, secs=60):
    end = time.time() + secs
    while time.time() < end:
        if f():
            return True
        time.sleep(0.03)
    return False


@pytest.fixture
def booth(tmp_path):
    said = []
    b = Booth({"jam_dir": str(tmp_path)}, said.append, [HUM])
    b.said = said
    yield b
    b.close()


def test_every_jam_is_a_proper_tune():
    for k in jams.JAMS:
        x = jams.render(k)
        assert x.shape[1] == 2 and 60 < len(x) / RATE < 180 and np.isfinite(x).all() and 0.5 < np.abs(x).max() <= 1
        s = x[: len(x) // RATE * RATE].reshape(-1, RATE, 2)
        assert (np.sqrt((s ** 2).mean((1, 2)))[:-3] > 0.02).all()                    # no holes
    jams.render.cache_clear()


def test_music_talk_and_shea_reach_the_radio(booth):
    got = []
    booth.out = got.append
    assert until(lambda: booth.title and booth.level > 0.01)
    booth.play("mama-bear")
    assert until(lambda: "Mama Bear" in booth.title)
    booth.talk(True)
    assert until(lambda: booth.mic_level > 0.2 and booth.duck > 0.2)
    booth.talk(False)
    assert booth.mic is None
    booth.say(np.full(RATE // 2, 0.3, np.float32))
    assert until(lambda: not booth.voice)
    booth.stop_music()
    assert until(lambda: booth.level < 0.001) and got[0].shape == (1024, 2)
    booth.out = None


@pytest.mark.skipif(not find_ffmpeg(), reason="needs ffmpeg")
def test_other_people_can_tune_in(booth):
    url = booth.on_air(port=0)
    assert booth.server.server_address[0] == "127.0.0.1"                               # nobody else, unless asked
    booth.play("dandelions")
    assert until(lambda: "Dandelions" in booth.title)
    page = urllib.request.urlopen(url, timeout=30).read().decode()
    assert "Shea FM" in page and json.load(urllib.request.urlopen(url + "now.json", timeout=30))["title"] == booth.title
    assert until(lambda: booth.burst)
    first = booth.burst[0]
    assert until(lambda: booth.burst[0] is not first)                                   # come in late, when the first bytes are gone
    titles = []
    kind, r = open_stream(url + "listen.mp3", titles.append)
    data = b""
    while len(data) < 60000:
        data += r.read()
    assert kind == "http" and booth.listeners == 1 and titles == [booth.title]
    assert all(data[i:i + 2] == b"\xff\xfb" for i in range(0, 50000, FRAME))              # whole frames from the very first byte
    r.close()
    for bad in ("etc/passwd", "../../etc/passwd", "listen.mp3/../x"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(url + bad, timeout=30)
    assert until(lambda: booth.listeners == 0)
    booth.off_air()
    assert not booth.live
    with pytest.raises(OSError):
        urllib.request.urlopen(url, timeout=2)


@pytest.mark.skipif(not find_ffmpeg(), reason="needs ffmpeg")
def test_icecast(booth):
    s = socket.create_server(("127.0.0.1", 0))
    got = {}

    def serve():
        c, _ = s.accept()
        got["head"] = c.recv(4096).decode()
        c.sendall(b"HTTP/1.1 100 Continue\r\n\r\n")
        n = b""
        while len(n) < 20000:
            n += c.recv(4096)
        got["mp3"] = n
        c.close()
    threading.Thread(target=serve, daemon=True).start()
    booth.cfg["station_icecast"] = f"http://source:h%40ck@127.0.0.1:{s.getsockname()[1]}/shea.mp3"
    booth.on_air(port=0)
    assert until(lambda: "mp3" in got)
    assert got["head"].startswith("PUT /shea.mp3 ") and "Basic c291cmNlOmhAY2s=" in got["head"] and got["mp3"][:1] == b"\xff"
    s.close()


def test_the_last_choice_wins(booth, monkeypatch):
    """A slow record must not push out the one you picked after it, or start after you asked for silence."""
    real, gate = jams.render, threading.Event()

    def slow(key):
        if key == "mama-bear":
            gate.wait(60)
        return real(key)
    monkeypatch.setattr(jams, "render", slow)
    booth.cfg["station_shea"] = False
    booth.play("mama-bear")
    booth.play("dandelions")
    booth.out = lambda x: None
    assert until(lambda: "Dandelions" in booth.title)
    gate.set()
    time.sleep(1)
    assert "Dandelions" in booth.title and not booth.busy
    gate.clear()
    booth.play("mama-bear")
    booth.stop_music()
    gate.set()
    time.sleep(1)
    assert booth.title == "" and booth.stopped


def test_crate_and_missing_microphone(tmp_path):
    (tmp_path / "Porch Song.mp3").write_bytes(b"x")
    assert crate({"jam_dir": str(tmp_path)})[-1][1] == "Porch Song" and len(crate({"jam_dir": "/nowhere"})) == len(jams.JAMS)
    said = []
    b = Booth({"jam_dir": str(tmp_path)}, said.append, [["/no/such/mic"]])
    b.out = lambda x: None
    b.talk(True)
    assert until(lambda: said) and "microphone" in said[0] and until(lambda: b.mic is None)
    b.close()
