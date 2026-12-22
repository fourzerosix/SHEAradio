#!/usr/bin/env python3
"""Regenerate the README pictures in assets/images from the demo planet. Needs Pillow and DejaVu Sans Mono."""
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from shot import render  # noqa: E402

from shearadio.catalog import Catalog  # noqa: E402
from shearadio.engine import Engine  # noqa: E402
from shearadio.geo import World  # noqa: E402
from shearadio.term import Screen  # noqa: E402
from shearadio.ui import App  # noqa: E402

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
            a.msg_until = 0
            a.draw()
            if not only or name in only:
                render(a.scr, OUT / f"screenshot-{name}.png")
                print(name)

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
            if name == "onair":
                a.dj.said = "Here's Copper Highway, by The Porch Lights. Turn it up a little, won't you?"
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
        a.overlay = "fx"
        a.eng.fx.fx[11].set_enabled(True)
        a.eng.fx.fx[10].set_enabled(True)
        a.fx_sel = 10
        shot("fx", 1)
        e.shutdown()


main()
