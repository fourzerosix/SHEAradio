"""The interface: a stage (globe, radios, visuals), the station browser, the now-playing deck and the Esc menu."""
from __future__ import annotations

import math
import os
import queue
import random
import re
import textwrap
import threading
import time
from datetime import datetime, timezone

import numpy as np

from . import __version__, config, gfx, kiwi, radios, scenes, tapes, visuals
from .control import Server
from .dj import DJ, MANNER, MICS, TALK, engines, install, oclock
from .dsp import FREQS, PRESET_ORDER, SPEAKER_ORDER, Spectrum
from .effects import SCENES, load_scene
from .geo import PLACED, distance_km, norm, sun_altitude
from .facts import HUSKY, RADIO, WONDER, Reel
from .globe import STYLES, Globe
from .painter import Painter, Studio
from .term import BOLD, CLUSTER0, cluster, fit, mix, text_width
from .themes import THEME_ORDER, Colors
from .extras import Extras
from .mind import Mind
from .tongues import PERSONAS
from .wall import LIGHT, WALLS, Wall
from .weather import SNOW, Desk

TABS = ["Near", "Find", "Lands", "Towns", "Genres", "Moods", "Langs", "Air", "Charts", "Favs", "Past", "Songs"]
NEAR, FIND, LANDS, TOWNS, GENRE, MOODS, LANGS, AIR, CHARTS, FAVS, PAST, SONGS = range(12)
SHELF = {LANDS: "countries", TOWNS: "towns", GENRE: "genres", MOODS: "moods", LANGS: "languages", AIR: "air", CHARTS: "charts"}
SLEEPS = [0, 15, 30, 60, 90]
HELP = [
    ("PLAY", ""), ("Enter", "play the selected or nearest station"), ("Space", "pause (radio keeps buffering)"), (", / .", "rewind / forward 10 seconds"),
    ("L", "jump to live"), ("n / p", "next / previous station"), ("r", "teleport: a random station"), ("s", "scan: 10 seconds of each"),
    ("D", "dawn patrol: where it is morning now"), ("- / =", "volume"), ("m / 0", "mute / switch off"), ("1-9", "presets (P then 1-9 stores)"), ("S", "sleep timer"),
    ("SOUND", ""), ("x", "effects pedalboard"), ("e", "equalizer"), ("t / T", "speaker: Hi-Fi, Car, Transistor..."),
    ("TAPE", ""), ("R", "record the station / stop"), ("K", "keep the last minute you heard"), ("O", "tape everything, effects and DJ too"), ("E", "your tapes: play, export, open"), ("@", "send this song to my phone or email"), ("o", "our own station: talk, play jams"),
    ("SHEA", ""), ("J", "DJ Shea on / off"), ("d", "a word from Shea"), ("A", "ask Shea, or just talk to her"), ("W", "the weather where the station is"),
    ("FIND", ""), ("/", "search"), ("k", "peek: what are these stations playing?"), ("H", "hunt for a song or artist on the air"), ("g", "go to a city or country"), ("Tab", "switch globe / list"),
    ("*  b", "favorite this station, bookmark this song"),
    ("LOOK", ""), ("Arrows", "spin the globe (or drag it)"), ("[ / ]", "zoom out / in (or wheel)"), ("a", "auto-tune when the globe stops"), ("G", "globe style: topography, snow globe..."),
    ("v / V", "next / previous stage"), ("w", "back to the globe"), ("I", "picture style: pixels, dots, blocks"), ("f", "full-screen stage"), ("c / C", "next / previous theme"), ("B", "theme background on / off"), ("y", "wallpaper: the ocean, sunrise"),
    ("{ / }", "browser narrower / wider"), ("F", "interesting facts on / off"), ("N", "nerd mode"), ("i", "station details"), ("u", "update the station book"), ("Esc", "menu"), ("q", "quit"),
]
DEDICATION = ("To my first best friend, my winter warrior, my dandelion eating sweet blue-eyed girl - pouncing through the Montana snow. "
              "You taught me how to be selfless and love unconditionally and without reason. We miss you Shea Bay - we love you Mama Bear.")
FRAME = ("t", "dt", "left", "right", "bass", "mid", "high", "beat", "volume", "muted", "dial", "noise", "on", "title", "name", "place", "clock", "freq", "quality", "speaker", "presets", "preset_on",
         "sun", "pop", "talking", "tuned", "local", "lvl", "stereo", "sky", "temp")


