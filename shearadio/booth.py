"""Our own station: a booth with a talk button, a stack of jams and DJ Shea, and a small stream server so other people can tune in.

  jams + microphone + DJ Shea --> [mixer thread, real time] --> this radio (without your own microphone, so nothing howls)
                                                            --> MP3 --> http://this-computer:8406/  and, if you have one, an Icecast server
Nothing listens on the network until you go on the air, and then only on this computer unless you say otherwise.
The microphone is open only while you talk.
"""
from __future__ import annotations

import base64
import html
import json
import queue
import random
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import numpy as np

from . import jams
from .audio import find_ffmpeg, kill
from .dsp import RATE
from .stream import UA
from .term import clean

BLOCK, PORT, GUESTS = 1024, 8406, 32
FRAME = 128000 // 8 * 1152 // RATE                                    # one MP3 frame at 128 kbit/s: 384 bytes at 48 kHz, always
KINDS = (".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".wav")
HOUSE = "The Sled Dogs"


def jam_dir(cfg) -> Path:
    return Path(cfg.get("jam_dir") or "~/Music/SHEAradio/Jams").expanduser()


def crate(cfg):
    """Everything there is to play: (key, title). House tunes first, then your own files."""
    d, own = jam_dir(cfg), []
    try:
        own = sorted((p for p in d.rglob("*") if p.suffix.lower() in KINDS and p.is_file()), key=lambda p: str(p).lower())[:2000] if d.is_dir() else []
    except OSError:
        pass
    return [(k, f"{HOUSE} - {jams.title(k)}") for k in jams.JAMS] + [(str(p), clean(p.stem, 90)) for p in own]


def microphones():
    """Commands that write the default microphone to stdout as mono 48 kHz s16le, best first."""
    ff, out = find_ffmpeg(), []
    if shutil.which("parec"):
        out.append(["parec", "--raw", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=30", "--client-name=SHEAradio"])
    if shutil.which("pw-record"):
        out.append(["pw-record", "--format=s16", f"--rate={RATE}", "--channels=1", "--latency=30ms", "-"])
    if shutil.which("arecord"):
        out.append(["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1"])
    if sys.platform == "darwin" and ff:
        out.append([ff, "-nostdin", "-v", "error", "-f", "avfoundation", "-i", ":default", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"])
    return out


class Mic:
    """Open between press and release."""

    def __init__(self, cmds=None):
        self.buf, self.lock, self.error, self.proc, self.open = deque(maxlen=RATE // 2 // BLOCK), threading.Lock(), "", None, True
        threading.Thread(target=self._run, args=(microphones() if cmds is None else cmds,), name="microphone", daemon=True).start()

    def _run(self, cmds):
        if not cmds:
            self.error = "no microphone program found: install pulseaudio-utils, pipewire or alsa-utils"
        for cmd in cmds:
            try:
                p = self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:
                continue
            got = False
            while self.open:
                b = p.stdout.read(BLOCK * 2)
                if len(b) < BLOCK * 2:
                    break
                got = True
                self.buf.append(np.frombuffer(b, "<i2").astype(np.float32) / 32768)
            kill(p)
            if got or not self.open:
                return
        self.error = self.error or "the microphone would not open"

    def read(self):
        while len(self.buf) > 8:                                       # stay close to now
            self.buf.popleft()
        return self.buf.popleft() if self.buf else None

    def close(self):
        self.open = False
        kill(self.proc)


class Deck:
    """One jam being played."""

    def __init__(self, key):
        self.pos, self.proc, self.x = 0, None, None
        if key in jams.JAMS:
            self.x = jams.render(key)
        else:
            self.proc = subprocess.Popen([find_ffmpeg() or "ffmpeg", "-nostdin", "-v", "error", "-i", key, "-vn", "-map", "0:a:0", "-f", "s16le", "-ac", "2", "-ar", str(RATE), "-"],
                                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read(self):
        """The next block, or None at the end."""
        if self.x is not None:
            b = self.x[self.pos:self.pos + BLOCK]
            self.pos += BLOCK
        else:
            d = self.proc.stdout.read(BLOCK * 4)
            b = np.frombuffer(d[: len(d) // 4 * 4], "<i2").reshape(-1, 2).astype(np.float32) / 32768
        if not len(b):
            return None
        return b if len(b) == BLOCK else np.concatenate((b, np.zeros((BLOCK - len(b), 2), np.float32)))

    def close(self):
        kill(self.proc)


PAGE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>{name}</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#090c13;color:#f2f6fb;font:18px/1.5 system-ui,sans-serif;text-align:center}}main{{padding:2rem;max-width:32rem}}h1{{font-size:2.4rem;margin:0}}
p{{color:#9aa8bd}}#t{{color:#ffb05c;font-size:1.2rem;min-height:3em}}audio{{width:100%}}</style><main><h1>{name}</h1><p>On the air right now, from somebody's own radio.</p><p id=t></p><audio controls autoplay src=/listen.mp3></audio>
<p>Made with SHEAradio, for Shea.</p></main><script>const f=()=>fetch('/now.json').then(r=>r.json()).then(d=>{{t.textContent=d.talking?'Live at the microphone':d.title}}).catch(()=>{{t.textContent='Off the air'}});f();setInterval(f,4000)</script></html>"""


class Booth(threading.Thread):
    def __init__(self, cfg, note=lambda s: None, mics=None):
        super().__init__(name="booth", daemon=True)
        self.cfg, self.note, self.mics = cfg, note, mics
        self.queue, self.last = deque(), ""
        self.title, self.key, self.deck, self.stopped = "", "", None, False
        self.mic, self.voice, self.duck = None, deque(), 0.0
        self.out = None                                              # the radio itself, when it is tuned to us
        self.level = self.mic_level = 0.0
        self.server = self.enc = self.cast = None
        self.guests, self.burst, self.lock = [], deque(maxlen=48), threading.Lock()
        self.cast_state = ""
        self.fresh, self.on_title = None, None
        self.turn, self.busy = 0, False                              # which request is the latest, and whether it is still loading
        self.quit = threading.Event()
        self.start()

    # ---- what is playing
    def play(self, key="", auto=False):
        """Put this on next, now. Without a key: whatever comes up. auto: only if nobody has asked for anything."""
        with self.lock:
            if auto and (self.busy or self.stopped):
                return
            self.turn += 1
            turn, self.busy, self.stopped = self.turn, True, False
        if auto and self.queue:
            key = self.queue.popleft()
        items = dict(crate(self.cfg))
        if key not in items:
            pool = [k for k in items if k != self.last] or list(items)
            key = random.choice(pool)

        def load():                                                  # a house tune takes a moment the first time
            try:
                deck = Deck(key)
                with self.lock:
                    late = turn != self.turn                         # you picked something else, or silence, in the meantime
                    if not late:
                        self.fresh, self.busy = (key, items[key], deck), False
                if late:
                    return deck.close()
                if self.cfg.get("station_shea", True) and random.random() < 0.7:          # our host, over the first bars
                    x = clip()
                    if x is not None and not self.stopped:
                        self.say(x)
            except Exception as e:  # noqa: BLE001
                self.note(f"cannot play that: {clean(e, 80)}")
                with self.lock:
                    self.busy = self.busy and turn != self.turn
        threading.Thread(target=load, name="deck", daemon=True).start()

    def stop_music(self):
        with self.lock:
            self.turn += 1
            self.stopped, self.busy, self.fresh = True, False, None
        d, self.deck, self.title = self.deck, None, ""
        if d:
            d.close()

    def talk(self, on):
        if on and not self.mic:
            self.mic = Mic(self.mics)
        elif not on and self.mic:
            m, self.mic = self.mic, None
            threading.Thread(target=m.close, daemon=True).start()

    def say(self, x):
        """DJ Shea, 48 kHz mono."""
        n = -(-len(x) // BLOCK) * BLOCK
        self.voice.extend(np.split(np.concatenate((x, np.zeros(n - len(x), np.float32))).astype(np.float32), n // BLOCK))

    @property
    def live(self):
        return self.server is not None

    @property
    def listeners(self):
        return len(self.guests)

    # ---- the mixer
    def run(self):
        nxt, loading = time.monotonic(), 0.0
        while not self.quit.is_set():
            if self.out is None and not self.live:                   # nobody can hear us: hold everything
                self.talk(False)
                self.quit.wait(0.05)
                nxt = time.monotonic()
                continue
            with self.lock:
                fresh, self.fresh = self.fresh, None
            if fresh:
                key, title, deck = fresh
                old, self.deck = self.deck, deck
                self.key = self.last = key
                self.title = title
                if old:
                    old.close()
                if self.on_title:
                    self.on_title(title)
            x = self.deck.read() if self.deck else None
            if x is None:
                if self.deck:
                    self.deck.close()
                    self.deck = None
                x = np.zeros((BLOCK, 2), np.float32)
                if not self.stopped and time.monotonic() - loading > 8:
                    loading = time.monotonic()
                    self.play(auto=True)
            elif self.deck:
                loading = 0.0
            v = self.voice.popleft() if self.voice else None
            m = self.mic.read() if self.mic else None
            if self.mic and self.mic.error:
                self.note(self.mic.error)
                self.talk(False)
            want = 0.78 if v is not None or self.mic else 0.0
            was, self.duck = self.duck, self.duck + (want - self.duck) * (0.2 if want else 0.04)
            x = x * (1 - np.linspace(was, self.duck, BLOCK, dtype=np.float32)[:, None])
            if v is not None:
                x = x + v[:, None]
            self.level = float(np.sqrt(np.mean(x * x)))
            if self.out:
                self.out((np.clip(x, -1, 1) * 32767).astype("<i2"))
            self.mic_level *= 0.8
            if m is not None:
                self.mic_level = max(self.mic_level, float(np.sqrt(np.mean(m * m))))
                x = x + np.tanh(m * 2.4)[:, None] * 0.8               # a little forgiving if you lean in
            enc = self.enc
            if enc:
                try:
                    enc.stdin.write((np.tanh(x * 1.05) * 32000).astype("<i2").tobytes())
                except (OSError, ValueError):
                    if self.live:
                        self.note("the encoder stopped, so we are off the air")
                        self.off_air()
            nxt = max(nxt + BLOCK / RATE, time.monotonic() - 0.5)
            self.quit.wait(max(nxt - time.monotonic(), 0))

    # ---- on the air
    def on_air(self, everybody=False, port=None):
        """Start the stream server. Returns the address to give people. everybody: the local network too, not just this computer."""
        ff = find_ffmpeg()
        if not ff:
            raise OSError("ffmpeg is needed to go on the air")
        booth, name = self, clean(self.cfg.get("station_name") or "Shea FM", 60)

        class Desk(BaseHTTPRequestHandler):
            server_version, sys_version = "SHEAradio", ""

            def log_message(self, *a):
                pass

            def do_GET(self):
                p = urlsplit(self.path).path
                if p in ("/listen.mp3", "/;", "/stream"):
                    return booth._serve(self, name)
                if p == "/now.json":
                    t, b = "application/json", json.dumps({"station": name, "title": booth.title, "talking": bool(booth.mic), "listeners": booth.listeners}).encode()
                elif p == "/":
                    t, b = "text/html; charset=utf-8", PAGE.format(name=html.escape(name)).encode()
                else:
                    return self.send_error(404)
                self.send_response(200)
                for k, q in (("Content-Type", t), ("Content-Length", str(len(b))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
                    self.send_header(k, q)
                self.end_headers()
                self.wfile.write(b)

        class House(ThreadingHTTPServer):
            daemon_threads = allow_reuse_address = True

            def handle_error(self, request, client_address):          # listeners come and go
                pass
        self.off_air()
        srv = House(("0.0.0.0" if everybody else "127.0.0.1", int(self.cfg.get("station_port", PORT) if port is None else port)), Desk)
        self.enc = subprocess.Popen([ff, "-nostdin", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-c:a", "libmp3lame", "-b:a", "128k", "-write_xing", "0", "-id3v2_version", "0", "-write_id3v1", "0", "-flush_packets", "1", "-f", "mp3", "-"],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self._pump, args=(self.enc,), name="encoder", daemon=True).start()
        self.server = srv
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.3}, name="stream server", daemon=True).start()
        if self.cfg.get("station_icecast"):
            self.cast_state = "connecting"
            threading.Thread(target=self._cast, args=(self.cfg["station_icecast"], name, srv), name="icecast", daemon=True).start()
        return f"http://{lan_address() if everybody else 'localhost'}:{srv.server_address[1]}/"

    def off_air(self):
        srv, enc, self.server, self.enc, self.cast_state = self.server, self.enc, None, None, ""
        if srv:
            threading.Thread(target=lambda: (srv.shutdown(), srv.server_close()), daemon=True).start()
        kill(enc)
        with self.lock:
            for q in self.guests:
                q.put_nowait(b"") if not q.full() else None
            self.guests, _ = [], self.burst.clear()

    def _pump(self, enc):
        """MP3 from the encoder to everybody listening. Someone too slow misses a bit instead of holding up the rest."""
        while True:
            d = enc.stdout.read(FRAME * 3)                           # whole frames, so whoever tunes in late still starts at the start of one
            if not d:
                return
            with self.lock:
                self.burst.append(d)
                for q in self.guests:
                    try:
                        q.put_nowait(d)
                    except queue.Full:
                        pass

    def _join(self):
        q = queue.Queue(maxsize=400)
        with self.lock:
            if len(self.guests) >= GUESTS:
                return None
            for d in self.burst:
                q.put_nowait(d)
            self.guests.append(q)
        return q

    def _leave(self, q):
        with self.lock:
            if q in self.guests:
                self.guests.remove(q)

    def _serve(self, h, name):
        q = self._join()
        if q is None:
            return h.send_error(503, "Full house")
        meta = 16000 if h.headers.get("Icy-MetaData") == "1" else 0
        try:
            h.send_response(200)
            for k, v in [("Content-Type", "audio/mpeg"), ("Cache-Control", "no-store"), ("icy-name", name.encode("ascii", "ignore").decode()), ("icy-br", "128")] + ([("icy-metaint", str(meta))] if meta else []):
                h.send_header(k, v)
            h.end_headers()
            h.connection.settimeout(20)
            left, said = meta, None
            while True:
                d = q.get(timeout=20)
                if not d:
                    return
                while meta and len(d) >= left:
                    now = "Live at the microphone" if self.mic else self.title
                    m = b""
                    if now != said:
                        m, said = f"StreamTitle='{now.replace(chr(39), chr(8217))}';".encode()[:4000], now
                        m += b"\0" * (-len(m) % 16)
                    h.wfile.write(d[:left] + bytes([len(m) // 16]) + m)
                    d, left = d[left:], meta
                h.wfile.write(d)
                left -= len(d)
        except (OSError, queue.Empty):
            pass
        finally:
            self._leave(q)

    def _cast(self, url, name, srv):
        """Hand the stream to an Icecast server, for listeners anywhere: http://source:password@host:8000/mount.mp3"""
        while self.server is srv:
            q = None
            try:
                u = urlsplit(url)
                key = base64.b64encode(f"{unquote(u.username or 'source')}:{unquote(u.password or '')}".encode()).decode()
                with socket.create_connection((u.hostname, u.port or (443 if u.scheme == "https" else 8000)), 15) as s:
                    if u.scheme == "https":
                        import ssl
                        s = ssl.create_default_context().wrap_socket(s, server_hostname=u.hostname)
                    s.sendall((f"PUT {u.path or '/shea.mp3'} HTTP/1.1\r\nHost: {u.hostname}:{u.port or 8000}\r\nAuthorization: Basic {key}\r\nUser-Agent: {UA}\r\nContent-Type: audio/mpeg\r\n"
                               f"Ice-Name: {name.encode('ascii', 'ignore').decode()}\r\nIce-Public: 0\r\nExpect: 100-continue\r\n\r\n").encode())
                    a = s.recv(2048).split(b"\r\n")[0].decode("latin-1")
                    if " 100" not in a and " 200" not in a:
                        raise OSError(clean(a, 80) or "refused")
                    q, self.cast_state = self._join(), "connected"
                    while q and self.server is srv:
                        d = q.get(timeout=20)
                        if not d:
                            break
                        s.sendall(d)
            except (OSError, ValueError, queue.Empty) as e:
                self.cast_state = f"trouble: {clean(e, 60)}"
            finally:
                if q:
                    self._leave(q)
            for _ in range(20):
                if self.server is not srv:
                    return
                time.sleep(0.5)

    def close(self):
        self.quit.set()
        self.talk(False)
        self.off_air()
        self.stop_music()


def clip(kinds=(("id", 4), ("montana", 3), ("love", 3), ("radio", 3), ("shout", 2))):
    """One of DJ Shea's recorded lines, or None."""
    from .dj import CLIPS, DJ
    kind = random.choices([k for k, _ in kinds], [w for _, w in kinds])[0]
    return DJ._load(random.choice([k for k in CLIPS if k.rstrip("0123456789") == kind]))


def lan_address():
    """This computer as the neighbors see it. Sends nothing."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return socket.gethostname()
    finally:
        s.close()
