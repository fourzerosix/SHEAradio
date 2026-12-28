"""The planet: country raster, 34,000 cities, time zones, sunlight, and placing stations that have no coordinates."""
from __future__ import annotations

import gzip
import json
import math
import time
import unicodedata
import zlib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

DATA = Path(__file__).resolve().parent / "data"
RAD = math.pi / 180.0
EARTH_KM = 6371.0
EXACT, CITY, REGION, GUESS = 0, 1, 2, 3
PLACED = ("station coordinates", "matched to the city", "matched to the region", "somewhere in the country")
CONTINENTS = {"AF": "Africa", "AN": "Antarctica", "AS": "Asia", "EU": "Europe", "NA": "North America",
              "OC": "Oceania", "SA": "South America"}


# real towns whose names are also ordinary words in a station's name
_NOT_PLACES = set("""university paradise mission orange hope liberty independence union media central gospel grace mobile enterprise victoria eden
aurora phoenix orion alpha delta omega eagle eagles lake country classic classics rock hits gold golden prime star stars sunrise sunshine sunset holiday music
radio love life live planet energy power metro nova joy peace trinity cross crown royal king queen prince princess impact freedom victory spring summer autumn winter
north south east west northwest northeast southwest southeast coast beach island islands valley village town city county park garden gardens bay harbor river mountain
mountains hill hills forest ocean pacific atlantic desert plaza center centre downtown midtown uptown online internet digital studio sound station voice student college
campus community public national federal international global world universal general capital imperial premier elite best best imperial superior normal reading nice
bath most tours split same sale salem moscow gay lady man men young old long fast fox bear buffalo wolf lion tiger falcon hawk apple cherry rose lily iris violet diamond
pearl ruby jade amber ivory silver copper bronze platinum steel iron stone marble crystal magnolia laurel cedar oak pine maple willow angel santa san saint monroe jackson
franklin madison lincoln jefferson washington hamilton houston marion florence charlotte alexandria smooth vocal salsa cumbia merengue tango polka fiesta tropical latina
latino romantica exitos clasica popular tropicana santos santiago cristo maria luz vida paz real nacional mundial del total mega mix marina mar sol luna arte cultura
stereo classico italia espana france deutschland africa america asia europe australia arena anna ada lima bari natal bergen""".split())
_KEEP = {("washington", "US"), ("houston", "US"), ("charlotte", "US"), ("phoenix", "US"), ("lima", "PE"), ("bari", "IT"), ("natal", "BR"), ("bergen", "NO"), ("santiago", "CL"),
         ("florence", "IT"), ("alexandria", "EG"), ("moscow", "RU"), ("nice", "FR"), ("split", "HR"), ("tours", "FR"), ("reading", "GB"), ("bath", "GB"), ("victoria", "CA"),
         ("hamilton", "CA"), ("santos", "BR"), ("orlando", "US")}


def norm(s: str) -> str:
    if not s.isascii():
        s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in s.lower()).split())


def _read(name: str) -> bytes:
    with gzip.open(DATA / name) as f:
        return f.read()


class City:
    __slots__ = ("name", "cc", "region", "lat", "lon", "pop", "tz")

    def __init__(self, name, cc, region, lat, lon, pop, tz):
        self.name, self.cc, self.region, self.lat, self.lon, self.pop, self.tz = name, cc, region, lat, lon, pop, tz


def unit(lat, lon):
    """Unit vectors: x toward 90 E, y toward the pole, z toward 0 N 0 E."""
    la, lo = np.asarray(lat, float) * RAD, np.asarray(lon, float) * RAD
    return np.stack((np.cos(la) * np.sin(lo), np.sin(la), np.cos(la) * np.cos(lo)), axis=-1)


