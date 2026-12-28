#!/usr/bin/env python3
"""Regenerate the README pictures in assets/images from the demo planet. Needs Pillow and DejaVu Sans Mono."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("SHEA_SS", "8")
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from shot import render  # noqa: E402

from shearadio.catalog import Catalog  # noqa: E402
from shearadio.engine import Engine  # noqa: E402
from shearadio.geo import World  # noqa: E402
from shearadio.term import Screen  # noqa: E402
from shearadio.ui import App  # noqa: E402
from shearadio.weather import Report  # noqa: E402

OUT = ROOT / "assets" / "images"


def main():
    only = sys.argv[1:]
    with tempfile.TemporaryDirectory() as d:
        cat = Catalog(World(), d + "/s.db", starter=False)
        cat.fill_demo(14000)
        e = Engine("none")
        e.start()

        class Term:
            screen = Screen(150, 44)
        a = App(Term, e, cat, {"remote": False, "splash": False}, sync=False)

        def shot(name, secs=2.5):
            end = time.time() + secs
            while time.time() < end:
                a.tick()
                a.draw()
                time.sleep(0.015)
            a.msg_until, a.scr.image = 0, None
            a.draw()
            if not only or name in only:
                render(a.scr, OUT / f"screenshot-{name}.png")
                print(name)

        def weather(w):
            r = Report({"current": {"weather_code": w[0], "temperature_2m": w[1]}}, a.cur.cc) if w else None
            a.report = lambda wait=False: r

        def go(place, theme=None, stage=None):
            p = cat.world.find_place(place)
            near = cat.nearby(p[1], p[2], 200)
            a.near = near
            a.set_tab(0)
            a.focus = "stage"
            a.play(near[0], near)
            a.globe.fly(p[1], p[2], 2.2, 0.1)
            if theme:
                a.c.set_theme(theme)
            if stage:
                a.set_stage(a.stages.index(stage))

        a.mode = "pixels"
        for i, p in enumerate(("berlin", "lagos", "osaka", "denver", "sao paulo", "mumbai", "dublin", "seoul", "cairo"), 1):
            q = cat.world.find_place(p)
            cat.set_preset(i, cat.nearby(q[1], q[2], 1)[0])
        go("lisbon", "shea", "Globe")
        a.globe.fly(34, -18, 1.0, 0.1)
        shot("globe", 4)
        go("milan", "planet")
        a.globe.fly(46, 9, 6, 0.1)
        shot("europe", 4)
        for name, stage, place, theme, n in (("shea", "Shea", "helena, us", "shea", 3), ("satellite", "Satellite", "nairobi", "shea", 1), ("city", "City walk", "tokyo", "synthwave", 6),
                                             ("trail", "Shea's trail", "anchorage", "northern-lights", 2), ("campfire", "Campfire", "missoula, us", "golden-hour", 4), ("jukebox", "Jukebox", "memphis, us", "recliner", 3),
                                             ("tower", "Radio tower", "bogota", "route-66", 5), ("onair", "On air", "new york", "tube-amp", 7), ("scanner", "Scanner", "chicago", "vfd", 4),
                                             ("deepsea", "Deep sea", "seattle", "ocean", 2), ("dash", "Car dash", "denver", "shea", 17), ("cathedral", "Cathedral", "vienna", "tube-amp", 22),
                                             ("boombox", "Boombox", "los angeles", "synthwave", 12), ("shortwave", "Shortwave", "reykjavik", "vfd", 8), ("lab", "Laboratory", "prague", "laboratory", 5),
                                             ("vinyl", "Vinyl", "havana", "gold", 3)):
            go(place, theme, stage)
            a.step(n)
            fake = {"satellite": (0, 24.0), "city": (61, 9.0), "trail": (71, -14.0), "dash": (73, -3.0), "tower": (2, 17.0), "campfire": (0, 4.0)}.get(name)
            weather(fake)
            if name == "onair":
                a.dj.said = "Take a breath, honey. Let it out slow. Here's The Porch Lights, with Copper Highway."
                e.say(__import__("numpy").random.default_rng(1).normal(0, .1, 48000 * 30).astype("float32"))
            shot(name, 4)
            e.voice.clear()
        go("tokyo", "shea", "Globe")
        a.query, a.focus = "mood:\"rainy day\" br:>=128", "list"
        a.set_tab(5)
        shot("moods", 2)
        a.focus = "stage"
        a.overlay = "help"
        shot("help", 2)
        a.overlay = ""
        go("helena, us", "shea", "Globe")
        a.globe.fly(46.7, -110.2, 11, 0.1)
        shot("montana", 3)
        a.cfg["wallpaper"] = a.wall.name = "sunrise"
        a.chat = [("you", "something sad from brazil"), ("shea", "Oh, good choice. Something for a rainy day from Brazil, coming up."), ("you", "and then take me home")]
        a.open_ask()
        a.ptext = "to Montana"
        shot("ask", 2)
        a.key("esc")
        a.open_booth()
        a.booth.cfg["station_port"] = 0
        a.booth.play("dandelions")
        shot("booth", 6)
        a.go_on_air()
        a.air = "http://192.168.1.20:8406/"
        a.cfg["station_everybody"] = True
        shot("booth", 2)
        a.go_on_air()
        a.cfg.pop("station_everybody")
        a.overlay = a.wall.name = a.cfg["wallpaper"] = ""
        a.overlay = "fx"
        a.eng.fx.fx[11].set_enabled(True)
        a.eng.fx.fx[10].set_enabled(True)
        a.fx_sel = 11
        shot("fx", 1)
        a.fx_sel = 0
        a.eng.chain.set_preset("Loudness")
        shot("eq", 1)
        a.overlay = "nerd"
        shot("nerd", 8)
        a.overlay = ""
        for name, style, la, lo, z in (("topography", "Topography", 44, -108, 3.4), ("snowglobe", "Snow globe", 42, -100, 1.0), ("citylights", "City lights", 40, 18, 1.5), ("blueprint", "Blueprint", 12, -60, 1.0)):
            go("helena, us" if name != "citylights" else "rome", "shea", "Globe")
            a.globe.style, a.globe._img_key = style, None
            a.globe.fly(la, lo, z, 0.1)
            shot(name, 3)
        a.globe.style = "Map"
        a.mode = "dots"                                                 # the same pictures where only characters are possible
        for name, stage, place in (("dots-shea", "Shea", "helena, us"), ("dots-onair", "On air", "new york")):
            go(place, "shea", stage)
            shot(name, 3)
        e.shutdown()


main()
