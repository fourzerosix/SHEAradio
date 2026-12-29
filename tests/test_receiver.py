import subprocess
import time

import numpy as np
import pytest
from conftest import realtime, wait

from shearadio.audio import find_ffmpeg
from shearadio.dsp import PRESET_ORDER, RATE, SPEAKER_ORDER, Chain, biquad
from shearadio.stream import StreamError, open_stream, parse_playlist


def pitch(engine):
    x = engine.tap[:, 0]
    return np.abs(np.fft.rfft(x * np.hanning(len(x)))).argmax() * RATE / len(x)


@realtime
@pytest.mark.parametrize("path", ["/icy", "/chunked", "/moved", "/hls/live.m3u8"])
def test_every_kind_of_station_plays_the_right_note(town, engine, path):
    engine.tune(town.url + path, "Loopback")
    assert wait(lambda: engine.status == "playing"), (engine.status, engine.error)
    time.sleep(1.6)
    assert abs(pitch(engine) - 440) < 5
    assert engine.underruns == 0


def test_song_titles_arrive(town, engine):
    seen = []
    engine.on_title = seen.append
    engine.tune(town.url + "/icy", "Loopback")
    assert wait(lambda: len(seen) >= 2)
    assert seen[0] == "Artist - Song 0" and engine.title.startswith("Artist - Song")


@pytest.mark.parametrize("path,why", [("/gone", "404"), ("/page", "web page")])
def test_failures_say_why(town, engine, path, why):
    engine.tune(town.url + path, "x")
    assert wait(lambda: engine.status == "failed")
    assert why in engine.error


def test_a_dropped_connection_reconnects(town, engine):
    before = town.hits.get("/drop", 0)
    engine.tune(town.url + "/drop", "x")
    assert wait(lambda: town.hits.get("/drop", 0) >= before + 2)
    assert engine.status in ("playing", "reconnecting", "buffering")


@realtime
def test_pause_rewind_and_live(town, engine):
    engine.tune(town.url + "/icy", "x")
    assert wait(lambda: engine.status == "playing")
    time.sleep(3)
    engine.toggle_pause()
    r = engine.r
    time.sleep(1.5)
    assert engine.r == r and engine.behind > 1.2
    engine.toggle_pause()
    assert engine.skip(-3) > 3
    assert engine.go_live() < 0.1


@realtime
def test_long_pause_outlives_the_buffer(engine):
    engine.cap, engine.ring = RATE * 4 // 1024 * 1024, np.zeros((RATE * 4 // 1024 * 1024, 2), np.int16)
    engine.tune("demo:1", "x")
    assert wait(lambda: engine.status == "playing")
    engine.toggle_pause()
    time.sleep(6)
    assert engine.w - engine.r <= engine.cap
    engine.toggle_pause()
    time.sleep(0.5)
    assert engine.status == "playing" and engine.level()[0] > 0.01


