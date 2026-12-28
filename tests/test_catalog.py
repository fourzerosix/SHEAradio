import math

import pytest

from shearadio import sources
from shearadio.catalog import Catalog, make_station
from shearadio.geo import CITY, EXACT, REGION, sun_position


@pytest.fixture
def cat(world, tmp_path):
    return Catalog(world, tmp_path / "s.db", starter=False)


def test_starts_with_a_seed(cat):
    assert len(cat.stations) > 40 and cat.search("jazz")
    assert all(s.lat is not None for s in cat.stations if s.src not in ("spot", "ai"))
    assert {s.src for s in cat.stations} >= {"ai", "art", "shea", "spot"}
    assert len(cat.search('air:"ai agents"')) >= 4 and len({s.cc for s in cat.search('air:"world weather"')}) > 150


def test_sync_cleans_dedupes_and_places(town, world, tmp_path, monkeypatch):
    c = Catalog(world, tmp_path / "s.db", starter=False, api=town.url)
    fav = c.search("kexp")[0]
    c.toggle_fav(fav)
    seen = []
    monkeypatch.setattr(sources, "ALL", ())
    monkeypatch.setattr(sources, "iprd", lambda *a: [])
    n = c.sync(lambda *a: seen.append(a))
    c.load()
    assert n == 1200 and seen                                    # the duplicate and the file:// entry are gone
    assert "\x1b" not in "".join(s.name for s in c.stations)
    s = {s.uuid: s for s in c.stations}
    assert s["u0"].placed == EXACT
    assert s["u3"].placed == CITY and s["u3"].city == "Osaka"
    assert s["u4"].placed in (CITY, REGION) and s["u4"].cc == "DE"
    assert fav.uuid in s and c.favs == [fav.uuid]                 # favorites survive a sync
    assert len(c.search("jazz")) == 600 and len(c.search("cc:jp -jazz src:rb")) == 200
    assert any("SHEAradio" in a for a in town.agents)
    c.dir.click("u5")
    assert town.clicks == ["u5"]


def test_failed_sync_keeps_the_old_copy(world, tmp_path):
    c = Catalog(world, tmp_path / "s.db", starter=False, api="http://127.0.0.1:9")
    n = len(c.stations)
    with pytest.raises(OSError):
        c.sync()
    c.load()
    assert len(c.stations) == n


def test_search_language(cat):
    cat.fill_demo(1500)
    assert all(s.cc == "JP" for s in cat.search("country:japan"))
    assert all(s.bitrate >= 192 for s in cat.search("br:>=192"))
    assert all("jazz" not in s.hay for s in cat.search("-jazz"))
    assert cat.search('unbalanced "quote') == []
    near = cat.search("near:tokyo")
    assert near and near[0].cc == "JP"
    day, night = len(cat.search("is:day")), len(cat.search("is:night"))
    assert day and night and day + night <= 1500


def test_marks(cat, tmp_path):
    a, b = cat.stations[:2]
    cat.set_preset(1, a)
    assert cat.preset(1) is a and a.uuid in cat.favs
    cat.mark_dead(b, "x")
    assert b.uuid in cat.dead
    cat.log_play(b)
    assert b.uuid not in cat.dead and cat.history()[0] is b
    cat.log_song("S", "T1")
    cat.log_song("S", "T1")
    assert len(cat.songs()) == 1 and cat.star_song("T1", "S") and len(cat.songs(starred=True)) == 1
    f = tmp_path / "f.m3u"
    f.write_text("#EXTM3U\n#EXTINF:-1,My Pirate\nhttp://example.com/live\n")
    assert cat.import_playlist(str(f)) == 1
    assert cat.search("my pirate") and cat.export_m3u(str(tmp_path / "o.m3u")) == 2


