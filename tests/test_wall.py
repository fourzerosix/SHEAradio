import time

import numpy as np
import pytest

from shearadio import wall
from shearadio.term import HAS, Screen, rgb, unrgb
from shearadio.themes import Colors
from shearadio.wall import LIGHT, WALLS, Wall


def hang(w, scr, c, mode, how="", keep=()):
    end = time.time() + 20
    while time.time() < end:
        got = w.hang(scr, c, mode, how, keep)
        if w.got:
            return got
        time.sleep(0.02)
    raise AssertionError("the wallpaper never arrived")


@pytest.mark.parametrize("mode", ["dots", "mosaic", "blocks"])
def test_wallpaper_goes_behind_words_and_spares_windows(mode):
    c, scr, w = Colors(), Screen(100, 30), Wall("ocean")
    hang(w, scr, c, mode)
    scr.clear(c.bg)
    scr.put(5, 10, "Loopback FM", rgb(90, 90, 90))
    scr.fill(20, 40, 6, 30, c.solid_bg)
    hang(w, scr, c, mode, keep=[(20, 40, 6, 30)])
    assert "Loopback FM" in scr.text()
    assert (scr.bg[20:26, 40:70] == c.solid_bg).all() and (scr.ch[20:26, 40:70] == 32).all()
    assert len(np.unique(scr.bg)) > 50
    fg, bg = (np.array(unrgb(int(v[5, 12]))) @ (.3, .59, .11) for v in (scr.fg, scr.bg))
    assert fg - bg > 60                                                # readable


def test_wallpaper_in_real_pixels():
    c, scr, w = Colors(), Screen(100, 30), Wall("ocean-bw", "bright")
    scr.clear(c.bg)
    seq, ident, y, x = hang(w, scr, c, "pixels", "direct")
    assert seq.startswith("\x1b_G") and "c=100,r=30" in seq and (y, x) == (0, 0)
    assert not (scr.bg & HAS).any()
    again = Screen(100, 30)
    again.clear(c.bg)
    assert w.hang(again, c, "pixels", "direct")[0] is seq              # sent once, not every frame


def test_without_ffmpeg_and_with_strange_settings(monkeypatch):
    monkeypatch.setattr(wall, "find_ffmpeg", lambda: None)
    monkeypatch.setattr(wall, "_photo", {})
    for name in WALLS:
        assert wall.photo(name).shape == (180, 320, 3)
    assert wall.photo("ocean").std() > 30
    w = Wall("../../etc/passwd", "blinding")
    assert w.name == "" and w.light in LIGHT and w.hang(Screen(10, 5), Colors(), "dots") is None
