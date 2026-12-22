"""Equalizer and spectrum analyzer (from DanEQ), plus the nostalgia: speaker models, tuning static, loudness leveling."""
from __future__ import annotations

import math

import numpy as np
from scipy import signal

RATE = 48000
FREQS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
PRESETS = {
    "Flat": [0] * 10,
    "Bass boost": [6, 5, 4, 2, 0, 0, 0, 0, 0, 0],
    "Treble boost": [0, 0, 0, 0, 0, 1, 3, 4, 5, 6],
    "Vocal": [-2, -2, -1, 1, 3, 4, 3, 1, 0, -1],
    "Loudness": [6, 4, 1, 0, -1, 0, -1, 1, 4, 5],
    "Rock": [4, 3, -1, -3, -1, 2, 4, 5, 5, 5],
    "Electronic": [5, 4, 1, 0, -2, 2, 1, 1, 4, 5],
    "Classical": [0, 0, 0, 0, 0, 0, -2, -2, -2, -4],
    "Late night": [-6, -4, -1, 1, 2, 2, 1, 0, -1, -3],
}
PRESET_ORDER = list(PRESETS)

# name: (low cut Hz, high cut Hz, filter order, resonances [(Hz, dB, Q)], mono, drive, hiss, crackle, fading)
SPEAKERS = {
    "Hi-Fi": None,
    "Car dash": (110, 5200, 2, [(180, 4, 1.0), (2400, 3, 1.2)], True, 1.6, 0.0006, 0.0, 0.0),
    "Transistor": (380, 3400, 3, [(1100, 6, 1.5), (2600, 4, 2.0)], True, 2.6, 0.0016, 0.0, 0.0),
    "Cathedral": (90, 3600, 2, [(150, 5, 1.1), (900, 2, 0.8)], True, 1.9, 0.0010, 0.0, 0.0),
    "Boombox": (55, 11000, 2, [(95, 6, 1.0), (6500, 3, 1.0)], False, 1.5, 0.0003, 0.0, 0.0),
    "Shortwave": (300, 2800, 4, [(1500, 3, 1.0)], True, 2.2, 0.0060, 0.0, 0.7),
    "Gramophone": (260, 4200, 3, [(800, 7, 1.8), (2100, 5, 2.2)], True, 3.0, 0.0022, 0.5, 0.0),
}
SPEAKER_ORDER = list(SPEAKERS)


def biquad(kind, f0, gain_db, q, fs=RATE):
    """RBJ cookbook biquad as one normalized second-order section."""
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * min(f0, 0.45 * fs) / fs
    cw, al = math.cos(w0), math.sin(w0) / (2.0 * q)
    if kind == "peak":
        b0, b1, b2, a0, a1, a2 = 1 + al * A, -2 * cw, 1 - al * A, 1 + al / A, -2 * cw, 1 - al / A
    else:
        s, g = 2.0 * math.sqrt(A) * al, 1 if kind == "lowshelf" else -1
        b0 = A * ((A + 1) - g * (A - 1) * cw + s)
        b1 = g * 2 * A * ((A - 1) - g * (A + 1) * cw)
        b2 = A * ((A + 1) - g * (A - 1) * cw - s)
        a0 = (A + 1) + g * (A - 1) * cw + s
        a1 = -g * 2 * ((A - 1) + g * (A + 1) * cw)
        a2 = (A + 1) + g * (A - 1) * cw - s
    return [b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]


