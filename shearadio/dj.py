"""DJ Shea: your host for the evening. She announces stations, songs and the hour in the manner of 1957.

Voice engines, best first:
  kokoro    neural, wonderful, Python 3.10+   pip install "shearadio[voice]", then a one-time 120 MB download
  piper     neural, good, any Python          same command, a one-time 58 MB download
  say       built into macOS
  espeak    espeak-ng or espeak from your package manager: charmingly mechanical
With none of these she still has her pre-recorded lines.
"""
from __future__ import annotations

import hashlib
import queue
import random
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np
from scipy import signal

from .audio import find_ffmpeg
from .config import data_dir
from .dsp import RATE, biquad
from .geo import DATA
from .stream import UA
from .term import clean

GH = "https://github.com/"
FILES = {
    "kokoro": [("kokoro.int8.onnx", GH + "thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx", "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb"),
               ("voices.bin", GH + "thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d")],
    "piper": [("piper.tar.gz", GH + "rhasspy/piper/releases/download/v0.0.2/voice-en-gb-southern_english_female-low.tar.gz", "7c1bbe23e61a57bdb450b137f69a83ff5358159262e1ed7d2308fa14f4924da9")],
}
PIPER_ONNX = "en-gb-southern_english_female-low.onnx"
TALK = ("every song", "now and then", "stations only")

# ---- what she says ----------------------------------------------------------------------------------------------------------
STATION = [
    "You're tuned to {station}, coming to you all the way from {place}, where it's {hour}.",
    "Well, hello {place}! This is {station}, and the time over there is {hour}.",
    "Hold on to your hat, darling. We've landed in {place}. This is {station}.",
    "{place}, sugar! It's {hour} in that part of the world, and you're listening to {station}.",
    "Pull up a chair and stay a while. This is {station}, live from {place}.",
    "Isn't the ionosphere grand? {station}, from {place}, clear as a bell.",
    "I do love it here. {station}, {place}. {hour} by the clock on their wall.",
]
NOWHERE = ["You're listening to {station}. Where in the world are they? They aren't telling, darling.", "This one's a mystery, sugar. {station}, somewhere out in the ether."]
SONG = [
    "Here's {title}, by {artist}. Turn it up a little, won't you?", "That's {artist} you're hearing, with {title}. Simply divine.",
    "Now spinning: {title}. That's {artist}, darling.", "{artist}, everybody, with {title}. If this doesn't move you, check your pulse.",
    "Oh, I adore this one. {title}, by {artist}.", "Straight from the turntable to your heart: {artist}, and {title}.",
    "Push back the coffee table. It's {title}, from {artist}.", "This is {artist}. The tune is called {title}. The mood is all yours.",
    "For everyone who's up late with the lights down low, here's {artist}, and {title}.",
]
TITLE_ONLY = ["This one's called {title}.", "Now playing, {title}. Isn't it swell?", "{title}, darling. That's what they're calling it."]
SPOT = ["Now we're really going out there. {station}. Mind the static, it's part of the charm.", "Real receivers, real antennas, real sky. {station}. Listen close, sugar."]
SEA = ["Hush now. This is a microphone under the sea. If you're lucky, you'll hear a whale."]
MIC = ["No music here, darling, just the world going about its business. {station}."]
FAIL = ["Well, shoot. {station} seems to have gone home for the night."]
# lines that ship as recordings: name -> text
CLIPS = {
    "hello1": "Good evening, darlings, and welcome to Shea Radio. The whole world is on the air tonight.",
    "hello2": "Well, hello there. You've found Shea Radio. Make yourself comfortable.",
    "hello3": "This is Shea Radio, and this is Shea. Let's see who's still awake out there.",
    "id1": "Shea Radio. All the world, on one dial.",
    "id2": "You're listening to Shea Radio, the friendliest signal in the sky.",
    "id3": "Shea Radio. If it's on the air, sugar, we'll find it.",
    "id4": "Stay right where you are. This is Shea Radio.",
    "id5": "From the bottom of the dial to the top of the world, this is Shea Radio.",
    "go1": "Hold on tight, darling. Here we go!", "go2": "Pack a bag, sugar. We're going somewhere new.", "go3": "Close your eyes and point at the map.",
    "dawn1": "Rise and shine! Somewhere on this earth, the sun is just coming up.", "dawn2": "Good morning! Well, it's morning there, anyway.",
    "night1": "It's getting late, darling. I'll turn the lights down when you drift off.",
    "dead1": "Nobody home on that one. Let's try the neighbors.", "dead2": "Well, shoot. They've gone off the air.",
    "rec1": "The tape is rolling, sugar.", "bye1": "Good night, darling. Leave the porch light on.", "bye2": "That's all from me. Sweet dreams, and keep your dial right here.",
    "test1": "Is this thing on? Testing. One, two, one, two. Oh, it is on. How do I sound?",
}
_JUNK = re.compile(r"(?i)https?:|www\.|\.(com|net|org|fm|de)\b|advert|commercial|unknown|untitled|\bspot\b|jingle|station id|no title|^\W*$|^[\d\W]+$")
_CUT = re.compile(r"(?i)[\(\[][^\)\]]*(official|video|audio|remaster|lyrics?|hd|hq|mono|stereo|explicit|clean|radio edit|\d{4})[^\)\]]*[\)\]]")


