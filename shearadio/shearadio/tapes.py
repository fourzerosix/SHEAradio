"""Your recordings: what is on the shelf, how long it runs, and getting it out in a format other people can open."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import wave
from pathlib import Path

from .audio import find_ffmpeg

KINDS = (".mp3", ".aac", ".ogg", ".opus", ".flac", ".wav", ".m4a")
FORMATS = {"mp3": ["-c:a", "libmp3lame", "-q:a", "2"], "flac": ["-c:a", "flac"], "wav": ["-c:a", "pcm_s16le"], "ogg": ["-c:a", "libvorbis", "-q:a", "6"]}


class Tape:
    __slots__ = ("path", "size", "at", "station", "title")

    def __init__(self, p: Path):
        st = p.stat()
        self.path, self.size, self.at, self.station = p, st.st_size, st.st_mtime, p.parent.name
        self.title = re.sub(r"^\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d ", "", p.stem)

    def seconds(self) -> float:
        """How long it runs. 0 when nothing here can tell."""
        if self.path.suffix == ".wav":
            try:
                with wave.open(str(self.path)) as w:
                    return w.getnframes() / w.getframerate()
            except (OSError, EOFError, wave.Error):
                return 0.0
        ff = find_ffmpeg()
        if not ff:
            return 0.0
        try:
            r = subprocess.run([ff, "-nostdin", "-hide_banner", "-i", str(self.path), "-f", "null", "-"], capture_output=True, text=True, errors="replace", timeout=40).stderr
            m = re.findall(r"time=(\d+):(\d+):([\d.]+)", r)
            return int(m[-1][0]) * 3600 + int(m[-1][1]) * 60 + float(m[-1][2]) if m else 0.0
        except (OSError, subprocess.TimeoutExpired):
            return 0.0


def shelf(folder: Path):
    """Everything recorded so far, newest first."""
    out = []
    for p in folder.rglob("*") if folder.is_dir() else ():
        try:
            if p.suffix.lower() in KINDS and p.is_file() and p.stat().st_size > 0:
                out.append(Tape(p))
        except OSError:
            continue
    return sorted(out, key=lambda t: -t.at)


def export_dir(cfg) -> Path:
    """Where exported copies go: the setting, or Downloads, or home."""
    d = cfg.get("export_dir")
    home = Path(os.path.expanduser("~"))
    return Path(os.path.expanduser(d)) if d else home / "Downloads" if (home / "Downloads").is_dir() else home


def export(tape: Tape, kind: str, to: Path) -> Path:
    """Write a copy as mp3, flac, wav or ogg, with artist and title filled in. Never overwrites."""
    ff = find_ffmpeg()
    if kind not in FORMATS:
        raise ValueError(f"cannot write {kind}: choose from {', '.join(FORMATS)}")
    if not ff:
        raise OSError("ffmpeg is needed to export")
    to.mkdir(parents=True, exist_ok=True)
    out, n = to / f"{tape.title}.{kind}", 1
    while out.exists():
        n += 1
        out = to / f"{tape.title} ({n}).{kind}"
    artist, sep, song = tape.title.partition(" - ")
    tags = ["-metadata", f"title={song if sep else tape.title}", "-metadata", f"artist={artist if sep else tape.station}", "-metadata", f"album={tape.station}", "-metadata", "comment=Recorded with SHEAradio"]
    r = subprocess.run([ff, "-nostdin", "-v", "error", "-n", "-i", str(tape.path), "-vn", "-map", "0:a:0"] + FORMATS[kind] + tags + [str(out)], capture_output=True, text=True, errors="replace")
    if r.returncode or not out.exists() or out.stat().st_size == 0:
        if out.exists():
            out.unlink()
        raise OSError((r.stderr.strip().splitlines() or ["ffmpeg could not read that file"])[-1][:200])
    return out


def reveal(path: Path) -> bool:
    """Open the folder in the file manager, when there is one."""
    try:
        cmd = ["open", "-R", str(path)] if sys.platform == "darwin" else ["xdg-open", str(path.parent)]
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False
