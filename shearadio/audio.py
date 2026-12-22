"""Sound output: pacat (PulseAudio, PipeWire, ThinLinc), pw-play, aplay, PortAudio (macOS), or silence."""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import sys
import time

import numpy as np

from .dsp import RATE

PIPE = 16384


class AudioError(RuntimeError):
    pass


def kill(proc) -> None:
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=0.7)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
            proc.wait(timeout=0.7)
        except Exception:  # noqa: BLE001
            pass


class PipeSink:
    """Raw float32 into a player's stdin."""

    def __init__(self, name, cmd, latency):
        self.name, self.latency = name, latency
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
        try:                                                  # a small pipe keeps the pause key snappy
            import fcntl
            fcntl.fcntl(self.proc.stdin, 1031, PIPE)
        except Exception:  # noqa: BLE001 - not Linux
            pass

    def probe(self) -> None:
        """Ask PulseAudio or PipeWire how much sound is waiting for us, so the meters can match (a ThinLinc session adds its own)."""
        if self.name != "pulse" or not shutil.which("pactl"):
            return
        try:
            out = subprocess.run(["pactl", "list", "sink-inputs"], capture_output=True, text=True, timeout=4, env=dict(os.environ, LC_ALL="C")).stdout
        except (OSError, subprocess.TimeoutExpired):
            return
        for b in out.split("Sink Input #")[1:]:
            if f'application.process.id = "{self.proc.pid}"' in b:
                us = [float(v) for v in re.findall(r"(?:Buffer|Sink) Latency: (\d+)", b)]
                if us and sum(us) < 3e6:
                    self.latency = sum(us) / 1e6 + PIPE / 8 / RATE

    def write(self, x: np.ndarray) -> None:
        try:
            self.proc.stdin.write(np.ascontiguousarray(x, "<f4").tobytes())
            self.proc.stdin.flush()
        except (OSError, ValueError):
            raise AudioError(f"{self.name} stopped")

    def close(self) -> None:
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        kill(self.proc)


class SdSink:
    name = "portaudio"
    latency = 0.08

    def __init__(self, device=None):
        try:
            import sounddevice as sd
            self.stream = sd.OutputStream(samplerate=RATE, channels=2, dtype="float32", device=device, latency=0.08)
            self.stream.start()
        except Exception as e:  # noqa: BLE001 - missing module, library or device
            raise AudioError(f"PortAudio: {e}")

    def write(self, x) -> None:
        try:
            self.stream.write(np.ascontiguousarray(x, np.float32))
        except Exception as e:  # noqa: BLE001
            raise AudioError(f"PortAudio: {e}")

    def close(self) -> None:
        try:
            self.stream.abort()
            self.stream.close()
        except Exception:  # noqa: BLE001
            pass


class NullSink:
    """Throws the sound away at exactly the right speed."""
    name, latency = "silent", 0.0

    def __init__(self):
        self.next = time.perf_counter()

    def write(self, x) -> None:
        self.next += len(x) / RATE
        d = self.next - time.perf_counter()
        if d > 0:
            time.sleep(d)
        elif d < -0.5:
            self.next = time.perf_counter()

    def close(self) -> None:
        pass


def _pulse_ok() -> bool:
    if not shutil.which("pacat"):
        return False
    if not shutil.which("pactl"):
        return True
    try:
        return subprocess.run(["pactl", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def open_sink(kind: str = "auto", device=None):
    r = str(RATE)
    if kind == "none":
        return NullSink()
    if kind == "pulse" or (kind == "auto" and sys.platform != "darwin" and _pulse_ok()):
        if not shutil.which("pacat"):
            raise AudioError("pacat not found (package pulseaudio-utils)")
        return PipeSink("pulse", ["pacat", "--playback", f"--rate={r}", "--channels=2", "--format=float32le", "--latency-msec=80",
                                  "--client-name=SHEAradio", "--stream-name=radio"] + ([f"--device={device}"] if device else []), 0.12)
    if kind == "pipewire" or (kind == "auto" and shutil.which("pw-cat") and
                              glob.glob(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent"), "pipewire-0"))):
        return PipeSink("pipewire", ["pw-cat", "--playback", "--rate", r, "--channels", "2", "--format", "f32", "--latency", "80ms", "-"], 0.10)
    if kind == "portaudio" or (kind == "auto" and sys.platform == "darwin"):
        return SdSink(device)
    if kind == "alsa" or (kind == "auto" and shutil.which("aplay") and glob.glob("/dev/snd/pcm*p")):
        return PipeSink("alsa", ["aplay", "-q", "-t", "raw", "-f", "FLOAT_LE", "-r", r, "-c", "2", "-B", "120000"]
                        + (["-D", device] if device else []) + ["-"], 0.12)
    if kind == "auto":
        return SdSink(device)
    raise AudioError(f"unknown output '{kind}'")


_ffmpeg = None


def find_ffmpeg() -> str:
    """The system's ffmpeg, or the one that `pip install imageio-ffmpeg` brings (handy without root). '' if neither."""
    global _ffmpeg
    if _ffmpeg is None:
        _ffmpeg = os.environ.get("SHEA_FFMPEG") or shutil.which("ffmpeg") or ""
        if not _ffmpeg:
            try:
                import imageio_ffmpeg
                _ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:  # noqa: BLE001
                _ffmpeg = ""
    return _ffmpeg


NO_FFMPEG = ("ffmpeg is needed to decode radio streams. Any one of these will do:\n"
             "  pip install imageio-ffmpeg          no root needed, works on Rocky and ThinLinc nodes\n"
             "  sudo apt install ffmpeg             Debian, Ubuntu\n"
             "  sudo dnf install ffmpeg-free        Fedora, or Rocky and RHEL 9 with EPEL enabled\n"
             "  brew install ffmpeg                 macOS")
