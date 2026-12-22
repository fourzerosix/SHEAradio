"""Nerd mode: the whole signal path with live numbers, plus sound servers, streams and processes. The collector is DanEQ's."""
from __future__ import annotations

import math
import os
import re
import subprocess
import threading
import time
from collections import deque
from typing import Dict, List

import numpy as np

from .braille import Canvas, blit
from .geo import PLACED
from .gfx import SS
from .term import BOLD, fit

try:
    import pwd
except ImportError:
    pwd = None

CLK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
PAGE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096

SERVERS = {"pipewire", "pipewire-pulse", "wireplumber", "pulseaudio", "pipewire-media-session",
           "jackd", "jackdbus", "jackd1", "alsa-sink", "pw-jack"}
TOOLS = {"easyeffects", "pavucontrol", "pasystray", "qjackctl", "carla", "ardour", "audacity",
         "mpd", "ffmpeg", "pw-top", "pw-cli", "pactl", "parec", "pacat", "helvum", "qpwgraph", "cava"}


# ---- pactl text parsers (pure functions, unit tested) -----------------------------------
def _blocks(text: str, header: str) -> List[List[str]]:
    out, cur = [], None
    for line in text.splitlines():
        if line.startswith(header):
            cur = [line]
            out.append(cur)
        elif cur is not None:
            cur.append(line)
    return out


def _field(lines: List[str], key: str) -> str:
    for ln in lines:
        s = ln.strip()
        if s.startswith(key + ":"):
            return s.split(":", 1)[1].strip()
    return ""


def _prop(lines: List[str], key: str) -> str:
    for ln in lines:
        s = ln.strip()
        if s.startswith(key + " ="):
            return s.split("=", 1)[1].strip().strip('"')
    return ""


def _vol(lines: List[str]) -> int:
    m = re.search(r"(\d+)%", _field(lines, "Volume"))
    return int(m.group(1)) if m else -1


def _usec(s: str) -> float:
    m = re.search(r"([\d.]+)\s*usec", s)
    return float(m.group(1)) / 1000.0 if m else -1.0


def parse_streams(text: str, header: str) -> List[Dict]:
    out = []
    for b in _blocks(text, header):
        pid = _prop(b, "application.process.id")
        out.append({
            "id": b[0].split("#")[-1].strip(),
            "app": _prop(b, "application.name") or _prop(b, "node.name") or "?",
            "media": _prop(b, "media.name"),
            "dev": _field(b, "Sink") or _field(b, "Source"),
            "vol": _vol(b), "mute": _field(b, "Mute") == "yes",
            "spec": _field(b, "Sample Specification"),
            "lat": _usec(_field(b, "Buffer Latency")),
            "corked": _field(b, "Corked") == "yes",
            "pid": int(pid) if pid.isdigit() else 0,
            "driver": _field(b, "Driver"),
        })
    return out


def parse_devices(text: str, header: str) -> List[Dict]:
    out = []
    for b in _blocks(text, header):
        name = _field(b, "Name")
        out.append({
            "id": b[0].split("#")[-1].strip(), "name": name,
            "desc": _field(b, "Description") or name,
            "state": _field(b, "State"), "spec": _field(b, "Sample Specification"),
            "vol": _vol(b), "mute": _field(b, "Mute") == "yes",
            "monitor": name.endswith(".monitor"), "driver": _field(b, "Driver"),
            "lat": _usec(_field(b, "Latency")),
        })
    return out


def parse_info(text: str) -> Dict[str, str]:
    d = {}
    for ln in text.splitlines():
        if ":" in ln:
            k, v = ln.split(":", 1)
            d[k.strip()] = v.strip()
    return d


def parse_alsa_status(text: str) -> Dict[str, str]:
    d = {}
    for ln in text.splitlines():
        if ":" in ln:
            k, v = ln.split(":", 1)
            d[k.strip()] = v.strip()
    return d


