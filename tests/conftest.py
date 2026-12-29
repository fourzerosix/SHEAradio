"""A pretend radio industry on localhost: SHOUTcast, Icecast, redirects, playlists, HLS, a directory API, and bad behavior."""
import gzip
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
    os.environ.pop(k, None)

from shearadio.audio import find_ffmpeg  # noqa: E402


class Encoder:
    """IMA ADPCM, the other direction."""

    def __init__(self):
        self.i = self.v = 0

    def __call__(self, xs):
        from shearadio.kiwi import JUMP, STEP
        out = []
        for x in xs.tolist():
            s, d = STEP[self.i], x - self.v
            c = 8 if d < 0 else 0
            d, r = abs(d), s >> 3
            for bit, q in ((4, s), (2, s >> 1), (1, s >> 2)):
                if d >= q:
                    c, d, r = c | bit, d - q, r + q
            self.v = max(-32768, min(32767, self.v - r if c & 8 else self.v + r))
            self.i = max(0, min(88, self.i + JUMP[c]))
            out.append(c)
        return bytes(a | b << 4 for a, b in zip(out[::2], out[1::2]))


class RadioTown:
    def __init__(self, root):
        self.root, self.clicks, self.hits, self.agents = Path(root), [], {}, set()
        self.kiwi_said = []
        ff = find_ffmpeg()
        for name, args in (("a.mp3", ["-c:a", "libmp3lame", "-b:a", "128k"]), ("a.aac", ["-c:a", "aac", "-b:a", "96k", "-f", "adts"])):
            subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=440:r=44100:d=60", "-ac", "2", *args, str(self.root / name)], check=True)
        (self.root / "hls").mkdir()
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=440:d=24", "-c:a", "aac", "-f", "hls", "-hls_time", "4",
                        "-hls_list_size", "0", str(self.root / "hls" / "live.m3u8")], check=True)
        self.s = socket.create_server(("127.0.0.1", 0))
        self.port = self.s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.stations = [dict(stationuuid=f"u{i}", name=f"Test {i} \x1b[31mFM", url=f"{self.url}/icy?{i}", url_resolved=f"{self.url}/icy?{i}", homepage="",
                              tags="jazz,Smooth Jazz" if i % 2 else "rock", countrycode=("JP", "DE", "US")[i % 3], state=("Osaka", "Bavaria", "")[i % 3],
                              language="", codec="MP3", bitrate=128, votes=i, clickcount=i, clicktrend=0, hls=0,
                              geo_lat=35.0 if i % 5 == 0 else None, geo_long=135.0 if i % 5 == 0 else None) for i in range(1200)]
        self.stations += [dict(self.stations[7], stationuuid="dup", clickcount=0, votes=0), dict(self.stations[8], stationuuid="evil", url_resolved="file:///etc/passwd", url="")]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(c,), daemon=True).start()

    def _one(self, c):
        try:
            self._answer(c)
        except OSError:
            pass
        finally:
            c.close()

    def _answer(self, c):
        req = b""
        while b"\r\n\r\n" not in req:
            d = c.recv(4096)
            if not d:
                return
            req += d
        lines = req.decode("latin-1").split("\r\n")
        u = urlsplit(lines[0].split()[1])
        p, q = u.path, parse_qs(u.query)
        self.hits[p] = self.hits.get(p, 0) + 1
        self.agents.update(ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith("user-agent:"))

        def plain(body, ctype="text/plain", code="200 OK", extra=""):
            c.sendall(f"HTTP/1.1 {code}\r\nContent-Type: {ctype}\r\nContent-Length: {len(body)}\r\n{extra}Connection: close\r\n\r\n".encode() + body)

        if p.endswith("/SND"):
            self._kiwi(c, next(ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith("sec-websocket-key")))
        elif p == "/status-json.xsl":
            plain(json.dumps({"icestats": {"source": [
                {"listenurl": "http://x:8000/MT-Missoula-WWG85", "server_name": "NOAA", "server_type": "audio/mpeg", "bitrate": 32},
                {"listenurl": "http://x:8000/jeju_harbor.ogg", "server_name": "mic", "server_type": "application/ogg"}]}}).encode(), "application/json")
        elif p == "/icy":
            c.sendall(b"ICY 200 OK\r\nicy-name:Loopback FM\r\nicy-genre:Test\r\ncontent-type:audio/mpeg\r\nicy-br:128\r\nicy-metaint:4096\r\n\r\n")
            self._stream(c, "a.mp3", 16000, 4096)
        elif p == "/drop":                                       # hangs up after three seconds, every time
            c.sendall(b"HTTP/1.0 200 OK\r\nContent-Type: audio/mpeg\r\n\r\n")
            self._stream(c, "a.mp3", 16000, 0, secs=3)
        elif p == "/chunked":
            c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: audio/aac\r\nTransfer-Encoding: chunked\r\n\r\n")
            self._stream(c, "a.aac", 12000, 0, chunked=True)
        elif p == "/moved":
            plain(b"", code="302 Found", extra="Location: /list.pls\r\n")
        elif p == "/list.pls":
            plain(f"[playlist]\nNumberOfEntries=2\nFile1={self.url}/gone\nFile2={self.url}/icy\n".encode(), "audio/x-scpls")
        elif p == "/page":
            plain(b"<html>hi</html>", "text/html")
        elif p.startswith("/hls/"):
            plain((self.root / p[1:]).read_bytes(), "application/vnd.apple.mpegurl" if p.endswith("m3u8") else "video/mp2t")
        elif p == "/json/stats":
            plain(json.dumps({"stations": len(self.stations)}).encode(), "application/json")
        elif p == "/json/stations":
            a, n = int(q["offset"][0]), int(q["limit"][0])
            plain(gzip.compress(json.dumps(self.stations[a:a + n]).encode()), "application/json", extra="Content-Encoding: gzip\r\n")
        elif p.startswith("/json/url/"):
            self.clicks.append(p.split("/")[-1])
            plain(b'{"ok":true}', "application/json")
        else:
            plain(b"nope", code="404 Not Found")

    def _kiwi(self, c, key):
        """Enough of a KiwiSDR to tune: the pitch you hear is the dial's last three digits of kHz times ten."""
        import base64
        import hashlib
        import struct

        import numpy as np
        acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        c.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {acc}\r\n\r\n".encode())
        said, state = self.kiwi_said, {"khz": None, "open": True}

        def frame(d):
            n = len(d)
            c.sendall(b"\x82" + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n)) + d)

        def listen():
            f = c.makefile("rb")
            while True:
                h = f.read(2)
                if len(h) < 2:
                    break
                n = h[1] & 127
                n = struct.unpack(">H", f.read(2))[0] if n == 126 else n
                m = f.read(4)
                t = bytes(b ^ m[i % 4] for i, b in enumerate(f.read(n)))
                if h[0] & 15 == 8:
                    break
                said.append(t.decode())
                if "freq=" in said[-1]:
                    state["khz"] = float(said[-1].split("freq=")[1].split()[0])
            state["open"] = False
        threading.Thread(target=listen, daemon=True).start()
        frame(b"MSG sample_rate=12000.0")
        while not any(s.startswith("SET auth") for s in said):
            time.sleep(0.02)
        frame(b"MSG badp=0 audio_init=0 audio_rate=12000")
        ph, seq, enc, t0 = 0.0, 0, Encoder(), time.time()
        while state["open"]:
            if state["khz"] is None:
                time.sleep(0.02)
                continue
            hz = state["khz"] % 1000 * 10
            a = ph + np.arange(2048) * 2 * np.pi * hz / 12000
            ph = (a[-1] + 2 * np.pi * hz / 12000) % (2 * np.pi)
            x = (np.sin(a) * 9000).astype(int)
            packed = seq % 2 == 0                                    # real ones mix compressed and plain frames too
            frame(b"SND" + bytes([0x10 if packed else 0]) + struct.pack("<I", seq) + struct.pack(">H", 540) + (enc(x) if packed else x.astype(">i2").tobytes()))
            seq += 1
            time.sleep(max(seq * 2048 / 12000 - 1.5 - (time.time() - t0), 0))

    def _stream(self, c, name, rate, meta, secs=1e9, chunked=False):
        data, pos, t0, sent, n = (self.root / name).read_bytes(), 0, time.time(), 0, 0
        size = meta or 2048
        while time.time() - t0 < secs:
            b = data[pos:pos + size]
            b += data[: size - len(b)]
            pos = (pos + size) % len(data)
            if meta:
                title = f"StreamTitle='Artist - Song {n // 12}';".encode() if n % 12 == 0 else b""
                b += bytes([(len(title) + 15) // 16]) + title.ljust((len(title) + 15) // 16 * 16, b"\0")
            c.sendall((b"%x\r\n" % len(b) + b + b"\r\n") if chunked else b)
            sent, n = sent + size, n + 1
            time.sleep(max(sent / rate - 2.0 - (time.time() - t0), 0))   # a two second burst, then real time


@pytest.fixture(scope="session")
def town(tmp_path_factory):
    if not find_ffmpeg():
        pytest.skip("ffmpeg not installed")
    return RadioTown(tmp_path_factory.mktemp("town"))


@pytest.fixture(scope="session")
def world():
    from shearadio.geo import World
    return World()


@pytest.fixture
def engine():
    from shearadio.engine import Engine
    e = Engine("none", dvr_seconds=30)
    e.start()
    yield e
    e.shutdown()


# Tests that measure sound in real time. A busy shared computer can stall for a moment and spoil the measurement, so they may try again.
# A real fault fails every time.
realtime = pytest.mark.flaky(reruns=3, reruns_delay=2)


def wait(cond, secs=60):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False