class App(Extras):
    def __init__(self, term, engine, cat, cfg, start=None, sync=True, painter=False):
        self.term, self.scr, self.eng, self.cat, self.cfg = term, term.screen if term else None, engine, cat, cfg
        self.world = cat.world
        self.c = Colors(cfg.get("theme", THEME_ORDER[0]), cfg.get("theme_background", True))
        self.globe = Globe(self.world)
        extra = scenes.make_all()
        scenes.Satellite.world = self.world
        self.radios = extra[:1] + radios.make_all() + extra[1:]
        self.visuals = visuals.make_all()
        self.stages = ["Globe"] + [r.name for r in self.radios] + ["Spectrum"] + [v.name for v in self.visuals]
        self.stage = self.stages.index(cfg["stage"]) if cfg.get("stage") in self.stages else 0
        self.focus, self.tab, self.full = "stage", NEAR, False
        self.query, self.typing, self.prompt, self.ptext = "", False, "", ""
        self.rows, self.sel, self.top = [], [0] * 12, [0] * 12
        self.back = FIND
        self.cur = None
        self.band, self.bi = [], 0
        self.needle, self.tune_t = 0.5, 0.0
        self.backup = []
        self.menu, self.overlay = [], ""
        self.eq_sel = 0
        self.msg, self.msg_until = "", 0.0
        self.t0 = self.now = time.monotonic()
        self.t, self.dt, self.fps_now = 0.0, 1 / 30, 0.0
        self.fps = max(5, min(int(cfg.get("fps") or 40), 60))
        self.spec = Spectrum()
        self.lvl = np.zeros(128)
        self.cap = np.zeros(128)
        self.bass_avg = self.beat = 0.0
        self.spun, self.near_at = False, 0.0
        self.near = []
        self.scan_at = 0.0
        self.sleep_i, self.sleep_at = 0, 0.0
        self.drag = None
        self.hot, self.tab_hot, self.lay = [], [], {}
        self.q = queue.Queue()
        self.sync_state, self.sync_stop = "", threading.Event()
        self.sent = 0
        self.running = True
        self.rx, self.rx_left = None, []                       # the shortwave receiver in use, and the next ones to try
        self.hunting, self.hunt_stop, self.hunt_at = "", threading.Event(), 0.0
        self.found = self.asked = self.asking = 0
        self.fx_sel, self.fx_knob, self.fx_scene = 2, 0, 0
        self.globe.style = cfg.get("globe") if cfg.get("globe") in STYLES else STYLES[0]
        self.desk, self.reel, self.nerd = Desk(), Reel(self.world), None
        self.by_land, self.tape_rows = {}, []
        self.mode, self.painter, self.studio, self.poke, self.use_painter = "dots", None, None, "", painter
        self.set_mode(cfg.get("picture", "auto"))
        self.wall, self.covered = Wall(cfg.get("wallpaper", ""), cfg.get("wallpaper_light", "soft")), []
        self.splash = 0.0 if not cfg.get("splash", True) else time.monotonic() + 2.2
        engine.volume = float(cfg.get("volume", 0.7))
        engine.static_on = bool(cfg.get("static", True))
        engine.chain.level_on = bool(cfg.get("level", True))
        if cfg.get("eq"):
            engine.chain.set_gains(cfg["eq"])
        engine.chain.set_speaker(cfg.get("speaker", "Hi-Fi"))
        engine.on_title = lambda s: self.q.put(("title", s))
        engine.on_fail = lambda s: self.q.put(("fail", s))
        engine.on_play = lambda: self.q.put(("on", ""))
        engine.fx.load(cfg.get("fx", {}))
        self.dj = DJ(engine.say, lambda m: self.q.put(("msg", m)))
        self.dj.talk = cfg.get("dj_talk", TALK[1]) if cfg.get("dj_talk") in TALK else TALK[1]
        self.dj.manner = cfg.get("dj_manner") if cfg.get("dj_manner") in MANNER else MANNER[0]
        self.dj.mic = cfg.get("dj_mic") if cfg.get("dj_mic") in MICS else MICS[0]
        self.dj.tongues = bool(cfg.get("dj_tongues", True))
        self.dj.extra = self.small_talk
        self.dj.persona = cfg.get("dj_persona") if cfg.get("dj_persona") in PERSONAS else next(iter(PERSONAS))
        self.mind = self.dj.mind = Mind(cfg)
        self.dj.facts = self.facts_now
        self.chat, self.thinking, self.minds = [], False, []
        self.sending, self.code, self.code_text = None, [], []
        self.booth, self.crate, self.crate_at, self.air, self.holding, self.booth_hot, self.booth_box = None, [], 0, "", 0.0, [], (0, 0, 0, 0)
        engine.speak = self.dj.render
        engine.sync = float(cfg.get("sync_ms", 0)) / 1000
        if cfg.get("dj", False):
            self.dj.on = True
            self.dj.clip("hello")
        self.remote = Server(self.status) if cfg.get("remote", True) else None
        self.refresh_catalog()
        lat, lon = cfg.get("view", [28.0, -60.0])[:2]
        self.globe.lat, self.globe.lon = float(lat), float(lon)
        self.set_tab(NEAR)
        self.want_sync = sync
        if sync and cat.age_days > cfg.get("update_days", 7) and not any(s.src == "demo" for s in cat.stations[:5]):
            self.start_sync()
        elif sync and time.time() - float(cat.meta("more") or 0) > 86400 and not any(s.src == "demo" for s in cat.stations[:5]):
            self.start_sync(small=True)
        if start:
            self.play(start)

    # ---- catalog ----------------------------------------------------------------------------------------------
    def refresh_catalog(self):
        self.globe.set_stations(self.cat.lat, self.cat.lon)
        if self.cur:
            self.cur = self.cat.by_id.get(self.cur.uuid, self.cur)
            self.band = [self.cat.by_id[s.uuid] for s in self.band if s.uuid in self.cat.by_id]
        self.by_land = {}
        for q in self.cat.stations:
            self.by_land[q.cc] = self.by_land.get(q.cc, 0) + 1
        self.near_at = 0
        self.near = self.cat.nearby(self.globe.lat, self.globe.lon, 200)

    def start_sync(self, small=False):
        if self.sync_state:
            return self.flash("already updating")
        self.sync_state = "contacting the station directory"

        def work():
            try:
                if small:
                    self.cat.sync_more(lambda a, b, k: self.q.put(("sync", str(k))))
                    self.q.put(("synced", -1))
                    return
                n = self.cat.sync(lambda a, b, k: self.q.put(("sync", k if isinstance(k, str) else f"{a:,} of {b:,} stations")), self.cfg.get("icecast", False), self.sync_stop)
                self.q.put(("synced", n))
            except Exception as e:  # noqa: BLE001 - shown to the user, the old list stays
                self.q.put(("nosync", str(e)))
        threading.Thread(target=work, name="sync", daemon=True).start()

    # ---- pictures ---------------------------------------------------------------------------------------------
    def set_mode(self, want):
        """How to draw: auto, pixels, dots, mosaic or blocks. Real pixels need a terminal that said yes."""
        can = bool(getattr(self.term, "graphics", ""))
        auto = "pixels" if can and not os.environ.get("SSH_CONNECTION") else "dots"
        self.mode = auto if want not in gfx.MODES else "dots" if want == "pixels" and not (can and self.use_painter) else want
        if self.mode == "pixels" and not self.use_painter:
            self.mode = "dots"
        self._paint(self.term.cell() if self.mode == "pixels" else 4)

    spare = None                                                              # a painter still unpacking their brushes

    def _paint(self, scale):
        if not self.use_painter or self.painter and self.painter.scale == scale:
            return
        if self.spare:
            self.spare.close()
            self.spare = None
        try:
            new = Painter(scale)
        except OSError:
            self.use_painter = False
            return
        if self.painter and self.painter.alive:
            self.spare = new                                                    # the old one works until the new one delivers
        else:
            self.painter = new

    def picture(self, stage, y, x, h, w, cx):
        """Draw a stage at a place on the screen. Returns its clickable spots."""
        self.covered.append((y, x, h, w))
        m = {"stage": stage, "mode": self.mode, "theme": (self.c.theme, self.c.use_bg), "how": getattr(self.term, "graphics", ""), "poke": self.poke,
             "cx": dict({k: getattr(cx, k) for k in FRAME if hasattr(cx, k)}, w=w, h=h, y=0, x=0, station=cx.station and {k: getattr(cx.station, k) for k in ("cc", "lat", "lon", "name")}, rack=getattr(cx, "rack", None))}
        p, s = self.painter, self.scr
        if p and p.alive:
            m["key"] = (stage, h, w, self.mode, m["theme"])
            q = self.spare
            if q and q.done:
                p.close()
                self.painter, self.spare = q, None
                p = q
            elif q and not q.alive:
                self.spare = None
            elif q:
                q.ask(m)
            if p.ask(m):
                self.poke = ""
            d = p.done
            if d is None or d["key"] != m["key"]:
                return []
            if d["err"]:
                s.put(y + h // 2, x + 2, fit("the painter dropped a brush: " + d["err"], w - 4, pad=False), self.c.warn)
            ch = d["ch"]
            if d["clusters"]:
                for i, t in enumerate(d["clusters"], d["first"]):
                    self.ids[i] = cluster(t)
                d["clusters"] = []
            if ch.max() >= CLUSTER0:                                              # accents that need two characters are numbered per process
                ch = ch.copy()
                for q in np.unique(ch[ch >= CLUSTER0]).tolist():
                    ch[d["ch"] == q] = CLUSTER0 + self.ids.get(q - CLUSTER0, 0)
            ys, xs = slice(y, y + h), slice(x, x + w)
            s.ch[ys, xs], s.fg[ys, xs], s.bg[ys, xs] = ch, d["fg"], d["bg"]
            if d["img"]:
                self.pic = (d["img"], d["id"], y + d["at"][0], x + d["at"][1])
            if p.ms > 90 and p.scale > 4 and p.frames > 40 and not self.spare:                      # too much for this machine: draw a little coarser
                self._paint(p.scale - 2)
            return [(a + y, b + x, c + y, d_ + x, act) for a, b, c, d_, act in d["hot"]]
        if p:
            self.painter, self.use_painter = None, False
            if self.mode == "pixels":
                self.mode = m["mode"] = "dots"
        if self.studio is None:
            self.studio = Studio(self.world)
        self.poke = ""
        return self.studio.paint(m, s, y, x)

    ids = {}
    pic = None

    # ---- what Shea can say about where we are -------------------------------------------------------------------
    def report(self, wait=False):
        c = self.cur
        if c is None or c.lat is None or c.src in ("spot", "demo") or not self.cfg.get("weather", True):
            return None
        return self.desk.get(c.lat, c.lon, c.cc, wait)

    def small_talk(self):
        r, c = self.report(), self.cur
        if c is None:
            return ""
        if r and random.random() < 0.6:
            return self.dj_line("snow") if r.code in SNOW and random.random() < 0.4 else r.spoken(c.city or self.world.countries.get(c.cc, "that part of the world"))
        return "Did you know? " + random.choice(random.choice((RADIO, WONDER, HUSKY)))

    @staticmethod
    def dj_line(kind):
        from .dj import CLIPS
        return random.choice([v for k, v in CLIPS.items() if k.startswith(kind)])

    def say_weather(self):
        if self.cur is None or self.cur.lat is None:
            return self.flash("play a station somewhere first")
        if not self.cfg.get("weather", True):
            return self.flash("weather is off: Esc > Weather")

        def work():
            r = self.report(wait=True)
            if r is None:
                return self.q.put(("msg", "no weather report from there right now"))
            self.q.put(("msg", f"{self.place(self.cur)}: {r.short}   (Open-Meteo.com)"))
            self.dj.speak(r.spoken(self.cur.city or self.place(self.cur)))
        threading.Thread(target=work, name="weather", daemon=True).start()

    # ---- tapes -----------------------------------------------------------------------------------------------------
    def keep_that(self):
        try:
            p = self.eng.keep(config.record_dir(self.cfg), float(self.cfg.get("keep_seconds", 60)))
        except OSError as e:
            return self.flash(f"cannot save: {e.strerror}")
        if p:
            self.dj.clip("keep")
        self.flash(f"kept: {p}" if p else "nothing to keep yet", 7)

    def open_tapes(self):
        self.tape_rows = tapes.shelf(config.record_dir(self.cfg))
        if not self.tape_rows:
            return self.flash("no tapes yet: R records, K keeps the last minute", 6)
        age = lambda t: datetime.fromtimestamp(t.at).strftime("%d %b %H:%M")  # noqa: E731
        self.menu = [["Tapes", lambda: [(f"{age(t)}  {fit(t.title, 44, pad=False)}", f"{t.path.suffix[1:]} {t.size / 1e6:.1f} MB", lambda t=t: self.sub("Tape", lambda: self.tape_menu(t))) for t in self.tape_rows], 0]]

    def tape_menu(self, t):
        to = tapes.export_dir(self.cfg)

        def out(kind):
            def go():
                self.menu.clear()
                self.flash(f"exporting {t.title}.{kind}...", 30)

                def work():
                    try:
                        self.q.put(("msg", f"exported: {tapes.export(t, kind, to)}"))
                    except (OSError, ValueError) as e:
                        self.q.put(("msg", f"export failed: {e}"))
                threading.Thread(target=work, name="export", daemon=True).start()
            return go

        def play():
            from .catalog import Station
            self.menu.clear()
            self.rx, self.rx_left, self.backup, self.band = None, [], [], []
            self.cur = Station(f"tape-{t.path}", t.title, f"file:{t.path}", "", f"your recording,{t.station.lower()}", "", "", "", t.path.suffix[1:].upper(), 0, 0, 0, 0, None, None, 3, 0, "", 0, "tape", "")
            self.eng.tune(self.cur.url, t.title)

        def reveal():
            self.menu.clear()
            self.flash(f"{t.path}" if not tapes.reveal(t.path) else f"opened {t.path.parent}", 8)
        name = str(to).replace(os.path.expanduser("~"), "~")
        return [("Play it", "", play)] + [(f"Export as {k.upper()}", f"to {name}", out(k)) for k in tapes.FORMATS] + [("Open the folder", "", reveal), ("Show the path", "", lambda: (self.menu.clear(), self.flash(str(t.path), 15)))]

    # ---- playing -----------------------------------------------------------------------------------------------
    def play(self, s, band=None, backup=(), fly=True):
        if s is None:
            return
        self.cur = s
        if band is not None:
            self.band = list(band)
        if s not in self.band:
            self.band = self.cat.nearby(s.lat, s.lon, 80) if s.lat is not None else [s]
            if s not in self.band:
                self.band.insert(0, s)
        self.bi = self.band.index(s)
        self.backup = [b for b in backup if b is not s][:6]
        self.rx, self.rx_left = None, []
        self.dj.hush()
        if s.uuid == "sheafm":
            self.start_booth()
        if s.src == "spot":
            self.rx_left = kiwi.ranked([q for q in self.cat.stations if q.src == "kiwi" and q.uuid not in self.cat.dead], s.lat, s.lon)[:6]
            if not self.rx_left:
                self.eng.turn_off()
                return self.flash("no shortwave receivers in the book yet: press u to update it", 7)
            self.next_rx()
        else:
            self.eng.tune(s.url, s.name)
            if s.src == "kiwi":
                self.rx = s
        if s.src in ("spot", "kiwi") and self.stages[self.stage] != "Shortwave":
            self.set_stage(self.stages.index("Shortwave"))
            self.focus = "stage"
        elif self.cfg.get("match_stage", False):
            want = "Deep sea" if s.src == "sea" else "Scanner" if any(k in s.tags for k in ("scanner", "police")) else ""
            if want:
                self.set_stage(self.stages.index(want))
        self.scan_at = self.now + 10 if self.scan_at else 0
        if fly and s.lat is not None:
            z = self.globe.zoom if self.stage == 0 and self.globe.zoom > 1.3 else 2.2
            self.globe.fly(s.lat, s.lon, z)
            self.spun = False

    def next_rx(self):
        """Point a listed frequency at the next receiver that might hear it."""
        r, self.rx_left = self.rx_left[0], self.rx_left[1:]
        self.rx = r
        self.eng.tune(r.url.rsplit("/", 2)[0] + "/" + self.cur.url[5:], self.cur.name)

    @property
    def kiwi(self):
        t = self.eng.tuner
        return t.kiwi if t and self.on else None

    def dial(self, d):
        """Turn the big knob of the shortwave set."""
        k = self.kiwi
        step = {"am": 5.0, "nbfm": 5.0, "cw": 0.1}.get(k.mode, 0.5)
        k.tune(round((k.khz + d * step) / step) * step)
        self.eng.hunt, self.hunted = True, self.now

    def step(self, d):
        if not self.band:
            self.band = self.cat.stations[:500]
            self.bi = -1 if d > 0 else 0
        if self.band:
            i = (self.bi + d) % len(self.band)
            nxt = [self.band[(i + k * (1 if d > 0 else -1)) % len(self.band)] for k in range(1, 6)]
            self.play(self.band[i], self.band, nxt)

    def teleport(self):
        pool = self.rows if self.tab in (FIND, FAVS) and self.rows else None
        if pool is None:
            by = {}
            for s in self.cat.stations:
                if s.lat is not None and s.uuid not in self.cat.dead and s.src not in ("spot", "kiwi", "shea"):
                    by.setdefault(s.cc, []).append(s)
            if not by:
                return
            pick = [random.choice(by[random.choice(list(by))]) for _ in range(6)]   # country first, so it is not always Germany
        else:
            pick = random.sample(pool, min(6, len(pool)))
        self.play(pick[0], None if pool is None else pool, pick[1:])
        if random.random() < 0.35:
            self.dj.clip("go")
        self.flash(f"teleported to {self.place(pick[0])}")

    def dawn(self):
        self.query = "is:dawn"
        self.set_tab(FIND)
        if self.rows:
            pool = self.rows[:300]
            pick = random.sample(pool, min(6, len(pool)))
            self.play(pick[0], self.rows, pick[1:])
            self.dj.clip("dawn")
            self.flash(f"good morning, {self.place(pick[0])}")

    def place(self, s):
        if s.src == "spot":
            return f"heard from {self.rx.name.split(': ')[-1]}" if self.rx else "somewhere in the ionosphere"
        land = self.world.countries.get(s.cc, s.cc)
        return ", ".join(x for x in (s.city or (s.state if s.state.lower() != land.lower() else ""), land) if x) or "somewhere on the internet"

    @property
    def on(self):
        return self.cur is not None and self.eng.status not in ("off", "failed")

    def status(self):
        s, e = self.cur, self.eng
        return {"status": "paused" if e.paused else e.status, "station": s.name if s else "", "title": e.title, "place": self.place(s) if s else "",
                "country": s.cc if s else "", "url": s.url if s else "", "volume": round(e.volume * 100), "muted": e.muted, "behind": round(e.behind, 1),
                "recording": bool(e.rec), "stations": len(self.cat.stations)}

    def flash(self, s, secs=4.0):
        self.msg, self.msg_until = s, self.now + secs

    def set_volume(self, v):
        self.eng.volume = max(0.0, min(1.0, v))
        self.eng.muted = False

    def set_stage(self, i):
        self.stage = i % len(self.stages)
        if self.cfg.get("match_speaker", True):
            r = self.stage - 1
            sp = self.radios[r].speaker if 0 <= r < len(self.radios) else "Hi-Fi"
            if sp != self.eng.chain.speaker:
                self.eng.chain.set_speaker(sp)
        self.flash(f"{self.stages[self.stage]}   speaker: {self.eng.chain.speaker}", 2.5)

    def record(self):
        if self.eng.rec:
            r = self.eng.stop_recording()
            self.flash(f"saved {r.files} file{'s' if r.files != 1 else ''} in {r.folder}", 7)
        else:
            try:
                p = self.eng.start_recording(config.record_dir(self.cfg), self.cfg.get("split_songs", True))
            except OSError as e:
                p = ""
                return self.flash(f"cannot record: {e.strerror}")
            if p:
                self.dj.clip("rec")
            self.flash(f"recording to {p}" if p else "nothing is playing yet", 5)

    def mixtape(self):
        try:
            p = self.eng.record_mix(config.record_dir(self.cfg))
        except OSError as e:
            return self.flash(f"cannot record: {e.strerror}")
        self.flash(f"taping everything you hear to {p}" if p else "mixtape saved", 6)

    def toggle_dj(self):
        d = self.dj
        d.on = not d.on
        self.cfg["dj"] = d.on
        if not d.on:
            d.hush()
            self.eng.voice.clear()
            return self.flash("DJ Shea has left the booth")
        d.clip("hello")
        ready = [n for n, have, ok in engines() if have and ok]
        fetch = [n for n, have, ok in engines() if have and not ok]
        if fetch and (not ready or ready[0] in ("say", "espeak")):
            self.flash("DJ Shea is on. Esc > DJ Shea > Fetch her voice, and she can announce songs too", 9)
        elif not ready:
            self.flash('DJ Shea is on with her recorded lines. For announcements: pip install "shearadio[voice]"', 9)
        else:
            self.flash(f"DJ Shea is on the air ({ready[0]} voice)")

    def fetch_voice(self):
        want = next((n for n, have, ok in engines() if have and not ok), None)
        if not want:
            ready = next((n for n, have, ok in engines() if have and ok), "")
            return self.flash(f"she is already using the {ready} voice" if ready else 'first run: pip install "shearadio[voice]"', 7)
        if self.sync_state:
            return self.flash("one download at a time")
        self.sync_state = "DJ Shea's voice"

        def work():
            try:
                install(want, lambda f, a, b: self.q.put(("sync", f"DJ Shea's voice {a / 1e6:.0f} of {b / 1e6:.0f} MB")))
                self.dj.forget()
                self.q.put(("synced", 0))
                self.q.put(("msg", "DJ Shea has found her voice"))
                self.dj.clip("test")
            except Exception as e:  # noqa: BLE001
                self.q.put(("nosync", f"voice download failed: {e}"))
        threading.Thread(target=work, name="voice", daemon=True).start()

    def hunt(self, words, stations):
        """Listen in on many stations at once for a title. With no words: just show what each one plays."""
        self.hunt_stop.set()
        self.hunt_stop = stop = threading.Event()
        self.found, self.asked, self.asking = 0, 0, len(stations)
        self.hunting = words or "peek"
        key = norm(words)

        def got(s, t):
            self.asked += 1
            if key and key in norm(t):
                self.q.put(("found", s))

        def work():
            self.cat.hunt(stations, got, stop)
            self.q.put(("hunted", (stop, words, len(stations))))             # behind the last find, so nothing is missed
        threading.Thread(target=work, name="hunt", daemon=True).start()

    # ---- the browser ---------------------------------------------------------------------------------------------
    def set_tab(self, i, keep=False):
        self.tab = i % len(TABS)
        c = self.cat
        t = self.tab
        if t == NEAR:
            self.rows = self.near
        elif t == FIND:
            self.rows = c.search(self.query)
        elif t in SHELF:
            self.rows = c.facet(SHELF[t])
        elif t == FAVS:
            self.rows = [c.by_id[u] for u in c.favs if u in c.by_id]
        elif t == PAST:
            self.rows = c.history()
        else:
            self.rows = c.songs()
        if not keep:
            self.sel[t] = self.top[t] = 0
        self.sel[t] = max(0, min(self.sel[t], len(self.rows) - 1))

    def open_row(self):
        if not self.rows:
            return
        r = self.rows[self.sel[self.tab]]
        if self.tab in SHELF:
            self.query, self.back = r[2], self.tab
            if self.tab == LANDS:
                la, lo = self.world.country_center(r[2][3:])
                self.globe.fly(la, lo, 2.4)
                self.spun = False
            self.set_tab(FIND)
        elif self.tab == SONGS:
            on = self.cat.star_song(r[3], r[2])
            self.set_tab(SONGS, keep=True)
            self.flash("bookmarked" if on else "bookmark removed")
        else:
            i = self.sel[self.tab]
            self.play(r, self.rows, self.rows[i + 1:i + 5] if self.tab == NEAR else (), fly=self.tab != NEAR)

    def move(self, d):
        t = self.tab
        self.sel[t] = max(0, min(self.sel[t] + d, len(self.rows) - 1))

    # ---- events ----------------------------------------------------------------------------------------------------
    def drain(self):
        while True:
            try:
                kind, v = self.q.get_nowait()
            except queue.Empty:
                break
            if kind == "title" and self.cur:
                if self.cur.src not in ("tape", "shea"):
                    self.cat.log_song(self.cur.name, v)
                    self.dj.song(v)
                if self.tab == SONGS:
                    self.set_tab(SONGS, keep=True)
            elif kind == "on" and self.cur:
                if self.cur.src != "tape":
                    self.cat.log_play(self.cur)
                c = self.cur
                pl = "" if c.lat is None or c.src == "spot" else self.place(c)
                self.report()
                if c.src not in ("tape", "shea"):
                    self.dj.station(c.name.split(": ")[-1] if c.src in ("kiwi", "mic", "sea") else c.name.split(", run by")[0], pl, oclock(self.world.local_time(c.tz)), c.src, self.eng.title, c.lang, c.cc)
                if self.cur.src == "rb" and self.cfg.get("clicks", True):
                    threading.Thread(target=self.cat.dir.click, args=(self.cur.uuid,), daemon=True).start()
            elif kind == "fail" and self.cur and self.rx_left:
                self.flash(f"{self.place(self.cur)}: {v}. Trying another receiver")
                self.next_rx()
            elif kind == "found":
                self.found += 1
            elif kind == "hunted":
                stop, words, n = v
                if stop is self.hunt_stop and not stop.is_set():             # not called off, not replaced by a newer one
                    self.hunting = ""
                    self.flash(f"hunt over: {self.found} of {n} stations are playing '{words}'" if words else "peeked")
                    if self.tab == FIND and self.query.startswith("playing:"):
                        self.set_tab(FIND, keep=True)                        # a quick hunt ends before the list ever looked
            elif kind == "fail" and self.cur:
                if self.cur.src not in ("tape", "shea"):
                    self.dj.clip("dead")
                    self.cat.mark_dead(self.cur, v)
                self.flash(f"{self.cur.name}: {v}", 6)
                if self.backup:
                    nxt, rest = self.backup[0], self.backup[1:]
                    self.play(nxt, self.band if nxt in self.band else None, rest, fly=not (self.stage == 0 and self.tab == NEAR))
                    self.backup = rest
                elif self.scan_at:
                    self.step(1)
            elif kind == "asked":
                self.answered(*v)
            elif kind == "sync":
                self.sync_state = v
            elif kind == "synced":
                self.sync_state = ""
                if v:
                    self.cat.load()
                    self.refresh_catalog()
                    self.set_tab(self.tab, keep=True)
                    if v > 0:
                        self.flash(f"the station book is up to date: {len(self.cat.stations):,} stations", 6)
            elif kind == "nosync":
                self.sync_state = ""
                self.flash(f"could not finish: {v}", 8)
            elif kind == "msg":
                self.flash(v, 6)
        while self.remote and not self.remote.queue.empty():
            cmd, arg = self.remote.queue.get()
            self.command(cmd, arg)

    def command(self, cmd, arg=""):
        if cmd == "vol":
            try:
                v = float(arg) / 100
                self.set_volume(self.eng.volume + v if arg[:1] in "+-" else v)
            except ValueError:
                pass
        elif cmd == "play":
            r = self.cat.search(arg)
            if r:
                self.play(r[0], r, r[1:5])
        elif cmd == "preset" and arg.isdigit():
            self.preset(int(arg))
        elif cmd == "star":
            self.key("b")
        elif cmd == "send":
            self.send_quick()
        elif cmd == "ask":
            self.ask(arg)
        elif cmd in ("talk", "onair"):
            b = self.start_booth()
            b.talk(not b.mic) if cmd == "talk" else self.go_on_air()
        else:
            self.key({"pause": " ", "next": "n", "prev": "p", "random": "r", "mute": "m", "live": "L", "record": "R", "off": "0", "keep": "K"}.get(cmd, ""))

    def preset(self, n):
        s = self.cat.preset(n)
        if s:
            self.play(s, [x for x in (self.cat.preset(k) for k in range(1, 10)) if x])
        else:
            self.flash(f"preset {n} is empty: press P then {n} to store this station")

    def key(self, k):
        e, g = self.eng, self.globe
        if self.prompt == "preset":
            self.prompt = ""
            if k in "123456789" and self.cur:
                self.cat.set_preset(int(k), self.cur)
                self.flash(f"preset {k}: {self.cur.name}")
            return
        if self.typing or self.prompt:
            return self.type_key(k)
        if self.menu:
            return self.menu_key(k)
        if self.overlay == "fx" and self.fx_key(k) or self.overlay == "booth" and self.booth_key(k):
            return
        if self.overlay == "booth" and k in ("esc", "q"):
            self.booth.talk(False)
        if self.overlay == "nerd" and k not in ("N", "esc", "q"):
            pass
        elif self.overlay and (self.overlay not in ("fx", "booth") or k in ("esc", "enter", "q")) and k != "C-c":
            self.overlay = ""
            return
        listy = self.focus == "list" and not self.full
        if self.kiwi and not listy and self.stages[self.stage] == "Shortwave" and k in ("left", "right", "S-left", "S-right", "M"):
            if k == "M":
                r = self.kiwi
                r.tune(r.khz, kiwi.MODES[(kiwi.MODES.index(r.mode) + 1) % len(kiwi.MODES)])
            else:
                self.dial({"left": -1, "right": 1, "S-left": -10, "S-right": 10}[k])
            return
        if k in ("up", "down", "left", "right"):
            if listy:
                if k in ("up", "down"):
                    self.move(-1 if k == "up" else 1)
                else:
                    self.set_tab(self.tab + (1 if k == "right" else -1), keep=True)
            elif self.stage == 0:
                g.push(*{"up": (34, 0), "down": (-34, 0), "left": (0, -48), "right": (0, 48)}[k])
                self.spun = True
            elif k in ("left", "right"):
                self.step(1 if k == "right" else -1)
            else:
                self.set_volume(e.volume + (0.05 if k == "up" else -0.05))
        elif k in ("S-left", "S-right", "S-up", "S-down"):
            g.push(*{"S-up": (90, 0), "S-down": (-90, 0), "S-left": (0, -130), "S-right": (0, 130)}[k])
            self.spun = True
        elif k in ("pgup", "pgdn"):
            self.move((self.lay.get("rows", 10) - 1) * (1 if k == "pgdn" else -1))
        elif k in ("home", "end"):
            self.move(-10 ** 9 if k == "home" else 10 ** 9)
        elif k == "enter":
            if listy:
                self.open_row()
            elif self.stage == 0 and self.near:
                self.play(self.near[0], self.near, self.near[1:5], fly=False)
            elif not self.on and self.cur:
                self.play(self.cur, self.band)
        elif k == "tab":
            self.focus = "stage" if self.focus == "list" else "list"
            if self.focus == "list":
                self.full = False
        elif k == "backspace" and self.tab == FIND:
            self.query = ""
            self.set_tab(self.back if self.back != FIND else FIND, keep=True)
        elif k == "/":
            self.typing, self.focus, self.full = True, "list", False
            self.back = FIND
            self.query = ""
            self.set_tab(FIND)
        elif k == "g":
            self.prompt, self.ptext = "place", ""
        elif k == " ":
            e.toggle_pause() if self.on else self.play(self.cur, self.band)
        elif k in (",", "."):
            b = e.skip(-10 if k == "," else 10)
            self.flash(f"{b:.0f} seconds behind live" if b > 0.5 else "live", 2)
        elif k == "L":
            e.go_live()
            self.flash("live", 2)
        elif k in ("n", "p"):
            self.step(1 if k == "n" else -1)
        elif k == "r":
            self.teleport()
        elif k == "s":
            self.scan_at = 0 if self.scan_at else self.now + 10
            self.flash("scanning: s stops on a station you like" if self.scan_at else "scan stopped here")
            if self.scan_at and not self.on:
                self.step(1)
        elif k == "D":
            self.dawn()
        elif k in ("-", "=", "+"):
            self.set_volume(e.volume + (-0.05 if k == "-" else 0.05))
        elif k == "m":
            e.muted = not e.muted
        elif k == "0":
            e.turn_off()
            self.scan_at = 0
        elif len(k) == 1 and k in "123456789":
            self.preset(int(k))
        elif k == "P":
            if self.cur:
                self.prompt = "preset"
                self.flash("store this station as preset 1-9 ?", 8)
        elif k in ("t", "T"):
            i = SPEAKER_ORDER.index(e.chain.speaker)
            e.chain.set_speaker(SPEAKER_ORDER[(i + (1 if k == "t" else -1)) % len(SPEAKER_ORDER)])
            self.cfg["match_speaker"] = False
            self.flash(f"speaker: {e.chain.speaker}")
        elif k in ("e", "x"):
            self.overlay = "fx"
            self.fx_sel = 0 if k == "e" else self.fx_sel or 2
            self.fx_knob = 0
        elif k == "N":
            self.overlay = "nerd"
        elif k == "G":
            g.cycle()
            self.stage = 0
            self.flash(f"globe: {g.style}" + ("   spin it to shake up the snow" if g.style == "Snow globe" else ""))
        elif k == "I":
            modes = [q for q in gfx.MODES if q != "pixels" or (getattr(self.term, "graphics", "") and self.use_painter)]
            self.cfg["picture"] = modes[(modes.index(self.mode) + 1) % len(modes)] if self.mode in modes else modes[0]
            self.set_mode(self.cfg["picture"])
            self.flash(f"pictures: {self.mode}" + ("" if "pixels" in modes else "   (this terminal cannot show real pixels: kitty, Ghostty, WezTerm and Konsole can)"), 6)
        elif k == "y":
            names = ["", *WALLS]
            self.hang(names[(names.index(self.wall.name) + 1) % len(names)])
            self.flash("wallpaper: " + WALLS.get(self.wall.name, "none"))
        elif k == "F":
            self.cfg["facts"] = not self.cfg.get("facts", True)
        elif k == "W":
            self.say_weather()
        elif k == "d":
            if self.dj.on:
                self.dj.aside()
            else:
                self.flash(self.dj_line(random.choice(("love", "montana", "radio"))), 9)
        elif k == "A":
            self.open_ask()
        elif k == "@":
            self.open_send()
        elif k == "o":
            self.open_booth()
        elif k == "E":
            self.open_tapes()
        elif k == "K":
            self.keep_that()
        elif k == "J":
            self.toggle_dj()
        elif k == "O":
            self.mixtape()
        elif k == "k":
            t = self.tab
            if t in SHELF or t == SONGS:
                self.flash("open a list of stations first")
            else:
                self.hunt("", self.rows[self.top[t]:self.top[t] + self.lay.get("rows", 30)])
                self.flash("asking what they are playing...")
        elif k == "H":
            if self.hunting:
                self.hunt_stop.set()
                self.hunting = ""
                self.flash("hunt called off")
            else:
                self.prompt, self.ptext = "hunt", ""
        elif k == "R":
            self.record()
        elif k == "*":
            s = self.rows[self.sel[self.tab]] if listy and self.rows and self.tab in (NEAR, FIND, FAVS, PAST) else self.cur
            if s:
                self.flash(("added to favorites: " if self.cat.toggle_fav(s) else "removed from favorites: ") + s.name)
                if self.tab == FAVS:
                    self.set_tab(FAVS, keep=True)
        elif k == "b":
            if e.title and self.cur:
                self.flash(("bookmarked: " if self.cat.star_song(e.title, self.cur.name) else "bookmark removed: ") + e.title)
        elif k in ("[", "]"):
            g.zoom_by(1 / 1.3 if k == "[" else 1.3)
        elif k == "a":
            self.cfg["autotune"] = not self.cfg.get("autotune", True)
            self.flash("auto-tune " + ("on: stop the globe anywhere to listen" if self.cfg["autotune"] else "off: Enter plays what is under the cross"))
        elif k == "w":
            self.set_stage(0)
            self.focus = "stage"
        elif k in ("v", "V"):
            self.set_stage(self.stage + (1 if k == "v" else -1))
        elif k == "f":
            self.full = not self.full
            self.focus = "stage"
        elif k in ("c", "C"):
            self.c.set_theme(THEME_ORDER[(THEME_ORDER.index(self.c.theme) + (1 if k == "c" else -1)) % len(THEME_ORDER)])
            self.flash(f"theme: {self.c.theme}", 2)
        elif k == "B":
            self.c.set_use_bg(not self.c.use_bg)
        elif k in ("{", "}"):
            self.cfg["side"] = self.lay.get("side", 48) + (-2 if k == "{" else 2)
        elif k == "i":
            self.overlay = "info"
        elif k == "S":
            self.set_sleep(SLEEPS[(self.sleep_i + 1) % len(SLEEPS)])
        elif k == "u":
            self.start_sync()
        elif k == "?":
            self.overlay = "help"
        elif k == "esc":
            self.menu = [["SHEAradio", self.main_menu, 0]]
        elif k in ("q", "C-c"):
            self.running = False

    def set_sleep(self, mins):
        self.sleep_i = SLEEPS.index(mins)
        self.sleep_at = self.now + mins * 60 if mins else 0
        self.flash(f"radio off in {mins} minutes" if mins else "sleep timer off")

    def type_key(self, k):
        if k == "C-c":
            self.running = False
        elif self.prompt:
            if k == "esc":
                if self.prompt == "ask":
                    self.overlay = ""
                self.prompt = ""
            elif k == "enter" and self.prompt == "ask":
                t, self.ptext = self.ptext, ""
                self.ask(t)
            elif k == "enter" and self.prompt == "say":
                self.prompt = ""
                if self.ptext.strip():
                    self.shea_says(self.ptext.strip())
            elif k == "enter" and self.prompt == "hunt":
                self.prompt = ""
                if self.ptext.strip():
                    pool = self.rows if self.tab in (NEAR, FIND, FAVS, PAST) and len(self.rows) > 20 else self.cat.stations
                    pool = [s for s in pool if s.url.startswith("http") and s.uuid not in self.cat.dead][:400]
                    words = self.ptext.strip().replace('"', "")
                    self.hunt(words, pool)
                    self.back, self.focus, self.full, self.query = FIND, "list", False, f'playing:"{words}"'
                    self.set_tab(FIND)
            elif k == "enter" and self.kiwi and re.fullmatch(r"\s*[\d.]+\s*(am|usb|lsb|cw|nbfm)?\s*", self.ptext.lower()):
                self.prompt = ""
                m = re.fullmatch(r"\s*([\d.]+)\s*(\w*)\s*", self.ptext.lower())
                try:
                    f = float(m[1])
                    self.kiwi.tune(f * 1000 if f < 30 else f, m[2])
                except ValueError:
                    pass
            elif k == "enter":
                self.prompt = ""
                p = self.world.find_place(self.ptext) if self.ptext.strip() else None
                if p:
                    self.stage = 0
                    self.globe.fly(p[1], p[2], p[3])
                    self.flash(p[0])
                    self.near = self.cat.nearby(p[1], p[2], 200)
                    self.set_tab(NEAR)
                    if self.cfg.get("autotune", True) and self.near:
                        self.play(self.near[0], self.near, self.near[1:5], fly=False)
                elif self.ptext.strip():
                    self.flash(f"never heard of '{self.ptext}'")
            elif k == "backspace":
                self.ptext = self.ptext[:-1]
            elif k == "C-u":
                self.ptext = ""
            elif len(k) == 1:
                self.ptext += k
        else:
            if k in ("esc", "enter"):
                self.typing = False
                if k == "esc" and self.query:
                    self.query = ""
                    self.set_tab(FIND)
            elif k == "tab":
                self.typing = False
            elif k in ("up", "down"):
                self.typing = False
                self.move(-1 if k == "up" else 1)
            else:
                q = self.query[:-1] if k == "backspace" else "" if k == "C-u" else self.query + k if len(k) == 1 else self.query
                if q != self.query:
                    self.query = q
                    self.set_tab(FIND)

    def fx_key(self, k):
        rack, ch = self.eng.fx, self.eng.chain
        eq = self.fx_sel == 0
        f = None if eq else rack.fx[self.fx_sel - 1]
        n = 10 if eq else len(f.PARAMS)
        self.fx_knob = min(self.fx_knob, n - 1)
        up = 1 if "up" in k else -1
        if k in ("tab", "btab", "pgdn", "pgup"):
            self.fx_sel, self.fx_knob = (self.fx_sel + (1 if k in ("tab", "pgdn") else -1)) % (len(rack.fx) + 1), 0
        elif k in ("left", "right"):
            self.fx_knob = (self.fx_knob + (1 if k == "right" else -1)) % n
        elif k in ("up", "down", "S-up", "S-down"):
            if eq:
                g = list(ch.gains)
                g[self.fx_knob] = max(-12, min(12, g[self.fx_knob] + up * (3 if k[0] == "S" else 1)))
                ch.set_gains(g)
            else:
                key = f.PARAMS[self.fx_knob][0]
                f.set_norm(key, f.norm(key) + 0.04 * up * (3 if k[0] == "S" else 1))
                if not f.enabled:
                    f.set_enabled(True)
        elif k in ("o", " "):
            if eq:                                                              # off remembers the curve, on brings it back
                if any(ch.gains):
                    self.eq_was = list(ch.gains)
                    ch.set_gains([0] * 10)
                else:
                    ch.set_gains(getattr(self, "eq_was", [4, 3, 1, 0, 0, 0, 1, 2, 3, 3]))
            else:
                f.set_enabled(not f.enabled)
        elif k == "0":
            if eq:
                ch.set_preset("Flat")
            else:
                f.reset_param(f.PARAMS[self.fx_knob][0])
        elif k == "b":
            rack.bypass = not rack.bypass
        elif k in ("p", "P"):
            d = 1 if k == "p" else -1
            if eq:
                i = PRESET_ORDER.index(ch.preset) if ch.preset in PRESET_ORDER else -1
                ch.set_preset(PRESET_ORDER[(i + d) % len(PRESET_ORDER)])
            else:
                self.fx_scene = (self.fx_scene + d) % len(SCENES)
                load_scene(rack, list(SCENES)[self.fx_scene])
        elif k in ("x", "e"):
            self.overlay = ""
        else:
            return False
        return True

    def rack_state(self):
        rack, ch = self.eng.fx, self.eng.chain
        units = [{"name": "EQ", "short": "EQ", "on": any(ch.gains), "bars": list(ch.gains), "desc": "10 bands, 12 dB either way", "meter": f"preset: {ch.preset}",
                  "knobs": [(f"{f / 1000:g}k" if f >= 1000 else str(f), 0, f"{g:+.0f}") for f, g in zip(FREQS, ch.gains)]}]
        for f in rack.fx:
            units.append({"name": f.name, "short": f.short, "on": f.enabled, "desc": f.desc, "meter": f.meter() if f.enabled else "", "knobs": [(q[1], f.norm(q[0]), f.fmt(q[0])) for q in f.PARAMS],
                          "spin": f.p.get("speed") if f.name == "Turntable" else None})
        self.fx_knob = min(self.fx_knob, len(units[self.fx_sel]["knobs"]) - 1)
        scene = "your own" if rack.any_on() and not self.fx_scene else list(SCENES)[self.fx_scene]
        return {"units": units, "sel": self.fx_sel, "knob": self.fx_knob, "scene": scene, "bypass": rack.bypass}

    # ---- the Esc menu -----------------------------------------------------------------------------------------------------
    def toggle(self, key, default, apply=None):
        def act():
            self.cfg[key] = not self.cfg.get(key, default)
            if apply:
                apply(self.cfg[key])
        return act

    def onoff(self, key, default=True):
        return "on" if self.cfg.get(key, default) else "off"

    def main_menu(self):
        e = self.eng
        return [
            ("Back to the radio", "", lambda: self.menu.clear()),
            ("Stage", self.stages[self.stage], lambda: self.sub("Stage", lambda: [(n, "", lambda i=i: self.set_stage(i)) for i, n in enumerate(self.stages)], self.stage)),
            ("Globe style", self.globe.style, lambda: self.sub("Globe style", lambda: [(n, "", lambda n=n: self.globe.cycle((STYLES.index(n) - STYLES.index(self.globe.style)))) for n in STYLES], STYLES.index(self.globe.style))),
            ("Pictures", self.mode, lambda: self.key_now("I")),
            ("Theme", self.c.theme, lambda: self.sub("Theme", lambda: [(n, "", lambda n=n: self.c.set_theme(n)) for n in THEME_ORDER], THEME_ORDER.index(self.c.theme))),
            ("Theme background", "on" if self.c.use_bg else "off", lambda: self.c.set_use_bg(not self.c.use_bg)),
            ("Wallpaper", WALLS.get(self.wall.name, "none"), lambda: self.sub("Wallpaper", self.wall_menu, (["", *WALLS]).index(self.wall.name))),
            ("Speaker", e.chain.speaker, lambda: self.sub("Speaker", lambda: [(n, "", lambda n=n: e.chain.set_speaker(n)) for n in SPEAKER_ORDER], SPEAKER_ORDER.index(e.chain.speaker))),
            ("Speaker follows the radio", self.onoff("match_speaker"), self.toggle("match_speaker", True)),
            ("Effects pedalboard", "bypassed" if e.fx.bypass else ", ".join(f.name for f in e.fx.fx if f.enabled)[:26] or "clean", lambda: (self.menu.clear(), setattr(self, "overlay", "fx"))),
            ("Effects presets", "", lambda: self.sub("Effects", lambda: [(n, "", lambda n=n: self.scene(n)) for n in SCENES], self.fx_scene)),
            ("Equalizer presets", e.chain.preset, lambda: self.sub("Equalizer", lambda: [(n, "", lambda n=n: e.chain.set_preset(n)) for n in PRESET_ORDER], 0)),
            ("DJ Shea", "on" if self.dj.on else "off", lambda: self.sub("DJ Shea", self.dj_menu, 0)),
            ("Ask Shea", "A", lambda: self.key_now("A")),
            ("Send this song to me", "@", lambda: self.key_now("@")),
            ("Our own station", "o", lambda: self.key_now("o")),
            ("Even out station loudness", self.onoff("level"), self.toggle("level", True, lambda v: setattr(e.chain, "level_on", v))),
            ("Static between stations", self.onoff("static"), self.toggle("static", True, lambda v: setattr(e, "static_on", v))),
            ("Auto-tune when the globe stops", self.onoff("autotune"), self.toggle("autotune", True)),
            ("New file for every song", self.onoff("split_songs"), self.toggle("split_songs", True)),
            ("Your tapes: play and export", "", self.open_tapes),
            ("Nerd mode", "", lambda: self.key_now("N")),
            ("Interesting facts", self.onoff("facts"), self.toggle("facts", True)),
            ("Weather from the station's town", self.onoff("weather"), self.toggle("weather", True)),
            ("Sleep timer", f"{SLEEPS[self.sleep_i]} min" if self.sleep_i else "off", lambda: self.set_sleep(SLEEPS[(self.sleep_i + 1) % len(SLEEPS)])),
            ("Update the station book", self.sync_state or (f"{self.cat.age_days:.0f} days old" if self.cat.age_days < 9999 else "never updated"), self.start_sync),
            ("Stage follows the kind of station", self.onoff("match_stage", False), self.toggle("match_stage", False)),
            ("Say hello with Shea at startup", self.onoff("splash"), self.toggle("splash", True)),
            ("Also list the Icecast directory", self.onoff("icecast", False), self.toggle("icecast", False)),
            ("Count my plays in the directory", self.onoff("clicks"), self.toggle("clicks", True)),
            ("Vote for this station", self.cur.name[:24] if self.cur and self.cur.src == "rb" else "", self.vote),
            ("For Shea", "", lambda: (self.menu.clear(), setattr(self, "overlay", "shea"))),
            ("Help", "", lambda: (self.menu.clear(), setattr(self, "overlay", "help"))),
            ("Quit", "", lambda: setattr(self, "running", False)),
        ]

    def hang(self, name):
        self.wall.name = self.cfg["wallpaper"] = name
        self.globe._img_key = None

    def wall_menu(self):
        def light():
            k = list(LIGHT)
            self.wall.light = self.cfg["wallpaper_light"] = k[(k.index(self.wall.light) + 1) % len(k)]
        here = self.wall.name
        return [("None", "on" if not here else "", lambda: self.hang(""))] + [(t, "on" if n == here else "", lambda n=n: self.hang(n)) for n, t in WALLS.items()] + [("How bright", self.wall.light, light)]

    def scene(self, n):
        self.fx_scene = list(SCENES).index(n)
        load_scene(self.eng.fx, n)

    def key_now(self, k):
        self.menu.clear()
        self.key(k)

    def dj_menu(self):
        d = self.dj

        def turn(attr, options):
            def act():
                setattr(d, attr, options[(options.index(getattr(d, attr)) + 1) % len(options)])
                self.cfg["dj_" + attr] = getattr(d, attr)
            return act

        def talk():
            d.talk = self.cfg["dj_talk"] = TALK[(TALK.index(d.talk) + 1) % len(TALK)]
        have = next((n for n, h, ok in engines() if h and ok), "recorded lines only")
        return [("In the booth", "on" if d.on else "off", self.toggle_dj), ("Announces", d.talk, talk), ("Speaks in", d.manner, turn("manner", MANNER)), ("Microphone", d.mic, turn("mic", MICS)),
                ("Personality", d.persona, self.next_persona), ("Her mind", self.cfg.get("mind_model", "on") if self.cfg.get("mind") else "her own lines", lambda: self.sub("Her mind", self.mind_menu)),
                ("Languages", "", lambda: self.sub("Languages", self.tongue_menu)),
                ("Uses the station's language", "on" if d.tongues else "off", lambda: (setattr(d, "tongues", not d.tongues), self.cfg.__setitem__("dj_tongues", d.tongues))),
                ("A word from Shea", "d", lambda: self.key("d")), ("The weather there", "W", self.say_weather), ("Voice", have, lambda: None),
                ("Fetch her voice", "one download", self.fetch_voice), ("Is this thing on?", "", lambda: d.clip("test") if d.on else self.toggle_dj())]

    def vote(self):
        if self.cur and self.cur.src == "rb":
            u = self.cur.uuid
            threading.Thread(target=lambda: self.q.put(("msg", self.cat.dir.vote(u) or "thanks")), daemon=True).start()
            self.menu.clear()

    def sub(self, title, build, at=0):
        self.menu.append([title, build, at])

    def menu_key(self, k):
        m = self.menu[-1]
        items = m[1]()
        if k in ("up", "down", "k", "j"):
            m[2] = (m[2] + (1 if k in ("down", "j") else -1)) % len(items)
            if m[0] in ("Theme", "Speaker", "Equalizer", "Stage", "Effects", "Globe style"):          # live preview
                items[m[2]][2]()
        elif k in ("pgup", "pgdn", "home", "end"):
            m[2] = max(0, min({"pgup": m[2] - 8, "pgdn": m[2] + 8, "home": 0, "end": 999}[k], len(items) - 1))
        elif k in ("enter", " ", "right"):
            if len(self.menu) > 1 and m[0] not in ("DJ Shea", "Tapes", "Tape", "Wallpaper", "Her mind", "Languages", "Send this song"):
                items[m[2]][2]()
                if self.menu:
                    self.menu.pop()
            else:
                items[m[2]][2]()
        elif k in ("esc", "left", "backspace", "q"):
            self.menu.pop()
        elif k == "C-c":
            self.running = False

    # ---- mouse ------------------------------------------------------------------------------------------------------------------
    def mouse(self, kind, y, x):
        L = self.lay
        if kind == "up" and self.holding:
            if time.monotonic() - self.holding > 0.4:                        # you held the button down: that was all you wanted to say
                self.booth.talk(False)
            self.holding = 0.0
        if kind == "up":
            d, self.drag = self.drag, None
            if d and d[0] == "globe" and not d[3]:                          # a click, not a drag
                g = L["stage"]
                p = self.globe.unproject(y - g[0], x - g[1], g[3], g[2])
                if p:
                    self.globe.fly(p[0], p[1], self.globe.zoom, 0.8)
                    self.spun = True
            return
        if self.menu:
            r = L.get("menu")
            if kind in ("wheelup", "wheeldown"):
                self.menu_key("up" if kind == "wheelup" else "down")
            elif kind == "down" and r:
                if r[0] <= y < r[0] + r[2] and r[1] <= x < r[1] + r[3]:
                    self.menu[-1][2] = min(r[4] + y - r[0], len(self.menu[-1][1]()) - 1)
                    self.menu_key("enter")
                else:
                    self.menu.clear()
            return
        if self.overlay == "fx" and self.fx_mouse(kind, y, x):
            return
        if self.overlay == "booth" and self.booth_mouse(kind, y, x):
            return
        if self.overlay and kind == "down" and self.overlay != "fx":
            self.overlay = self.prompt = ""
            return
        if self.drag and kind == "drag":
            d = self.drag
            if d[0] == "globe":
                if d[3] or abs(y - d[1]) + abs(x - d[2]) > 0:
                    g = L["stage"]
                    self.globe.drag((y - d[1]) * 4, (x - d[2]) * 2, self.globe.radius(g[3], g[2]))
                    self.spun = True
                    self.drag = ["globe", y, x, True]
            elif d[0] == "side":
                self.cfg["side"] = self.scr.w - x
            elif d[0] == "vol":
                self.set_volume(self.eng.volume + (d[1] - y + (x - d[2]) * 0.4) * 0.05)
                self.drag = ["vol", y, x, True]
            return
        b, s = L.get("browser"), L["stage"]
        if b and b[0] <= y < b[0] + b[2] and b[1] <= x < b[1] + b[3]:
            if kind in ("wheelup", "wheeldown"):
                return self.move(-3 if kind == "wheelup" else 3)
            if kind != "down":
                return
            if x == b[1]:
                self.drag = ["side", y, x, True]
                return
            self.focus = "list"
            for x0, x1, i in self.tab_hot:
                if y == b[0] + 1 and x0 <= x < x1:
                    return self.set_tab(i, keep=True)
            if y == b[0] + 2:
                return self.key("/")
            i = self.top[self.tab] + y - L["row0"]
            if 0 <= y - L["row0"] < L["rows"] and i < len(self.rows):
                again = self.sel[self.tab] == i                    # click to select, click again to play
                self.sel[self.tab] = i
                if again or self.tab in SHELF:
                    self.open_row()
            return
        if s[0] <= y < s[0] + s[2] and s[1] <= x < s[1] + s[3]:
            if kind == "down":
                self.focus = "stage"
            if self.stage == 0:
                if kind in ("wheelup", "wheeldown"):
                    self.globe.zoom_by(1.18 if kind == "wheelup" else 1 / 1.18)
                elif kind == "down":
                    self.globe.target = None
                    self.globe.vlat = self.globe.vlon = 0
                    self.drag = ["globe", y, x, False]
                return
            act = next((a for y0, x0, y1, x1, a in self.hot if y0 <= y <= y1 and x0 <= x <= x1), "")
            wheel = {"wheelup": 1, "wheeldown": -1}.get(kind, 0)
            if act == "vol":
                if wheel:
                    self.set_volume(self.eng.volume + 0.04 * wheel)
                elif kind == "down":
                    self.drag = ["vol", y, x, True]
            elif self.kiwi and self.stages[self.stage] == "Shortwave" and (wheel or act == "tune"):
                self.dial(wheel or 1)
            elif act == "tune" or (wheel and act in ("", "band")):
                x0, x1 = next(((h[1], h[3]) for h in self.hot if h[4] == "tune"), (x, x))
                self.step(wheel or (1 if x >= (x0 + x1) / 2 else -1))
            elif kind == "down" and act == "band" and self.band:
                x0, x1 = next((h[1], h[3]) for h in self.hot if h[4] == "band")
                n = min(len(self.band), 41)
                i = self.bi // 41 * 41 + int(round((x - x0) / max(x1 - x0, 1) * (n - 1)))
                self.step(min(i, len(self.band) - 1) - self.bi)
            elif kind == "down" and act:
                if act.startswith("preset-"):
                    self.preset(int(act[7:]))
                elif act == "rewind":
                    self.key(",")
                elif act == "tone":
                    self.key("t")
                elif act == "dj":
                    self.key("J")
                elif act == "scan":
                    self.key("s")
                elif act == "photo":
                    self.poke = "photo"
                else:
                    self.command(act)
            return
        d = L.get("deck")
        if d and d[0] <= y < d[0] + d[2]:
            if kind in ("wheelup", "wheeldown"):
                self.set_volume(self.eng.volume + (0.04 if kind == "wheelup" else -0.04))
            elif kind == "down":
                for x0, x1, n in L.get("presets", ()):
                    if y == d[0] + d[2] - 2 and x0 <= x < x1:
                        return self.preset(n)
                self.key(" ")

    # ---- one tick of the clock ------------------------------------------------------------------------------------------------------
    def tick(self):
        now = time.monotonic()
        self.dt = min(now - self.now, 0.2)
        self.now, self.t = now, now - self.t0
        self.fps_now += ((1 / self.dt if self.dt > 0 else 0) - self.fps_now) * 0.05
        self.drain()
        g, e = self.globe, self.eng
        g.auto = not self.on and self.stage == 0 and (self.focus == "stage" or self.full) and now - g.moved > 12 and not self.menu and self.tab == NEAR and self.cur is None
        g.step(self.dt)
        e.hunt = self.spun and g.moving and self.stage == 0 or now - getattr(self, "hunted", 0) < 0.12
        if self.hunting and self.tab == FIND and self.query.startswith("playing:") and now - self.hunt_at > 0.7:
            self.hunt_at = now
            self.set_tab(FIND, keep=True)
        if self.stage == 0 and (g.moving or g.auto) and now - self.near_at > 0.25 and (self.spun or g.auto):
            self.near_at = now
            self.near = self.cat.nearby(g.lat, g.lon, 200)
            if self.tab == NEAR:
                self.set_tab(NEAR)
        if self.spun and not g.moving and not self.drag and now - g.moved > 0.55:
            self.spun = False
            self.near = self.cat.nearby(g.lat, g.lon, 200)
            if self.tab == NEAR:
                self.set_tab(NEAR)
            if self.cfg.get("autotune", True) and self.near:
                s = self.near[0]
                if distance_km(g.lat, g.lon, s.lat, s.lon) < 1100 / max(g.zoom, 0.8):
                    if s is not self.cur or not self.on:
                        self.play(s, self.near, self.near[1:5], fly=False)
                else:
                    self.flash("only static out here", 2)
        if self.scan_at and now > self.scan_at and e.status == "playing" and not e.paused:
            self.scan_at = now + 10
            self.step(1)
        if self.sleep_at:
            left = self.sleep_at - now
            if left <= 0:
                e.turn_off()
                self.sleep_at, self.sleep_i = 0, 0
        n = len(self.band)
        goal = (self.bi % 41) / max(min(n - 1, 40), 1) if n > 1 else 0.5
        self.needle += (goal - self.needle) * min(self.dt * 5, 1)
        # meters
        self.left, self.right = e.level()
        raw = self.spec.bars(e.view(self.spec.sizes[0]).mean(axis=1), 128, center=True) if (self.left + self.right) > 1e-4 else np.zeros(128)
        up, dn = 1 - math.exp(-self.dt * 45), 1 - math.exp(-self.dt * 10)
        self.lvl += (raw - self.lvl) * np.where(raw > self.lvl, up, dn)
        self.cap = np.maximum(self.cap - self.dt * 0.35, self.lvl)
        self.bass = float(self.lvl[:42].mean())
        self.beat = max(self.beat - self.dt * 4, 0)
        if self.bass > self.bass_avg * 1.22 + 0.03 and self.beat < 0.3:
            self.beat = 1.0
        self.bass_avg += (self.bass - self.bass_avg) * min(self.dt * 2.5, 1)

    def levels(self, n):
        k = np.linspace(0, 127, n)
        return np.interp(k, np.arange(128), self.lvl), np.interp(k, np.arange(128), self.cap)

    # ---- drawing ------------------------------------------------------------------------------------------------------------------------
    def box(self, y, x, h, w, title="", right="", hot=False):
        c, s = self.c, self.scr
        b = c.curve & ~BOLD if hot else c.border
        s.put(y, x, "\u256d" + "\u2500" * (w - 2) + "\u256e", b)
        s.put(y + h - 1, x, "\u2570" + "\u2500" * (w - 2) + "\u256f", b)
        for r in range(1, h - 1):
            s.put(y + r, x, "\u2502", b)
            s.put(y + r, x + w - 1, "\u2502", b)
        if title:
            title = fit(title, w - 8, pad=False)
            s.put(y, x + 2, "\u2524", b)
            s.put(y, x + 3, title, c.title)
            s.put(y, x + 3 + text_width(title), "\u251c", b)
        if right and text_width(right) + text_width(title) + 12 < w:
            k = text_width(right)
            s.put(y, x + w - 4 - k, "\u2524", b)
            s.put(y, x + w - 3 - k, right, c.text)
            s.put(y, x + w - 3, "\u251c", b)

    def window(self, h, w, title, right=""):
        """A floating panel in the middle of the screen. Returns (y, x) of the inside."""
        h, w = min(h, self.scr.h - 2), min(w, self.scr.w - 2)
        y, x = (self.scr.h - h) // 2, (self.scr.w - w) // 2
        self.scr.fill(y, x, h, w, self.c.solid_bg)
        self.covered.append((y, x, h, w))
        self.box(y, x, h, w, title, right, hot=True)
        return y + 1, x + 2, h - 2, w - 4

    def draw_splash(self):
        cx = radios.RCtx()
        cx.t, cx.left = self.t, max(self.splash - self.now, 0)
        self.picture("splash", 0, 0, self.scr.h, self.scr.w, cx)

    def draw_shea(self):
        lines = textwrap.wrap(DEDICATION, 60)
        y, x, h, w = self.window(len(lines) + 4, 66, "For Shea", "")
        for i, t in enumerate(lines[:h - 2]):
            self.scr.put(y + 1 + i, x + (w - text_width(t)) // 2, t, self.c.text | BOLD)

    def fx_mouse(self, kind, y, x):
        """True when the pedalboard used the event."""
        if kind == "drag" and self.drag and self.drag[0] == "fx":
            d = (self.drag[1] - y) + (x - self.drag[2]) * 0.25
            if self.fx_sel == 0:
                g = list(self.eng.chain.gains)
                g[self.fx_knob] = max(-12, min(12, g[self.fx_knob] + (self.drag[1] - y) * 1.6))
                self.eng.chain.set_gains(g)
            else:
                f = self.eng.fx.fx[self.fx_sel - 1]
                key = f.PARAMS[self.fx_knob][0]
                f.set_norm(key, f.norm(key) + d * 0.06)
            self.drag = ["fx", y, x, True]
            return True
        hit = next((a for y0, x0, y1, x1, a in self.hot if y0 <= y <= y1 and x0 <= x <= x1), "")
        what, _, n = hit.partition("-")
        if what == "knob" and kind in ("down", "wheelup", "wheeldown"):
            self.fx_knob = int(n)
            if kind == "down":
                self.drag = ["fx", y, x, True]
            else:
                self.fx_key("up" if kind == "wheelup" else "down")
            return True
        if what in ("unit", "stomp") and kind == "down":
            self.fx_sel, self.fx_knob = int(n), 0
            if what == "stomp":
                self.fx_key("o")
            return True
        st = self.lay["stage"]
        return st[0] <= y < st[0] + st[2] and st[1] <= x < st[1] + st[3] and kind != "up"

    def draw(self):
        s, c = self.scr, self.c
        c.papered = bool(self.wall.name)
        s.clear(c.bg)
        self.pic, self.covered = None, []
        self._draw(s, c)
        wall = self.wall.hang(s, c, self.mode, getattr(self.term, "graphics", ""), self.covered)
        if hasattr(self.term, "picture"):
            self.term.picture(self.pic, wall)

    def _draw(self, s, c):
        W, H = s.w, s.h
        if self.splash and self.now < self.splash and W >= 30 and H >= 10:
            return self.draw_splash()
        if W < 50 or H < 16:
            s.put(0, 0, fit("SHEAradio needs at least 50x16", W), c.warn)
            return
        deck = 0 if self.full and self.stage and H < 34 else 8 if H >= 30 else 7
        body = H - 2 - deck
        side = 0
        if not self.full:
            side = max(36, min(int(self.cfg.get("side") or W * 0.36), W - 40, 90)) if W >= 90 else 0
        self.lay = {"side": side}
        if self.overlay == "nerd":
            if self.nerd is None:
                from .nerd import Nerd
                self.nerd = Nerd()
            self.nerd.col.active.set()
            self.lay["stage"], self.hot = (1, 0, 0, 0), []
            self.nerd.draw(self, 1, 0, body, W)
        elif W < 90 and not self.full and self.focus == "list" and self.overlay != "fx":              # small terminals show one thing at a time
            self.lay["stage"] = (1, 0, 0, 0)
            self.draw_browser(1, 0, body, W)
        else:
            self.draw_stage(1, 0, body, W - side)
            if side:
                self.draw_browser(1, W - side, body, side)
        if deck:
            self.draw_deck(1 + body, 0, deck, W)
        self.draw_header()
        self.draw_footer()
        if self.nerd and self.overlay != "nerd":
            self.nerd.col.active.clear()
        if self.overlay not in ("", "fx", "nerd"):
            getattr(self, "draw_" + self.overlay)()
        if self.menu:
            self.draw_menu()

    def draw_header(self):
        s, c, e = self.scr, self.c, self.eng
        s.put(0, 1, "SHEAradio", c.curve)
        s.put(0, 13, f"v{__version__}", c.dim)
        n = f"{len(self.cat.stations):,} stations"
        s.put(0, 21, n, c.text)
        if self.hunting:
            s.put(0, 23 + len(n), f"asked {self.asked} of {self.asking}" + (f", found {self.found}" if self.hunting != "peek" else ""), c.accent)
        elif self.sync_state:
            s.put(0, 23 + len(n), "/-\\|"[int(self.t * 6) % 4] + " updating: " + fit(self.sync_state, 40, pad=False), c.accent)
        chips = [(f"{self.fps_now:.0f}fps", c.dim), (e.sink_name or "...", c.warn if e.sink_error else c.dim), (datetime.now(timezone.utc).strftime("%H:%M UTC"), c.text)]
        if e.muted:
            chips.append(("MUTE", c.warn))
        if self.scan_at:
            chips.append(("SCAN", c.accent))
        if self.dj.on:
            chips.append(("DJ" if e.talking < .01 else "DJ on air", c.warn if e.talking > .01 else c.accent))
        if e.fx.any_on():
            chips.append(("FX off" if e.fx.bypass else "FX", c.accent))
        if e.mix:
            chips.append(("\u25cf TAPE", c.warn))
        if self.sleep_at:
            chips.append((f"sleep {max(int((self.sleep_at - self.now) / 60) + 1, 1)}m", c.accent))
        if e.rec:
            m = int(time.time() - e.rec.start)
            chips.append((("\u25cf " if self.t % 1 < 0.6 else "  ") + f"REC {m // 60}:{m % 60:02d} {e.rec.bytes / 1e6:.1f}MB", c.warn))
        x = s.w - 1
        lim = 24 + len(n) + (54 if self.sync_state else 0)
        for text, a in chips:
            x -= len(text) + 2
            if x < lim:
                break
            s.put(0, x, text, a)

    def draw_footer(self):
        s, c = self.scr, self.c
        y = s.h - 1
        if self.prompt == "hunt":
            s.put(y, 1, "Hunt the airwaves for: ", c.accent)
            s.put(y, 24, self.ptext + "\u2588", c.text)
            return
        if self.prompt == "place":
            s.put(y, 1, "Go to: ", c.accent)
            s.put(y, 8, self.ptext + "\u2588", c.text)
            if s.w > 90:
                s.put(y, max(14 + text_width(self.ptext), 40), "a city, a country, 'paris, us' or 64.1, -21.9", c.dim)
            return
        if self.eng.voice and self.dj.said:
            s.put(y, 1, fit('Shea: "' + self.dj.said + '"', s.w - 2, pad=False), c.text | BOLD)
            return
        if self.now < self.msg_until:
            s.put(y, 1, fit(self.msg, s.w - 2, pad=False), c.accent)
            return
        if self.eng.sink_error and int(self.t / 6) % 2:
            s.put(y, 1, fit(f"no sound output ({self.eng.sink_error}); trying again", s.w - 2, pad=False), c.warn)
            return
        if self.focus == "list" and not self.full:
            keys = (("Enter", "play"), ("Left/Right", "shelf"), ("/", "search"), ("*", "favorite"), ("Tab", "globe"), ("Space", "pause"), ("r", "random"), ("v", "stage"), ("Esc", "menu"), ("?", "help"))
        elif self.stage == 0:
            keys = (("Arrows", "spin"), ("[ ]", "zoom"), ("Enter", "play"), ("g", "go to"), ("/", "search"), ("r", "random"), ("D", "dawn"), ("G", "style"), ("v", "stages"), ("Tab", "list"), ("Esc", "menu"), ("?", "help"))
        elif self.kiwi and self.stages[self.stage] == "Shortwave":
            keys = (("Left/Right", "tune the receiver"), ("Shift", "faster"), ("M", "mode"), ("g", "type a frequency, 7200 lsb"), ("n/p", "next spot"), ("w", "globe"), ("Esc", "menu"))
        else:
            keys = (("Left/Right", "tune"), ("Up/Down", "volume"), ("1-9", "presets"), ("s", "scan"), ("t", "speaker"), ("x", "effects"), ("J", "DJ Shea"), ("I", "picture"), ("v", "next stage"), ("w", "globe"), ("f", "full"), ("Esc", "menu"), ("?", "help"))
        x = 1
        for k, t in keys:
            if x + len(k) + len(t) + 3 > s.w:
                break
            s.put(y, x, k, c.curve)
            s.put(y, x + len(k) + 1, t, c.dim)
            x += len(k) + len(t) + 3

    def draw_stage(self, y, x, h, w):
        s, c = self.scr, self.c
        name = self.stages[self.stage]
        self.hot = []
        hot = self.focus == "stage" and not self.full
        iy, ix, ih, iw = y + 1, x + 1, h - 2, w - 2
        self.lay["stage"] = (iy, ix, ih, iw)
        if ih < 3:
            return
        if self.overlay == "fx":
            cx = radios.RCtx()
            cx.t, cx.rack = self.t, self.rack_state()
            if iw < 40 or ih < 14:
                s.put(iy + ih // 2, ix + 1, fit("the pedalboard needs a bigger window", iw - 2), c.dim)
            else:
                self.hot = self.picture("rack", iy, ix, ih, iw, cx)
            return self.box(y, x, h, w, "Effects pedalboard", "x closes", True)
        if self.stage == 0:
            g = self.globe
            cc = self.world.country_at(g.lat, g.lon)
            pick = -1
            if self.focus == "list" and self.rows and self.tab in (FIND, FAVS, PAST):
                pick = self.rows[self.sel[self.tab]].i
            hi = cc
            if self.focus == "list" and self.tab == LANDS and self.rows:
                hi = self.rows[self.sel[LANDS]][2][3:]
            g.draw(s, iy, ix, ih, iw, c, self.t, self.cur.i if self.on else -1, pick, hi, labels=True, name=self.cur.name if self.on else "")
            where = self.world.countries.get(cc, "") if cc else "open water"
            if g.zoom > 2.5 and cc:
                k = self.world.nearest_city(g.lat, g.lon)
                where = k.name + ", " + self.world.countries.get(k.cc, where)
            self.box(y, x, h, w, ("Globe  " if g.style == "Map" else g.style + "  ") + where, "", hot)
            spot = f" {abs(g.lat):05.2f}\u00b0 {'N' if g.lat >= 0 else 'S'}   {abs(g.lon):06.2f}\u00b0 {'E' if g.lon >= 0 else 'W'} "
            if iw > len(spot) + 34:                                              # where the cross is, on a little brass plate
                k = x + w - 3 - len(spot)
                s.put(y, k - 8, f" x{g.zoom:.1f} ".rjust(7), c.dim)
                s.put(y, k, spot, c.accent, mix(c.solid_bg, c.accent, 0.20))
            if self.near and ih > 12 and not self.typing:                      # what is under the cross right now
                n = self.near[0]
                d = float(distance_km(g.lat, g.lon, n.lat, n.lon))
                if d < 1100 / max(g.zoom, 0.8):
                    t = fit(f" {n.name}  {self.place(n)} ", iw - 4, pad=False)
                    s.put(iy + ih - 1, ix + (iw - text_width(t)) // 2, t, c.text | BOLD, mix(c.solid_bg, c.accent, 0.25))
            return
        cu, e = self.cur, self.eng
        if (iw < 40 or ih < 11) and self.stage <= len(self.radios) or iw < 12 or ih < 4:
            s.put(iy + ih // 2, ix + 1, fit("this one needs a bigger window", iw - 2), c.dim)
        elif self.stage <= len(self.radios):
            cx = radios.RCtx()
            cx.station = cu
            cx.t, cx.dt, cx.lvl = self.t, self.dt, self.lvl.astype(np.float32)
            cx.left, cx.right, cx.bass, cx.beat = self.left, self.right, self.bass, self.beat
            cx.mid, cx.high = float(self.lvl[42:98].mean()), float(self.lvl[98:].mean())
            cx.volume, cx.muted, cx.dial, cx.noise = e.volume, e.muted, self.needle, e.noise
            cx.on, cx.speaker = self.on, e.chain.speaker
            cx.freq = f"{87.5 + self.needle * 20.5:.2f}"
            cx.stereo = e.view(2048) if name in ("Laboratory",) else None
            rep = self.report() if self.on else None
            cx.sky, cx.temp = (rep.code, rep.short) if rep else (-1, "")
            cx.talking = e.talking
            cx.presets = [q.name if q else "" for q in (self.cat.preset(j) for j in range(1, 10))]
            if self.kiwi:
                cx.tuned = (self.kiwi.khz, self.kiwi.mode, self.kiwi.dbm)
                cx.freq = f"{self.kiwi.khz / 1000:.3f}"
            if cu:
                lt = self.world.local_time(cu.tz)
                cx.local, cx.clock = lt, lt.strftime("%H:%M")
                cx.name, cx.title, cx.place, cx.quality = cu.name, e.title, self.place(cu), cu.quality
                if cu.lat is not None:
                    cx.sun = float(sun_altitude(cu.lat, cu.lon))
                near = self.world.by_name.get(norm(cu.city), []) if cu.city else []
                cx.pop = max((k.pop for k in near if k.cc == cu.cc), default=0)
                cx.preset_on = next((k for k, v in self.cat.presets.items() if v == cu.uuid), -1)
            self.hot = self.picture(self.stage - 1, iy, ix, ih, iw, cx)
        else:
            v = self.stage - 1 - len(self.radios)
            lv, cp = self.levels(iw * 2)
            ctx = visuals.Ctx(s.put, c, iy, ix, iw, ih, lv, self.t, self.dt, 48000, e.view(8192).mean(axis=1), e.view(2048))
            if v == 0:
                visuals.draw_bars(ctx, "braille", lv, cp)
            else:
                self.visuals[v - 1].draw(ctx)
        self.box(y, x, h, w, name, "speaker: " + e.chain.speaker, hot)

    def draw_browser(self, y, x, h, w):
        s, c, t = self.scr, self.c, self.tab
        hot = self.focus == "list"
        self.lay["browser"] = (y, x, h, w)
        n = len(self.rows)
        self.box(y, x, h, w, "Stations", f"{self.sel[t] + 1:,} of {n:,}" if n else "none", hot)
        iw, self.tab_hot = w - 2, []
        px = x + 1
        i0 = 0
        while i0 < t and sum(len(k) + 1 for k in TABS[i0:min(t + 2, len(TABS))]) > iw - 2:       # slide so the open shelf is in view
            i0 += 1
        if i0:
            s.put(y + 1, px, "\u2039", c.curve)
            self.tab_hot.append((px, px + 1, i0 - 1))
            px += 1
        for i in range(i0, len(TABS)):
            k = TABS[i]
            if px + len(k) >= x + w - 1:
                s.put(y + 1, x + w - 2, "\u203a", c.curve)
                self.tab_hot.append((x + w - 2, x + w - 1, i))
                break
            s.put(y + 1, px, k, (c.curve if i == t else c.dim), c.sel if i == t else None)
            self.tab_hot.append((px, px + len(k) + 1, i))
            px += len(k) + 1
        if t == FIND or self.typing:
            s.put(y + 2, x + 1, "/", c.accent)
            q = self.query + ("\u2588" if self.typing and self.t % 1 < 0.6 else "")
            s.put(y + 2, x + 3, fit(q or "jazz country:japan br:>=192 -news", iw - 4), c.text if self.query or self.typing else c.faint)
        else:
            hint = {NEAR: "what the globe is pointing at", LANDS: "every country with a radio", TOWNS: "cities by how much is on the air", GENRE: "shelves first, then #tags", MOODS: "for the hour and the decade",
                    LANGS: "what they speak on air", AIR: "scanners, hams, whales, weather, spies", CHARTS: "ways to be surprised",
                    FAVS: "press * on a station to keep it", PAST: "where you have been", SONGS: "Enter bookmarks a song"}[t]
            s.put(y + 2, x + 1, fit(hint, iw), c.faint)
        rows = h - 4
        self.lay["row0"], self.lay["rows"] = y + 3, rows
        self.top[t] = max(min(self.top[t], self.sel[t]), self.sel[t] - rows + 1, 0)
        if not n and t == FIND and self.query:
            s.put(y + 4, x + 2, "nothing on this frequency", c.dim)
        for r in range(min(rows, n - self.top[t])):
            i = self.top[t] + r
            row, yy = self.rows[i], y + 3 + r
            on = i == self.sel[t]
            bg = (c.sel if hot else mix(c.solid_bg, c.accent, 0.14)) if on else None
            if on:
                s.put(yy, x + 1, " " * iw, c.text, bg)
            if t in SHELF:
                s.put(yy, x + 2, fit(row[0], iw - 12), c.text if not on else c.text | BOLD, bg)
                if not row[1]:
                    continue
                bar = int(min(math.log10(row[1] + 1) / 4, 1) * 5)
                s.put(yy, x + w - 10, f"{row[1]:>6,}", c.dim, bg)
                s.put(yy, x + w - 3, "\u2581\u2582\u2583\u2585\u2587"[max(bar - 1, 0)], c.at(bar / 5), bg)
                continue
            if t == SONGS:
                s.put(yy, x + 1, "*" if row[4] else " ", c.accent, bg)
                s.put(yy, x + 2, datetime.fromtimestamp(row[1]).strftime("%H:%M "), c.dim, bg)
                s.put(yy, x + 8, fit(row[3], iw - 8), c.text, bg)
                continue
            playing = row is self.cur and self.on
            dead = row.uuid in self.cat.dead
            mark = "\u25b8" if playing else "*" if row.uuid in self.cat.favs else "x" if dead else " "
            s.put(yy, x + 1, mark, c.accent, bg)
            right = f"{row.bitrate:>4}" if row.bitrate else "    "
            mid = (row.city or row.state or self.world.countries.get(row.cc, "")) if iw > 40 else ""
            mw = min(max(iw // 3, 10), 18) if mid or iw > 40 else 0
            song = self.cat.now.get(row.uuid)
            if song and time.time() - song[1] < 900:
                mid, mw = song[0] or "no title", max(iw // 2, mw)
            nm = iw - 3 - 4 - 3 - mw
            s.put(yy, x + 3, fit(row.name, nm), c.accent if playing else c.faint if dead else c.text | (BOLD if on else 0), bg)
            if mw:
                s.put(yy, x + 3 + nm + 1, fit(mid, mw - 2), c.at(0.8) if song and song[0] else c.dim, bg)
            s.put(yy, x + w - 9, row.cc, mix(c.dim, c.curve, 0.5), bg)
            s.put(yy, x + w - 6, right, c.dim, bg)
        if n > rows > 2:                                                           # scroll bar
            k = int(self.top[t] / max(n - rows, 1) * (rows - 1))
            s.put(y + 3 + k, x + w - 1, "\u2503", c.curve)

    def draw_deck(self, y, x, h, w):
        s, c, e, cu = self.scr, self.c, self.eng, self.cur
        self.lay["deck"] = (y, x, h, w)
        k = int(round(e.volume * 12))
        vol = "vol " + "\u25ae" * k + "\u25af" * (12 - k) + (" mute" if e.muted else f" {e.volume * 100:3.0f}%")
        state = {"off": "off", "tuning": "tuning", "playing": "on the air", "buffering": "buffering", "reconnecting": "reconnecting", "failed": "no signal"}[e.status]
        if e.paused:
            state = "paused"
        self.box(y, x, h, w, "Now playing  " + state, vol)
        ih, left = h - 2, x + 2
        if self.stage and w > 70:                                                    # a little globe, so you know where you are
            gw = ih * 2 + 2
            m = Globe.__new__(Globe)
            m.__dict__.update(self.globe.__dict__)
            m.style = "Map" if m.style == "Snow globe" else m.style
            m.zoom, m._grid_key, m._img_key = 1.0, getattr(self, "_mk", (None, None))[0], None
            m._grid = getattr(self, "_mg", None)
            m.draw(s, y + 1, x + 1, ih, gw, c, self.t, cu.i if cu and self.on else -1, stars=False, cross=False, labels=False, dots=False)
            self._mk, self._mg = (m._grid_key, None), m._grid
            left = x + gw + 2
        facts = w >= 118 and self.cfg.get("facts", True)
        sw = int(w * (0.30 if facts else 0.36)) if w > 76 else 0
        fw = min(max(int(w * 0.23), 28), 46) if facts else 0
        tw = w - (left - x) - sw - fw - 3
        if fw:
            fx = x + w - 1 - sw - fw
            for r in range(ih):
                s.put(y + 1 + r, fx, "\u2502", c.faint)
            s.put(y + 1, fx + 2, "Did you know?", c.curve)
            fact = self.reel.get(self.t, cu if self.on else None, self.by_land)
            rows = textwrap.wrap(fact, fw - 4)
            for i, ln in enumerate(rows[: ih - 1]):
                s.put(y + 2 + i, fx + 2, ln + ("..." if i == ih - 2 and len(rows) > ih - 1 else ""), c.text)
            tw -= 1
        if cu is None:
            s.put(y + 1, left, fit("The whole world is on the air. Where to?", tw), c.text | BOLD)
            for i, ln in enumerate(("Spin the globe and stop anywhere to listen.", "Or press r for a random station, / to search,", "D for wherever it is morning right now.")[: ih - 2]):
                s.put(y + 2 + i, left, fit(ln, tw), c.dim)
        else:
            fav = "* " if cu.uuid in self.cat.favs else ""
            s.put(y + 1, left, fit(fav + cu.name, tw), c.accent)
            title = e.title if e.status != "failed" else e.error
            tt = title or {"tuning": "searching for the signal...", "failed": e.error}.get(e.status, "")
            if text_width(tt) > tw - 1:                                               # marquee
                loop = tt + "   ~   "
                k = int(self.t * 5) % len(loop)
                tt = (loop + loop)[k:k + tw]
            s.put(y + 2, left, fit(tt, tw), c.text | BOLD if e.status != "failed" else c.warn)
            lt = self.world.local_time(cu.tz)
            alt = float(sun_altitude(cu.lat, cu.lon)) if cu.lat is not None else 0
            sky = "" if cu.lat is None else "daylight" if alt > 6 else "golden hour" if alt > -1 else "twilight" if alt > -12 else "night"
            rep = self.report() if self.on else None
            wx = f", {rep.short}" if rep else ""
            s.put(y + 3, left, fit(f"{self.place(cu)}   {lt.strftime('%a %H:%M')}{', ' + sky if sky else ''}{wx}" if cu.src != "tape" else "your own recording", tw), c.curve & ~BOLD)
            if ih >= 6:
                s.put(y + 4, left, fit(cu.tags.replace(",", ", ") or cu.lang or "no tags", tw), c.dim)
            yy = y + (5 if ih >= 6 else 4)
            behind = e.behind if self.on else 0
            tail = "LIVE" if behind < 0.6 else f"-{int(behind) // 60}:{int(behind) % 60:02d}"
            bw = max(min(tw - 34, 24), 6)
            buf = min(e.buffered / (e.cap * 0.75 / 48000), 1) if self.on else 0
            head = max(buf - behind / (e.cap * 0.75 / 48000), 0)
            s.put(yy, left, cu.quality, c.text)
            bx = left + 12
            for q in range(bw):
                f = (q + 0.5) / bw
                s.put(yy, bx + q, "\u2501", c.at(0.35 + 0.6 * f) if f <= head else c.dim if f <= buf else c.faint)
            s.put(yy, bx + bw + 1, tail, c.ok if tail == "LIVE" and self.on else c.warn if self.on else c.faint)
            kb = e.tuner.rate_kbps if e.tuner else 0
            if tw > bw + 32 and kb:
                s.put(yy, bx + bw + 8, f"{kb:.0f} kb/s in", c.dim)
        pr = []                                                                        # preset buttons along the bottom
        px = left
        for i in range(1, 10):
            p = self.cat.preset(i)
            lab = fit(p.name, 11, pad=False) if p else "--"
            cell = f"{i} {lab}"
            if px + text_width(cell) + 1 > left + tw:
                break
            on = p is not None and p is cu and self.on
            s.put(y + h - 2, px, str(i), c.curve)
            s.put(y + h - 2, px + 2, lab, c.accent if on else c.text if p else c.faint)
            pr.append((px, px + text_width(cell) + 1, i))
            px += text_width(cell) + 2
        self.lay["presets"] = pr
        if sw:
            lv, cp = self.levels(sw * 2)
            visuals.draw_bars(visuals.Ctx(s.put, c, y + 1, x + w - 1 - sw, sw, ih, lv, self.t, self.dt, 48000, None, None), "braille", lv, cp)

    # ---- overlays -----------------------------------------------------------------------------------------------------------------------------
    def draw_menu(self):
        s, c = self.scr, self.c
        title, build, at = self.menu[-1]
        items = build()
        w = min(max(max(text_width(a) + text_width(b) for a, b, _ in items) + 8, 34), s.w - 4)
        y, x, h, iw = self.window(len(items) + 2, w, title)
        top = max(0, min(at - h // 2, len(items) - h))
        self.lay["menu"] = (y, x - 1, h, iw + 2, top)
        for r in range(min(h, len(items))):
            a, b, _ = items[top + r]
            on = top + r == at
            bg = c.sel if on else None
            if on:
                s.put(y + r, x - 1, " " * (iw + 2), c.text, bg)
            s.put(y + r, x, fit(a, iw), c.text | (BOLD if on else 0), bg)
            if b:
                b = fit(b, max(iw - text_width(a) - 2, 6), pad=False)
                s.put(y + r, x + iw - text_width(b), b, c.accent if on else c.dim, bg)

    def draw_help(self):
        s, c = self.scr, self.c
        cols = 2 if s.w >= 104 else 1
        per = math.ceil(len(HELP) / cols)
        y, x, h, w = self.window(per + 2, 50 * cols + 4, "Help", "any key closes")
        for i, (k, t) in enumerate(HELP):
            r, q = i % per, i // per
            if r >= h:
                continue
            if not t:
                s.put(y + r, x + q * 50, k, c.accent)
            else:
                s.put(y + r, x + q * 50, k, c.curve)
                s.put(y + r, x + q * 50 + 12, fit(t, 37, pad=False), c.text)

    def draw_info(self):
        s, c, e, cu = self.scr, self.c, self.eng, self.cur
        if cu is None:
            rows = [("Station", "nothing tuned")]
        else:
            t, info = e.tuner, (e.tuner.info if e.tuner else {})
            icy = info.get("icy", {})
            rows = [("Station", cu.name), ("Playing", e.title or "-"), ("Place", self.place(cu)),
                    ("Position", (f"{cu.lat:.3f}, {cu.lon:.3f}  ({PLACED[cu.placed]})" if cu.lat is not None else "unknown")),
                    ("Language", cu.lang or "-"), ("Tags", cu.tags or "-"), ("Homepage", cu.homepage or "-"), ("Listed as", f"{cu.quality}, {cu.votes:,} votes, {cu.clicks:,} plays a day, trend {cu.trend:+d}"), None,
                    ("Stream", info.get("address") or cu.url), ("Server", info.get("server") or "-"), ("Format", info.get("type") or "-"),
                    ("Says it is", ", ".join(icy.get(k, "") for k in ("icy-name", "icy-genre", "icy-br") if icy.get(k)) or "-"),
                    ("Receiving", f"{t.rate_kbps:.0f} kb/s, {t.bytes / 1e6:.1f} MB so far" if t and t.raw else "-"),
                    ("Buffer", f"{e.buffered:.0f} s kept, {e.behind:.1f} s behind live, {e.underruns} dropouts"),
                    ("Output", f"{e.sink_name}, engine load {e.load * 100:.0f}%, leveler {20 * math.log10(max(e.chain.agc, 1e-3)):+.1f} dB"),
                    ("Screen", f"{s.w}x{s.h} {s.color}, {self.fps_now:.0f} fps, {self.sent / 1024:.0f} KB per frame"), ("Station book", str(self.cat.path))]
        y, x, h, w = self.window(len(rows) + 2, 92, "Station details", "any key closes")
        for i, r in enumerate(rows[:h]):
            if r:
                s.put(y + i, x, r[0], c.curve)
                s.put(y + i, x + 14, fit(r[1], w - 14, pad=False), c.text)

    # ---- main loop --------------------------------------------------------------------------------------------------------------------------------
    def save(self):
        self.cfg.update(theme=self.c.theme, theme_background=self.c.use_bg, stage=self.stages[self.stage], volume=round(self.eng.volume, 3), speaker=self.eng.chain.speaker,
                        eq=self.eng.chain.gains, fx=self.eng.fx.state(), view=[round(self.globe.lat, 2), round(((self.globe.lon + 180) % 360) - 180, 2)], last=self.cur.uuid if self.cur else "", globe=self.globe.style)
        config.save(self.cfg)

    def handle(self, ev):
        if self.splash and self.now < self.splash:
            self.splash = 0.0
            if ev[0] == "mouse" or ev[1] in ("esc", "enter", " "):
                return
        if ev[0] == "key":
            self.key(ev[1])
        elif ev[0] == "text":
            for ch in ev[1]:
                if self.typing or self.prompt and self.prompt != "preset":
                    self.key(ch)
        else:
            self.mouse(ev[1], ev[2], ev[3])

    def loop(self):
        nxt = time.monotonic()
        while self.running:
            self.term.sync_size()
            self.tick()
            self.draw()
            self.sent = self.term.draw()
            nxt = max(nxt + 1 / self.fps, time.monotonic() + 0.002)
            while self.running:
                left = nxt - time.monotonic()
                for ev in self.term.poll(max(left, 0)):
                    self.handle(ev)
                if left <= 0:
                    break

    def close(self):
        self.hunt_stop.set()
        self.sync_stop.set()
        if self.remote:
            self.remote.close()
        for q in (self.painter, self.spare):
            if q:
                q.close()
        if self.booth:
            self.booth.close()
        self.wall.drop()
        if self.nerd:
            self.nerd.close()
        self.save()
