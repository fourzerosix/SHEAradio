"""shearadio --selftest: proves the important parts work on this machine, offline, in a few seconds."""
from __future__ import annotations

import tempfile
import time

import numpy as np


def run() -> int:
    from .audio import find_ffmpeg
    from .catalog import Catalog
    from .dsp import RATE, SPEAKER_ORDER, Chain, Spectrum
    from .engine import Engine
    from .geo import World, sun_position
    from .stream import ok_url, parse_playlist
    from .term import Parser, Screen
    from .ui import App

    fails = 0

    def check(name, ok, note=""):
        nonlocal fails
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + note if note else ''}")

    w = World()
    check("map", w.country_at(38.6, -90.2) == "US" and w.country_at(-15, -120) == "", f"{len(w.codes) - 1} countries, {len(w.cities):,} cities")
    check("places", w.find_place("tokyo")[0] == "Tokyo, Japan" and w.locate("DE", "Bavaria", "x", "k")[2].name == "Munich")
    check("sun", abs(sun_position(0)[0] + 23) < 0.6)
    with tempfile.TemporaryDirectory() as d:
        c = Catalog(w, d + "/s.db", starter=False)
        c.fill_demo(1200)
        check("catalog", len(c.search("country:japan")) > 0 and all(s.cc == "JP" for s in c.search("country:japan")), f"{len(c.stations):,} stations")
        check("playlists", parse_playlist("[playlist]\nFile1=http://a/b", "http://x/") == ["http://a/b"] and not ok_url("file:///etc/passwd"))
        t = np.arange(RATE) / RATE
        tone = (0.3 * np.sin(2 * np.pi * 1000 * t)).astype(np.float32)
        bars = Spectrum().bars(tone, 60)
        check("analyzer", abs(np.geomspace(35, 17000, 61)[bars.argmax()] - 1000) < 120)
        good = True
        for sp in SPEAKER_ORDER:
            ch = Chain()
            ch.set_speaker(sp)
            y = ch.process(np.stack((tone, tone), 1)[:8192])
            good &= bool(np.isfinite(y).all() and np.abs(y).max() > 0.01)
        check("speakers", good, ", ".join(SPEAKER_ORDER))
        p = Parser()
        p.feed(b"\x1b[A\x1b[<0;5;6Mq")
        check("keyboard and mouse", p.events() == [("key", "up"), ("mouse", "down", 5, 4), ("key", "q")])
        e = Engine("none", dvr_seconds=20)
        e.start()

        class Fake:
            screen = Screen(140, 42)

        app = App(Fake, e, c, {"remote": False, "splash": False}, sync=False)
        app.play(c.stations[0])
        end = time.time() + 6
        while time.time() < end and not (e.status == "playing" and e.level()[0] > 0.01):
            time.sleep(0.05)
        check("receiver", e.status == "playing" and e.level()[0] > 0.01, e.title)
        from .effects import SCENES, load_scene
        good = True
        for n in SCENES:
            load_scene(e.fx, n)
            time.sleep(0.12)
            good &= bool(np.isfinite(e.tap).all())
        load_scene(e.fx, "Clean")
        check("effects", good, f"{len(e.fx.fx)} units, {len(SCENES)} scenes")
        ok, slow = True, 0.0
        for i, name in enumerate(app.stages):
            app.set_stage(i)
            try:
                for _ in range(3):
                    t0 = time.perf_counter()
                    app.tick()
                    app.draw()
                    n = len(Fake.screen.flush())
                    slow = max(slow, time.perf_counter() - t0)
                    ok &= n >= 0
            except Exception as ex:  # noqa: BLE001
                ok = False
                print(f"      {name}: {type(ex).__name__}: {ex}")
        check("stages", ok, f"{len(app.stages)} drawn, slowest frame {slow * 1000:.0f} ms")
        e.shutdown()
        c.db.close()
    from .dj import CLIPS, DATA, engines
    v = [n for n, have, ready in engines() if have and ready]
    check("DJ Shea", all((DATA / "dj" / f"{n}.mp3").exists() for n in CLIPS), "voice: " + (v[0] if v else "recorded lines"))
    ff = find_ffmpeg()
    print(f"{'PASS' if ff else 'NOTE'}  ffmpeg  {ff or 'not found: needed for real stations, see --doctor'}")
    print("all good" if not fails else f"{fails} problem(s)")
    return 1 if fails else 0