def split_title(raw: str):
    """'Artist - Title (Official Video)' -> (artist, title), or ('', '') when it is not a song."""
    t = " ".join(_CUT.sub(" ", clean(raw, 140)).replace("_", " ").split())
    if len(t) < 3 or len(t) > 110 or _JUNK.search(t):
        return "", ""
    a, sep, b = t.partition(" - ")
    if not sep:
        a, sep, b = t.partition(" \u2013 ")
    return (a.strip(), b.split(" - ")[0].strip()) if sep and b.strip() else ("", t)


def speakable(t: str) -> str:
    """Write it the way it should be read out."""
    for a, b in ((r"\s*&\s*", " and "), (r"(?i)\b(feat|ft)\.?\s", "featuring "), (r"(?i)\bvs\.?\s", "versus "), (r"(?i)\bfm\b", "F M"), (r"(?i)\bam\b(?=\s|$)(?<=\bAM)", "A M"),
                 (r"[|/\\*#~<>{}\[\]\"]+", " "), (r"\s+", " ")):
        t = re.sub(a, b, t)
    if t.isupper() and len(t) > 5:
        t = t.title()
    return t.strip()


def oclock(dt) -> str:
    """7:05 PM -> 'five past seven in the evening'"""
    words = "twelve one two three four five six seven eight nine ten eleven twelve".split()
    h, m = dt.hour, 5 * round(dt.minute / 5)
    part = "in the morning" if 4 <= h < 12 else "in the afternoon" if 12 <= h < 17 else "in the evening" if 17 <= h < 22 else "at night"
    if m == 60:
        h, m = (h + 1) % 24, 0
    if m == 0:
        return "midnight" if h == 0 else "noon" if h == 12 else f"{words[h % 12]} o'clock {part}"
    n = {5: "five", 10: "ten", 15: "a quarter", 20: "twenty", 25: "twenty five", 30: "half"}
    return f"{n[m]} past {words[h % 12]} {part}" if m <= 30 else f"{n[60 - m]} to {words[(h + 1) % 12]} {part}"