def test_recording_is_the_original_bytes_split_by_song(town, engine, tmp_path):
    engine.tune(town.url + "/icy", "Loop/../back FM")
    assert wait(lambda: engine.status == "playing")
    engine.start_recording(tmp_path)
    assert wait(lambda: engine.rec and engine.rec.files >= 2)
    engine.stop_recording()
    files = sorted(tmp_path.rglob("*.mp3"))
    assert len(files) >= 2 and all(f.parent.parent == tmp_path for f in files)
    big = max(files, key=lambda f: f.stat().st_size)
    r = subprocess.run([find_ffmpeg(), "-v", "error", "-i", str(big), "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0


def test_only_web_addresses_are_opened():
    for bad in ("file:///etc/passwd", "concat:http://a|http://b", "http://a b/", "gopher://x/", "-i"):
        with pytest.raises(StreamError):
            open_stream(bad)


def test_playlists():
    assert parse_playlist("[playlist]\nFile1=http://a/b\n", "http://x/") == ["http://a/b"]
    assert parse_playlist("#EXTM3U\n#EXTINF:-1,x\nhttp://a/b\n", "http://x/") == ["http://a/b"]
    assert parse_playlist('<asx><ref href="http://a/b"/></asx>', "http://x/") == ["http://a/b"]
    assert parse_playlist("#EXTM3U\nlive/one.mp3", "http://x/y/z.m3u") == ["http://x/y/live/one.mp3"]


def test_speakers_and_presets_stay_in_bounds():
    x = (np.random.default_rng(1).standard_normal((RATE, 2)) * 0.2).astype(np.float32)
    for sp in SPEAKER_ORDER:
        for eq in PRESET_ORDER:
            c = Chain()
            c.set_speaker(sp)
            c.set_preset(eq)
            y = np.concatenate([c.process(b) for b in np.split(x[: 1024 * 20], 20)])
            assert np.isfinite(y).all() and np.abs(y).max() < 6, (sp, eq)


def test_equalizer_band_really_is_that_loud():
    from scipy import signal
    for g in (-9, 6):
        _, h = signal.sosfreqz([biquad("peak", 1000, g, 1.41)], worN=[2 * np.pi * 1000 / RATE])
        assert abs(20 * np.log10(abs(h[0])) - g) < 0.01


@realtime
def test_shortwave_receiver_tunes_live(town, engine):
    engine.tune(f"kiwi:127.0.0.1:{town.port}/7044/lsb", "x")
    assert wait(lambda: engine.status == "playing"), engine.error
    time.sleep(1)
    assert abs(pitch(engine) - 440) < 6
    k = engine.tuner.kiwi
    assert -80 < k.dbm < -70
    k.tune(7100.0, "usb")
    assert wait(lambda: abs(pitch(engine) - 1000) < 6)
    assert any("SHEAradio" in s for s in town.kiwi_said) and any("mod=usb" in s for s in town.kiwi_said)
    engine.turn_off()


@realtime
def test_effects_and_turntable(engine):
    from shearadio.effects import SCENES, load_scene
    engine.tune("demo:3", "x")
    assert wait(lambda: engine.status == "playing")
    load_scene(engine.fx, "Chopped and screwed")
    a, t = engine.r, time.time()
    time.sleep(2)
    assert 0.70 < (engine.r - a) / RATE / (time.time() - t) < 0.86            # slower than life
    assert engine.behind > 0.2
    for n in SCENES:
        load_scene(engine.fx, n)
        time.sleep(0.15)
        assert np.isfinite(engine.tap).all()


@realtime
def test_dj_ducks_the_music_and_the_tape_catches_it(engine, tmp_path):
    engine.chain.level_on = False
    engine.tune("demo:3", "x")
    assert wait(lambda: engine.status == "playing")
    p = engine.record_mix(tmp_path)
    time.sleep(0.5)
    engine.say(np.zeros(RATE * 2, np.float32))
    time.sleep(1.2)
    assert engine.duck > 0.6
    time.sleep(3)
    assert engine.duck < 0.1 and not engine.voice
    engine.record_mix(tmp_path)
    r = subprocess.run([find_ffmpeg(), "-v", "error", "-i", p, "-f", "null", "-"], capture_output=True, text=True)
    assert r.returncode == 0 and not r.stderr


def test_dj_reads_titles_like_a_person():
    import datetime

    from shearadio.dj import CLIPS, DATA, broadcast, oclock, speakable, split_title
    assert split_title("Miles Davis - So What [Remastered 1997]") == ("Miles Davis", "So What")
    assert split_title("http://spam.example") == ("", "") == split_title("ADVERT: buy") == split_title("1234")
    assert speakable("Simon & Garfunkel") == "Simon and Garfunkel" and speakable("LOUD TITLE") == "Loud Title"
    assert oclock(datetime.datetime(2026, 1, 1, 19, 5)) == "five past seven in the evening"
    assert oclock(datetime.datetime(2026, 1, 1, 23, 58)) == "midnight"
    x = broadcast(np.sin(np.arange(24000) / 10), 24000)
    assert x.dtype == np.float32 and np.abs(x).max() < 0.7 and len(x) > RATE
    assert all((DATA / "dj" / f"{n}.mp3").stat().st_size > 3000 for n in CLIPS)


def test_peek_hears_the_title(town):
    from shearadio.stream import peek_title
    assert peek_title(town.url + "/icy").startswith("Artist - Song")
    assert peek_title(town.url + "/gone") == "" == peek_title("file:///etc/passwd")
