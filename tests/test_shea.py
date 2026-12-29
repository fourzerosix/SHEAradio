"""DJ Shea, the weather, the facts, and the clock behind the meters."""
import json
import time

import numpy as np
from conftest import realtime, wait

from shearadio import dj, facts, weather
from shearadio.dsp import RATE, Spectrum

SAMPLE = {"utc_offset_seconds": -25200, "current": {"time": "2026-12-22T07:15", "temperature_2m": -12.4, "apparent_temperature": -19.0, "relative_humidity_2m": 80, "weather_code": 73, "wind_speed_10m": 21.0, "wind_direction_10m": 315},
          "daily": {"weather_code": [73, 0], "temperature_2m_max": [-6.0, 1.0], "temperature_2m_min": [-15.0, -11.0], "precipitation_probability_max": [90, 5]}}


def test_every_line_can_be_filled_and_every_clip_exists():
    for pool in (dj.STATION, dj.NOWHERE, dj.SPOT, dj.SEA, dj.MIC, dj.ROBOT, dj.FAIL):
        for t in pool:
            assert "{" not in t.format(station="Radio X", place="Lisbon, Portugal", hour="noon")
    for t in dj.SONG + dj.TITLE_ONLY:
        assert "{" not in t.format(artist="A", title="B")
    for voice, st, so, kind in dj.TONGUES.values():
        assert all("{" not in t.format(station="X", place="Y") for t in st) and all("{" not in t.format(artist="A", title="B") for t in so) and kind
    assert len(dj.CLIPS) > 90 and all((dj.DATA / "dj" / f"{n}.mp3").exists() for n in dj.CLIPS)
    out = " ".join(dj.CLIPS.values())
    assert all(w in out for w in ("Jake", "Luna", "Sophie", "Montana", "dandelion", "not alone", "loved"))


def test_she_picks_the_language_of_the_station(monkeypatch):
    f = dj.DJ.language
    assert f("spanish", "US") == "" or dj.tongue_ready("es")                             # no voice for it, no attempt
    monkeypatch.setattr(dj, "tongue_ready", lambda t: t != "de")
    assert f("spanish", "US") == "es" and f("", "BR") == "pt" and f("Fran\u00e7ais", "CA") == "fr" and f("", "FR") == "fr"
    assert f("english,spanish", "ES") == "" and f("", "US") == "" and f("german", "DE") == ""


def test_morse_is_real_morse():
    x = dj.morse("SOS", 20, 620)
    env = np.convolve(np.abs(x), np.ones(240) / 240, "same") > 0.05
    edge = np.flatnonzero(np.diff(env.astype(int)))
    marks = (edge[1::2] - edge[::2]) / RATE
    assert "".join("-" if m > 0.12 else "." for m in marks) == "...---..."


def test_weather_is_said_in_the_right_units():
    us, ca = weather.Report(SAMPLE, "US"), weather.Report(SAMPLE, "CA")
    assert us.short == "10 F, snow" and ca.short == "-12 C, snow"
    text = " ".join(ca.bulletin("Banff", "dawn"))
    assert "minus 12 degrees Celsius" in text and "northwest" in text and "90 percent" in text and "Tomorrow, clear skies" in text


def test_world_weather_station_speaks(engine, monkeypatch):
    said = []

    def speak(t):
        said.append(t)
        return np.sin(np.arange(RATE // 2) * 0.05).astype(np.float32) * 0.5
    monkeypatch.setattr(weather.Desk, "fetch", staticmethod(lambda la, lo, cc="": weather.Report(json.loads(json.dumps(SAMPLE)), cc)))
    engine.speak = speak
    engine.tune("wx:46.6/-112.0/US/Helena, Montana", "Shea's World Weather")
    assert wait(lambda: engine.status == "playing")
    assert "Helena" in said[0] and "quarter past seven in the morning" in said[0] and engine.title.startswith("Helena, Montana: 10 F")
    engine.speak = lambda t: None
    engine.tune("wx:46.6/-112.0/US/Helena, Montana", "Shea's World Weather")
    assert wait(lambda: engine.status == "failed") and "voice" in engine.error


def test_facts_fit_and_do_not_repeat(world):
    assert all(f.strip() and len(f) < 150 for f in facts.RADIO + facts.HUSKY + list(facts.LANDS.values()))
    assert set(facts.LANDS) <= set(world.countries)
    r = facts.Reel(world)
    got = [r.get(i * 20.0, None, {}) for i in range(1, 25)]
    assert len(set(got)) > 20


@realtime
def test_meters_show_the_sound_in_your_ears():
    """A sound server that swallows audio in gulps, a click, and the moment its bar lights up."""
    from shearadio import engine as mod

    class Gulps:
        name, latency = "gulps", 0.10

        def __init__(self):
            self.t0, self.n = time.perf_counter(), 0

        def write(self, x):
            self.n += len(x)
            while self.n > np.floor((time.perf_counter() - self.t0) * RATE / 2400) * 2400 + 0.10 * RATE:
                time.sleep(0.001)

        def close(self):
            pass
    e = mod.Engine("none")
    sink = e.sink = Gulps()
    e._open = lambda: None
    e.status, at = "playing", [0]
    e.chain.level_on = False
    x = np.zeros((RATE * 4, 2), np.float32)
    t = np.arange(4800) / RATE
    x[RATE * 2:RATE * 2 + 4800] = 0.5 * np.sin(2 * np.pi * 1000 * t)[:, None]

    def pull():
        at[0] += mod.BLOCK
        return x[at[0] - mod.BLOCK:at[0]] if at[0] < len(x) else None
    e._pull = pull
    e.start()
    sp, lit = Spectrum(), []
    while time.perf_counter() - sink.t0 < 3:
        if sp.bars(e.view(6144).mean(1), 128, center=True)[64:80].max() > 0.8:
            lit.append(time.perf_counter() - sink.t0)
        time.sleep(0.004)
    e._quit.set()
    assert abs((lit[0] + lit[-1]) / 2 - 2.05) < 0.035, lit
