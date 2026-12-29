"""Draws every stage at many window sizes, in-process, with and without the station list."""
import numpy as np
import pytest

from shearadio.catalog import Catalog
from shearadio.engine import Engine
from shearadio.term import Screen
from shearadio.themes import THEME_ORDER
from shearadio.ui import FIND, App


@pytest.fixture(scope="module")
def app(world, tmp_path_factory):
    c = Catalog(world, tmp_path_factory.mktemp("l") / "s.db")
    c.fill_demo(600)
    e = Engine("none", dvr_seconds=20)

    class Term:
        screen = Screen(140, 42)
    a = App(Term, e, c, {"remote": False, "splash": False}, sync=False)
    a.play(c.stations[0])
    e.start()
    yield a
    e.shutdown()


@pytest.mark.parametrize("size", [(50, 16), (52, 17), (64, 20), (80, 24), (89, 30), (90, 25), (100, 60), (132, 28), (200, 40), (300, 90), (20, 5)])
def test_sizes(app, size):
    app.scr.resize(*size)
    for full in (False, True):
        app.full = full
        for i in range(len(app.stages)):
            app.set_stage(i)
            for focus in ("stage", "list"):
                app.focus = focus
                app.tick()
                app.draw()
        for o in ("help", "info", "shea", "fx", "nerd"):
            app.overlay = o
            app.draw()
        app.overlay = ""
        app.key("esc")
        app.draw()
        app.key("esc")
    assert len(app.scr.flush()) > 0


def test_themes_tabs_and_plain_background(app):
    app.scr.resize(120, 36)
    app.full, app.focus = False, "list"
    for t in THEME_ORDER:
        app.c.set_theme(t)
        app.draw()
    app.key("B")
    app.draw()
    assert (app.scr.bg[0] == 0).all()
    for i in range(12):
        app.set_tab(i)
        app.draw()
    app.key("B")


def test_no_key_crashes(app):
    app.scr.resize(120, 36)
    for k in list("ntTxe*b[]IGFWdKENawvVcC{}iS?,.L-=m+sDrP5 0gx") + ["J", "J", "O", "O", "k", "H", "esc", "M", "up", "down", "left", "right", "enter", "esc", "tab", "pgup", "pgdn", "home", "end", "btab", "f1", "backspace"]:
        app.key(k)
        app.tick()
        app.draw()
    app.overlay, app.menu, app.typing, app.prompt = "", [], False, ""


def test_splash_and_plain_blocks(app, monkeypatch):
    app.scr.resize(120, 36)
    app.splash = app.now + 9
    app.draw()
    assert "S H E A r a d i o" in app.scr.text()
    app.splash = 0.0
    for mode in ("mosaic", "blocks", "dots"):
        monkeypatch.setattr(app, "mode", mode)
        app.set_stage(1)
        app.draw()
    assert app.set_mode("pixels") is None and app.mode == "dots"            # no real pixels without a terminal that offers them


def test_real_pixels_have_the_right_shape():
    from shearadio import gfx, painter, radios, term
    s = term.Screen(60, 20)
    st = painter.Studio()
    cx = {"t": 1.0, "w": 60, "h": 20, "lvl": np.zeros(128, np.float32), "presets": [], "station": None}
    st.paint({"theme": ("shea", True), "mode": "pixels", "stage": 0, "cx": cx}, s)
    y, x, h, w, a = s.image
    assert (h, w) == (20, 60) and a.shape == (40 * gfx.SS, 60 * gfx.SS, 3) and a.std() > 10
    seq = painter.kitty(a, w, h, 7, "direct", "")
    assert seq.startswith("\x1b_Ga=T") and seq.endswith("\x1b\\") and max(len(q) for q in seq.split("\x1b\\")) < 4300
    gfx.MODE = "dots"
    assert radios


def test_painter_process_draws_and_survives_a_change_of_brushes(app):
    import time
    from shearadio.painter import Painter
    app.scr.resize(120, 40)
    app.overlay, app.menu, app.full = "", [], False
    app.use_painter, app.painter = True, Painter(4)
    app.set_stage(app.stages.index("Campfire"))
    end = time.time() + 60
    while time.time() < end and app.painter.frames < 4:
        app.tick()
        app.draw()
        time.sleep(0.02)
    old = app.painter
    assert old.frames >= 4 and old.done["err"] == "" and len(set(app.scr.ch[5:20, 5:60].ravel().tolist())) > 5
    app._paint(6)
    assert app.painter is old                                                 # still working while the new one unpacks
    while time.time() < end + 60 and app.painter is old:
        app.tick()
        app.draw()
        time.sleep(0.02)
    assert app.painter is not old and app.painter.scale == 6 and not old.alive
    app.painter.p.kill()                                                      # and if the painter dies the show goes on
    time.sleep(0.5)
    for _ in range(3):
        app.tick()
        app.draw()
    assert app.painter is None and len(set(app.scr.ch[5:20, 5:60].ravel().tolist())) > 5
    app.use_painter = False


