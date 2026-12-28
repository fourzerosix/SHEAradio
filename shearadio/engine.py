"""The receiver: tunes stations, keeps a rewindable buffer of live radio, records, and feeds the sound card.

  station --> [feeder thread: HTTP, titles, raw recording] --> ffmpeg --> [reader thread] --> ring buffer
  ring buffer --> [player thread: rewind, static, speaker model, EQ, volume] --> sound card
"""
from __future__ import annotations

import math
import re
import subprocess
import threading
import time
import wave
from collections import deque
from datetime import datetime
from pathlib import Path

import numpy as np

from . import synth
from .audio import AudioError, NullSink, find_ffmpeg, kill, open_sink
from .dsp import RATE, Chain, limit
from .effects import FxRack
from .kiwi import Session
from .stream import UA, Response, StreamError, open_stream
from .term import clean

BLOCK = 1024
HIST = 1024 * 64
EXT = {"audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/aac": "aac", "audio/aacp": "aac", "audio/x-aac": "aac",
       "audio/ogg": "ogg", "application/ogg": "ogg", "audio/flac": "flac", "audio/opus": "opus"}


def safe_name(s: str, limit_: int = 80) -> str:
    s = re.sub(r"[^\w .,()'-]+", "_", clean(s), flags=re.UNICODE).strip(" ._")
    return s[:limit_].strip(" ._") or "untitled"


class Recorder:
    """Writes the station's own bytes (no re-encoding) or WAV when only decoded sound is available."""

    def __init__(self, folder: Path, station: str, ext: str, split: bool):
        self.folder, self.station, self.ext = folder / safe_name(station), station, ext
        self.split = split and ext in ("mp3", "aac")           # these can be cut anywhere
        self.start, self.bytes, self.files = time.time(), 0, 0
        self.f = self.path = None
        self.lock = threading.Lock()
        self.folder.mkdir(parents=True, exist_ok=True)
        self._open("")

    def _open(self, title):
        stamp = datetime.now().strftime("%Y-%m-%d %H.%M.%S")
        self.path = self.folder / f"{stamp} {safe_name(title or self.station)}.{self.ext}"
        if self.ext == "wav":
            self.f = wave.open(str(self.path), "wb")
            self.f.setnchannels(2)
            self.f.setsampwidth(2)
            self.f.setframerate(RATE)
        else:
            self.f = open(self.path, "wb")
        self.files += 1

    def title(self, t):
        if self.split and t:
            with self.lock:
                if self.f:
                    self.f.close()
                    self._open(t)

    def write(self, data: bytes):
        with self.lock:
            if self.f:
                self.f.writeframes(data) if self.ext == "wav" else self.f.write(data)
                self.bytes += len(data)

    def close(self):
        with self.lock:
            if self.f:
                self.f.close()
                self.f = None


