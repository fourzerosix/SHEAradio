"""Shea FM's house band: original tunes, written as code and played by this file, so they are ours to put on the air.

    python -m shearadio.jams DIRECTORY        writes them as MP3 (the website uses this)
"""
from __future__ import annotations

import functools
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import signal

from .audio import find_ffmpeg
from .dsp import RATE

# key: (title, beats a minute, swing, key as a MIDI note, chords as (semitones from the key, shape) one per bar, feel)
JAMS = {
    "dandelions": ("Dandelions for Lunch", 84, 0.16, 53, [(0, "maj7"), (-1, "m7"), (-3, "m7"), (-5, "maj7"), (5, "maj7"), (4, "m7"), (2, "m7"), (7, "dom")], "porch"),
    "big-sky": ("Big Sky, Cold Nose", 100, 0.0, 55, [(0, "maj"), (0, "sus"), (-2, "maj"), (5, "maj"), (0, "maj"), (9, "m"), (5, "maj"), (7, "sus")], "trail"),
    "snowbank": ("Snowbank Shuffle", 116, 0.08, 52, [(0, "m7"), (0, "m7"), (5, "m7"), (5, "m7"), (-4, "maj7"), (-2, "dom"), (0, "m7"), (7, "m7")], "party"),
    "mama-bear": ("Goodnight, Mama Bear", 63, 0.0, 49, [(0, "maj7"), (9, "m7"), (5, "maj7"), (7, "sus"), (0, "maj7"), (4, "m7"), (5, "maj7"), (0, "maj")], "lullaby"),
}
SHAPES = {"maj": (0, 4, 7, 12), "m": (0, 3, 7, 12), "sus": (0, 5, 7, 12), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10), "dom": (0, 4, 7, 10)}


def hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


@functools.lru_cache(maxsize=600)
def note(kind, n, length):
    """One note of one instrument."""
    f, t = hz(n), np.arange(int(RATE * length / 100)) / RATE
    if kind == "keys":                                                          # an old electric piano, struck gently
        x = np.sin(2 * np.pi * f * t + 1.1 * np.exp(-t * 4) * np.sin(2 * np.pi * f * t) + 0.16 * np.exp(-t * 26) * np.sin(2 * np.pi * f * 14 * t)) * np.exp(-t * 1.5)
    elif kind == "pluck":                                                       # a steel string: noise going around and around a delay
        p = RATE / f
        burst = np.random.default_rng(n).uniform(-1, 1, int(p))
        x = np.zeros(len(t))
        x[: len(burst)] = burst - burst.mean()
        k = int(p - 0.5)
        fr = p - 0.5 - k
        a = np.zeros(k + 3)
        a[0], a[k], a[k + 1], a[k + 2] = 1, -0.497 * (1 - fr), -0.497, -0.497 * fr
        x = signal.lfilter([1], a, signal.lfilter([0.35], [1, -0.65], x))
        x *= 1.6
    elif kind == "box":                                                         # a music box
        x = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 6) + 0.12 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 16)) * np.exp(-t * 2.2)
    elif kind == "bass":
        x = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 5) + 0.1 * np.sin(6 * np.pi * f * t) * np.exp(-t * 9)) * np.exp(-t * 1.3)
    else:                                                                       # "air": a soft, slow pad
        x = sum(np.sin(2 * np.pi * f * d * t + d * 9) for d in (0.997, 1.0, 1.0035)) / 3 + 0.2 * np.sin(4 * np.pi * f * t)
        x *= np.minimum(t / 0.7, 1)
    x *= np.minimum(t * 350, 1) * np.minimum((t[-1] - t) * (12 if kind != "air" else 2.0) + 1e-4, 1)
    return x.astype(np.float32)


@functools.lru_cache(maxsize=8)
def drum(kind):
    t, r = np.arange(int(RATE * 0.4)) / RATE, np.random.default_rng(7)
    if kind == "kick":
        return (np.sin(2 * np.pi * (46 * t + 9 * (1 - np.exp(-t * 28)) / 2.8)) * np.exp(-t * 11)).astype(np.float32)
    n = r.normal(0, 1, len(t))
    if kind == "hat":
        return (signal.sosfilt(signal.butter(3, 7500, "highpass", fs=RATE, output="sos"), n) * np.exp(-t * 60) * 0.35).astype(np.float32)
    if kind == "shake":
        return (signal.sosfilt(signal.butter(2, [3500, 9500], "bandpass", fs=RATE, output="sos"), n) * np.minimum(t * 40, 1) * np.exp(-t * 28) * 0.4).astype(np.float32)
    return ((signal.sosfilt(signal.butter(2, [900, 6500], "bandpass", fs=RATE, output="sos"), n) * np.exp(-t * 20) + 0.5 * np.sin(2 * np.pi * 185 * t) * np.exp(-t * 26)) * 0.55).astype(np.float32)