class Lines:
    """Vector lines for close views, with less detail the farther away you are."""
    BORDER, STATE, RIVER = 0, 1, 2

    def __init__(self, b):
        n, m = np.frombuffer(b, "<u4", 2).tolist()

        def whole(at):
            z = sum(np.frombuffer(b, np.uint8, n, at + i * n).astype(np.int64) << (8 * i) for i in range(3))
            return np.cumsum(np.where(z & 1, -(z >> 1) - 1, z >> 1)) * 0.006
        lon, lat = whole(8) - 180, 90 - (180 - whole(8 + 3 * n))
        size = np.frombuffer(b, "<u4", m, 8 + 7 * n)
        kind = np.frombuffer(b, np.uint8, m, 8 + 7 * n + 4 * m)
        self.level = np.frombuffer(b, np.uint8, n, 8 + 6 * n)
        self.line = np.repeat(np.arange(m), size)
        self.kind, self.rank = np.repeat(kind // 32, size), np.repeat(kind % 32, size) / 2
        self.xyz = unit(lat, lon).astype(np.float32)
        self.cache = {}

    def pick(self, level, rank):
        """Segments worth drawing: (start vectors, end vectors, kind)."""
        key = level, rank
        if key not in self.cache:
            i = np.nonzero((self.level <= level) & (self.rank <= rank))[0]
            a, b = i[:-1], i[1:]
            ok = self.line[a] == self.line[b]
            if len(self.cache) > 8:
                self.cache.clear()
            self.cache[key] = self.xyz[a[ok]], self.xyz[b[ok]], self.kind[a[ok]]
        return self.cache[key]


class World:
    def __init__(self):
        meta = json.loads(_read("world.json.gz"))
        self.gw, self.gh = meta["grid"]
        self.grid = np.frombuffer(_read("world.bin.gz"), np.uint8).reshape(self.gh, self.gw)
        self.codes = meta["codes"]                             # raster value -> ISO country code
        self.index = {c: i for i, c in enumerate(self.codes) if c}
        self.countries = {k: v[0] for k, v in meta["countries"].items()}
        self.continent = {k: v[1] for k, v in meta["countries"].items()}
        self.capital = {k: v[2] for k, v in meta["countries"].items()}
        self.tz_names = meta["tz"]
        self.cities, self.by_name, self.by_cc, self.regions = [], {}, {}, {}
        for line in _read("cities.tsv.gz").decode("utf-8").split("\n"):       # biggest first
            name, cc, reg, lat, lon, pop, tz, alts = line.split("\t")
            c = City(name, cc, reg, float(lat), float(lon), int(pop), int(tz))
            self.cities.append(c)
            self.by_cc.setdefault(cc, []).append(c)
            for k in [norm(name)] + (alts.split("|") if alts else []):
                self.by_name.setdefault(k, []).append(c)
            if reg:
                self.regions.setdefault((cc, norm(reg)), c)
        for c in self.cities[:600]:
            if c.name.endswith(" City"):
                self.by_name.setdefault(norm(c.name[:-5]), []).insert(0, c)       # New York is New York City
        self.city_lat = np.array([c.lat for c in self.cities])
        self.city_lon = np.array([c.lon for c in self.cities])
        self._relief = self._lights = self._fine = self._lines = self._names = None
        self._buckets = {}
        for i, c in enumerate(self.cities):
            self._buckets.setdefault((math.floor(c.lat), math.floor(c.lon)), []).append(i)
        self._country_keys = {norm(n): cc for cc, n in self.countries.items()}
        self._country_keys.update({"usa": "US", "america": "US", "uk": "GB", "england": "GB", "scotland": "GB", "wales": "GB",
                                   "holland": "NL", "czechia": "CZ", "czech republic": "CZ", "korea": "KR", "uae": "AE",
                                   "russia": "RU", "ivory coast": "CI", "turkey": "TR", "turkiye": "TR", "vatican": "VA", "russian federation": "RU",
                                   "viet nam": "VN", "syrian arab republic": "SY", "holy see": "VA", "lao people s democratic republic": "LA",
                                   "brunei darussalam": "BN", "congo": "CG", "cote d ivoire": "CI", "macedonia": "MK", "swaziland": "SZ"})

    # ---- pictures of the whole planet, made when somebody looks --------------------------------
    @property
    def relief(self):
        """(height 0..1, hillshade about -1..1), 720 by 1440."""
        if self._relief is None:
            d = np.frombuffer(_read("relief.bin.gz"), np.uint8).reshape(720, 1440)
            z = np.cumsum(d, axis=1, dtype=np.uint8).astype(np.float32) / 250
            gy, gx = np.gradient(z)
            self._relief = z, np.clip((gx * 0.75 + gy * 0.95) * 16, -1, 1)
        return self._relief

    @property
    def lights(self):
        """City lights, 0..1, 720 by 1440."""
        if self._lights is None:
            from scipy.ndimage import gaussian_filter
            a = np.zeros((720, 1440), np.float32)
            p = np.array([c.pop for c in self.cities], np.float32)
            np.add.at(a, (((90 - self.city_lat) * 4).astype(int).clip(0, 719), ((self.city_lon + 180) * 4).astype(int) % 1440), p ** 0.55 / 900)
            self._lights = np.clip(a * 1.1 + gaussian_filter(a, 1.0) * 3.0, 0, 1) ** 0.75
        return self._lights

    @property
    def fine(self):
        """Land and lakes at a fortieth of a degree, one bit each: 7200 by 14400."""
        if self._fine is None:
            a = np.frombuffer(_read("fine.bin.gz"), np.uint8).reshape(7200, 1800)
            self._fine = np.bitwise_xor.accumulate(a, axis=0)
        return self._fine

    def land(self, lat, lon):
        """Dry land? For arrays of radians. Lakes are not."""
        iy = np.clip(((0.5 - lat / math.pi) * 7200).astype(np.int32), 0, 7199)
        ix = ((lon / (2 * math.pi) + 0.5) * 14400).astype(np.int32) % 14400
        return (self.fine[iy, ix >> 3] >> (7 - (ix & 7)).astype(np.uint8)) & 1 > 0

    @property
    def lines(self):
        """Borders, state lines and rivers."""
        if self._lines is None:
            self._lines = Lines(_read("lines.bin.gz"))
        return self._lines

    @property
    def names(self):
        """Seas, ranges, peaks and states: (name, unit vectors, kind, how close to be before it shows)."""
        if self._names is None:
            rows = json.loads(_read("names.json.gz"))
            self._names = [r[0] for r in rows], unit([r[1] for r in rows], [r[2] for r in rows]), [r[3] for r in rows], np.array([r[4] for r in rows])
        return self._names

    # ---- lookups ------------------------------------------------------------------------
    def country_at(self, lat, lon) -> str:
        y = min(int((90.0 - lat) / 180.0 * self.gh), self.gh - 1)
        x = int((lon + 180.0) / 360.0 * self.gw) % self.gw
        return self.codes[self.grid[max(y, 0), x]]

    def country_code(self, text: str) -> str:
        t = text.strip()
        if len(t) == 2 and t.upper() in self.countries:
            return t.upper()
        k = norm(t)
        if k in self._country_keys:
            return self._country_keys[k]
        k = norm(t.split(",")[0].split("(")[0])                  # "Bolivia, Plurinational State of"
        if k in self._country_keys:
            return self._country_keys[k]
        hits = [cc for n, cc in self._country_keys.items() if n.startswith(k)] if len(k) >= 3 else []
        return hits[0] if hits else ""

    def nearest_city(self, lat, lon) -> City:
        """The city people would name: close by, with bigger ones pulling harder than their suburbs."""
        r, k = int(math.floor(lat)), int(math.floor(lon))
        near = [i for a in (-1, 0, 1) for b in (-1, 0, 1) for i in self._buckets.get((r + a, (k + b + 180) % 360 - 180), ())]
        if near:
            best, cl = (0.0, None), math.cos(lat * RAD)
            for i in near:
                c = self.cities[i]
                d = 111.2 * math.hypot(c.lat - lat, ((c.lon - lon + 180) % 360 - 180) * cl)
                sc = (c.pop + 500) ** 0.5 / (d + 4) ** 1.6
                if d < 90 and sc > best[0]:
                    best = (sc, c)
            if best[1]:
                return best[1]
        d = (self.city_lat - lat) ** 2 + (((self.city_lon - lon + 180) % 360 - 180) * math.cos(lat * RAD)) ** 2
        return self.cities[int(d.argmin())]

    def find_place(self, text: str):
        """'tokyo', 'paris, us', 'japan', '64.1,-21.9' -> (label, lat, lon, zoom) or None."""
        p = [q.strip() for q in text.split(",") if q.strip()]
        try:
            if len(p) == 2:
                la, lo = float(p[0]), float(p[1])
                if abs(la) <= 90 and abs(lo) <= 180:
                    return f"{la:.2f}, {lo:.2f}", la, lo, 5.0
        except ValueError:
            pass
        if not p:
            return None
        cc = self.country_code(p[0]) if len(p) == 1 else ""
        if cc and norm(p[0]) in self._country_keys or (cc and len(p[0]) == 2):
            la, lo = self.country_center(cc)
            return self.countries[cc], la, lo, 2.4
        cand = self.by_name.get(norm(p[0]), [])
        if len(p) > 1:
            want, reg = self.country_code(p[1]), norm(p[1])
            cand = [c for c in cand if c.cc == want or norm(c.region).startswith(reg)]
        if not cand:
            k = norm(p[0])
            cand = [c for c in self.cities if norm(c.name).startswith(k)][:1] if len(k) >= 3 else []
        if cand:
            c = max(cand, key=lambda c: c.pop)
            return f"{c.name}, {self.countries.get(c.cc, c.cc)}", c.lat, c.lon, 5.0
        if cc:
            la, lo = self.country_center(cc)
            return self.countries[cc], la, lo, 2.4
        return None

    def country_center(self, cc):
        cs = self.by_cc.get(cc, [])[:12]
        if not cs:
            i = self.index.get(cc)
            if i is None:
                return 0.0, 0.0
            ys, xs = np.nonzero(self.grid == i)
            return 90 - float(ys.mean()) / self.gh * 180, float(xs.mean()) / self.gw * 360 - 180
        w = np.array([math.sqrt(c.pop + 1) for c in cs])
        return float((w * [c.lat for c in cs]).sum() / w.sum()), float((w * [c.lon for c in cs]).sum() / w.sum())

    # ---- placing stations ------------------------------------------------------------------
    def locate(self, cc: str, state: str, name: str, key: str):
        """Best guess for a station without coordinates: (lat, lon, city, how)."""
        cc = cc.upper()
        for part in [state] + state.replace("/", ",").replace("-", ",").replace("(", ",").split(","):
            k = norm(part)
            if len(k) < 2:
                continue
            r = self.regions.get((cc, k))
            for c in self.by_name.get(k, ()):
                if c.cc == cc and (r is None or c.pop > 200000):             # Wyoming is a state first, and a town in Michigan second
                    return c.lat, c.lon, c, CITY
            c = r
            if c:
                return self._jitter(c, key, 0.10) + (c, REGION)
        words = norm(name).split()
        for n in (2, 1):                                                         # "Montana Public Radio"
            for i in range(len(words) - n + 1):
                k = " ".join(words[i:i + n])
                c = self.regions.get((cc, k)) if len(k) > 3 and k not in _NOT_PLACES else None
                if c and not any(q.cc == cc and q.pop > 200000 for q in self.by_name.get(k, ())):
                    return self._jitter(c, key, 0.10) + (c, REGION)
        best = None
        for n in (3, 2, 1):
            for i in range(len(words) - n + 1):
                k = " ".join(words[i:i + n])
                if len(k) < 4 or k.isdigit() or (n == 1 and k in _NOT_PLACES and (k, cc) not in _KEEP):
                    continue
                for c in self.by_name.get(k, ()):
                    if c.cc == cc and (c.pop > 40000 or n > 1) and (best is None or c.pop > best.pop):
                        best = c
            if best:
                return best.lat, best.lon, best, CITY
        cs = self.by_cc.get(cc)
        if not cs:
            if cc in self.index:
                la, lo = self.country_center(cc)
                return la, lo, None, GUESS
            return math.nan, math.nan, None, GUESS
        cs = cs[:12]
        total = sum(math.sqrt(c.pop + 1) for c in cs)
        x = (zlib.crc32(key.encode()) / 2 ** 32) * total
        for c in cs:
            x -= math.sqrt(c.pop + 1)
            if x <= 0:
                break
        return self._jitter(c, key, 0.35) + (c, GUESS)

    def _jitter(self, c, key, amt):
        h = zlib.crc32(b"j" + key.encode())
        la = c.lat + ((h & 0xFFFF) / 65535 - 0.5) * amt
        lo = c.lon + ((h >> 16) / 65535 - 0.5) * amt
        return (la, lo) if self.country_at(la, lo) == c.cc else (c.lat, c.lon)

    # ---- time -----------------------------------------------------------------------------------
    def local_time(self, tz: int) -> datetime:
        try:
            return datetime.now(ZoneInfo(self.tz_names[tz]))
        except Exception:  # noqa: BLE001 - no tz database on this machine
            return datetime.now(timezone.utc)


def sun_position(ts=None):
    """Latitude and longitude where the sun is straight overhead (good to about half a degree)."""
    d = (time.time() if ts is None else ts) / 86400.0 + 2440587.5 - 2451545.0
    g = (357.529 + 0.98560028 * d) * RAD
    q = 280.459 + 0.98564736 * d
    lam = (q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) * RAD
    e = 23.439 * RAD
    dec = math.asin(math.sin(e) * math.sin(lam))
    ra = math.atan2(math.cos(e) * math.sin(lam), math.cos(lam)) / RAD
    gmst = (18.697374558 + 24.06570982441908 * d) % 24 * 15
    return dec / RAD, (ra - gmst + 180) % 360 - 180


def sun_altitude(lat, lon, ts=None):
    """Degrees above the horizon. Works on arrays."""
    sl, so = sun_position(ts)
    s = np.sin(np.asarray(lat) * RAD) * math.sin(sl * RAD) + \
        np.cos(np.asarray(lat) * RAD) * math.cos(sl * RAD) * np.cos((np.asarray(lon) - so) * RAD)
    return np.arcsin(np.clip(s, -1, 1)) / RAD


def distance_km(lat0, lon0, lat, lon):
    lat, lon = np.asarray(lat) * RAD, np.asarray(lon) * RAD
    a = np.sin((lat - lat0 * RAD) / 2) ** 2 + math.cos(lat0 * RAD) * np.cos(lat) * np.sin((lon - lon0 * RAD) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