class Tuner:
    """One attempt to receive one station. Thrown away when you change the station."""

    def __init__(self, eng, url, name):
        self.eng, self.url, self.name = eng, url, name
        self.stop = threading.Event()
        self.resp = self.proc = self.kiwi = None
        self.info = {}
        self.bytes, self.t0 = 0, time.monotonic()
        self.rate_kbps = 0.0
        self.raw = self.announced = False
        self.decoded = 0
        threading.Thread(target=self._run, name="tuner", daemon=True).start()

    def close(self):
        self.stop.set()
        threading.Thread(target=self._teardown, daemon=True).start()

    def _teardown(self):
        if self.resp:
            self.resp.close()
        if self.kiwi:
            self.kiwi.close()
        kill(self.proc)

    def _title(self, t):
        if not self.stop.is_set():
            self.eng._title(self, clean(t))

    def _run(self):
        tries = 0
        while not self.stop.is_set():
            before = self.decoded
            try:
                self._receive()
                err = "the stream ended"
            except (StreamError, OSError, ValueError) as e:
                err = str(e) or "connection lost"
            except Exception as e:  # noqa: BLE001 - whatever it was, the radio must keep running
                err = f"{type(e).__name__}: {e}"
            self._teardown()
            if self.stop.is_set():
                return
            if self.url.startswith("file:") and self.decoded:                  # a tape that played to its end is not a broken station
                while self.eng.w - self.eng.r > BLOCK and not self.stop.wait(0.05):
                    pass
                if not self.stop.is_set():
                    self.eng.status = "off"
                return
            tries = 1 if self.decoded - before > RATE * 20 else tries + 1
            if tries > (3 if self.decoded else 1):
                self.eng._failed(self, err)
                return
            self.eng.status = "reconnecting"
            self.stop.wait(0.7 * tries)

    def _receive(self):
        if self.url.startswith("demo:"):
            return self._demo()
        if self.url.startswith("kiwi:"):
            return self._shortwave()
        if self.url.startswith("wx:"):
            return self._weather()
        if self.url.startswith("booth:"):
            return self._ours()
        if self.url.startswith("file:"):
            return self._file()
        exe = find_ffmpeg()
        if not exe:
            raise StreamError("ffmpeg is missing (see: shearadio --doctor)")
        kind, src = open_stream(self.url, self._title)
        if self.stop.is_set():
            if isinstance(src, Response):
                src.close()
            return
        base = [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-probesize", "96k", "-analyzeduration", "700000"]
        out = ["-vn", "-sn", "-map", "0:a:0", "-f", "s16le", "-ac", "2", "-ar", str(RATE), "pipe:1"]
        if kind == "http":
            self.resp, self.raw = src, True
            self.info = {"address": src.url, "server": src.headers.get("server", ""), "type": src.ctype,
                         "icy": {k: clean(v) for k, v in src.headers.items() if k.startswith("icy-")}}
            self.proc = subprocess.Popen(base + ["-i", "pipe:0"] + out, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            threading.Thread(target=self._feed, args=(src, self.proc), name="feeder", daemon=True).start()
        else:
            self.raw = False
            self.info = {"address": src, "server": "", "type": "HLS" if kind == "hls" else "via proxy", "icy": {}}
            self.proc = subprocess.Popen(base + ["-protocol_whitelist", "http,https,httpproxy,tcp,tls,crypto", "-user_agent", UA, "-i", src] + out,
                                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        need = BLOCK * 4
        proc = self.proc
        while not self.stop.is_set():
            buf = proc.stdout.read(need)
            if len(buf) < 4:
                break
            self._pcm(np.frombuffer(buf[: len(buf) // 4 * 4], "<i2").reshape(-1, 2))
        if self.decoded == 0 and not self.stop.is_set():
            raise StreamError("no sound in that stream")

    def _pcm(self, x):
        self.decoded += len(x)
        rec = self.eng.rec
        if rec and not self.raw and self.eng.tuner is self:
            rec.write(x.tobytes())
        self.eng._push(self, x)

    def _feed(self, resp, proc):
        mark, count = time.monotonic(), 0
        try:
            while not self.stop.is_set():
                d = resp.read()
                if not d:
                    break
                self.bytes += len(d)
                count += len(d)
                now = time.monotonic()
                if now - mark > 4:
                    self.rate_kbps, mark, count = count * 8 / 1000 / (now - mark), now, 0
                rec = self.eng.rec
                if rec and self.eng.tuner is self:
                    rec.write(d)
                proc.stdin.write(d)
        except (OSError, ValueError, StreamError):
            pass
        try:
            proc.stdin.close()
        except OSError:
            pass

    def _shortwave(self):
        self.raw = False
        k = self.kiwi = Session(self.url)
        self.info = {"address": f"{k.host}:{k.port}", "server": "KiwiSDR", "type": "shortwave receiver", "icy": {}}
        try:
            k.run(self.stop, self._pcm)
        finally:
            k.close()

    def _file(self):
        """One of your own recordings."""
        self.info = {"address": self.url[5:], "server": "your tapes", "type": Path(self.url).suffix[1:], "icy": {}}
        exe = find_ffmpeg()
        if not exe:
            raise StreamError("ffmpeg is missing (see: shearadio --doctor)")
        self.proc = subprocess.Popen([exe, "-nostdin", "-v", "error", "-i", self.url[5:], "-vn", "-map", "0:a:0", "-f", "s16le", "-ac", "2", "-ar", str(RATE), "pipe:1"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._title(self.name)
        t0 = time.monotonic() - 2.0
        while not self.stop.is_set():
            buf = self.proc.stdout.read(BLOCK * 4)
            if len(buf) < 4:
                break
            self._pcm(np.frombuffer(buf[: len(buf) // 4 * 4], "<i2").reshape(-1, 2))
            while self.decoded / RATE > time.monotonic() - t0 and not self.stop.wait(0.01):
                if self.eng.paused:
                    t0 += 0.01
        if not self.decoded and not self.stop.is_set():
            raise StreamError("cannot play that file")

    def _ours(self):
        """Our own station, straight from the booth."""
        b = self.eng.booth
        if b is None:
            raise StreamError("nobody is in the booth: press o in the radio")
        self.info = {"address": "the booth (press o)", "server": "SHEAradio", "type": "live", "icy": {}}
        if b.title:
            self._title(b.title)
        b.on_title, b.out = self._title, self._pcm
        try:
            while not self.stop.wait(0.2):
                pass
        finally:
            if b.out == self._pcm:                                     # unless somebody tuned in again already
                b.out = b.on_title = None

    def _weather(self):
        """DJ Shea reads the forecast for one city, over soft chords, again and again."""
        from .dj import oclock
        from .weather import Desk
        _, _, rest = self.url.partition(":")
        lat, lon, cc, place = rest.split("/", 3)
        self.info = {"address": "api.open-meteo.com", "server": "Weather data by Open-Meteo.com", "type": "spoken forecast", "icy": {}}
        bed, pos, nxt = synth.chords(), 0, time.monotonic() - 1.3
        while not self.stop.is_set():
            try:
                rep = Desk.fetch(float(lat), float(lon), cc)
            except (OSError, ValueError, KeyError) as e:
                raise StreamError(f"no weather report: {clean(e, 60)}")
            self._title(f"{place}: {rep.short}")
            for line in rep.bulletin(place, oclock(rep.time)) + [None]:
                x = np.zeros(RATE * 5, np.float32) if line is None else self.eng.speak(line)
                if x is None:
                    raise StreamError("DJ Shea needs her voice for this one: shearadio voice install")
                x = np.concatenate((x, np.zeros(-len(x) % BLOCK + BLOCK * 14, np.float32)))
                for i in range(0, len(x), BLOCK):
                    if self.stop.is_set():
                        return
                    b = np.take(bed, np.arange(pos, pos + BLOCK), axis=0, mode="wrap")
                    pos = (pos + BLOCK) % len(bed)
                    self._pcm((np.clip(b + x[i:i + BLOCK, None] * 0.75, -1, 1) * 32767).astype("<i2"))
                    nxt += BLOCK / RATE
                    now = time.monotonic()
                    nxt = max(nxt, now - 1.3)                          # she took a moment to think
                    self.stop.wait(max(nxt - now, 0))

    def _demo(self):
        self.info = {"address": self.url, "server": "built in", "type": "synthesized", "icy": {}}
        tape = synth.tape(self.url)
        nxt, pos, n = time.monotonic() - 1.2, 0, 0
        while not self.stop.is_set():
            if n % (RATE * 24 // BLOCK) == 0:
                self._title(synth.title(self.url, n))
            self._pcm(np.take(tape, np.arange(pos, pos + BLOCK), axis=0, mode="wrap"))
            pos, n = (pos + BLOCK) % len(tape), n + 1
            nxt += BLOCK / RATE
            self.stop.wait(max(nxt - time.monotonic(), 0))


class Engine(threading.Thread):
    PRE = int(RATE * 0.9)                                    # start playing with this much in hand

    def __init__(self, output="auto", device=None, dvr_seconds=180):
        super().__init__(name="player", daemon=True)
        self.output, self.device = output, device
        self.cap = int(max(dvr_seconds, 20) * RATE) // BLOCK * BLOCK
        self.ring = np.zeros((self.cap, 2), np.int16)
        self.lock = threading.Lock()
        self.w = self.r = self.start_at = 0
        self.titles = deque(maxlen=400)                       # (position, title)
        self.tuner = None
        self.rec = None
        self.chain = Chain()
        self.fx = FxRack(RATE)
        self.voice = deque()                                  # DJ audio waiting to go out: mono float blocks
        self.talking = self.duck = 0.0
        self.mix = None                                       # recorder for what you actually hear
        self._frac = 0.0
        self.volume, self.muted, self.paused = 0.7, False, False
        self.status, self.error = "off", ""                   # off, tuning, playing, buffering, reconnecting, failed
        self.static_on = True
        self.hunt = False                                     # the globe is being spun: static, please
        self.noise = 0.0                                      # how much static is mixed in right now
        self.sink = None
        self.sink_name, self.sink_error = "", ""
        self.underruns = 0
        self.load = 0.0
        self.on_title = self.on_fail = self.on_play = None
        self.booth = None                                     # our own station, once somebody opens it
        self.speak = lambda text: None                        # set by whoever has a DJ: text to 48 kHz mono, or None
        self.hist = np.zeros((HIST, 2), np.float32)           # what went to the sound card lately, for the meters
        self.out_n, self._clock, self._clock_t = 0, None, 0.0
        self.sync = 0.0                                       # seconds, if your sound arrives later than we think
        self._quit = threading.Event()
        self._fill = False
        self._g = 0.0
        self.bye = False

    # ---- control ---------------------------------------------------------------------------------
    def tune(self, url: str, name: str):
        self.stop_recording()
        if self.tuner:
            self.tuner.close()
        with self.lock:
            self.r = self.start_at = self.w
            self.titles.clear()
            self.status, self.error, self.paused, self._fill = "tuning", "", False, True
            self._frac = 0.0
            self.chain._loud = 0.0
            self.tuner = Tuner(self, url, name)

    def turn_off(self):
        self.stop_recording()
        t, self.tuner = self.tuner, None
        if t:
            t.close()
        self.status, self.error = "off", ""

    def toggle_pause(self):
        if self.tuner:
            self.paused = not self.paused

    def skip(self, secs: float):
        """Back in time (negative) or forward again. Returns seconds behind live."""
        with self.lock:
            lo = max(self.start_at, self.w - int(self.cap * 0.75))
            hi = max(self.w - self.PRE, lo)
            self.r = int(max(min(self.r + int(secs * RATE), hi), lo))
        return self.behind

    def go_live(self):
        self.paused = False
        return self.skip(1e6)

    @property
    def behind(self) -> float:
        return max(self.w - self.r - self.PRE, 0) / RATE

    @property
    def buffered(self) -> float:
        return min(self.w - self.start_at, self.cap) / RATE

    @property
    def title(self) -> str:
        r, cur = self.r, ""
        for p, t in list(self.titles):
            if p <= r + BLOCK * 8 or not cur:
                cur = t
        return cur

    def start_recording(self, folder: Path, split=True) -> str:
        t = self.tuner
        if not t or self.status not in ("playing", "buffering"):
            return ""
        ext = EXT.get(t.info.get("type", ""), "mp3") if t.raw else "wav"
        self.rec = Recorder(folder, t.name, ext, split)
        return str(self.rec.path)

    def stop_recording(self):
        rec, self.rec = self.rec, None
        if rec:
            rec.close()
        return rec

    def say(self, x: np.ndarray):
        """Queue the DJ. The music ducks while there is something in the queue."""
        n = -(-len(x) // BLOCK) * BLOCK
        x = np.concatenate((x, np.zeros(n - len(x), np.float32))).astype(np.float32)
        self.voice.extend(np.split(x, n // BLOCK))

    def keep(self, folder: Path, secs: float) -> str:
        """Save what you just heard: the last secs seconds before the point you are listening to. Returns the path."""
        with self.lock:
            n = int(min(secs * RATE, self.r - self.start_at, self.cap))
            if n < RATE // 2 or not self.tuner:
                return ""
            x = self.ring[np.arange(self.r - n, self.r) % self.cap].copy()
            name, title = self.tuner.name, self.title
        rec = Recorder(folder, name, "wav", False)
        path = rec.path.with_name(rec.path.name.replace(safe_name(name) + ".wav", safe_name(title or name) + ".wav"))
        rec.write(x.astype("<i2").tobytes())
        rec.close()
        rec.path.replace(path)
        return str(path)

    def record_mix(self, folder: Path) -> str:
        """Start or stop taping the output: effects, static, DJ and all. Returns the path."""
        m, self.mix = self.mix, None
        if m:
            m.close()
            return ""
        self.mix = Recorder(folder, "Mixtapes", "wav", False)
        return str(self.mix.path)

    def shutdown(self):
        if self.mix:
            self.record_mix(Path("."))
        self.turn_off()
        self._quit.set()
        if self.is_alive():
            self.join(1.5)

    # ---- called by the tuner ------------------------------------------------------------------------
    def _title(self, tuner, t):
        if tuner is not self.tuner:
            return
        if not self.titles or self.titles[-1][1] != t:
            self.titles.append((self.w, t))
            if self.rec:
                self.rec.title(t)
            if t and self.on_title:
                self.on_title(t)

    def _failed(self, tuner, err):
        if tuner is self.tuner:
            self.status, self.error = "failed", err
            self.stop_recording()
            if self.on_fail:
                self.on_fail(err)

    def _push(self, tuner, x):
        # a stream that arrives faster than real time waits here instead of overwriting what is still unheard
        while tuner is self.tuner and not self.paused and self.w - self.r > self.cap * 0.8 and not tuner.stop.is_set():
            time.sleep(0.02)
        with self.lock:
            if tuner is not self.tuner:
                return
            n, p = len(x), self.w % self.cap
            k = min(n, self.cap - p)
            self.ring[p:p + k] = x[:k]
            if k < n:
                self.ring[: n - k] = x[k:]
            self.w += n
            if self.w - self.r > self.cap - BLOCK * 8:         # paused for longer than the buffer holds
                self.r = self.w - int(self.cap * 0.75)
            self.start_at = max(self.start_at, self.w - self.cap)

    # ---- the player thread ----------------------------------------------------------------------------
    def _pull(self):
        table = self.fx.fx[0]
        speed = table.p["speed"] if table.enabled and not self.fx.bypass else 1.0
        with self.lock:
            have = self.w - self.r
            if self.paused or self.tuner is None or self.status == "failed":
                return None
            if self._fill:
                if have < self.PRE:
                    return None
                self._fill = False
                if not self.tuner.announced and self.on_play:
                    self.tuner.announced = True
                    threading.Thread(target=self.on_play, daemon=True).start()
                self.status = "playing"
            if have < BLOCK:
                self._fill = True
                if self.status == "playing":
                    self.underruns += 1
                    self.status = "buffering"
                return None
            if speed > 1 and have < self.PRE:                     # caught up with live: nothing left to rush
                speed = 1.0
            need = BLOCK if speed == 1.0 else int(self._frac + BLOCK * speed) + 2
            if have < need:
                return None
            p = self.r % self.cap
            k = min(need, self.cap - p)
            out = self.ring[p:p + k]
            out = np.concatenate((out, self.ring[: need - k])) if k < need else out.copy()
            if speed == 1.0:
                self.r += BLOCK
                self._frac = 0.0
            else:                                                 # like a thumb on the platter
                at = self._frac + np.arange(BLOCK) * speed
                i = at.astype(int)
                f = (at - i)[:, None]
                out = out[i] * (1 - f) + out[i + 1] * f
                end = self._frac + BLOCK * speed
                self.r += int(end)
                self._frac = end - int(end)
            if self.status == "reconnecting" and self.tuner.decoded and self.w - self.r > self.PRE:
                self.status = "playing"
            return out.astype(np.float32) / 32768.0

    def _open(self):
        try:
            self.sink = open_sink(self.output, self.device)
            self.sink_error = ""
        except (AudioError, OSError) as e:
            self.sink, self.sink_error = NullSink(), str(e)
        self.sink_name = self.sink.name

    def _probe(self):
        while not self._quit.wait(1.0):
            s = self.sink
            if hasattr(s, "probe") and self.status == "playing":
                s.probe()
            self._quit.wait(6.0)

    def run(self):
        self._open()
        threading.Thread(target=self._probe, name="latency", daemon=True).start()
        retry = time.monotonic() + 3
        while not self._quit.is_set():
            t0 = time.perf_counter()
            x = self._pull()
            hunting = self.static_on and (self.status == "tuning" or self.hunt) and not self.paused
            goal = 0.55 if hunting else 0.0
            old, self.noise = self.noise, self.noise + (goal - self.noise) * (0.30 if hunting else 0.05)
            if x is None:
                x = np.zeros((BLOCK, 2), np.float32)
            try:
                if self.status in ("playing", "reconnecting", "buffering"):
                    x = self.fx.process(self.chain.process(x))
                if self.noise > 0.004:                         # static melts into the station as it locks
                    s = np.linspace(old, self.noise, BLOCK, dtype=np.float32)[:, None]
                    x = x * (1 - np.minimum(s * 1.4, 0.8)) + self.chain.static(BLOCK, min(self.noise * 2, 1)) * s * 0.5
            except (ValueError, FloatingPointError):
                pass                                          # a filter was swapped mid-block
            v = self.voice.popleft() if self.voice else None      # the DJ talks, the band plays softer
            self.talking = float(np.sqrt(np.mean(v * v))) if v is not None else 0.0
            want = 0.72 if v is not None else 0.0
            was, self.duck = self.duck, self.duck + (want - self.duck) * (0.22 if want else 0.035)
            if self.duck > 0.002:
                x = x * (1 - np.linspace(was, self.duck, BLOCK, dtype=np.float32)[:, None])
            if v is not None:
                x = x + v[:, None]
            p = self.out_n % HIST
            self.hist[p:p + BLOCK] = x
            g = 0.0 if self.muted else self.volume ** 2.2
            y = limit(x * np.linspace(self._g, g, BLOCK, dtype=np.float32)[:, None])
            self._g = g
            mix = self.mix
            if mix:
                mix.write((limit(x) * 32767).astype("<i2").tobytes())
            self.load += 0.05 * ((time.perf_counter() - t0) * RATE / BLOCK - self.load)
            try:
                self.sink.write(y)
                self._tick()
            except AudioError as e:                            # sound server restarted, or a ThinLinc session moved
                self.sink.close()
                self.sink, self.sink_error, self.sink_name = NullSink(), str(e), "silent"
                retry = time.monotonic() + 2
            if self.sink_error and self.output != "none" and time.monotonic() > retry:
                self.sink.close()
                self._open()
                retry = time.monotonic() + 5
        self.sink.close()

    # ---- meters ------------------------------------------------------------------------------------------
    def _tick(self):
        """Sound servers swallow audio in gulps. Playback itself is steady, so keep a steady clock beside it."""
        now = time.perf_counter()
        self.out_n += BLOCK
        off = self.out_n - now * RATE                          # largest right after a gulp, when the buffers are full
        c = self._clock
        self._clock = off if c is None or off > c or c - off > RATE * 0.5 else c + (off - c) * 0.004

    @property
    def latency(self) -> float:
        return getattr(self.sink, "latency", 0.0) + self.sync

    def view(self, n=8192) -> np.ndarray:
        """The n samples around the one that is in your ears right now (not the one just handed to the sound server)."""
        if self._clock is None:
            return np.zeros((n, 2), np.float32)
        at = self._clock + (time.perf_counter() - self.latency) * RATE
        end = int(min(at + n // 2, self.out_n))
        end = max(end, self.out_n - HIST + n, 0)
        return self.hist[np.arange(end - n, end) % HIST]

    @property
    def tap(self) -> np.ndarray:
        """The newest 16384 samples."""
        return self.hist[np.arange(self.out_n - 16384, self.out_n) % HIST]

    def level(self):
        x = self.view(2400)
        return [math.sqrt(float(np.mean(x[:, k] ** 2))) for k in (0, 1)]