# ---- /proc helpers ---------------------------------------------------------------------------
def read_proc(pid: int):
    """(name, state, ticks, threads, rss_mb, uid) or None."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            raw = f.read()
        name = raw[raw.index("(") + 1: raw.rindex(")")]
        rest = raw[raw.rindex(")") + 2:].split()
        ticks = int(rest[11]) + int(rest[12])
        uid = os.stat(f"/proc/{pid}").st_uid
        return name, rest[0], ticks, int(rest[17]), int(rest[21]) * PAGE / 1048576.0, uid
    except (OSError, ValueError, IndexError):
        return None


def snd_users() -> Dict[int, str]:
    """pid -> 'ALSA' for processes holding /dev/snd/* open (only those we may inspect)."""
    out = {}
    try:
        ents = os.listdir("/proc")
    except OSError:
        return out
    for ent in ents:
        if not ent.isdigit():
            continue
        try:
            for fd in os.listdir(f"/proc/{ent}/fd"):
                try:
                    if os.readlink(f"/proc/{ent}/fd/{fd}").startswith("/dev/snd/"):
                        out[int(ent)] = "ALSA"
                        break
                except OSError:
                    continue
        except OSError:
            continue
    return out


def alsa_cards() -> List[str]:
    try:
        with open("/proc/asound/cards") as f:
            return [ln.rstrip() for ln in f if ln.strip() and ln[:2].strip().isdigit()]
    except OSError:
        return []


def alsa_running() -> List[Dict[str, str]]:
    out = []
    base = "/proc/asound"
    try:
        for card in sorted(os.listdir(base)):
            if not card.startswith("card"):
                continue
            for pcm in sorted(os.listdir(f"{base}/{card}")):
                if not pcm.startswith("pcm"):
                    continue
                for sub in sorted(os.listdir(f"{base}/{card}/{pcm}")):
                    if not sub.startswith("sub"):
                        continue
                    try:
                        with open(f"{base}/{card}/{pcm}/{sub}/status") as f:
                            st = parse_alsa_status(f.read())
                    except OSError:
                        continue
                    if st.get("state") == "RUNNING":
                        st["where"] = f"{card}/{pcm}"
                        out.append(st)
    except OSError:
        pass
    return out


def run(*args: str) -> str:
    try:
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=4)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def ppid(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/stat") as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


class Collector(threading.Thread):
    def __init__(self, interval: float = 1.5):
        super().__init__(name="nerd", daemon=True)
        self.interval = interval
        self.data = {"procs": [], "sinks": [], "sources": [], "inputs": [], "outputs": [],
                     "info": {}, "cards": [], "alsa": [], "have_pactl": True, "t": 0.0}
        self.active = threading.Event()
        self._prev, self._hist = {}, {}
        self._stop_evt = threading.Event()
        self._snd, self._snd_t = {}, 0.0

    def stop(self):
        self._stop_evt.set()
        self.active.set()

    def run(self):
        while not self._stop_evt.is_set():
            self.active.wait()
            if self._stop_evt.is_set():
                return
            try:
                self.collect()
            except Exception:  # noqa: BLE001 - never kill the thread
                pass
            self._stop_evt.wait(self.interval)

    def collect(self):
        t = time.time()
        info_txt = run("pactl", "info")
        if not os.path.isdir("/proc"):          # macOS and other systems without /proc
            self.collect_ps(info_txt)
            return
        have = bool(info_txt)
        inputs = parse_streams(run("pactl", "list", "sink-inputs"), "Sink Input #") if have else []
        outputs = parse_streams(run("pactl", "list", "source-outputs"), "Source Output #") if have else []
        sinks = parse_devices(run("pactl", "list", "sinks"), "Sink #") if have else []
        sources = parse_devices(run("pactl", "list", "sources"), "Source #") if have else []
        if t - self._snd_t > 3.0:
            self._snd, self._snd_t = snd_users(), t
        names = {x["id"]: x["name"] for x in sinks + sources}
        for st in inputs + outputs:
            st["dev"] = names.get(st["dev"], st["dev"])
        pids = {s["pid"]: "stream" for s in inputs + outputs if s["pid"]}
        mine = os.getpid()
        procs, seen = [], set()
        for ent in os.listdir("/proc"):
            if not ent.isdigit():
                continue
            pid = int(ent)
            info = read_proc(pid)
            if info is None:
                continue
            name, state, ticks, thr, rss, uid = info
            tags = []
            if name in SERVERS:
                tags.append("server")
            if name in TOOLS:
                tags.append("tool")
            if pid in pids:
                tags.append("stream")
            if pid in self._snd:
                tags.append("alsa")
            if pid == mine or ppid(pid) == mine or name in ("parec", "pacat"):
                tags.append("shearadio" if pid == mine else "sound out" if name == "pacat" else "helper")
            if not tags:
                continue
            seen.add(pid)
            prev = self._prev.get(pid)
            cpu = 0.0
            if prev and t > prev[1]:
                cpu = max(0.0, (ticks - prev[0]) / CLK / (t - prev[1]) * 100.0)
            self._prev[pid] = (ticks, t)
            h = self._hist.setdefault(pid, deque(maxlen=16))
            h.append(cpu)
            try:
                user = pwd.getpwuid(uid).pw_name
            except (KeyError, AttributeError):
                user = str(uid)
            procs.append({"pid": pid, "name": name, "user": user, "state": state, "cpu": cpu, "rss": rss,
                          "threads": thr, "tags": ",".join(tags), "hist": list(h)})
        for pid in list(self._prev):
            if pid not in seen:
                self._prev.pop(pid, None)
                self._hist.pop(pid, None)
        self.data = {"procs": procs, "sinks": sinks, "sources": sources, "inputs": inputs, "outputs": outputs,
                     "info": parse_info(info_txt), "cards": alsa_cards(), "alsa": alsa_running(),
                     "have_pactl": have, "t": t}


MAC_NAMES = {"coreaudiod", "audiod", "audioclocksyncd", "BlackHole", "Music", "Spotify", "VLC", "mpv", "afplay",
             "SwitchAudioSource", "parec", "pacat", "Audio Hijack", "Loopback", "eqMac", "Logic Pro X", "GarageBand"}


def _collect_ps(self, info_txt):
    """macOS and other systems without /proc: use ps, plus PortAudio devices when available."""
    t = time.time()
    out = run("ps", "-axo", "pid=,user=,pcpu=,rss=,stat=,comm=")
    procs, mine = [], os.getpid()
    for ln in out.splitlines():
        parts = ln.split(None, 5)
        if len(parts) < 6 or not parts[0].isdigit():
            continue
        pid, user, cpu, rss, state, comm = int(parts[0]), parts[1], float(parts[2] or 0), int(parts[3] or 0), parts[4], parts[5]
        name = os.path.basename(comm)
        tags = []
        if name in ("coreaudiod", "audiod"):
            tags.append("server")
        if name in MAC_NAMES or any(h in name.lower() for h in ("blackhole", "audio")):
            tags.append("tool" if "server" not in tags else "")
        if pid == mine:
            tags = ["shearadio"]
        if not [x for x in tags if x]:
            continue
        h = self._hist.setdefault(pid, deque(maxlen=16))
        h.append(cpu)
        procs.append({"pid": pid, "name": name[:24], "user": user, "state": state[:1], "cpu": cpu, "rss": rss / 1024.0,
                      "threads": 0, "tags": ",".join(x for x in tags if x), "hist": list(h)})
    devs = []
    self.data = {"procs": procs, "sinks": devs, "sources": [], "inputs": [], "outputs": [], "info": {},
                 "cards": [], "alsa": [], "have_pactl": False, "t": t}


Collector.collect_ps = _collect_ps


class Nerd:
    """Draws the panels. Created the first time somebody asks."""

    def __init__(self):
        self.col = Collector()
        self.col.start()
        self.hist = {k: deque(maxlen=400) for k in ("load", "net", "buf", "fps", "level", "paint", "tty")}
        self.at, self.top = 0.0, 0

    def sample(self, app):
        now = time.monotonic()
        if now - self.at < 0.2:
            return
        self.at, e = now, app.eng
        t = e.tuner
        for k, v in (("load", e.load * 100), ("net", t.rate_kbps if t else 0), ("buf", (e.w - e.r) / 48000 if t else 0), ("fps", app.fps_now), ("tty", app.sent / 1024 * app.fps_now),
                     ("level", 20 * math.log10(max(app.left, app.right, 1e-4)) + 60), ("paint", app.painter.ms if app.painter else 0)):
            self.hist[k].append(float(v))

    @staticmethod
    def graph(app, y, x, h, w, vals, top, color, floor=0.0):
        cv = Canvas(w, h)
        v = list(vals)[-w * 2:]
        n = len(v)
        for i, q in enumerate(v):
            cv.vspan(w * 2 - n + i, h * 4 - 1, (1 - min(max((q - floor) / max(top - floor, 1e-6), 0), 1)) * (h * 4 - 1))
        blit(app.scr.put, y, x, [(b, app.c.at(1 - i / h)) for i, b in enumerate(cv.bands(h))] if color is None else [(cv, color)])

    def draw(self, app, y, x, h, w):
        s, c, e, cu = app.scr, app.c, app.eng, app.cur
        self.sample(app)
        s.fill(y, x, h, w, c.solid_bg if c.use_bg else 0)
        t = e.tuner
        info = t.info if t else {}
        icy = info.get("icy", {})
        d = self.col.data
        srv = d.get("info", {})

        def table(yy, xx, hh, ww, rows, k=11):
            for i, r in enumerate(rows[:hh]):
                s.put(yy + i, xx, r[0], c.dim)
                s.put(yy + i, xx + k, fit(str(r[1]), ww - k, pad=False), r[2] if len(r) > 2 else c.text)

        # the signal path, left to right
        on = app.on
        fxs = [f.short for f in e.fx.fx if f.enabled] if not e.fx.bypass else []
        path = [("AIR", info.get("type", "").split("/")[-1][:9] or "-", on), ("NET", f"{t.rate_kbps:.0f}kb/s" if t and t.raw else "-", on), ("DECODE", "ffmpeg" if t and t.proc else "native", on),
                ("BUFFER", f"{(e.w - e.r) / 48000 if t else 0:.1f}s", on), ("LEVEL", f"{20 * math.log10(max(e.chain.agc, 1e-3)):+.1f}dB", on and e.chain.level_on), ("EQ", e.chain.preset[:9], any(e.chain.gains)),
                ("SPEAKER", e.chain.speaker[:9], e.chain.speaker != "Hi-Fi"), ("FX", (fxs[0] + (f"+{len(fxs) - 1}" if len(fxs) > 1 else "")) if fxs else "clean", bool(fxs)),
                ("SHEA", "talking" if e.voice else "in" if app.dj.on else "out", bool(e.voice)), ("OUT", (e.sink_name or "-")[:9], not e.sink_error)]
        app.box(y, x, 4, w, "Signal path", "N closes")
        cw = (w - 4) // len(path)
        for i, (a, b, lit) in enumerate(path):
            s.put(y + 1, x + 2 + i * cw, a, (c.curve if lit else c.faint))
            s.put(y + 2, x + 2 + i * cw, b[: cw - 1], c.text if lit else c.dim)
            if i:
                on_ = lit and int(app.t * 12) % len(path) == i
                s.put(y + 1, x + i * cw, "\u25b8", c.accent if on_ else c.dim)
        y, h = y + 4, h - 4
        h1 = max(min(h // 3, 9), 5)
        cols = 4 if w >= 120 else 3 if w >= 90 else 2
        gw = w // cols
        peak = max(max(self.hist["net"], default=0), 64) * 1.1
        graphs = [("DSP load", "load", 25.0, f"{e.load * 100:.1f}% of one core", 0), ("Network in", "net", peak, f"{t.rate_kbps if t else 0:.0f} kb/s", 0),
                  ("Level", "level", 60.0, f"{self.hist['level'][-1] - 60 if self.hist['level'] else -60:.0f} dBFS", 0), ("Frames", "fps", max(app.fps * 1.15, 10), f"{app.fps_now:.0f} of {app.fps} fps", 0)]
        for i, (title, k, top, right, fl) in enumerate(graphs[:cols]):
            ww = gw if i < cols - 1 else w - gw * (cols - 1)
            app.box(y, x + i * gw, h1, ww, title, right)
            self.graph(app, y + 1, x + i * gw + 1, h1 - 2, ww - 2, self.hist[k], top, None, fl)
        y, h = y + h1, h - h1
        h2 = max(min(h // 2, 15), 6)
        thirds = 3 if w >= 110 else 2
        tw = w // thirds
        pos = f"{cu.lat:.4f}, {cu.lon:.4f} ({PLACED[cu.placed]})" if cu and cu.lat is not None else "unknown"
        app.box(y, x, h2, tw, "Station")
        table(y + 1, x + 2, h2 - 2, tw - 4, [("name", cu.name if cu else "-", c.accent), ("title", e.title or "-"), ("position", pos), ("source", {"rb": "Radio Browser", "iprd": "IPRD", "kiwi": "KiwiSDR", "ai": "AI station list", "shea": "Open-Meteo and DJ Shea"}.get(cu.src, cu.src) if cu else "-"),
              ("address", info.get("address") or (cu.url if cu else "-")), ("server", info.get("server") or "-"), ("content", info.get("type") or "-"), ("claims", ", ".join(v for k, v in icy.items() if k in ("icy-name", "icy-genre", "icy-br")) or "-"),
              ("listed", f"{cu.quality}, {cu.votes:,} votes, {cu.clicks:,} plays, trend {cu.trend:+d}" if cu else "-"), ("tags", cu.tags if cu else "-"), ("uuid", cu.uuid if cu else "-"),
              ("shortwave", f"{t.kiwi.khz:.2f} kHz {t.kiwi.mode} {t.kiwi.dbm:.0f} dBm" if t and t.kiwi else "-"), ("homepage", cu.homepage or "-" if cu else "-")])
        app.box(y, x + tw, h2, tw, "Engine")
        x2 = e.view(4096)
        rms, pk = float(np.sqrt((x2 ** 2).mean())), float(np.abs(x2).max())
        corr = float(np.corrcoef(x2[:, 0], x2[:, 1])[0, 1]) if x2.std() > 1e-5 and x2[:, 1].std() > 1e-6 else 1.0
        table(y + 1, x + tw + 2, h2 - 2, tw - 4, [("clock", f"48000 Hz, block 1024 (21.3 ms), sample {e.out_n:,}"), ("buffer", f"{e.buffered:.1f} of {e.cap / 48000 * .75:.0f} s kept, {e.behind:.1f} s behind live"), ("dropouts", e.underruns, c.warn if e.underruns else c.ok),
              ("latency", f"{e.latency * 1000:.0f} ms to your ears"), ("loudness", f"rms {20 * math.log10(max(rms, 1e-5)):.1f}  peak {20 * math.log10(max(pk, 1e-5)):.1f} dBFS  crest {20 * math.log10(max(pk, 1e-5) / max(rms, 1e-5)):.1f}"),
              ("stereo", f"correlation {corr:+.2f}"), ("equalizer", " ".join(f"{g:+.0f}" for g in e.chain.gains) if any(e.chain.gains) else "flat"), ("effects", ", ".join(fxs) or "none"),
              ("received", f"{t.bytes / 1e6:.2f} MB, {t.decoded / 48000:.0f} s decoded" if t else "-"), ("recording", f"{e.rec.path.name} {e.rec.bytes / 1e6:.1f} MB" if e.rec else "no"), ("DJ voice", f"{app.dj.engine or 'not loaded'}, {len(e.voice) * 1024 / 48000:.1f} s queued"),
              ("weather", f"{len(app.desk.book)} places remembered"), ("threads", f"{threading.active_count()}: " + ", ".join(sorted({q.name.split('-')[0] for q in threading.enumerate()})))])
        if thirds == 3:
            xx, ww = x + 2 * tw, w - 2 * tw
            app.box(y, xx, h2, ww, "Screen and book")
            p = app.painter
            table(y + 1, xx + 2, h2 - 2, ww - 4, [("terminal", f"{os.environ.get('TERM_PROGRAM') or os.environ.get('TERM', '?')}, {s.w}x{s.h}, {s.color}"), ("graphics", {"file": "kitty protocol, shared memory", "direct": "kitty protocol, inline"}.get(getattr(app.term, "graphics", ""), "characters only")),
                  ("pictures", f"{app.mode}, {p.scale if p else SS} samples per pixel"), ("painter", f"{p.ms:.0f} ms a frame, {p.frames:,} frames, pid {p.p.pid}" if p else "drawing in line"), ("to screen", f"{app.sent / 1024:.1f} KB a frame, {app.sent / 1024 * app.fps_now:.0f} KB/s"),
                  ("stations", f"{len(app.cat.stations):,}, {len(app.cat.dead)} resting"), ("book", str(app.cat.path)), ("server", srv.get("Server Name") or srv.get("Server Version") or ("no PulseAudio" if not d["have_pactl"] else "-")),
                  ("sink", srv.get("Default Sink", "-")), ("format", srv.get("Default Sample Specification", "-")), ("load", " ".join(f"{q:.2f}" for q in os.getloadavg()) if hasattr(os, "getloadavg") else "-"), ("pid", os.getpid())])
        y, h = y + h2, h - h2
        if h < 4:
            return
        left = w if w < 110 else int(w * 0.52)
        procs = sort_procs(d["procs"], "cpu")
        app.box(y, x, h, left, "Processes", f"{len(procs)} with sound or work for us")
        s.put(y + 1, x + 2, fit(f"{'PID':>7} {'NAME':<16} {'ROLE':<20} {'CPU%':>6} {'MEM':>6} {'THR':>4}  HISTORY", left - 4), c.title)
        for i, q in enumerate(procs[: h - 3]):
            row = f"{q['pid']:>7} {q['name'][:16]:<16} {q['tags'][:20]:<20} {q['cpu']:>6.1f} {q['rss']:>5.0f}M {q['threads']:>4}  "
            s.put(y + 2 + i, x + 2, fit(row, left - 4, pad=False), c.accent & ~BOLD if "shearadio" in q["tags"] else c.text if q["cpu"] > 0.05 else c.dim)
            if len(row) + 12 < left:
                self.graph(app, y + 2 + i, x + 2 + len(row), 1, 8, q["hist"], max(20.0, max(q["hist"])), c.at(min(q["cpu"] / 60, 1)))
        if not procs:
            s.put(y + 2, x + 2, "looking...", c.dim)
        if w > left:
            xx, ww = x + left, w - left
            app.box(y, xx, h, ww, "Streams and devices")
            rows = [(">", f"{q['app'][:18]:<18} {q['vol']:>3}%  {q['spec']}  {q['lat']:.0f} ms{'  paused' if q['corked'] else ''}", c.text) for q in d["inputs"]]
            rows += [("<", f"{q['app'][:18]:<18} {q['vol']:>3}%  {q['spec']}", c.text) for q in d["outputs"]]
            rows += [("*" if q["name"] == srv.get("Default Sink") else " ", f"{q['state'].lower():<9} {q['desc']}", c.dim) for q in d["sinks"]]
            for i, (a, b, col) in enumerate((rows or [("", "no sound server to ask" if not d["have_pactl"] else "nothing is playing", c.dim)])[: h - 2]):
                s.put(y + 1 + i, xx + 2, a, c.accent)
                s.put(y + 1 + i, xx + 4, fit(b, ww - 6, pad=False), col)

    def close(self):
        self.col.stop()


def sort_procs(procs, key):
    return sorted(procs, key=lambda p: (-p["cpu"], p["pid"]))
