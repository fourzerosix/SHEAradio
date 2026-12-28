#!/usr/bin/env python3
"""The station book for the web player: stations.json. Usage: stations.py OUT

Built from the program's own catalog, so stations without coordinates are placed on the map by city, and genres are the same as in the
terminal. Downloads the current directory when it can; without a network it uses the snapshot that ships with the program.
A web page may only play https, so http stations are listed only when their host is known to answer on https too.
"""
import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shearadio.catalog import GENRES, Catalog, _rx  # noqa: E402
from shearadio.geo import REGION, World  # noqa: E402


def site_of(url):
    return ".".join((urlsplit(url).hostname or "").split(".")[-2:])


def main():
    world = World()
    with tempfile.TemporaryDirectory() as tmp:
        cat = Catalog(world, Path(tmp) / "book.db")
        try:
            print("directory:", cat.sync(), "stations")
            cat.load()
        except Exception as e:  # noqa: BLE001 - the site must build without the directory
            print("directory not reachable, using the snapshot:", str(e)[:120])
        stations = list(cat.stations)
    good = Counter(site_of(s.url) for s in stations if s.url.startswith("https://"))
    names, rules = [n for n, _ in GENRES], [_rx(k) for _, k in GENRES]
    rows, seen = [], set()
    for s in sorted(stations, key=lambda s: (-s.clicks, -s.votes)):
        url = s.url
        if s.lat is None or s.src in ("wx",) and not url.startswith("https"):
            continue
        if url.startswith("http://"):
            if urlsplit(url).port or good[site_of(url)] < 5:
                continue
            url = "https://" + url[7:]
        if not url.startswith("https://") or re.search(r"\.(m3u|pls|asx|xspf)(\?|$)", url) or s.codec in ("FLV", "WMA"):
            continue
        key = url.split("?")[0].rstrip("/;")
        if key in seen:
            continue
        seen.add(key)
        tags = [t.strip() for t in s.tags.split(",")]
        g = [i for i, r in enumerate(rules) if any(r.search(t) for t in tags)]
        region = s.city or s.state or (world.nearest_city(s.lat, s.lon).region if s.placed == REGION else "")
        rows.append([s.name[:70], url, round(s.lat, 2), round(s.lon, 2), ", ".join(x for x in (region, world.countries.get(s.cc, "")) if x), g,
                     s.uuid if s.src == "rb" else "", 1 if s.hls or ".m3u8" in url else 0])
    out = Path(sys.argv[1]) / "stations.json"
    out.write_text(json.dumps({"genres": names, "rows": rows}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(rows):,} stations for the web, {out.stat().st_size / 1e6:.1f} MB, {sum(bool(r[5]) for r in rows):,} with a genre")


main()