def test_globe_styles_and_the_plate(app):
    app.cfg["facts"] = True
    app.scr.resize(140, 40)
    app.set_stage(0)
    seen = set()
    for _ in range(5):
        app.key("G")
        app.globe.push(10, 60)
        app.tick()
        app.draw()
        seen.add(app.globe.style)
    assert len(seen) == 5 and "\u00b0" in app.scr.text() and "Did you know?" in app.scr.text()
    app.globe.target, app.globe.zoom, app.globe.lat, app.globe.lon = None, 1.0, 40.0, -100.0
    app.globe.style = "Snow globe"
    y, x = 14, 40
    p = app.globe.unproject(y, x, 90, 30)
    sx, sy, sz = app.globe.project(app.globe._unit(*p), 90, 30)
    assert abs(sx / 2 - x) < 1.2 and abs(sy / 4 - y) < 1.2                  # what you click is what you get
    app.globe.style = "Map"


def test_effects_rack_turns(app):
    app.key("x")
    app.key("up")
    assert app.eng.fx.any_on()
    app.key("esc")
    app.key("e")
    app.key("up")
    assert app.eng.chain.gains[0] == 1 and app.overlay == "fx"
    app.key("0")
    for _ in range(14):
        app.key("tab")
        app.key("right")
        app.draw()
    app.key("p")
    app.key("b")
    app.key("esc")
    assert app.overlay == ""
    app.eng.fx.bypass = False
    for f in app.eng.fx.fx:
        f.set_enabled(False)


def test_failed_station_moves_on(app):
    good = app.cat.stations[5]
    bad = app.cat.stations[6]
    url, bad.url = bad.url, "file:///etc/passwd"
    app.play(bad, app.cat.stations[:20], [good])
    import time
    end = time.time() + 60
    while time.time() < end and app.cur is bad:
        app.tick()
        time.sleep(0.05)
    bad.url = url
    assert app.cur is good and bad.uuid in app.cat.dead


@pytest.mark.parametrize("secs", [0.0, 0.3, 1.2])
def test_hunt_shows_what_it_found_however_quick_it_was(app, monkeypatch, secs):
    import time
    picks = app.cat.stations[:30]

    def fake(stations, on_found, stop, workers=8):
        time.sleep(secs)
        for s in stations:
            app.cat.now[s.uuid] = ("Artist - Song 0", time.time())
            on_found(s, "Artist - Song 0")
    monkeypatch.setattr(app.cat, "hunt", fake)
    app.scr.resize(120, 36)
    app.overlay, app.menu, app.hunt_at = "", [], 0.0
    app.query, app.back = 'playing:"song 0"', FIND
    app.hunt("song 0", picks)
    app.set_tab(FIND)
    app.rows = []                                              # what the list showed before anybody answered
    end = time.time() + 60
    while time.time() < end and not (app.hunting == "" and app.found == 30 and len(app.rows) == 30):
        app.tick()
        app.draw()
        time.sleep(0.01)
    assert app.hunting == "" and app.found == 30 and len(app.rows) == 30
    app.cat.now.clear()


def test_wallpaper_key_and_menu(app):
    import time
    app.menu, app.overlay = [], ""
    for size in ((50, 16), (120, 36), (20, 5), (200, 50)):
        app.scr.resize(*size)
        for _ in range(len(app.wall.names()) if hasattr(app.wall, "names") else 4):
            app.key("y")
            for i in (0, 1, app.stages.index("Spectrum")):
                app.set_stage(i)
                for _ in range(3):
                    app.draw()
                    time.sleep(0.02)
        assert app.wall.name == app.cfg["wallpaper"] == ""
    app.sub("Wallpaper", app.wall_menu, 1)
    app.menu_key("enter")
    assert app.wall.name == "ocean"
    app.draw()
    app.menu.clear()
    app.hang("")
