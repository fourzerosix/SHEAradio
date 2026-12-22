"""Draws every stage at many window sizes, in-process, with and without the station list."""
import pytest

from shearadio.catalog import Catalog
from shearadio.engine import Engine
from shearadio.term import Screen
from shearadio.themes import THEME_ORDER
from shearadio.ui import App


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
        for o in ("help", "info", "eq", "fx"):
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
    for k in list("ntTxe*b[]awvVcC{}iS?,.L-=m+sDrP5 0gx") + ["J", "J", "O", "O", "k", "H", "esc", "M", "up", "down", "left", "right", "enter", "esc", "tab", "pgup", "pgdn", "home", "end", "btab", "f1", "backspace"]:
        app.key(k)
        app.tick()
        app.draw()
    app.overlay, app.menu, app.typing, app.prompt = "", [], False, ""


def test_splash_and_plain_blocks(app, monkeypatch):
    from shearadio import gfx
    app.scr.resize(120, 36)
    app.splash = app.now + 9
    app.draw()
    assert "S H E A r a d i o" in app.scr.text()
    app.splash = 0.0
    monkeypatch.setattr(gfx, "MOSAIC", False)
    app.set_stage(1)
    app.draw()


def test_effects_rack_turns(app):
    app.key("x")
    app.key("up")
    assert app.eng.fx.any_on()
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
    end = time.time() + 8
    while time.time() < end and app.cur is bad:
        app.tick()
        time.sleep(0.05)
    bad.url = url
    assert app.cur is good and bad.uuid in app.cat.dead
