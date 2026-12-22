"""Offline stations for --demo: every one plays its own little synthesized loop, no network and no copyrights."""
from __future__ import annotations

import functools
import random
import zlib

import numpy as np

from .dsp import RATE

SCALES = [(0, 2, 4, 7, 9), (0, 3, 5, 7, 10), (0, 2, 3, 7, 8), (0, 1, 5, 7, 8), (0, 2, 4, 6, 9)]
PROGS = [(0, 5, 3, 4), (0, 3, 4, 3), (0, 4, 5, 3), (0, 0, 3, 4), (0, 2, 3, 1)]
WORDS_A = ("Copper", "Midnight", "Static", "Velvet", "Winter", "Paper", "Neon", "Hollow", "Thunder", "Lunar", "Rusty", "Electric",
           "Crooked", "Golden", "Frosty", "Analog")
WORDS_B = ("Lightning", "Avenue", "Dandelion", "Signal", "Parade", "Castle", "Harbor", "Transistor", "Orchard", "Mountain", "Highway",
           "Satellite", "Heartbeat", "Switchboard", "Weather", "Antenna")
BANDS = ("The Loose Wires", "Blue Eyes and the Howlers", "The Sled Dogs", "Snowdrift Five", "Doctor Kilohertz", "The Night Shift",
         "Tesla's Pigeons", "Arc and Spark", "Ground Loop", "The Porch Lights")


def _rng(url):
    return random.Random(zlib.crc32(url.encode()))


def title(url: str, n: int) -> str:
    r = random.Random(zlib.crc32(f"{url}{n}".encode()))
    return f"{r.choice(BANDS)} - {r.choice(WORDS_A)} {r.choice(WORDS_B)}"


@functools.lru_cache(maxsize=6)
def tape(url: str) -> np.ndarray:
    """Eight bars of int16 stereo."""
    r = _rng(url)
    bpm, root = r.choice((74, 86, 96, 108, 120, 126)), r.randint(40, 51)
    scale, prog = r.choice(SCALES), r.choice(PROGS)
    step = int(RATE * 60 / bpm / 4)
    n = step * 16 * 8
    out = np.zeros((n + RATE, 2), np.float32)
    noise = np.random.default_rng(r.randint(0, 1 << 30))

    def note(semi):
        return 440.0 * 2 ** ((semi - 69) / 12)

    def deg(d, octave=0):
        return root + scale[d % 5] + 12 * (d // 5 + octave)

    def add(at, sig, pan=0.0, vol=1.0):
        m = min(len(sig), len(out) - at)
        out[at:at + m, 0] += sig[:m] * vol * (1 - max(pan, 0))
        out[at:at + m, 1] += sig[:m] * vol * (1 + min(pan, 0))

    def tone(f, secs, kind, dec):
        t = np.arange(int(RATE * secs)) / RATE
        w = 2 * np.pi * f * t
        s = {"soft": np.sin(w) + 0.3 * np.sin(2 * w), "reed": sum(np.sin(w * k) / k for k in (1, 3, 5, 7)),
             "bell": np.sin(w + 1.6 * np.exp(-t * 5) * np.sin(3.01 * w)), "saw": sum(np.sin(w * k) / k for k in range(1, 9))}[kind]
        return (s * np.exp(-t * dec) * np.minimum(t * 200, 1)).astype(np.float32)

    lead, drums = r.choice(("soft", "reed", "bell", "saw")), r.random() < 0.8
    pat = [r.random() < 0.55 for _ in range(16)]
    kick = [i % 8 == 0 or r.random() < 0.12 for i in range(16)]
    tk = np.arange(int(RATE * 0.3)) / RATE
    kd = (np.sin(2 * np.pi * (48 * tk + 9 * (1 - np.exp(-tk * 32)))) * np.exp(-tk * 11)).astype(np.float32)
    hat = (noise.standard_normal(2400) * np.exp(-np.arange(2400) / 420)).astype(np.float32)
    hat = np.diff(hat, prepend=0)
    sn = (noise.standard_normal(7200) * np.exp(-np.arange(7200) / 1500)).astype(np.float32)
    for bar in range(8):
        ch = prog[bar % 4]
        for k in (0, 2, 4):
            add(bar * 16 * step, tone(note(deg(ch + k, 1)), step * 15 / RATE, "soft", 0.7), (k - 2) * 0.25, 0.075)
        for i in range(16):
            at = (bar * 16 + i) * step
            if i in (0, 6, 8, 14):
                add(at, tone(note(deg(ch, 0)), 0.35, "saw", 5), 0, 0.17)
            if pat[i] or (bar % 4 == 3 and i > 11):
                add(at, tone(note(deg(ch + r.choice((0, 1, 2, 4, 5)), 2)), 0.5, lead, 6), r.uniform(-0.5, 0.5), 0.11)
            if drums:
                if kick[i]:
                    add(at, kd, 0, 0.55)
                if i % 8 == 4:
                    add(at, sn, 0.1, 0.10)
                if i % 2 == 0 or r.random() < 0.2:
                    add(at, hat, 0.3, 0.10)
    out[:RATE] += out[n:]
    out = out[:n]
    return (np.tanh(out / np.abs(out).max() * 1.5) * 0.62 * 32767).astype(np.int16)


def chords() -> np.ndarray:
    """Forty seconds of soft pads to talk over."""
    t = np.arange(RATE * 10) / RATE
    env = np.sin(np.pi * t / 10) ** 0.6
    out = []
    for notes in ((57, 60, 64, 71), (53, 60, 65, 69), (48, 55, 64, 67), (55, 59, 62, 69)):
        y = np.zeros((len(t), 2))
        for i, n in enumerate(notes):
            f = 440 * 2 ** ((n - 69) / 12)
            for d, side in ((0.997, 0), (1.003, 1)):
                y[:, side] += np.sin(2 * np.pi * f * d * t + i) + 0.25 * np.sin(4 * np.pi * f * d * t)
        out.append(y * env[:, None] * 0.016)
    return np.concatenate(out).astype(np.float32)
