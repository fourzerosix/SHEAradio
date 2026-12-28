"""The station book: a local SQLite copy of the Radio Browser directory, search, favorites, presets, history, songs."""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import random
import re
import shlex
import socket
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from .config import data_dir
from . import sources
from .geo import CITY, DATA, EXACT, World, distance_km, norm, sun_altitude
from .stream import UA, ok_url, parse_playlist, peek_title
from .term import clean

SERVERS = ["de1.api.radio-browser.info", "at1.api.radio-browser.info", "nl1.api.radio-browser.info", "fi1.api.radio-browser.info"]
PAGE = 10000
STALE_DAYS = 7

# The directory has over ten thousand free-form tags. These shelves pull the useful ones together.
GENRES = [
    ("Jazz", "jazz bebop swing bigband"), ("Blues", "blues"), ("Soul and Funk", "soul funk motown rnb|r&b"), ("Classical", "classical klassik baroque opera symphony"),
    ("Rock", "rock"), ("Classic Rock", "classic rock"), ("Metal", "metal"), ("Punk", "punk hardcore punk ska"), ("Indie and Alternative", "indie alternative college"),
    ("Pop", "pop"), ("Top 40 and Hits", "top 40|top40|hits|charts"), ("Oldies", "oldies|golden oldies|50s|60s"), ("70s", "70s|1970"), ("80s", "80s|1980"), ("90s", "90s|1990"),
    ("2000s", "00s|2000s"), ("Hip Hop", "hip hop|hiphop|hip-hop|rap|trap|boom bap"), ("R&B", "rnb|r&b|urban"), ("Reggae and Dub", "reggae|dub|ska|dancehall|roots"),
    ("Electronic", "electronic|electronica|electro|edm|idm"), ("House", "house"), ("Techno", "techno"), ("Trance", "trance|psytrance|goa"),
    ("Drum and Bass", "drum and bass|dnb|jungle|breakbeat"), ("Synthwave and Vaporwave", "synthwave|vaporwave|retrowave|synthpop|new wave"),
    ("Ambient and Chill", "ambient|chill|downtempo|lounge|lofi|lo-fi|new age|meditation"), ("Country", "country|americana|bluegrass|honky tonk"),
    ("Folk", "folk|celtic|acoustic|traditional"), ("Latin", "latin|salsa|bachata|cumbia|merengue|reggaeton|tropical|regional mexican|ranchera|banda"),
    ("Brazilian", "mpb|samba|bossa nova|sertanejo|forro|pagode"), ("African", "afrobeat|afrobeats|african|highlife|amapiano|afro"),
    ("Bollywood and Indian", "bollywood|hindi|tamil|telugu|malayalam|punjabi|bhangra|carnatic"), ("Asian Pop", "kpop|k-pop|jpop|j-pop|anime|cpop|mandopop|cantopop"),
    ("Middle Eastern", "arabic|persian|turkish|oriental"), ("World", "world music|world|ethnic|balkan|flamenco|fado|polka|schlager"), ("Disco and Dance", "disco|dance|eurodance|club"),
    ("News", "news|noticias|nachrichten|info"), ("Talk", "talk|spoken|podcast|interview"), ("Sports", "sport|sports|football|deportes"), ("Public Radio", "public radio|npr|bbc|culture"),
    ("Community and College", "community|college radio|student|university|campus|freeform|local radio"), ("Comedy", "comedy|humor|humour"),
    ("Old Time Radio", "old time radio|otr|radio drama|drama|mystery"), ("Kids", "kids|children|kinder|disney"), ("Religious", "christian|gospel|catholic|religious|islam|quran|worship"),
    ("Scanner, Air and Weather", "scanner|police|atc|air traffic|weather|noaa|aviation|ham radio|shortwave"), ("Christmas and Holiday", "christmas|xmas|holiday|weihnachten"),
    ("Soundtracks and Games", "soundtrack|film|movie|video game|game music|chiptune|8bit"),
]
GENRES = [(n, [k for k in (t.split("|") if "|" in t else t.split())]) for n, t in GENRES]
GENRES = [(n, (["classic rock"] if n == "Classic Rock" else ["rnb", "r&b", "motown", "soul", "funk"] if n == "Soul and Funk" else k)) for n, k in GENRES]