class Chain:
    """Everything between the decoder and the sound card. process() takes and returns float32 (n, 2)."""

    def __init__(self):
        self.gains = [0.0] * 10
        self.preset = "Flat"
        self.speaker = "Hi-Fi"
        self.level_on = True
        self.agc = 1.0
        self._loud = 0.0
        self._eq = self._eq_zi = self._sp = self._sp_zi = None
        self._pre = 1.0
        self.rng = np.random.default_rng(31)
        self.t = 0
        self._low = 0.0
        self._pop = np.zeros(0, np.float32)

    def set_preset(self, name):
        if name in PRESETS:
            self.set_gains(PRESETS[name])
            self.preset = name

    def set_gains(self, gains):
        self.gains = [float(max(-12, min(12, g))) for g in gains]
        self.preset = "Custom"
        for n, g in PRESETS.items():
            if [float(x) for x in g] == self.gains:
                self.preset = n
        if any(self.gains):
            kinds = ["lowshelf"] + ["peak"] * 8 + ["highshelf"]
            sos = np.array([biquad(k, f, g, 1.41 if k == "peak" else 0.707) for k, f, g in zip(kinds, FREQS, self.gains)])
            zi = self._eq_zi if self._eq_zi is not None else np.zeros((10, 2, 2))
            self._pre = 10 ** (-max(max(self.gains), 0) * 0.6 / 20)
            self._eq_zi, self._eq = zi, sos
        else:
            self._eq, self._eq_zi, self._pre = None, None, 1.0

    def set_speaker(self, name):
        if name not in SPEAKERS:
            return
        spec = SPEAKERS[name]
        if spec is None:
            self._sp = None
        else:
            lo, hi, order, res = spec[:4]
            sos = np.vstack([signal.butter(order, [lo, hi], "band", fs=RATE, output="sos")]
                            + [np.array([biquad("peak", f, g, q)]) for f, g, q in res])
            self._sp_zi = np.zeros((len(sos), 2, 2))
            self._sp = sos
        self.speaker = name

    def process(self, x: np.ndarray, live: bool = True) -> np.ndarray:
        n = len(x)
        if self.level_on and live:
            ms = float(np.mean(x * x))
            if ms > 1e-6:                                    # stations differ wildly in loudness: aim for about -17 dBFS
                self._loud += (ms - self._loud) * (0.004 if self._loud > 0 else 1.0) * n / 1024
                want = min(max(0.14 / math.sqrt(self._loud + 1e-9), 0.3), 2.8)
                new = self.agc + (want - self.agc) * 0.01 * n / 1024
                x = x * np.linspace(self.agc, new, n, dtype=np.float32)[:, None]
                self.agc = new
        eq, zi = self._eq, self._eq_zi
        if eq is not None and zi is not None:
            x, self._eq_zi = signal.sosfilt(eq, x * self._pre, axis=0, zi=zi)
        sp = self._sp
        if sp is not None:
            _, _, _, _, mono, drive, hiss, crackle, fade = SPEAKERS[self.speaker] or (0,) * 9
            if mono:
                x = np.repeat(x.mean(axis=1, keepdims=True), 2, axis=1)
            if len(sp) == len(self._sp_zi):
                x, self._sp_zi = signal.sosfilt(sp, x, axis=0, zi=self._sp_zi)
            x = np.tanh(x * drive * 1.6) / (1.0 + 0.35 * drive)
            t = (self.t + np.arange(n)) / RATE
            if fade:                                         # slow ionospheric fading, deep then gone
                x = x * (1 - fade * 0.5 * (1 + np.sin(2 * np.pi * 0.13 * t) * np.sin(2 * np.pi * 0.047 * t + 1)))[:, None]
            if hiss:
                x = x + self.rng.standard_normal((n, 1)) * hiss * 3
            if crackle and self.rng.random() < crackle * n / 6000:
                k = int(self.rng.integers(0, max(n - 60, 1)))
                x[k:k + 40] += (self.rng.standard_normal((len(x[k:k + 40]), 1)) * np.exp(-np.arange(len(x[k:k + 40])) / 8)[:, None] * 0.25)
        self.t += n
        return x.astype(np.float32)

    def static(self, n: int, whistle: float = 0.5) -> np.ndarray:
        """What a dial sounds like between two stations: hiss, crackle and a sliding heterodyne whistle."""
        w = self.rng.standard_normal(n).astype(np.float32)
        a = np.exp(-2 * math.pi * 2600 / RATE)
        y, zf = signal.lfilter([1 - a], [1, -a], w, zi=[self._low])
        self._low = float(zf[0])
        t = (self.t + np.arange(n)) / RATE
        flutter = 0.75 + 0.25 * np.sin(2 * np.pi * 3.1 * t) * np.sin(2 * np.pi * 0.7 * t)
        out = y * 0.42 * flutter
        if whistle:
            out = out + 0.035 * whistle * np.sin(2 * np.pi * (900 * t + 260 * np.sin(2 * np.pi * 0.61 * t)))
        if self.rng.random() < 0.35 * n / 1024:
            k = int(self.rng.integers(0, max(n - 90, 1)))
            m = len(out[k:k + 90])
            out[k:k + 90] += self.rng.standard_normal(m) * np.exp(-np.arange(m) / 22) * 0.5
        self.t += n
        return np.repeat(out[:, None], 2, axis=1).astype(np.float32)


def limit(x: np.ndarray) -> np.ndarray:
    a = np.abs(x)
    if a.size and a.max() > 0.9:
        x = np.where(a > 0.9, np.sign(x) * (0.9 + 0.1 * np.tanh((a - 0.9) / 0.1)), x)
    return x


class Spectrum:
    """Three FFT sizes: long windows for bass detail, short ones for quick treble."""

    def __init__(self, nfft: int = 6144, rate: int = RATE):
        self.rate, self.sizes = rate, (nfft, nfft // 2, nfft // 4)
        self.win = {n: np.hanning(n) for n in self.sizes}
        self.cache = {}

    def bars(self, x, nbars, fmin=35.0, fmax=17000.0, tilt=3.0, top=-14.0, span=46.0, center=False):
        """Levels 0..1 on a log frequency axis. center: the moment of interest is the middle of x, not its end."""
        edges = np.geomspace(fmin, fmax, nbars + 1)
        mid = np.sqrt(edges[:-1] * edges[1:])
        val = np.zeros(nbars)
        for n, lo, hi in ((self.sizes[0], 0, 300), (self.sizes[1], 300, 2500), (self.sizes[2], 2500, 1e9)):
            m = (mid >= lo) & (mid < hi)
            if not m.any():
                continue
            k = (len(x) - n) // 2
            seg = x[k:k + n] if center and k >= 0 else x[-n:]
            if len(seg) < n:
                seg = np.concatenate((np.zeros(n - len(seg)), seg))
            p = (np.abs(np.fft.rfft(seg * self.win[n])) * 2 / self.win[n].sum()) ** 2
            key = (n, nbars, fmin, fmax)
            if key not in self.cache:
                hz = self.rate / n
                a = np.floor(edges[:-1] / hz).astype(int)
                b = np.maximum(np.ceil(edges[1:] / hz).astype(int), a + 1)
                self.cache[key] = (mid / hz, a, b, (edges[1:] - edges[:-1]) >= hz)
            c, a, b, wide = self.cache[key]
            v = np.interp(c, np.arange(len(p)), p)
            for k in np.nonzero(m & wide)[0]:
                v[k] = p[a[k]:b[k]].max()
            val[m] = v[m]
        db = 10 * np.log10(val + 1e-12) + tilt * np.log2(mid / 1000.0)
        return np.clip((db - (top - span)) / span, 0, 1)
