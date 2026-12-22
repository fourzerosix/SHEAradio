"""Tuning real shortwave receivers. KiwiSDR owners around the world share theirs; this is a polite client for them.

It connects the way the project's own kiwiclient does (so an owner's limit on outside programs applies to us),
says who it is, uses one slot, and hangs up when you do. Protocol: github.com/jks-prv/kiwiclient.
"""
from __future__ import annotations

import base64
import math
import os
import re
import socket
import struct
import time

import numpy as np
from scipy import signal

from . import __version__

BANDS = {"am": (-4900, 4900), "usb": (300, 2700), "lsb": (-2700, -300), "cw": (300, 700), "nbfm": (-6000, 6000)}
MODES = list(BANDS)
STEP = (7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
        253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
        3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767)
JUMP = (-1, -1, -1, -1, 2, 4, 6, 8) * 2


class KiwiError(OSError):
    pass


class Adpcm:
    """IMA ADPCM, low nibble first."""

    def __init__(self):
        self.i = self.v = 0

    def decode(self, data: bytes) -> np.ndarray:
        i, v = self.i, self.v
        out = np.empty(len(data) * 2, np.float32)
        n = 0
        for b in data:
            for c in (b & 15, b >> 4):
                s = STEP[i]
                d = s >> 3
                if c & 1:
                    d += s >> 2
                if c & 2:
                    d += s >> 1
                if c & 4:
                    d += s
                v = max(-32768, v - d) if c & 8 else min(32767, v + d)
                i = max(0, min(88, i + JUMP[c]))
                out[n] = v
                n += 1
        self.i, self.v = i, v
        return out


class Upsampler:
    """12 or 20.25 kHz up to 48 kHz, smooth across block edges."""

    def __init__(self, rate: float, out: int = 48000):
        self.step = rate * 4 / out
        self.fir = signal.firwin(63, 0.9 / 4).astype(np.float32) * 4
        self.zi = np.zeros(62, np.float32)
        self.last, self.pos = 0.0, 0.0

    def __call__(self, x):
        up = np.zeros(len(x) * 4, np.float32)
        up[::4] = x
        y, self.zi = signal.lfilter(self.fir, [1.0], up, zi=self.zi)
        y = np.concatenate(([self.last], y))
        self.last = y[-1]
        t = np.arange(self.pos, len(y) - 1, self.step)
        self.pos = (t[-1] + self.step if len(t) else self.pos) - (len(y) - 1)
        return np.interp(t, np.arange(len(y)), y).astype(np.float32)


def parse_url(url: str):
    """kiwi:host:port/7200/lsb -> (host, port, kHz, mode)"""
    m = re.fullmatch(r"kiwi:([A-Za-z0-9.-]{1,120}):(\d{1,5})/([\d.]+)/([a-z]+)", url)
    if not m or m[4] not in BANDS or not 0 < int(m[2]) < 65536:
        raise KiwiError("bad receiver address")
    return m[1], int(m[2]), min(max(float(m[3]), 5.0), 30000.0), m[4]