def broadcast(x: np.ndarray, rate: int) -> np.ndarray:
    """A plain voice becomes a lady at a ribbon microphone in 1957."""
    x = np.asarray(x, np.float64)
    if rate != RATE:
        g = np.gcd(int(rate), RATE)
        x = signal.resample_poly(x, RATE // g, int(rate) // g)
    sos = np.vstack([signal.butter(2, 130, "highpass", fs=RATE, output="sos"), signal.butter(2, 7200, "lowpass", fs=RATE, output="sos"),
                     [biquad("peak", 230, 2.5, 0.9, RATE)], [biquad("peak", 2900, 4.0, 0.8, RATE)]])
    x = signal.sosfilt(sos, x)
    x = x / (np.abs(x).max() + 1e-6)
    env = signal.sosfiltfilt(signal.butter(1, 9, fs=RATE, output="sos"), np.abs(x))      # gentle old-fashioned leveling
    x = x / (0.35 + np.clip(env, 0, None) * 2.2)
    x = np.tanh(x / (np.abs(x).max() + 1e-6) * 1.8)
    room = np.zeros(len(x) + int(RATE * 0.25))
    room[: len(x)] = x
    for ms, k in ((11, .20), (23, .14), (37, .09), (71, .05)):                            # a small wood-paneled studio
        d = int(RATE * ms / 1000)
        room[d:d + len(x)] += x * k
    return (room / (np.abs(room).max() + 1e-6) * 0.62).astype(np.float32)


# ---- voices ------------------------------------------------------------------------------------------------------------------
def voice_dir() -> Path:
    return data_dir() / "voice"


def _have(mod: str) -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def engines():
    """[(name, installed, ready)] in order of preference."""
    d = voice_dir()
    return [("kokoro", _have("kokoro_onnx"), all((d / f[0]).exists() for f in FILES["kokoro"])),
            ("piper", _have("piper"), (d / PIPER_ONNX).exists()),
            ("say", sys.platform == "darwin" and bool(shutil.which("say")), True),
            ("espeak", bool(shutil.which("espeak-ng") or shutil.which("espeak")), True)]


def install(name: str, progress=None) -> None:
    """Fetch a voice model. Checked against a known SHA-256 before use."""
    d = voice_dir()
    d.mkdir(parents=True, exist_ok=True)
    for fname, url, digest in FILES[name]:
        if (d / fname).exists():
            continue
        tmp, h = d / (fname + ".part"), hashlib.sha256()
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            total, got = int(r.headers.get("Content-Length") or 0), 0
            while True:
                b = r.read(1 << 18)
                if not b:
                    break
                f.write(b)
                h.update(b)
                got += len(b)
                if progress:
                    progress(fname, got, total)
        if h.hexdigest() != digest:
            tmp.unlink()
            raise OSError(f"{fname} did not arrive intact")
        if fname.endswith(".tar.gz"):
            with tarfile.open(tmp) as t:
                for m in t.getmembers():
                    if m.isfile() and Path(m.name).name.startswith("en-gb-") and "/" not in m.name.strip("./"):
                        (d / Path(m.name).name).write_bytes(t.extractfile(m).read())
            tmp.unlink()
        else:
            tmp.replace(d / fname)


class Kokoro:
    def __init__(self):
        from kokoro_onnx import Kokoro as K
        d = voice_dir()
        self.k = K(str(d / "kokoro.int8.onnx"), str(d / "voices.bin"))
        try:                                                     # part London, part New York: the old mid-Atlantic manner
            self.v = self.k.get_voice_style("bf_emma") * 0.6 + self.k.get_voice_style("af_bella") * 0.4
        except Exception:  # noqa: BLE001
            self.v = "bf_emma"

    def __call__(self, text):
        return self.k.create(text, voice=self.v, speed=0.96, lang="en-gb")


class Piper:
    def __init__(self):
        from piper import PiperVoice
        self.v = PiperVoice.load(str(voice_dir() / PIPER_ONNX))

    def __call__(self, text):
        parts = [c for c in self.v.synthesize(text)]
        return np.concatenate([c.audio_float_array for c in parts]), parts[0].sample_rate


class Command:
    """Voices that are programs: macOS say, espeak."""

    def __init__(self, name):
        self.name = name

    def __call__(self, text):
        out = voice_dir() / "say.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        if self.name == "say":
            cmd = ["say", "-v", "Moira", "-r", "165", "-o", str(out), "--file-format=WAVE", "--data-format=LEI16@22050", "--", text]
            if subprocess.run(cmd, capture_output=True, timeout=30).returncode:
                subprocess.run(cmd[:1] + cmd[3:], capture_output=True, timeout=30, check=True)
        else:
            exe = shutil.which("espeak-ng") or shutil.which("espeak")
            subprocess.run([exe, "-v", "en-gb+f3", "-s", "148", "-p", "58", "-w", str(out), "--", text], capture_output=True, timeout=30, check=True)
        with wave.open(str(out)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
            return x.reshape(-1, w.getnchannels()).mean(1), w.getframerate()


class DJ(threading.Thread):
    """Runs in the background. Nothing here can hold up the music."""

    def __init__(self, say, note=lambda s: None):
        super().__init__(name="dj", daemon=True)
        self.out, self.note = say, note
        self.on, self.talk = False, TALK[1]
        self.q = queue.Queue(maxsize=3)
        self.voice, self.engine = None, ""
        self.busy = False
        self.last, self.songs = 0.0, 0
        self.said = ""
        self.start()

    # ---- cues from the interface
    def clip(self, kind: str):
        if self.on:
            self._put(("clip", random.choice([k for k in CLIPS if k.startswith(kind)])))

    def station(self, name, place, when, src="", song=""):
        if not self.on:
            return
        name = speakable(re.sub(r"\s*\d{2,3}[.,]\d\s*(MHz)?", " ", name))[:70]
        pool = SEA if src == "sea" else MIC if src == "mic" else SPOT if src in ("spot", "kiwi") else STATION if place else NOWHERE
        t = random.choice(pool).format(station=name, place=speakable(place or ""), hour=when)
        a, b = split_title(song)
        if a and src not in ("sea", "mic", "spot", "kiwi") and random.random() < 0.6:
            t += " " + random.choice(SONG).format(artist=speakable(a), title=speakable(b))
        self.songs = 0
        self._put(("text", t))

    def song(self, raw):
        self.songs += 1
        if not self.on or self.talk == TALK[2] or (self.talk == TALK[1] and self.songs % 3) or time.monotonic() - self.last < 20:
            return
        a, b = split_title(raw)
        if b:
            self._put(("text", random.choice(SONG if a else TITLE_ONLY).format(artist=speakable(a), title=speakable(b))))

    def _put(self, item):
        try:
            self.q.put_nowait(item)
        except queue.Full:
            pass

    def hush(self):
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break

    # ---- voice
    def warm(self) -> str:
        """Load the best voice that is ready. Returns its name, or ''."""
        if self.voice is None:
            for name, have, ready in engines():
                if have and ready:
                    try:
                        self.voice = Kokoro() if name == "kokoro" else Piper() if name == "piper" else Command(name)
                        self.engine = name
                        break
                    except Exception as e:  # noqa: BLE001 - a broken voice must not stop the radio
                        self.note(f"the {name} voice would not start: {clean(e, 80)}")
        return self.engine

    def forget(self):
        self.voice, self.engine = None, ""

    @staticmethod
    def _load(name):
        ff = find_ffmpeg()
        p = DATA / "dj" / f"{name}.mp3"
        if not ff or not p.exists():
            return None
        r = subprocess.run([ff, "-nostdin", "-v", "error", "-i", str(p), "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"], capture_output=True, timeout=15)
        return np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768 if r.stdout else None

    def run(self):
        while True:
            kind, what = self.q.get()
            self.busy = True
            try:
                if kind == "clip":
                    x, self.said = self._load(what), CLIPS[what]
                elif self.warm():
                    x, self.said = broadcast(*self.voice(what.replace("Shea", "Shay"))), what
                else:                                               # no engine: at least say who we are
                    n = random.choice([k for k in CLIPS if k.startswith("id")])
                    x, self.said = (self._load(n), CLIPS[n]) if time.monotonic() - self.last > 90 else (None, "")
                if x is not None and self.on:
                    self.out(x)
                    self.last = time.monotonic() + len(x) / RATE
                    time.sleep(len(x) / RATE)                       # one thing at a time
            except Exception as e:  # noqa: BLE001
                self.note(f"DJ Shea lost her voice: {clean(e, 90)}")
            self.busy = False