MOODS = [
    ("Slow morning", "acoustic|jazz|bossa nova|folk|easy listening|smooth jazz|coffee"), ("Deep focus", "ambient|instrumental|piano|study|lofi|lo-fi|minimal|idm"),
    ("Road trip", "classic rock|americana|southern rock|country|70s|roadhouse|blues rock"), ("House party", "party|dance|funk|disco|house|club|hits"),
    ("Slow dance", "love songs|romantic|ballads|love|slow|quiet storm|soul ballads"), ("Rainy day", "blues|trip hop|triphop|downtempo|singer-songwriter|jazz ballads|slowcore"),
    ("Workout", "workout|fitness|edm|hardstyle|drum and bass|gym|hard rock"), ("Lights out", "sleep|relax|relaxation|meditation|spa|nature sounds|new age|drone"),
    ("Dinner at eight", "lounge|swing|big band|bossa nova|cocktail|exotica|crooners"), ("Weird and wonderful", "experimental|avant-garde|freeform|eclectic|outsider|noise|improvisation"),
    ("Nostalgia", "oldies|golden oldies|50s|60s|nostalgia|old time radio|evergreens|retro"), ("Angry", "punk|hardcore|thrash|death metal|metalcore|industrial|grindcore"),
    ("Sunny side", "reggae|ska|tropical|calypso|surf|soca|salsa|beach"), ("After midnight", "techno|deep house|dub|darkwave|goth|synthwave|minimal techno"),
    ("With the kids", "kids|children|family|kinder|enfants|lullabies"), ("Learn something", "culture|education|science|history|documentary|public radio|literature"),
]
DECADES = [("1920s to 40s", "20s|30s|40s|1920s|1930s|1940s|swing|big band|ragtime"), ("1950s", "50s|1950s|rockabilly|doo wop|doo-wop|rock n roll"), ("1960s", "60s|1960s|motown|british invasion|surf"),
           ("1970s", "70s|1970s|disco|glam rock"), ("1980s", "80s|1980s|new wave|synthpop|italo disco|hair metal"), ("1990s", "90s|1990s|grunge|eurodance|britpop"),
           ("2000s", "00s|2000s|2000er"), ("2010s and now", "10s|2010s|20er|new music|current hits|charts|top 40")]
# talk on the air that is not a radio show: matched against names as well as tags
AIR = [("Police, fire and scanner", "scanner|police|sheriff|fire dept|fire department|fire dispatch|ems dispatch|public safety|emergency services|sf 10 33"),
       ("Ham radio", "ham radio|amateur radio|hamradio|repeater|shortwave receiver"), ("AI agents and robots", "ai agent|ai radio|ai generated|artificial intelligence|ki radio|neural radio"), ("World weather", "weather radio|noaa|weatheradio|meteo marine|volmet|marine weather|wetter|meteo"),
       ("Aviation", "atc|air traffic|aviation|airport|volmet"), ("Space", "nasa|space station|mission control|iss|space weather|satellite"),
       ("Whales and hydrophones", "hydrophone|whales|underwater"), ("Open microphones", "open microphone|soundscape|field recording|birdsong|nature sounds"),
       ("Sound art and nature", "sound art|nature sounds|bees|pond|natural radio|soundscape"), ("Time signals and beacons", "time signal|beacon"), ("Mystery and utility", "numbers station|mystery|utility|military|cb radio"),
       ("Shortwave broadcasters", "shortwave broadcast|shortwave|short wave|kurzwelle|world service")]


def _rx(keys):
    return re.compile("|".join(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])" for a in keys))


SHELVES = {"genre": dict(GENRES), "mood": {n: k.split("|") for n, k in MOODS}, "decade": {n: k.split("|") for n, k in DECADES}, "air": {n: k.split("|") for n, k in AIR}}
CHARTS = [("Popular right now", "sort:clicks"), ("Climbing", "is:rising"), ("Most loved ever", "sort:votes"), ("Lossless", "codec:flac"), ("256k and better", "is:hifi"),
          ("Good morning, over there", "is:dawn"), ("Sunset, over there", "is:dusk"), ("The night side of the planet", "is:night"), ("Shuffle the whole world", "sort:random"),
          ("Heard but never saved", "is:visited -is:fav")]

COLS = "uuid,name,url,homepage,tags,cc,state,lang,codec,bitrate,votes,clicks,trend,lat,lon,placed,hls,city,tz,src,hay"


class Station:
    __slots__ = COLS.split(",") + ["i"]

    def __init__(self, *v):
        (self.uuid, self.name, self.url, self.homepage, self.tags, self.cc, self.state, self.lang, self.codec, self.bitrate, self.votes,
         self.clicks, self.trend, self.lat, self.lon, self.placed, self.hls, self.city, self.tz, self.src, self.hay) = v
        self.i = -1

    def row(self):
        return tuple(getattr(self, k) for k in COLS.split(","))

    @property
    def quality(self):
        c = self.codec if self.codec not in ("", "UNKNOWN") else "?"
        return f"{c} {self.bitrate}k" if self.bitrate else c


