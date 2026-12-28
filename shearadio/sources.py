"""More places to find stations than one directory: each function returns a list of Station objects and touches one public source."""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import urllib.request
from urllib.parse import urlsplit

from .geo import DATA
from .kiwi import SPOTS
from .stream import UA, ok_url
from .term import clean

IPRD = "https://iprd-org.github.io/iprd/site_data/metadata/catalog.json"
KIWI = "http://rx.linkfanel.net/kiwisdr_com.js"
WX = "https://wxradio.org"
MICS = "https://locus.creacast.com:9443"
ORCA = "https://live.orcasound.net/api/json/feeds"


def fetch(url, limit=60_000_000, timeout=60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = r.read(limit)
        return gzip.decompress(d) if r.headers.get("Content-Encoding") == "gzip" else d


def uid(kind, url):
    return kind + "-" + hashlib.sha1(url.encode()).hexdigest()[:20]


def iprd(make, world, data=None):
    """International Public Radio Directory (MIT): only the streams its robot found working lately."""
    out = []
    for s in json.loads(data or fetch(IPRD))["stations"]:
        try:
            st = max(s["streams"], key=lambda q: q.get("reliability", 0))
            if st.get("reliability", 0) < 0.9:
                continue
            web = s.get("website") or ""
            tags = [t for t in (s.get("tags") or s.get("genres") or []) if t.lower() not in ("unknown", "variety")]
            out.append(make(world, uid("iprd", st["url"]), s["name"], st["url"], "" if "tunein" in web else web, ",".join(tags), world.country_code(s.get("country", "")),
                            codec="" if st.get("format") == "Unknown" else st.get("format", ""), bitrate=st.get("bitrate", 0), src="iprd"))
        except (KeyError, TypeError, ValueError):
            continue
    return [s for s in out if s]


def starter(make, world):
    """The snapshot of that directory which ships with the program, so the globe is never empty."""
    out = []
    for name, url, cc, tags in json.loads(gzip.decompress((DATA / "starter.json.gz").read_bytes())):
        out.append(make(world, uid("iprd", url), name, url, "", tags, cc, src="iprd"))
    return [s for s in out if s]


def anywhere(world, text):
    """A city mentioned in free text, whatever the country."""
    words = [w for w in re.split(r"[^\w]+", text) if w]
    best = None
    for n in (3, 2, 1):
        for i in range(len(words) - n + 1):
            for c in world.by_name.get(" ".join(words[i:i + n]).lower(), ())[:1]:
                if c.pop > 60000 and len(c.name) > 3 and (best is None or c.pop > best.pop):
                    best = c
        if best:
            return best
    return None


def icecast_mounts(base, data=None):
    """Every stream on one Icecast server, through its official status-json.xsl."""
    src = json.loads(re.sub(rb":\s*-\s*,", b": null,", data or fetch(base + "/status-json.xsl", 8_000_000, 25)))["icestats"].get("source", [])
    for s in [src] if isinstance(src, dict) else src:
        path = urlsplit(s.get("listenurl") or "").path
        if len(path) > 1:
            yield base + path, path.strip("/"), s


def weather(make, world, data=None):
    """NOAA weather radio, relayed by volunteers at wxradio.org (Canada closed its network in March 2026). Not for emergencies."""
    out = []
    for url, mount, s in icecast_mounts(WX, data):
        m = re.match(r"([A-Z]{2})-(.+?)-([A-Z]{2,3}\d+\w*)", mount)
        st, city, call = m.groups() if m else ("", mount, "")
        city = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", city).replace("_", " ").replace("-", " ")
        cc = "CA" if st in ("AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT") else "US"
        out.append(make(world, uid("wx", url), f"Weather Radio {call} {city} {st}".replace("  ", " "), url, "https://noaaweatherradio.org/",
                        "weather radio,noaa,weather", cc, city, "english", "MP3" if "mpeg" in (s.get("server_type") or "") else "", s.get("bitrate") or 0, src="wx"))
    return [s for s in out if s]


def microphones(make, world, data=None):
    """Locus Sonus open microphones: gardens, harbors, forests and rooftops, live."""
    out = []
    for url, mount, s in icecast_mounts(MICS, data):
        text = clean(re.sub(r"[_.-]+", " ", re.sub(r"\.(ogg|mp3|opus)$", "", mount)))
        c = anywhere(world, text + " " + str(s.get("server_description") or ""))
        out.append(make(world, uid("mic", url), f"Open microphone: {text.title()}", url, "https://locusonus.org/soundmap/", "open microphone,soundscape,nature,field recording",
                        c.cc if c else "", "", "", "OGG" if "ogg" in (s.get("server_type") or "") else "", lat=c.lat if c else None, lon=c.lon if c else None, src="mic"))
    return [s for s in out if s]


NODES = [("Orcasound Lab", "rpi_orcasound_lab", 48.558, -123.174), ("North San Juan Channel", "rpi_north_sjc", 48.591, -123.059),
         ("Port Townsend", "rpi_port_townsend", 48.136, -122.760), ("Bush Point", "rpi_bush_point", 48.034, -122.604),
         ("Sunset Bay", "rpi_sunset_bay", 47.865, -122.334), ("Point Robinson", "rpi_point_robinson", 47.388, -122.373)]


def hydrophones(make, world, data=None):
    """Orcasound: microphones under the Salish Sea, where the killer whales are."""
    nodes = NODES
    try:
        nodes = []
        for d in json.loads(data or fetch(ORCA, 2_000_000, 20))["data"]:
            a = d["attributes"]
            p = a.get("location_point") or {}
            lo, la = (p.get("coordinates") or [None, None])[:2]
            if a.get("visible", True):
                nodes.append((a["name"], a["node_name"], la, lo, a.get("bucket") or "audio-orcasound-net"))
        nodes = nodes or NODES
    except (OSError, ValueError, KeyError, TypeError):
        nodes = NODES
    out = []
    for n in nodes:
        url = f"orca:{n[4] if len(n) > 4 else 'audio-orcasound-net'}/{n[1]}"
        if re.fullmatch(r"orca:[a-z0-9.-]+/[A-Za-z0-9_-]+", url):
            out.append(make(world, uid("sea", url), f"Hydrophone: {n[0]}", url, "https://live.orcasound.net/", "hydrophone,ocean,whales,orca,underwater,nature", "US", "Washington",
                            codec="AAC", hls=1, lat=n[2], lon=n[3], src="sea"))
    return [s for s in out if s]


def receivers(make, world, data=None):
    """Public KiwiSDR shortwave receivers whose owners allow other programs. votes carries the signal-to-noise score."""
    text = (data or fetch(KIWI, 8_000_000, 30)).decode("utf-8", "replace")
    text = text[text.index("["):text.rindex("]") + 1]
    out = []
    for r in json.loads(re.sub(r",\s*(?=[\]}])", "", text)):
        try:
            u = urlsplit(r["url"])
            host, port = u.hostname or "", u.port or 80
            if u.scheme != "http" or not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", host) or host.endswith("proxy.kiwisdr.com"):
                continue                                           # the shared proxy is for browsers
            if str(r.get("offline", "no")).lower() in ("yes", "true", "1") or int(r.get("ext_api") or 0) < 1:
                continue
            if int(r.get("users") or 0) >= int(r.get("users_max") or 4):
                continue
            g = r.get("gps") or ""
            la, lo = (float(q) for q in (re.findall(r"-?\d+\.?\d*", g)[:2] if isinstance(g, str) else g[:2]))
            snr = max([int(q) for q in re.findall(r"\d+", str(r.get("snr") or r.get("snr_hf") or 0))] or [0])
            url = f"kiwi:{host}:{port}/7200/lsb"
            place = clean(r.get("loc") or r.get("name"), 60)
            out.append(make(world, uid("kiwi", f"{host}:{port}"), f"Shortwave receiver: {place}", url, f"http://{host}:{port}/", "shortwave receiver,sdr,ham radio",
                            world.country_at(la, lo), "", "", "SDR", votes=min(snr, 60), lat=la, lon=lo, src="kiwi"))
        except (KeyError, TypeError, ValueError):
            continue
    return [s for s in out if s]


def spots(make, world):
    """Frequencies worth a visit. Playing one picks a receiver that is likely to hear it."""
    out = []
    for name, khz, mode, at, tags in SPOTS:
        la, lo = at or (None, None)
        s = make(world, f"spot-{khz:g}-{mode}", name, f"spot:{khz:g}/{mode}", "", "shortwave," + tags, "", codec=f"{khz / 1000:g}M", lat=la, lon=lo, src="spot")
        if s:
            s.bitrate, s.city, s.cc = 0, "", ""
            out.append(s)
    return out


AGENTS = [("Backlink Broadcast, run by an AI (Gemini)", "https://streaming.live365.com/a13541"), ("Thinking Frequencies, run by an AI (Claude)", "https://streaming.live365.com/a46431"),
          ("OpenAIR, run by an AI (GPT)", "https://streaming.live365.com/a81044"), ("Grok and Roll, run by an AI (Grok)", "https://streaming.live365.com/a15419")]
ROBOTS = [("The Frequency, an all-AI station", "https://stream.bestairadio.com/live", "comedy,talk", "https://bestairadio.com"),
          ("MELODEATH.AI, metal made by machines", "https://a7.asurahosting.com/listen/melodeath.ai_radio_station/radio.mp3", "melodic death metal,metal", "https://www.ai-metal-radio-station.nl/")]
FARM = "http://audio.wavefarm.org"
FARMED = [("Here GOES: a weather satellite, turned into sound", "heregoes", "space weather,satellite"), ("Solar Radio: it sings when the sun is out", "solarradio", "solar powered,sound art"),
          ("Wave Farm pond station", "pondstation", "pond,soundscape,nature sounds"), ("Weather Warlock: a synthesizer played by the weather", "weatherwarlock", "weather,sound art"),
          ("On the 1s: road noise turned into saxophone", "trafficsaxx", "sound art"), ("The Listening Apiary: inside a beehive", "listening-apiary", "bees,nature sounds,soundscape"), ("WGXC 90.7 Radio for Open Ears", "wgxc", "community radio,experimental,freeform")]


def curiosities(make, world):
    """Stations run by AI agents, and sound art made of weather, satellites, bees and traffic. Checked by hand in December 2026."""
    out = [make(world, uid("ai", u), n, u, "https://andonlabs.com/radio", "ai agent,ai radio,experimental", "US", "", "english", "MP3", lat=37.77, lon=-122.42, src="ai") for n, u in AGENTS]
    out += [make(world, uid("ai", u), n, u, h, "ai radio,ai generated," + t, "", "", "english", "MP3", src="ai") for n, u, t, h in ROBOTS]
    out += [make(world, uid("art", m), n, f"{FARM}/{m}.mp3", "https://wavefarm.org/", "sound art,experimental," + t, "US", "", "", "MP3", lat=42.32, lon=-74.08, src="art") for n, m, t in FARMED]
    return [s for s in out if s]


def shea_fm(make, world):
    """Our own station. It lives where the snow is."""
    return make(world, "sheafm", "Shea FM", "booth:", "", "our own station,original music,dj shea,montana", "US", "Montana", "english", "LIVE", lat=46.60, lon=-112.04, src="shea")


def forecasts(make, world):
    """Shea's world weather: a spoken forecast for the biggest city of every country, and every other very big city."""
    out, seen = [shea_fm(make, world)], set()
    for c in world.cities[:9000]:
        if c.cc in seen and c.pop < 2_500_000 or (c.cc, c.name) in seen:
            continue
        seen |= {c.cc, (c.cc, c.name)}
        out.append(make(world, f"wx-{c.cc}-{c.name}", f"Shea's World Weather: {c.name}", f"wx:{c.lat:.2f}/{c.lon:.2f}/{c.cc}/{c.name}", "https://open-meteo.com/", "weather radio,weather,forecast", c.cc,
                        lang="english", codec="SHEA", lat=c.lat, lon=c.lon, src="shea"))
    for name, cc in (("Helena", "US"), ("Missoula", "US"), ("Bozeman", "US"), ("Whitefish", "US"), ("Hamilton", "US")):
        c = next((k for k in world.by_name.get(name.lower(), ()) if k.cc == cc and k.region == "Montana"), None)
        if c:
            out.append(make(world, f"wx-MT-{c.name}", f"Shea's World Weather: {c.name}, Montana", f"wx:{c.lat:.2f}/{c.lon:.2f}/{cc}/{c.name}, Montana", "https://open-meteo.com/", "weather radio,weather,forecast,montana", cc,
                            lang="english", codec="SHEA", lat=c.lat, lon=c.lon, src="shea"))
    return [s for s in out if s]


ALL = (("weather radio", "wx", weather), ("open microphones", "mic", microphones), ("hydrophones", "sea", hydrophones), ("shortwave receivers", "kiwi", receivers))
assert ok_url(IPRD)