class Session:
    def __init__(self, url: str):
        self.host, self.port, self.khz, self.mode = parse_url(url)
        self.dbm = -127.0
        self.sock = None
        self.buf = b""
        self.ready = False
        self.want = True

    # ---- websocket, just enough of it
    def _connect(self, timeout=12.0):
        s = socket.create_connection((self.host, self.port), timeout)
        s.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        s.sendall((f"GET /{int(time.time())}/SND HTTP/1.1\r\nHost: {self.host}:{self.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        b = b""
        while b"\r\n\r\n" not in b:
            d = s.recv(4096)
            if not d or len(b) > 16384:
                raise KiwiError("the receiver hung up")
            b += d
        head, self.buf = b.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0] + b" ":
            raise KiwiError("the receiver turned us away")
        self.sock = s

    def _send(self, text: str, op=1):
        d = text.encode()
        mask = os.urandom(4)
        n = len(d)
        head = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n))
        self.sock.sendall(head + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(d)))

    def _take(self, n: int) -> bytes:
        while len(self.buf) < n:
            d = self.sock.recv(65536)
            if not d:
                raise KiwiError("the receiver hung up")
            self.buf += d
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _message(self) -> bytes:
        out = b""
        while True:
            a, b = self._take(2)
            n = b & 127
            if n == 126:
                n = struct.unpack(">H", self._take(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._take(8))[0]
            if n > 1 << 21:
                raise KiwiError("the receiver sent nonsense")
            mask = self._take(4) if b & 128 else b""
            d = self._take(n)
            if mask:
                d = bytes(c ^ mask[i % 4] for i, c in enumerate(d))
            op = a & 15
            if op == 8:
                raise KiwiError("the receiver ended the session")
            if op == 9:
                self._send(d.decode("latin-1"), 10)
                continue
            if op == 10:
                continue
            out += d
            if a & 128:
                return out

    # ---- radio
    def tune(self, khz: float, mode: str = ""):
        """Turn the dial. Works before and during reception."""
        self.khz = min(max(khz, 5.0), 30000.0)
        if mode in BANDS:
            self.mode = mode
        self.want = True

    def _setup(self):
        lo, hi = BANDS[self.mode]
        self._send(f"SET mod={'nbfm' if self.mode == 'nbfm' else self.mode} low_cut={lo} high_cut={hi} freq={self.khz:.3f}")
        self.want = False

    def run(self, stop, sink):
        """Receive until stop is set, passing int16 stereo at 48 kHz to sink()."""
        self._connect()
        self._send("SET auth t=kiwi p=")
        dec, up, alive = Adpcm(), Upsampler(12000.0), 0.0
        while not stop.is_set():
            if self.ready:
                if self.want:
                    self._setup()
                if time.monotonic() - alive > 2:
                    alive = time.monotonic()
                    self._send("SET keepalive")
            try:
                m = self._message()
            except socket.timeout:
                raise KiwiError("no answer: the receiver is full or not open to other programs")
            tag, body = m[:3], m[3:]
            if tag == b"MSG":
                for part in body.decode("utf-8", "ignore").split():
                    k, _, v = part.partition("=")
                    if k == "badp" and v != "0":
                        raise KiwiError("that receiver is full or wants a password" if v in ("1", "5") else "that receiver is not taking visitors")
                    elif k in ("too_busy", "down", "redirect"):
                        raise KiwiError("that receiver is full" if k == "too_busy" else "that receiver is down")
                    elif k == "audio_rate" and v.isdigit():
                        self._send(f"SET AR OK in={v} out=44100")
                    elif k == "sample_rate":
                        try:
                            r = float(v)
                        except ValueError:
                            continue
                        if 8000 < r < 30000:
                            up = Upsampler(r)
                        for c in ("squelch=0 max=0", "genattn=0", "gen=0 mix=-1", f"ident_user=SHEAradio_{__version__}_(github.com/fourzerosix/SHEAradio)"):
                            self._send("SET " + c)
                        self._setup()
                        self._send("SET agc=1 hang=0 thresh=-100 slope=6 decay=1000 manGain=50")
                        self._send("SET keepalive")
                        self.ready = True
            elif tag == b"SND" and len(body) > 7:
                flags, _, meter = body[0], body[1:5], struct.unpack(">H", body[5:7])[0]
                self.dbm += (0.1 * meter - 127 - self.dbm) * 0.3
                data = body[7:]
                if flags & 0x08:
                    continue                                       # two-channel modes we never ask for
                if flags & 0x20:
                    dec = Adpcm()
                if flags & 0x10:
                    x = dec.decode(data)
                else:
                    x = np.frombuffer(data[: len(data) // 2 * 2], "<i2" if flags & 0x80 else ">i2").astype(np.float32)
                y = np.clip(up(x), -32768, 32767).astype(np.int16)
                if len(y):
                    sink(np.repeat(y[:, None], 2, axis=1))

    def close(self):
        s, self.sock = self.sock, None
        if s:
            try:
                s.sendall(b"\x88\x82\0\0\0\0" + struct.pack(">H", 1001))
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            s.close()


# ---- where to listen --------------------------------------------------------------------------------------------------
# (what, kHz, mode, latitude and longitude it is heard near, tags)
SPOTS = [
    ("Ham radio 20 meters, voices from everywhere", 14250, "usb", None, "ham radio,voice"),
    ("Ham radio 40 meters, the evening crowd", 7200, "lsb", (39, -90), "ham radio,voice"),
    ("Ham radio 40 meters in Europe", 7130, "lsb", (49, 9), "ham radio,voice"),
    ("Ham radio 75 meters, old friends after dark", 3860, "lsb", (40, -83), "ham radio,voice"),
    ("Ham radio 80 meters in Europe", 3700, "lsb", (50, 8), "ham radio,voice"),
    ("Ham radio 15 meters, daytime long distance", 21300, "usb", None, "ham radio,voice"),
    ("Ham radio 10 meters, when the sun is busy", 28400, "usb", None, "ham radio,voice"),
    ("Maritime Mobile Service Net 14.300", 14300, "usb", (32, -85), "ham radio,net,sea"),
    ("Morse code, 40 meters", 7030, "cw", None, "ham radio,morse code"),
    ("Morse code, 20 meters", 14030, "cw", None, "ham radio,morse code"),
    ("FT8, the sound of computers whispering", 14074, "usb", None, "ham radio,digital"),
    ("CB channel 19, truckers when conditions allow", 27185, "am", (35, -92), "cb radio,truckers"),
    ("WWV time signal, 10 MHz", 10000, "am", (40, -104), "time signal"),
    ("WWV time signal, 5 MHz, better at night", 5000, "am", (40, -104), "time signal"),
    ("WWV time signal, 15 MHz, better by day", 15000, "am", (40, -104), "time signal"),
    ("CHU Canada time signal", 7850, "usb", (45, -75), "time signal"),
    ("Shannon Volmet, weather for pilots over Europe", 5505, "usb", (52, -8), "aviation,weather,volmet"),
    ("Shannon Volmet by day", 13264, "usb", (52, -8), "aviation,weather,volmet"),
    ("Royal Air Force Volmet, weather day and night", 5450, "usb", (51, -2), "aviation,weather,volmet"),
    ("New York and Gander Volmet, weather for pilots", 10051, "usb", (43, -65), "aviation,weather,volmet"),
    ("New York and Gander Volmet, after dark", 6604, "usb", (43, -65), "aviation,weather,volmet"),
    ("Pacific Volmet: Tokyo, Hong Kong, Auckland, Honolulu", 6679, "usb", (30, 140), "aviation,weather,volmet"),
    ("Pacific Volmet by day", 8828, "usb", (30, 140), "aviation,weather,volmet"),
    ("South Asia Volmet: Mumbai, Bangkok, Singapore", 6676, "usb", (14, 90), "aviation,weather,volmet"),
    ("South Asia Volmet by day", 11387, "usb", (14, 90), "aviation,weather,volmet"),
    ("China Volmet: Beijing and Guangzhou", 8849, "usb", (32, 114), "aviation,weather,volmet"),
    ("Africa Volmet: Brazzaville and Antananarivo", 10057, "usb", (-8, 28), "aviation,weather,volmet"),
    ("Australia marine weather, east (VMC)", 8176, "usb", (-26.4, 146.3), "marine weather,weather"),
    ("Australia marine weather, west (VMW)", 8113, "usb", (-26.6, 120.2), "marine weather,weather"),
    ("Lightning around the world, very low frequency", 6, "usb", None, "natural radio,lightning,mystery"),
    ("North Atlantic air traffic", 8864, "usb", (53, -20), "aviation,air traffic"),
    ("US Air Force HF network 11175", 11175, "usb", (38, -95), "aviation,military,utility"),
    ("US Air Force HF network 8992", 8992, "usb", (38, -95), "aviation,military,utility"),
    ("The Buzzer, Russian mystery station UVB-76", 4625, "usb", (57, 28), "numbers station,mystery"),
    ("WRMI Miami shortwave", 9955, "am", (26, -80), "shortwave broadcast"),
    ("WWCR Nashville shortwave, evenings", 4840, "am", (36, -87), "shortwave broadcast"),
    ("Longwave: DCF77 time beacon, Germany", 77.5, "cw", (50, 9), "time signal,longwave"),
]


def ranked(receivers, lat=None, lon=None):
    """Receivers worth trying first: good ears, close to where the signal is, a different one each time among equals."""
    import random

    def score(s):
        q = s.votes / 30.0 + random.random() * 0.35
        if lat is not None and s.lat is not None:
            a = math.radians(s.lat - lat), math.radians((s.lon - lon + 180) % 360 - 180) * math.cos(math.radians(lat))
            q -= math.hypot(*a) * 6371 / 2500
        return -q
    return sorted(receivers, key=score)