def make_station(world: World, uuid, name, url, homepage="", tags="", cc="", state="", lang="", codec="", bitrate=0, votes=0, clicks=0,
                 trend=0, lat=None, lon=None, hls=0, src="rb"):
    """Clean up one directory entry and find its place on the map. None if it is unusable."""
    url = (url or "").strip()
    name = clean(name, 120).strip(" -_|*#~.\"'") or clean(urllib.parse.urlsplit(url).hostname or "", 80)
    if not name or not (ok_url(url) or url.startswith(("booth:", "demo:", "kiwi:", "orca:", "spot:", "wx:"))):
        return None
    cc = clean(cc, 2).upper()
    state, tags, lang = clean(state, 60), ",".join(t.strip() for t in clean(tags, 300).lower().split(",") if t.strip()), clean(lang, 80).lower()
    try:
        lat, lon = float(lat), float(lon)
        good = abs(lat) <= 90 and abs(lon) <= 180 and (abs(lat) > 0.01 or abs(lon) > 0.01)
    except (TypeError, ValueError):
        good = False
    if good:
        c, placed = world.nearest_city(lat, lon), EXACT
    else:
        lat, lon, c, placed = world.locate(cc, state, name, uuid)
    if not cc and c is not None:
        cc = c.cc
    city = c.name if c is not None and (placed <= CITY) else ""
    if math.isnan(lat):
        lat = lon = None
    hay = norm(" ".join((name, tags.replace(",", " "), world.countries.get(cc, ""), cc, state, lang, city)))
    return Station(uuid, name, url, clean(homepage, 200), tags, cc, state, lang, clean(codec, 12).upper(), int(bitrate or 0) if int(bitrate or 0) < 10000 else 0,
                   int(votes or 0), int(clicks or 0), int(trend or 0), lat, lon, placed, int(hls or 0), city, c.tz if c is not None else 0, src, hay)