def test_the_sun_is_where_it_should_be():
    lat, lon = sun_position(1782000000 // 86400 * 86400 + 43200)  # noon UTC in June 2026
    assert 23 < lat < 23.6 and abs(lon) < 2


def test_places(world):
    assert world.find_place("tokyo")[0] == "Tokyo, Japan"
    assert world.find_place("paris, us")[0].endswith("United States")
    assert world.find_place("japan")[0] == "Japan"
    assert world.find_place("nowhere at all") is None
    assert math.isclose(world.find_place("10, 20")[1], 10)
    assert world.country_at(-15, -120) == "" and world.country_at(38.6, -90.2) == "US"


def test_starter_book_ships_and_is_placed(world, tmp_path):
    c = Catalog(world, tmp_path / "s.db")
    assert len(c.stations) > 10000
    assert sum(s.lat is not None for s in c.stations) > 0.9 * len(c.stations)
    assert not [s for s in c.stations if s.city == "University"]
    for k in ("countries", "towns", "genres", "moods", "languages", "air", "charts"):
        rows = c.facet(k)
        assert rows or k == "languages", k
        for label, n, q in rows[:40]:
            if n:
                assert len(c.search(q)) == n or k == "towns" and len(c.search(q)) > n or label.startswith("#"), (k, label, n, len(c.search(q)))
    assert c.search("decade:80s") and c.search('mood:"rainy day"') and c.search("air:ham")


def test_weather_and_microphones(town, world):
    from shearadio.stream import urllib
    data = urllib.request.urlopen(town.url + "/status-json.xsl").read()
    w = sources.weather(make_station, world, data)
    assert w[0].city == "Missoula" and w[0].cc == "US" and w[0].url.startswith("https://wxradio.org/")
    m = sources.microphones(make_station, world, data)
    assert any("Jeju" in s.name for s in m)


def test_receiver_list_respects_the_owners(world):
    row = dict(url="http://sdr.example.org:8073", name="n", loc="Hamilton, Montana", gps="(46.2, -114.1)", users="1", users_max="4", ext_api="4", snr="28,30", offline="no")
    rows = [row, dict(row, url="http://a.example.org:8073", ext_api="0"), dict(row, url="http://b.example.org:8073", users="4"),
            dict(row, url="http://c.proxy.kiwisdr.com:8073"), dict(row, url="http://evil/../x:1"), dict(row, url="http://d.example.org:8073", offline="yes")]
    import json
    text = "// comment\nvar kiwisdr_com =\n[" + ",\n".join(json.dumps(r) for r in rows) + ",\n]\n;\n"
    got = sources.receivers(make_station, world, text.encode())
    assert [s.url for s in got] == ["kiwi:sdr.example.org:8073/7200/lsb"] and got[0].cc == "US" and got[0].votes == 30


def test_hydrophones(world):
    import json
    d = {"data": [{"attributes": {"name": "Lab", "node_name": "rpi_lab", "bucket": "b-net", "location_point": {"type": "Point", "coordinates": [-123.1, 48.5]}}}]}
    s = sources.hydrophones(make_station, world, json.dumps(d).encode())
    assert s[0].url == "orca:b-net/rpi_lab" and s[0].lat == 48.5


def test_states_win_over_small_towns_of_the_same_name():
    from shearadio.geo import CITY, REGION, World
    w = World()
    for state, name, region, how in (("", "KUFM 89.1 Montana Public Radio", "Montana", REGION), ("Wyoming", "Jazz Wyoming", "Wyoming", REGION), ("", "Radio Free Kansas", "Kansas", REGION),
                                     ("New York", "WNYC", "New York", CITY), ("", "Denver Jazz", "Colorado", CITY)):
        _, _, c, h = w.locate("US", state, name, name)
        assert (c.region, h) == (region, how), name


def test_fine_map():
    import math
    import numpy as np
    from shearadio.geo import World
    w = World()
    at = lambda la, lo: bool(w.land(np.array([math.radians(la)]), np.array([math.radians(lo)]))[0])  # noqa: E731
    assert at(46.6, -112.0) and at(41.6, -87.7) and not at(43.5, -87.0) and not at(47.7, -87.5) and not at(37.7, -122.3) and not at(0, -30)      # Helena, Chicago, two Great Lakes, San Francisco Bay
    a, b, k = w.lines.pick(3, 9)
    assert set(np.unique(k)) == {0, 1, 2} and np.allclose(np.linalg.norm(a, axis=1), 1, atol=1e-3) and (np.sum(a * b, axis=1) > 0.99).all()
    assert "Montana" in w.names[0] and "Rocky Mountains" in w.names[0]
