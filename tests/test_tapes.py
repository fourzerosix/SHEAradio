"""Rewind, record, keep, export: checked by listening to what comes out."""
import subprocess
import time

import numpy as np
from conftest import realtime, wait

from shearadio import synth, tapes
from shearadio.audio import find_ffmpeg
from shearadio.dsp import RATE


def note(x):
    x = np.asarray(x, float)
    x = x[:, 0] if x.ndim > 1 else x
    return np.abs(np.fft.rfft(x * np.hanning(len(x)))).argmax() * RATE / len(x)


def decode(path):
    r = subprocess.run([find_ffmpeg(), "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "2", "-ar", str(RATE), "-"], capture_output=True)
    return np.frombuffer(r.stdout, "<i2").reshape(-1, 2) / 32768


def ladder(_):
    """One minute of tones: second n plays 300 + 50 n Hz, so every moment can be recognized."""
    t = np.arange(RATE) / RATE
    x = np.concatenate([np.sin(2 * np.pi * (300 + 50 * n) * t) for n in range(60)]) * 0.3
    return (np.stack((x, x), 1) * 32767).astype("<i2")


def second(engine):
    return (note(engine.tap[-9600:]) - 300) / 50


@realtime
def test_rewind_goes_back_to_that_very_moment(engine, monkeypatch):
    monkeypatch.setattr(synth, "tape", ladder)
    engine.tune("demo:1", "Ladder FM")
    assert wait(lambda: engine.status == "playing")
    time.sleep(9)
    now = second(engine)
    assert engine.skip(-5) > 4.5
    time.sleep(0.5)
    assert abs(now - second(engine) - 4.5) < 1.1                            # five seconds back, half a second later
    engine.skip(3)
    time.sleep(0.5)
    assert abs(now - second(engine) - 1.0) < 1.1
    engine.go_live()
    time.sleep(0.5)
    assert engine.behind < 0.1 and second(engine) >= now


@realtime
def test_keep_saves_what_you_just_heard(engine, monkeypatch, tmp_path):
    monkeypatch.setattr(synth, "tape", ladder)
    engine.tune("demo:1", "Ladder FM")
    assert wait(lambda: engine.status == "playing")
    time.sleep(6)
    p = engine.keep(tmp_path, 3)
    x = decode(p)
    assert abs(len(x) / RATE - 3) < 0.05
    first, last = (note(x[:9600]) - 300) / 50, (note(x[-9600:]) - 300) / 50
    assert abs(last - first - 3) < 1.1 and abs(second(engine) - last) < 1.1
    assert tapes.shelf(tmp_path)[0].station == "Ladder FM"


@realtime
def test_record_then_export_then_play_the_copy(town, engine, tmp_path):
    engine.tune(town.url + "/icy", "Loopback FM")
    assert wait(lambda: engine.status == "playing")
    engine.start_recording(tmp_path / "tapes", True)
    time.sleep(5)
    engine.stop_recording()
    t = tapes.shelf(tmp_path / "tapes")
    assert t and t[0].path.suffix == ".mp3" and t[-1].seconds() > 0.5
    big = max(t, key=lambda q: q.size)
    for kind in tapes.FORMATS:
        out = tapes.export(big, kind, tmp_path / "out")
        x = decode(out)
        assert out.suffix == "." + kind and abs(len(x) / RATE - big.seconds()) < 0.4
        assert abs(note(x[RATE // 4:RATE // 4 + 24000]) - 440) < 5, kind
    again = tapes.export(big, "mp3", tmp_path / "out")
    assert again != out and "(2)" in again.name                               # never overwrites
    info = subprocess.run([find_ffmpeg(), "-hide_banner", "-i", str(again)], capture_output=True, text=True).stderr
    assert "Artist" in info and "Loopback FM" in info
    ended = []
    engine.on_fail = ended.append
    engine.tune(f"file:{again}", "My tape")
    assert wait(lambda: engine.status == "playing")
    time.sleep(1)
    assert abs(note(engine.tap[-24000:]) - 440) < 5
    assert wait(lambda: engine.status == "off") and not ended            # reaching the end is not a failure


@realtime
def test_the_command_line_can_export(town, engine, tmp_path, monkeypatch, capsys):
    from shearadio.cli import main
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "c"))
    monkeypatch.setenv("HOME", str(tmp_path))
    engine.tune(town.url + "/chunked", "Loopback FM")
    assert wait(lambda: engine.status == "playing")
    engine.start_recording(tmp_path / "Music" / "SHEAradio", True)
    time.sleep(2)
    engine.stop_recording()
    assert main(["tapes"]) == 0 and "Loopback FM" in capsys.readouterr().out
    assert main(["tapes", "export", "1", "flac", str(tmp_path / "desk")]) == 0
    assert decode(capsys.readouterr().out.strip()).std() > 0.05