class Directory:
    """Client for the Radio Browser API, a free community service. Finds its servers, identifies itself, counts clicks."""

    def __init__(self, base: str = ""):
        self.base = base.rstrip("/")
        self.servers = []

    def _find(self):
        if self.base:
            return [self.base]
        if not self.servers:
            names = []
            try:
                for info in socket.getaddrinfo("all.api.radio-browser.info", 443, proto=socket.IPPROTO_TCP):
                    try:
                        h = socket.gethostbyaddr(info[4][0])[0]
                        if h.endswith(".radio-browser.info") and h not in names:
                            names.append(h)
                    except OSError:
                        pass
            except OSError:
                pass
            random.shuffle(names)
            extra = [s for s in SERVERS if s not in names]
            random.shuffle(extra)
            self.servers = ["https://" + s for s in names + extra]
        return self.servers

    def get(self, path: str, timeout=40):
        err = None
        for base in list(self._find()):
            try:
                req = urllib.request.Request(base + path, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    data = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        data = gzip.decompress(data)
                return json.loads(data)
            except Exception as e:  # noqa: BLE001 - any trouble: next server
                err = e
                if base in self.servers and len(self.servers) > 1:
                    self.servers.remove(base)
                    self.servers.append(base)
        raise OSError(f"no directory server answered ({err})")

    def click(self, uuid):
        try:
            self.get("/json/url/" + urllib.parse.quote(uuid), 10)
        except (OSError, ValueError):
            pass

    def vote(self, uuid) -> str:
        try:
            return clean(self.get("/json/vote/" + urllib.parse.quote(uuid), 10).get("message", ""))
        except (OSError, ValueError, AttributeError) as e:
            return clean(e, 80)


class Catalog:
    def __init__(self, world: World, path=None, api: str = "", starter: bool = True):
        self.world = world
        self.path = Path(path) if path else data_dir() / "stations.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.dir = Directory(api)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
        cols = ",".join(f"{c} {'PRIMARY KEY' if c == 'uuid' else ''}" for c in COLS.split(","))
        self.db.executescript(f"""PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS stations({cols});
            CREATE TABLE IF NOT EXISTS meta(k PRIMARY KEY, v);
            CREATE TABLE IF NOT EXISTS favs(uuid PRIMARY KEY, at, data);
            CREATE TABLE IF NOT EXISTS presets(slot PRIMARY KEY, uuid);
            CREATE TABLE IF NOT EXISTS plays(at, uuid, name);
            CREATE TABLE IF NOT EXISTS songs(at, station, title, starred DEFAULT 0);
            CREATE TABLE IF NOT EXISTS dead(uuid PRIMARY KEY, at, why);""")
        self.stations, self.by_id, self.now = [], {}, {}
        self.fixed = [s for fn in (sources.spots, sources.curiosities, sources.forecasts) for s in fn(make_station, world)]
        if starter and not self.db.execute("SELECT 1 FROM stations LIMIT 1").fetchone():
            seed = self.seed()
            names = {(norm(s.name), s.cc) for s in seed}
            more = {(norm(s.name), s.cc): s for s in sources.starter(make_station, world)}
            self._store([s for k, s in more.items() if k not in names], "iprd")
            self._store(seed, "seed")
        self.load()

    # ---- loading ---------------------------------------------------------------------------------------
    def meta(self, k, v=None):
        with self.lock:
            if v is not None:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, v))
                self.db.commit()
                return v
            r = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
            return r[0] if r else None

    def load(self):
        with self.lock:
            rows = self.db.execute(f"SELECT {COLS} FROM stations").fetchall()
            favs = [r[0] for r in self.db.execute("SELECT uuid FROM favs ORDER BY at")]
            kept = dict(self.db.execute("SELECT uuid, data FROM favs"))
            self.presets = dict(self.db.execute("SELECT slot, uuid FROM presets"))
            self.dead = {r[0] for r in self.db.execute("SELECT uuid FROM dead WHERE at > ?", (time.time() - 3 * 86400,))}
        st = [Station(*r) for r in rows]
        if not st:
            st = self.seed()
        st += self.fixed
        ids = {s.uuid for s in st}
        for u in favs:                                          # a favorite that left the directory is still a favorite
            if u not in ids and kept.get(u):
                try:
                    st.append(Station(*json.loads(kept[u])))
                except (ValueError, TypeError):
                    pass
        st.sort(key=lambda s: (-s.clicks, -s.votes, s.name))
        for i, s in enumerate(st):
            s.i = i
        self.stations = st
        self.by_id = {s.uuid: s for s in st}
        self.favs = [u for u in favs if u in self.by_id]
        self.lat = np.array([s.lat if s.lat is not None else np.nan for s in st], float)
        self.lon = np.array([s.lon if s.lon is not None else np.nan for s in st], float)
        self._facets = {}

    def seed(self):
        out = []
        for n, u, h, t, cc, state, lang, codec, br, la, lo in json.loads((DATA / "seed.json").read_text(encoding="utf-8")):
            uid = "seed-" + hashlib.sha1(u.encode()).hexdigest()[:16]
            out.append(make_station(self.world, uid, n, u, h, t, cc, state, lang, codec, br, lat=la, lon=lo, src="seed"))
        return [s for s in out if s]

    @property
    def age_days(self):
        t = self.meta("synced")
        return (time.time() - float(t)) / 86400 if t else 1e9

    # ---- syncing ----------------------------------------------------------------------------------------
    def sync(self, progress=None, icecast=False, stop=None):
        """Download the whole directory. The old copy stays in place until the new one is complete."""
        rows, urls, raw, off = {}, {}, 0, 0
        try:
            total = int(self.dir.get("/json/stats", 15).get("stations", 0))
        except (OSError, ValueError, AttributeError, TypeError):
            total = 0
        while not (stop and stop.is_set()):
            page = self.dir.get(f"/json/stations?hidebroken=true&order=name&limit={PAGE}&offset={off}", 120)
            if not isinstance(page, list):
                raise OSError("the directory sent something unexpected")
            for d in page:
                raw += 1
                if raw % 200 == 0:
                    time.sleep(0.001)                              # let the music and the screen breathe
                try:
                    url = d.get("url_resolved") or d.get("url") or ""
                    s = make_station(self.world, str(d["stationuuid"])[:64], d.get("name"), url, d.get("homepage"), d.get("tags") or "", d.get("countrycode") or "",
                                     d.get("state") or "", d.get("language") or "", d.get("codec") or "", d.get("bitrate"), d.get("votes"),
                                     d.get("clickcount"), d.get("clicktrend"), d.get("geo_lat"), d.get("geo_long"), d.get("hls"))
                except (KeyError, TypeError, ValueError):
                    continue
                if s is None:
                    continue
                key = re.sub(r"^https?://", "", s.url).rstrip("/;")
                old = urls.get(key)
                if old:                                         # the same stream listed twice: keep the popular one
                    if (rows[old].clicks, rows[old].votes) >= (s.clicks, s.votes):
                        continue
                    del rows[old]
                urls[key] = s.uuid
                rows[s.uuid] = s
            off += len(page)
            if progress:
                progress(raw, max(total, raw), len(rows))
            if len(page) < PAGE:
                break
        if stop and stop.is_set():
            return 0
        if not rows:
            raise OSError("the directory came back empty")
        self._store(rows.values(), "rb")
        self.meta("synced", str(time.time()))
        self.sync_more(progress, set(urls), total)
        if icecast:
            try:
                self.sync_icecast()
            except (OSError, ValueError, ET.ParseError):
                pass                                            # optional extra, never worth failing over
        return len(rows)

    def sync_more(self, progress=None, have=None, count=0, only=None):
        """The smaller sources. Any of them may be down: that is fine, yesterday's copy stays."""
        key = lambda u: re.sub(r"^https?://", "", u).rstrip("/;")  # noqa: E731
        if have is None:
            have = {key(r[0]) for r in self.db.execute("SELECT url FROM stations WHERE src='rb'")}
        got = {}
        jobs = list(sources.ALL) + ([("more directories", "iprd", sources.iprd)] if not only else [])
        for name, src, fn in jobs:
            if only and src not in only:
                continue
            if progress:
                progress(count, count, name)
            try:
                new = {s.uuid: s for s in fn(make_station, self.world) if key(s.url) not in have}
            except Exception:  # noqa: BLE001 - somebody else's server, somebody else's format
                continue
            if src == "iprd":                                     # one entry per name and country is enough from a second directory
                known = {(norm(r[0]), r[1]) for r in self.db.execute("SELECT name, cc FROM stations WHERE src='rb'")}
                new = {s.uuid: s for s in {(norm(s.name), s.cc): s for s in new.values()}.values() if (norm(s.name), s.cc) not in known}
            if new:
                self._store(new.values(), src)
                got[src] = len(new)
        self.meta("more", str(time.time()))
        return got

    def sync_icecast(self, url="https://dir.xiph.org/yp.xml"):
        """Optional second source: the Icecast directory. It has no countries, so these only show up in searches."""
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=90) as r:
            data = r.read(80_000_000)
        if b"<!ENTITY" in data[:4000]:
            raise ValueError("refusing XML with entities")
        have, out = {re.sub(r"^https?://", "", s.url).rstrip("/;") for s in self.stations}, {}
        for e in ET.fromstring(data).iter("entry"):
            g = {c.tag: (c.text or "") for c in e}
            u = g.get("listen_url", "").strip()
            key = re.sub(r"^https?://", "", u).rstrip("/;")
            if key in have or not ok_url(u):
                continue
            t = g.get("server_type", "").lower()
            br = re.search(r"\d+", g.get("bitrate", ""))
            codec = "MP3" if "mpeg" in t else "AAC" if "aac" in t else "OGG" if "ogg" in t else ""
            s = make_station(self.world, "ice-" + hashlib.sha1(u.encode()).hexdigest()[:20], g.get("server_name"), u, "", g.get("genre", "").replace(" ", ","),
                             codec=codec, bitrate=int(br[0]) if br and int(br[0]) < 2000 else 0, src="ice")
            if s:
                out[s.uuid] = s
        if out:
            self._store(out.values(), "ice")
        return len(out)

    def _store(self, stations, src):
        q = f"INSERT OR REPLACE INTO stations({COLS}) VALUES({','.join('?' * len(COLS.split(',')))})"
        with self.lock, self.db:
            if src:
                self.db.execute("DELETE FROM stations WHERE src=?", (src,))
                if src == "rb":
                    self.db.execute("DELETE FROM stations WHERE src='seed'")
            self.db.executemany(q, [s.row() for s in stations])

    def fill_demo(self, n=4000):
        """A made-up planet of stations for --demo and the tests."""
        self.fixed = []
        rnd = random.Random(1818)
        cs = self.world.cities[:9000]
        w = [math.sqrt(c.pop) for c in cs]
        first = ("Radio", "Studio", "FM", "Kiss", "Mega", "Nova", "Echo", "Pulse", "Metro", "Wave", "Galaxy", "Retro", "Pirate", "Voltage", "Moon")
        last = ("One", "Plus", "Classic", "Gold", "Nights", "Express", "Underground", "Live", "Central", "Deluxe", "24", "Coast", "Machine")
        out = []
        for i, c in enumerate(rnd.choices(cs, w, k=n)):
            g, keys = rnd.choice(GENRES)
            nm = f"{rnd.choice(first)} {c.name} {rnd.choice(last)}" if rnd.random() < 0.6 else f"{c.name} {rnd.choice(keys).title()} {rnd.randint(87, 107)}.{rnd.randrange(1, 10, 2)}"
            out.append(make_station(self.world, f"demo-{i}", nm, f"demo:{i}", "", ",".join(rnd.sample(keys, min(2, len(keys)))), c.cc, c.region, "", rnd.choice(("MP3", "MP3", "AAC", "OGG")),
                                    rnd.choice((64, 96, 128, 128, 192, 256, 320)), rnd.randint(0, 9000), int(rnd.paretovariate(1.1)) % 5000, rnd.randint(-20, 40),
                                    c.lat + rnd.uniform(-.1, .1), c.lon + rnd.uniform(-.1, .1), src="demo"))
        self._store([s for s in out if s], "demo")
        self.load()

    # ---- search --------------------------------------------------------------------------------------------
    def search(self, q: str, limit: int = 0):
        """Words match anywhere (name, tags, country, city, language). Fields narrow it down, a minus sign excludes:
        jazz country:japan br:>=192 -news near:denver is:night sort:votes"""
        try:
            toks = shlex.split(q)
        except ValueError:
            toks = q.replace('"', " ").split()
        words, nots, tests, sort, near = [], [], [], "", None
        w = self.world
        for t in toks:
            neg = t.startswith("-") and len(t) > 1
            if neg:
                t = t[1:]
            k, sep, v = t.partition(":")
            k, nv = k.lower(), norm(v)
            f = None
            if sep and v:
                if k in ("cc", "country", "in"):
                    cc = w.country_code(v)
                    f = (lambda s, cc=cc: s.cc == cc)
                elif k == "continent":
                    ks = {a for a, n in (("AF", "africa"), ("AS", "asia"), ("EU", "europe"), ("NA", "north america"), ("OC", "oceania"), ("SA", "south america")) if n.startswith(nv)}
                    f = (lambda s, ks=ks: w.continent.get(s.cc) in ks)
                elif k in ("tag", "genre", "mood", "decade", "air"):
                    shelf = SHELVES.get(k, {})
                    keys = next((ks for n, ks in shelf.items() if norm(n) == nv), None) or next((ks for n, ks in shelf.items() if len(nv) > 2 and norm(n).startswith(nv)), None)
                    if k == "decade" and not keys and re.fullmatch(r"(19|20)?\d0s?", nv):
                        d = nv.rstrip("s")[-2:] + "s"
                        keys = [d, ("20" if d in ("00s", "10s", "20s") else "19") + d]
                    if keys:
                        rx = _rx(keys)
                        if k == "air":
                            f = (lambda s, rx=rx: rx.search(s.hay) is not None)
                        else:
                            f = (lambda s, rx=rx: rx.search(s.tags) is not None)
                    else:
                        f = (lambda s, v=v.lower(): v in s.tags)
                elif k in ("playing", "song", "artist"):
                    f = (lambda s, v=nv: v in norm(self.now.get(s.uuid, ("", 0))[0]))
                elif k in ("src", "source"):
                    f = (lambda s, v=nv: s.src == v)
                elif k in ("lang", "language"):
                    f = (lambda s, v=nv: v in norm(s.lang))
                elif k in ("city", "state"):
                    f = (lambda s, v=nv: v in norm(s.city + " " + s.state))
                elif k == "name":
                    f = (lambda s, v=nv: v in norm(s.name))
                elif k == "codec":
                    f = (lambda s, v=v.upper(): v in s.codec)
                elif k in ("br", "bitrate"):
                    m = re.match(r"(>=|<=|>|<|=)?(\d+)", v)
                    if m:
                        op, n = m[1] or ">=", int(m[2])
                        f = {">=": lambda s, n=n: s.bitrate >= n, "<=": lambda s, n=n: 0 < s.bitrate <= n, ">": lambda s, n=n: s.bitrate > n,
                             "<": lambda s, n=n: 0 < s.bitrate < n, "=": lambda s, n=n: s.bitrate == n}[op]
                elif k == "near":
                    p = w.find_place(v)
                    if p:
                        near = (p[1], p[2])
                        continue
                    f = (lambda s: False)
                elif k == "sort":
                    sort = v.lower()
                    continue
                elif k == "is":
                    if nv in ("day", "night", "dawn", "dusk", "morning", "evening"):
                        alt = sun_altitude(np.nan_to_num(self.lat), np.nan_to_num(self.lon))
                        later = sun_altitude(np.nan_to_num(self.lat), np.nan_to_num(self.lon), time.time() + 600)
                        ok = {"day": alt > 0, "night": alt < -6}.get(nv)
                        if ok is None:
                            up = later > alt
                            ok = (alt > -8) & (alt < 12) & (up if nv in ("dawn", "morning") else ~up)
                        ok = ok & ~np.isnan(self.lat)
                        f = (lambda s, ok=ok: 0 <= s.i < len(ok) and ok[s.i])
                    elif nv in ("fav", "favorite", "favourite"):
                        fs = set(self.favs)
                        f = (lambda s, fs=fs: s.uuid in fs)
                    elif nv == "visited":
                        vs = {q.uuid for q in self.history(5000)}
                        f = (lambda s, vs=vs: s.uuid in vs)
                    elif nv == "hifi":
                        f = (lambda s: s.bitrate >= 256 or "FLAC" in s.codec)
                    elif nv == "rising":
                        f = (lambda s: s.trend > 0)
                        sort = sort or "trend"
            if f is None:
                (nots if neg else words).append(norm(t))
            else:
                tests.append((f, neg))
        res = self.stations
        for x in words:
            if x:
                res = [s for s in res if x in s.hay]
        for x in nots:
            if x:
                res = [s for s in res if x not in s.hay]
        for f, neg in tests:
            res = [s for s in res if bool(f(s)) != neg]
        if near and res:
            idx = np.array([s.i for s in res])
            d = distance_km(near[0], near[1], self.lat[idx], self.lon[idx])
            d = np.where(np.isnan(d), 1e9, d)
            order = np.argsort(d, kind="stable")
            res = [res[i] for i in order.tolist() if d[i] < 800]
        elif words and not sort:
            full = " ".join(words)
            res = sorted(res, key=lambda s: (s.uuid in self.dead, full not in norm(s.name)))
        elif self.dead and res is not self.stations:
            res = sorted(res, key=lambda s: s.uuid in self.dead)
        keys = {"votes": lambda s: -s.votes, "clicks": lambda s: -s.clicks, "trend": lambda s: -s.trend, "bitrate": lambda s: -s.bitrate,
                "name": lambda s: norm(s.name), "country": lambda s: w.countries.get(s.cc, "~")}
        if sort in keys:
            res = sorted(res, key=keys[sort])
        elif sort == "random":
            res = random.sample(res, len(res))
        return list(res[:limit] if limit else res)

    def nearby(self, lat, lon, n=300, km=None):
        if not len(self.lat):
            return []
        d = distance_km(lat, lon, self.lat, self.lon)
        d = np.where(np.isnan(d), 1e9, d)
        k = min(n, len(d) - 1)
        idx = np.argpartition(d, k)[: k + 1] if k > 0 else np.arange(len(d))
        idx = idx[np.lexsort((idx, np.round(d[idx] / 15)))]      # within 15 km, the popular station wins
        return [self.stations[i] for i in idx.tolist() if d[i] < (km or 1e8)]

    # ---- shelves -----------------------------------------------------------------------------------------------
    def facet(self, kind):
        """[(label, count, query)] for countries, genres, languages."""
        if kind in self._facets:
            return self._facets[kind]
        out = []
        if kind == "countries":
            n = {}
            for s in self.stations:
                n[s.cc] = n.get(s.cc, 0) + 1
            out = [(self.world.countries.get(c, c), k, f"cc:{c}") for c, k in n.items() if c in self.world.countries]
            out.sort(key=lambda r: r[0])
        elif kind == "genres":
            tags = {}
            for s in self.stations:
                for t in s.tags.split(","):
                    if t:
                        tags[t] = tags.get(t, 0) + 1
            out = self._shelf("genre", tags)
            out += [("#" + t, k, f'tag:"{t}"') for t, k in sorted(tags.items(), key=lambda r: -r[1])[:400] if k > 2 and '"' not in t]
        elif kind == "moods":
            tags = {t: 1 for s in self.stations for t in s.tags.split(",") if t}
            out = self._shelf("mood", tags) + self._shelf("decade", tags)
        elif kind == "air":
            rx = [_rx(k) for k in SHELVES["air"].values()]
            n = [0] * len(rx)
            for h in (s.hay for s in self.stations):
                for g, r in enumerate(rx):
                    if r.search(h):
                        n[g] += 1
            out = [(name, n[g], f'air:"{name}"') for g, name in enumerate(SHELVES["air"]) if n[g]]
            k = sum(s.src == "kiwi" for s in self.stations)
            out.insert(2, ("Frequencies worth a visit", sum(s.src == "spot" for s in self.stations), "src:spot"))
            if k:
                out.insert(3, ("Shortwave receivers you can tune", k, "src:kiwi"))
        elif kind == "towns":
            n = {}
            for s in self.stations:
                if s.city and s.placed <= CITY:
                    n[(s.city, s.cc)] = n.get((s.city, s.cc), 0) + 1
            out = [(f"{c}, {self.world.countries.get(cc, cc)}", k, f'city:"{c}" cc:{cc}') for (c, cc), k in sorted(n.items(), key=lambda r: (-r[1], r[0]))[:1500] if '"' not in c]
        elif kind == "charts":
            out = [(n, 0, q) for n, q in CHARTS]
        elif kind == "languages":
            n = {}
            for s in self.stations:
                for t in s.lang.split(","):
                    if t.strip():
                        n[t.strip()] = n.get(t.strip(), 0) + 1
            out = [(t.title(), k, f'lang:"{t}"') for t, k in sorted(n.items(), key=lambda r: -r[1]) if '"' not in t]
        self._facets[kind] = out
        return out

    def _shelf(self, kind, tags):
        names, on = list(SHELVES[kind].items()), {}
        for g, (_, keys) in enumerate(names):                    # sort every distinct tag onto its shelves once
            rx = _rx(keys)
            for t in tags:
                if rx.search(t):
                    on.setdefault(t, []).append(g)
        n = [0] * len(names)
        for s in self.stations:
            if s.tags:
                for g in {g for t in s.tags.split(",") for g in on.get(t, ())}:
                    n[g] += 1
        return [(name, n[g], f'{kind}:"{name}"') for g, (name, _) in enumerate(names) if n[g]]

    # ---- what is playing out there
    def hunt(self, stations, on_found, stop, workers=8):
        """Ask many stations what they are playing. on_found(station, title) runs in worker threads."""
        todo = iter([s for s in stations if s.url.startswith("http") and not s.hls])
        lock = threading.Lock()

        def work():
            while not stop.is_set():
                with lock:
                    s = next(todo, None)
                if s is None:
                    return
                t = clean(peek_title(s.url), 160)
                self.now[s.uuid] = (t, time.time())
                on_found(s, t)
        ts = [threading.Thread(target=work, daemon=True) for _ in range(workers)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

    # ---- your own marks ------------------------------------------------------------------------------------------
    def toggle_fav(self, s: Station) -> bool:
        with self.lock, self.db:
            if s.uuid in self.favs:
                self.favs.remove(s.uuid)
                self.db.execute("DELETE FROM favs WHERE uuid=?", (s.uuid,))
                return False
            self.favs.append(s.uuid)
            self.db.execute("INSERT OR REPLACE INTO favs VALUES(?,?,?)", (s.uuid, time.time(), json.dumps(s.row())))
            return True

    def set_preset(self, slot: int, s: Station):
        if s.uuid not in self.favs:
            self.toggle_fav(s)
        self.presets[slot] = s.uuid
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO presets VALUES(?,?)", (slot, s.uuid))

    def preset(self, slot: int):
        return self.by_id.get(self.presets.get(slot, ""))

    def log_play(self, s: Station):
        self.dead.discard(s.uuid)
        with self.lock, self.db:
            self.db.execute("INSERT INTO plays VALUES(?,?,?)", (time.time(), s.uuid, s.name))
            self.db.execute("DELETE FROM dead WHERE uuid=?", (s.uuid,))

    def mark_dead(self, s: Station, why: str):
        self.dead.add(s.uuid)
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO dead VALUES(?,?,?)", (s.uuid, time.time(), why))

    def history(self, n=200):
        with self.lock:
            ids = [r[0] for r in self.db.execute("SELECT uuid FROM plays GROUP BY uuid ORDER BY MAX(at) DESC LIMIT ?", (n,))]
        return [self.by_id[u] for u in ids if u in self.by_id]

    def log_song(self, station: str, title: str):
        with self.lock, self.db:
            last = self.db.execute("SELECT title FROM songs ORDER BY rowid DESC LIMIT 1").fetchone()
            if title and not (last and last[0] == title):
                self.db.execute("INSERT INTO songs VALUES(?,?,?,0)", (time.time(), station, title))

    def songs(self, n=500, starred=False):
        """[(rowid, time, station, title, starred)] newest first."""
        with self.lock:
            return self.db.execute(f"SELECT rowid, at, station, title, starred FROM songs {'WHERE starred' if starred else ''} "
                                   "ORDER BY rowid DESC LIMIT ?", (n,)).fetchall()

    def star_song(self, title: str, station: str) -> bool:
        with self.lock, self.db:
            r = self.db.execute("SELECT rowid, starred FROM songs WHERE title=? ORDER BY rowid DESC LIMIT 1", (title,)).fetchone()
            if r:
                self.db.execute("UPDATE songs SET starred=? WHERE rowid=?", (0 if r[1] else 1, r[0]))
                return not r[1]
            self.db.execute("INSERT INTO songs VALUES(?,?,?,1)", (time.time(), station, title))
            return True

    # ---- playlists ---------------------------------------------------------------------------------------------------
    def import_playlist(self, path: str) -> int:
        """Add stations from an .m3u, .pls or .xspf file, as favorites."""
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        names, last = {}, ""
        for line in text.splitlines():
            if line.startswith("#EXTINF"):
                last = line.split(",", 1)[-1].strip()
            elif re.match(r"(?i)https?://", line.strip()):
                names[line.strip()], last = last, ""
        files = dict(re.findall(r"(?im)^file(\d+)=(\S+)", text))
        for k, t in re.findall(r"(?im)^title(\d+)=(.+)$", text):
            if k in files:
                names[files[k]] = t.strip()
        n = 0
        for u in parse_playlist(text, "http://localhost/"):
            s = next((x for x in self.stations if x.url == u), None)
            if s is None:
                s = make_station(self.world, "my-" + hashlib.sha1(u.encode()).hexdigest()[:20], names.get(u) or u, u, src="mine")
                if s is None:
                    continue
                self._store([s], "")
            if s.uuid not in self.favs:
                self.toggle_fav(s)
            n += 1
        self.load()
        return n

    def export_m3u(self, path: str, stations=None) -> int:
        st = stations if stations is not None else [self.by_id[u] for u in self.favs]
        Path(path).write_text("#EXTM3U\n" + "".join(f"#EXTINF:-1,{s.name}\n{s.url}\n" for s in st), encoding="utf-8")
        return len(st)