def melody(rng, scale, chords, bars=8):
    """Two bars of tune, answered, repeated and brought home: a, a', b, a."""
    def phrase(end):
        out, at, d = [], 0.0, int(rng.integers(3, 7))
        while at < 7.4:
            n = float(rng.choice([0.5, 0.5, 1.0, 1.0, 1.5, 2.0]))
            if rng.random() < 0.8:
                out.append((at, d, n))
            d = int(np.clip(d + rng.choice([-2, -1, -1, 1, 1, 2]), 0, 9))
            at += n
        if out:
            out[-1] = (out[-1][0], end, 2.0)
        return out
    a, b = phrase(4), phrase(6)
    home = a[:-1] + [(a[-1][0], 5, 3.0)]
    tune = []
    for k, ph in enumerate((a, a[:-1] + [(a[-1][0], 2, 2.0)], b, home)):
        tune += [(k * 8 + t, d, n) for t, d, n in ph]
    out = []
    for t, d, n in tune:
        root, shape = chords[int(t // 4) % len(chords)]
        p = scale[d % 5] + 12 * (d // 5)
        if t % 4 in (0, 2):                                                     # land on a note of the chord when it counts
            tones = [(root + s) % 12 for s in SHAPES[shape]]
            p = min((q for q in range(p - 6, p + 7) if q % 12 in tones), key=lambda q: abs(q - p))
        out.append((t, p, n))
    return out


@functools.lru_cache(maxsize=2)
def render(name) -> np.ndarray:
    """The whole tune: 48 kHz stereo, float32, about a minute and a half to two minutes."""
    title, bpm, swing, key, chords, feel = JAMS[name]
    rng = np.random.default_rng(sum(name.encode()))
    beat = 60 / bpm
    rounds = 5 if feel != "lullaby" else 3
    total = int((rounds * 32 + 5) * beat * RATE)
    dry, wet = np.zeros((total, 2), np.float32), np.zeros((total, 2), np.float32)

    def put(at, x, vol, pan=0.0, send=0.25):
        half = at * 2 % 1
        at += swing * beat if abs(half) < 1e-6 and int(at * 2) % 2 else 0
        i = max(int((at * beat + rng.normal(0, 0.004)) * RATE), 0)
        x = x[: total - i]
        for ch, k in ((0, 1 - max(pan, 0)), (1, 1 + min(pan, 0))):
            dry[i:i + len(x), ch] += x * vol * k
            wet[i:i + len(x), ch] += x * vol * k * send
    minor = chords[0][1] in ("m", "m7")
    scale = (0, 3, 5, 7, 10) if minor else (0, 2, 4, 7, 9)
    tune = melody(rng, scale, chords)
    lead = {"porch": "keys", "trail": "pluck", "party": "keys", "lullaby": "box"}[feel]
    secs = lambda beats: int(beats * beat * 100)  # noqa: E731
    for r in range(rounds):
        t0, full = r * 32, 0 < r < rounds - 1
        for b in range(8):
            root, shape = chords[b]
            at, tones = t0 + b * 4, [key + root + s for s in SHAPES[shape]]
            low = key + root - 12 - (12 if key + root > 56 else 0)
            for n in tones[:4]:
                put(at, note("air", n, secs(4.6)), 0.052, (n % 5 - 2) * 0.2, 0.5)
            if feel == "trail":                                                 # fingers rolling over the strings
                for i, q in enumerate((0, 2, 1, 3, 2, 1, 3, 2)):
                    put(at + i / 2, note("pluck", tones[q], secs(2.6)), 0.17 * rng.uniform(0.8, 1.1), -0.35)
            elif feel == "lullaby":
                for i, q in enumerate((0, 1, 2, 3)):
                    put(at + i, note("keys", tones[q], secs(3)), 0.085 * rng.uniform(0.85, 1.1), -0.2, 0.5)
            else:
                for h in ((0, 2.5) if feel == "porch" else (0, 0.75, 1.5, 2.75, 3.5)):
                    for i, n in enumerate(tones):
                        put(at + h + i * 0.012, note("keys", n, secs(2.6 if feel == "porch" else 0.7)), 0.075 * rng.uniform(0.8, 1.05), (-0.3, -0.1, 0.1, 0.3)[i])
            if feel != "lullaby":
                walk = {"porch": ((0, 0, 1.6), (2.5, 7, 0.9), (3.5, 5, 0.5)), "trail": ((0, 0, 1.8), (2, 7, 1.6)), "party": ((0, 0, 0.45), (0.5, 12, 0.3), (1.5, 0, 0.45), (2, 7, 0.45), (2.5, 12, 0.3), (3.5, 10 if minor else 7, 0.4))}[feel]
                for h, s, n in walk:
                    put(at + h, note("bass", low + s, secs(n)), 0.30, 0, 0.05)
            else:
                put(at, note("bass", low, secs(3.6)), 0.20, 0, 0.1)
            if r and feel != "lullaby":
                kicks = {"porch": (0, 2.5), "trail": (0, 2), "party": (0, 1, 2, 3)}[feel]
                for h in kicks:
                    put(at + h, drum("kick"), 0.42, 0, 0.02)
                for h in (1, 3):
                    put(at + h, drum("snare"), 0.20 if feel != "trail" else 0.11, 0.05, 0.2)
                for i in range(8):
                    put(at + i / 2, drum("shake" if feel == "trail" else "hat"), (0.16 if i % 2 else 0.10) * rng.uniform(0.7, 1.1), 0.3, 0.05)
        if r == 0 and feel != "lullaby":
            continue                                                            # the band settles in before anybody sings
        up = 12 if full and r % 2 == 0 else 0
        for t, p, n in tune:
            put(t0 + t, note(lead, key + 12 + p + (12 if lead == "box" else 0), secs(n + 0.8)), (0.15 if lead != "pluck" else 0.24) * rng.uniform(0.85, 1.05), 0.2, 0.45)
            if up and t % 4 == 0:
                put(t0 + t, note("box", key + 24 + p, secs(2)), 0.03, -0.4, 0.7)
    end = rounds * 32
    for i, s in enumerate(SHAPES[chords[0][1]]):                                # and home
        put(end + i * 0.06, note(lead, key + s + (12 if lead == "box" else 0), secs(4.6)), 0.12, (i - 1.5) * 0.2, 0.6)
    put(end, note("bass", key - 12, secs(4.4)), 0.26, 0, 0.1)
    m = int(RATE * 1.9)
    air = rng.normal(0, 1, (m, 2)) * np.exp(-np.arange(m) / RATE * 3.4)[:, None]
    air = signal.sosfilt(signal.butter(1, [260, 5200], "bandpass", fs=RATE, output="sos"), air, axis=0)
    air /= np.sqrt((air ** 2).sum(0))
    x = dry + np.stack([signal.fftconvolve(wet[:, c], air[:, c])[:total] for c in (0, 1)], 1) * 0.9
    x = signal.sosfilt(np.vstack([signal.butter(2, 32, "highpass", fs=RATE, output="sos"), signal.butter(1, 13500, "lowpass", fs=RATE, output="sos")]), x, axis=0)
    x = np.tanh(x / np.sqrt(np.mean(x ** 2)) * 0.15) * 1.15
    x[-int(RATE * 1.5):] *= np.linspace(1, 0, int(RATE * 1.5))[:, None]
    return (x / np.abs(x).max() * 0.86).astype(np.float32)


def title(name):
    return JAMS[name][0]


def main(folder):
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    for name in JAMS:
        r = subprocess.run([find_ffmpeg() or "ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-b:a", "112k", "-metadata", f"title={title(name)}",
                            "-metadata", "artist=The Sled Dogs", "-metadata", "album=Shea FM", str(out / f"{name}.mp3")], input=render(name).tobytes())
        if r.returncode:
            sys.exit(f"could not write {name}.mp3")
        print(name, f"{len(render(name)) / RATE:.0f} s")


if __name__ == "__main__":
    main(sys.argv[1])
