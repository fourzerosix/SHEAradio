"""Command line. With no arguments it opens the radio; with a command it does one thing and leaves."""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import __version__, config

EPILOG = """commands (all work without the full-screen interface):
  play WORDS...          play the best match, e.g.  play kexp   play jazz country:japan br:>=192
  search WORDS...        list matching stations (--json for scripts)
  random [WORDS...]      play something, anywhere
  update                 download the full station directory now
  countries | genres     what is on the shelves
  favorites              list your favorites
  songs [--starred]      every song title you have heard, newest first
  hunt WORDS...          ask 400 stations what they are playing right now, list the ones that match
  voice [install|test]   DJ Shea's voice: what is installed, fetch it, or hear it
  voice install german   teach her a language: german dutch norwegian icelandic ukrainian greek catalan polish russian
  mind [on|off|ADDRESS|MODEL]
                         let DJ Shea think with a language model (Ollama, or any OpenAI-style server)
  ask WORDS...           ask her for something, e.g.  ask something sad from brazil
  send [setup|test]      send the song you are hearing to your phone or email
  tapes                  list your recordings (play one with: tapes play 1)
  tapes export N [mp3|flac|wav|ogg] [FOLDER]
                         save a copy anybody can open; default mp3, into Downloads
  weather PLACE...       the weather there, now
  import FILE            add stations from an .m3u, .pls or .xspf file to your favorites
  export FILE            write your favorites as an .m3u playlist
  ctl COMMAND            control a running SHEAradio: pause next prev random mute live record keep off
                         vol +5 | vol 40 | play WORDS | preset 3 | star | send | ask WORDS | talk | onair | status

search words: plain words match name, tags, country, city and language. Fields:
  country:japan  genre:"hip hop"  tag:bebop  lang:french  city:berlin  near:denver  continent:africa
  codec:aac  br:>=192  is:day is:night is:dawn is:dusk is:fav is:hifi is:rising  sort:votes  -news
  mood:"rainy day"  decade:80s  air:ham  air:"police, fire and scanner"  is:visited
"""


def parser():
    p = argparse.ArgumentParser(prog="shearadio", description="All the world, on one dial: a terminal radio named for Shea, a very good dog.",
                                epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", nargs="*", metavar="COMMAND", help="see below; leave it out to open the radio")
    p.add_argument("--version", action="version", version=f"SHEAradio {__version__}")
    p.add_argument("--stage", help="open on this stage: globe, 'car dash', cathedral, boombox, shortwave, satellite, 'city walk', campfire, spectrum, vinyl...")
    p.add_argument("--wallpaper", choices=("ocean", "ocean-bw", "sunrise", "none"), help="a picture behind everything: Shea and Momma on the ocean, or Shea at sunrise")
    p.add_argument("--theme", help="color theme (shearadio --list-themes)")
    p.add_argument("--list-themes", action="store_true")
    p.add_argument("--color", choices=("auto", "truecolor", "256"), help="force the color depth (default: auto)")
    p.add_argument("--fps", type=int, help="frames per second, 5-60 (default 40; try 12 on a slow link)")
    p.add_argument("--picture", choices=("auto", "pixels", "dots", "mosaic", "blocks"), help="how to draw pictures (default: real pixels if the terminal can, else dots)")
    p.add_argument("--globe", help="globe style: map, topography, 'city lights', 'snow globe', blueprint")
    p.add_argument("--nerd", action="store_true", help="start in nerd mode")
    p.add_argument("--no-mouse", action="store_true")
    p.add_argument("--output", default=None, choices=("auto", "pulse", "pipewire", "alsa", "portaudio", "none"), help="sound output")
    p.add_argument("--device", help="output device name")
    p.add_argument("--volume", type=int, metavar="0-100")
    p.add_argument("--speaker", help="Hi-Fi, 'Car dash', Transistor, Cathedral, Boombox, Shortwave, Gramophone")
    p.add_argument("--sleep", type=float, metavar="MIN", help="play/random: stop after this many minutes")
    p.add_argument("--at", metavar="HH:MM", help="play/random: wait until this time (an alarm clock)")
    p.add_argument("--record", action="store_true", help="play/random: record too")
    p.add_argument("--limit", type=int, default=25, help="search: how many results")
    p.add_argument("--json", action="store_true", help="search/status: machine readable")
    p.add_argument("--starred", action="store_true", help="songs: only bookmarked ones")
    p.add_argument("--no-update", action="store_true", help="do not refresh the station book in the background")
    p.add_argument("--dj", action="store_true", help="start with DJ Shea in the booth")
    p.add_argument("--no-splash", action="store_true")
    p.add_argument("--demo", action="store_true", help="a make-believe planet with synthesized stations: no network, no ffmpeg")
    p.add_argument("--doctor", action="store_true", help="check sound, ffmpeg, terminal and network")
    p.add_argument("--selftest", action="store_true", help="quick offline check of the receiver, the map and the interface")
    return p


def doctor() -> int:
    from .audio import NO_FFMPEG, AudioError, find_ffmpeg, open_sink
    from .catalog import Directory
    from .term import detect_color
    bad = 0

    def say(ok, what, detail=""):
        nonlocal bad
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {what:<12} {detail}")

    print(f"SHEAradio {__version__}, Python {sys.version.split()[0]} on {sys.platform}")
    ff = find_ffmpeg()
    say(bool(ff), "ffmpeg", ff or "\n" + NO_FFMPEG)
    try:
        s = open_sink("auto")
        s.close()
        say(True, "sound", s.name)
    except (AudioError, OSError) as e:
        say(False, "sound", f"{e}\n        Linux: install pulseaudio-utils (pacat). macOS: pip install sounddevice")
    d = detect_color()
    say(True, "colors", d + ("" if d == "truecolor" else "  (if your terminal can do 24-bit color, try --color truecolor)"))
    enc = (sys.stdout.encoding or "").lower().replace("-", "")
    say(enc == "utf8", "unicode", enc + ("" if enc == "utf8" else "  (set LANG to a UTF-8 locale, e.g. C.UTF-8)"))
    try:
        st = Directory(os.environ.get("SHEA_API", "")).get("/json/stats", 10)
        say(True, "directory", f"{st.get('stations', 0):,} stations listed, {st.get('stations_broken', 0):,} of them broken")
    except (OSError, ValueError, AttributeError) as e:
        say(False, "directory", f"{e}\n        behind a proxy? set https_proxy")
    return 1 if bad else 0


def headless(args, station, backups) -> int:
    from .engine import Engine
    if args.at:
        try:
            h, m = (int(v) for v in args.at.split(":"))
            now = datetime.now()
            when = now.replace(hour=h, minute=m, second=0, microsecond=0)
        except ValueError:
            print("--at wants a time like 07:30", file=sys.stderr)
            return 2
        if when <= now:
            when += timedelta(days=1)
        print(f"{station.name} will come on at {when:%a %H:%M}. Leave this running.")
        time.sleep(max((when - datetime.now()).total_seconds(), 0))
    cfg = config.load()
    e = Engine(args.output or cfg.get("output", "auto"), args.device or cfg.get("device"))
    e.volume = (args.volume if args.volume is not None else 100 * cfg.get("volume", 0.7)) / 100
    e.static_on = bool(cfg.get("static", True)) and sys.stdout.isatty()
    if args.speaker:
        e.chain.set_speaker(speaker(args.speaker))
    if station.url.startswith("wx:"):
        from .dj import DJ
        e.speak = DJ(lambda x: None).render
    if station.url == "booth:":
        from .booth import Booth
        e.booth = Booth(cfg)
    e.on_title = lambda t: print(f"  {datetime.now():%H:%M}  {t}", flush=True) if t else None
    e.start()
    rest = [s for s in backups if s is not station]
    e.tune(station.url, station.name)
    print(f"{station.name}   [{station.quality}]   Ctrl-C stops", flush=True)
    end = time.monotonic() + args.sleep * 60 if args.sleep else None
    warned = False
    try:
        while end is None or time.monotonic() < end:
            time.sleep(0.2)
            if e.sink_error and not warned:
                warned = True
                print(f"no sound output: {e.sink_error}", file=sys.stderr)
            if args.record and not e.rec and e.status == "playing":
                print("  recording to", e.start_recording(config.record_dir(cfg), cfg.get("split_songs", True)))
            if e.status == "off" and station.url.startswith("file:"):
                break
            if e.status == "failed":
                print(f"  {station.name}: {e.error}", file=sys.stderr)
                if not rest:
                    return 1
                station = rest.pop(0)
                print(f"trying {station.name}")
                e.tune(station.url, station.name)
    except KeyboardInterrupt:
        print()
    finally:
        e.shutdown()
    return 0


def tape_shelf(words, args, p) -> int:
    from . import tapes
    cfg = config.load()
    rows = tapes.shelf(config.record_dir(cfg))
    if not words:
        for i, t in enumerate(rows[: args.limit], 1):
            print(f"{i:>4}  {datetime.fromtimestamp(t.at):%Y-%m-%d %H:%M}  {t.size / 1e6:>7.1f} MB  {t.path.suffix[1:]:<5} {t.title}   ({t.station})")
        if not rows:
            print(f"no recordings in {config.record_dir(cfg)}", file=sys.stderr)
        return 0 if rows else 1
    if words[0] not in ("export", "play") or len(words) < 2 or not words[1].isdigit() or not 0 < int(words[1]) <= len(rows):
        p.error("try: tapes | tapes play 1 | tapes export 1 mp3 ~/Desktop")
    t = rows[int(words[1]) - 1]
    if words[0] == "play":
        from .geo import World  # noqa: F401 - keeps start-up errors in one place
        s = type("S", (), {"name": t.title, "url": f"file:{t.path}", "quality": t.path.suffix[1:]})()
        return headless(args, s, [])
    try:
        out = tapes.export(t, words[2].lower().lstrip(".") if len(words) > 2 else "mp3", Path(os.path.expanduser(words[3])) if len(words) > 3 else tapes.export_dir(cfg))
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    print(out)
    return 0


def mind(words) -> int:
    from .mind import Mind
    cfg = config.load()
    if words:
        w = words[0]
        if w == "off":
            cfg["mind"] = False
        elif re.match(r"https?://", w):
            cfg.update(mind=True, mind_url=w)
            cfg.pop("mind_model", None)
        else:
            cfg["mind"] = True
            if w != "on":
                cfg["mind_model"] = w
    m = Mind(cfg)
    if not cfg.get("mind"):
        config.save(cfg)
        print("DJ Shea uses her own lines. To give her a language model: shearadio mind on")
        return 0
    try:
        have = m.models()
        if cfg.get("mind_model") not in have:
            if cfg.get("mind_model"):
                print(f"no model called {cfg['mind_model']} there. It has: {', '.join(have)}", file=sys.stderr)
                return 1
            m.model()
        print(f"thinking with {m.model()} at {m.url}")
        print("  " + (m.line("Say hello to your listener.", {}, cfg.get("dj_persona", "")) or f"(no answer: {m.why})"))
        print("others there: " + ", ".join(q for q in have if q != m.model())) if len(have) > 1 else None
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"no language model at {m.url}: {e}\nThe easy way: install Ollama (ollama.com), then: ollama pull llama3.2", file=sys.stderr)
        return 1
    config.save(cfg)
    return 0


def send_song(words) -> int:
    from . import control, send
    cfg = config.load()
    if words[:1] == ["setup"]:
        ready = send.setup(cfg)
        config.save(cfg)
        print("Ready. Try: shearadio send test" if ready else "Nothing set up. The code to scan (@ in the radio) works without any of this.")
        return 0
    if words[:1] == ["test"]:
        n = send.Note("The Sled Dogs - Dandelions for Lunch", "Shea FM", "Helena, Montana")
    else:
        try:
            st = control.send("status")
        except (OSError, ValueError, AttributeError):
            print("SHEAradio is not running", file=sys.stderr)
            return 1
        if not st.get("station"):
            print("nothing is playing", file=sys.stderr)
            return 1
        n = send.Note(st.get("title", ""), st["station"], st.get("place", ""), st.get("url", ""))
    done = 0
    for name, ready, go in (("phone", cfg.get("send_phone"), lambda: send.push(cfg["send_phone"], n)), ("email", cfg.get("smtp_host") and cfg.get("send_email"), lambda: send.mail(cfg, n))):
        if ready:
            try:
                go()
                done += 1
                print(f"{n.title}: sent to your {name}")
            except Exception as e:  # noqa: BLE001 - whatever the server said, say it
                print(f"{name}: {e}", file=sys.stderr)
    if not done:
        print("nowhere to send it yet: shearadio send setup", file=sys.stderr) if not (cfg.get("send_phone") or cfg.get("smtp_host")) else None
        return 1
    return 0


def voice(words, args) -> int:
    from . import dj
    if words[:1] == ["install"] and len(words) > 1:
        k = dj.speaks(words[1])
        if not k:
            print(f"she can learn: {', '.join(v[0].lower() for v in dj.MORE.values())}", file=sys.stderr)
            return 1
        try:
            dj.install(k, lambda f, a, b: print(f"\r  {f} {a / 1e6:.0f} of {b / 1e6:.0f} MB", end="", flush=True))
        except OSError as e:
            print(f"\n{e}", file=sys.stderr)
            return 1
        print(f"\nDJ Shea speaks {dj.SPOKEN[k]} now" + ("" if dj.tongue_ready(k) else ', once you have: pip install "shearadio[languages]"'))
        return 0
    if words[:1] == ["install"]:
        want = next((n for n, have, ok in dj.engines() if n in dj.FILES and have and not ok), None)
        if want is None:
            if any(have for n, have, _ in dj.engines() if n in dj.FILES):
                print("already installed")
                return 0
            print('First: pip install "shearadio[voice]"', file=sys.stderr)
            return 1
        try:
            dj.install(want, lambda f, a, b: print(f"\r  {f} {a / 1e6:.0f} of {b / 1e6:.0f} MB", end="", flush=True))
        except OSError as e:
            print(f"\n{e}", file=sys.stderr)
            return 1
        print("\nDJ Shea has her voice. Press J in the radio, or try: shearadio voice test")
        return 0
    if words[:1] == ["test"]:
        import numpy as np
        from .audio import open_sink
        d = dj.DJ(lambda x: None)
        name = d.warm()
        text = " ".join(words[1:]) or "Good evening, darling. This is Shea Radio, and the whole world is on the air tonight."
        x = d.render(text) if name else dj.DJ._load("hello1")
        if x is None:
            print("no voice and no ffmpeg", file=sys.stderr)
            return 1
        print(name or "recorded line")
        s = open_sink(args.output or "auto", args.device)
        for b in np.array_split(np.concatenate((x, np.zeros(12000, np.float32))), max(len(x) // 1024, 1)):
            s.write(np.repeat(b[:, None], 2, axis=1))
        time.sleep(0.3)
        s.close()
        return 0
    print("languages:", ", ".join(n for k, n in dj.SPOKEN.items() if dj.tongue_ready(k)) or "English")
    for n, have, ok in dj.engines():
        print(f"{n:<8} {'ready' if have and ok else 'installed, needs: shearadio voice install' if have else 'not installed'}")
    return 0


def speaker(name: str) -> str:
    from .dsp import SPEAKER_ORDER
    for s in SPEAKER_ORDER:
        if re.sub(r"\W", "", s.lower()).startswith(re.sub(r"\W", "", name.lower())):
            return s
    raise SystemExit(f"no speaker called '{name}'. Choose from: {', '.join(SPEAKER_ORDER)}")


def main(argv=None) -> int:
    p = parser()
    args = p.parse_args(argv)
    cmd, words = (args.command[0], args.command[1:]) if args.command else ("", [])
    q = " ".join(f'"{w}"' if " " in w and ":" not in w else re.sub(r"^([\w]+):(.* .*)$", r'\1:"\2"', w) for w in words)
    if args.list_themes:
        from .themes import THEME_ORDER
        print(" ".join(THEME_ORDER))
        return 0
    if args.doctor:
        return doctor()
    if args.selftest:
        from .selftest import run
        return run()
    if cmd == "ctl":
        from .control import COMMANDS, send
        if not words or words[0] not in COMMANDS:
            print("usage: shearadio ctl " + " | ".join(COMMANDS), file=sys.stderr)
            return 2
        try:
            st = send(" ".join(words))
        except (OSError, ValueError, AttributeError):
            print("SHEAradio is not running", file=sys.stderr)
            return 1
        if words[0] == "status":
            print(json.dumps(st, ensure_ascii=False) if args.json else f"{st.get('status')}: {st.get('station')}  {st.get('title')}".strip())
        return 0
    known = ("voice", "tapes", "weather", "hunt", "play", "search", "random", "update", "countries", "genres", "favorites", "songs", "import", "export", "mind", "send", "ask")
    if cmd and cmd not in known:
        p.error(f"unknown command '{cmd}' (try: {', '.join(known)}, ctl)")

    if cmd == "voice":
        return voice(words, args)
    if cmd == "mind":
        return mind(words)
    if cmd == "send":
        return send_song(words)
    if cmd == "tapes":
        return tape_shelf(words, args, p)
    from .audio import NO_FFMPEG, find_ffmpeg
    from .catalog import Catalog
    from .geo import World
    world = World()
    if cmd == "weather":
        from .weather import Desk
        at = world.find_place(" ".join(words)) if words else None
        if not at:
            p.error("weather where? e.g. shearadio weather helena, us")
        try:
            r = Desk.fetch(at[1], at[2], world.country_at(at[1], at[2]))
        except (OSError, ValueError, KeyError) as e:
            print(f"no report: {e}", file=sys.stderr)
            return 1
        print(f"{at[0]}: {r.short}, feels like {r.deg(r.feels)}, wind {r.wind:.0f} km/h, high {r.deg(r.high[0])}, low {r.deg(r.low[0])}   (Weather data by Open-Meteo.com)")
        return 0
    config.adopt()
    tmp = None
    if args.demo:
        import tempfile
        tmp = tempfile.TemporaryDirectory(prefix="shearadio-")
        cat = Catalog(world, os.path.join(tmp.name, "demo.db"), starter=False)
        cat.fill_demo()
    else:
        cat = Catalog(world, api=os.environ.get("SHEA_API", ""))

    def bar(a, b, k):
        print(f"\r  {a:,} of {b:,} stations", end="", file=sys.stderr, flush=True)

    def need_book():
        """Commands that search deserve the full directory, not just the starter book."""
        if not args.demo and not args.no_update and cat.age_days > 1e6:
            print("First run: downloading the station directory...", file=sys.stderr)
            try:
                cat.sync(bar)
                cat.load()
            except OSError as e:
                print(f"\n  {e}. Using the small built-in list.", file=sys.stderr)
            print(file=sys.stderr)

    if cmd == "update":
        try:
            n = cat.sync(bar, config.load().get("icecast", False))
        except OSError as e:
            print(f"\nupdate failed: {e}", file=sys.stderr)
            return 1
        print(f"\n{n:,} stations")
        return 0
    if cmd == "import":
        for f in words:
            try:
                print(f"{f}: {cat.import_playlist(f)} stations added to your favorites")
            except OSError as e:
                print(f"{f}: {e.strerror}", file=sys.stderr)
                return 1
        return 0
    if cmd == "export":
        if len(words) != 1:
            p.error("export needs one file name")
        print(f"{cat.export_m3u(words[0])} favorites written to {words[0]}")
        return 0
    if cmd == "songs":
        for _, at, st, title, star in cat.songs(args.limit if args.limit != 25 else 200, args.starred):
            print(f"{datetime.fromtimestamp(at):%Y-%m-%d %H:%M} {'*' if star else ' '} {title}   ({st})")
        return 0
    if cmd in ("countries", "genres"):
        need_book()
        for label, n, query in cat.facet(cmd):
            print(f"{n:>7,}  {label:<34} {query}")
        return 0
    if cmd == "hunt":
        need_book()
        if not words:
            p.error("hunt for what?")
        import threading
        from .geo import norm
        pool = [s for s in cat.stations if s.url.startswith("http") and s.uuid not in cat.dead][:400]
        key, hits = norm(" ".join(words)), []

        def got(s, t):
            if key in norm(t):
                hits.append(s)
                print(f"{t}\n    on {s.name}, {cat.world.countries.get(s.cc, s.cc)}   {s.url}", flush=True)
        try:
            cat.hunt(pool, got, threading.Event())
        except KeyboardInterrupt:
            pass
        print(f"{len(hits)} of {len(pool)} stations", file=sys.stderr)
        return 0 if hits else 1
    if cmd == "ask":
        from .mind import Mind
        if not words:
            p.error("ask her what? e.g. shearadio ask something sad from brazil")
        need_book()
        say, q = Mind(config.load()).ask(" ".join(words), {}, "", world)
        print(say)
        if not q:
            return 0
        cmd = "random"
    if cmd in ("search", "favorites", "play", "random"):
        need_book()
        hits = [cat.by_id[u] for u in cat.favs] if cmd == "favorites" else cat.search(q)
        if cmd in ("search", "favorites"):
            hits = hits[: args.limit] if cmd == "search" else hits
            if args.json:
                print(json.dumps([dict(name=s.name, url=s.url, country=s.cc, city=s.city, tags=s.tags, codec=s.codec, bitrate=s.bitrate, lat=s.lat, lon=s.lon, homepage=s.homepage)
                                  for s in hits], ensure_ascii=False, indent=1))
            else:
                from .term import fit
                for s in hits:
                    print(f"{fit(s.name, 40)} {s.cc:<2} {fit(s.city or s.state, 18)} {s.quality:<10} {fit(s.tags, 40, pad=False)}")
            return 0 if hits else 1
        if cmd in ("play", "random"):                              # listed frequencies need the shortwave set on screen
            hits = [s for s in hits if s.src != "spot"]
        if not hits:
            print("nothing on this frequency", file=sys.stderr)
            return 1
        if not find_ffmpeg() and not args.demo:
            print(NO_FFMPEG, file=sys.stderr)
            return 1
        if cmd == "random":
            random.shuffle(hits)
        return headless(args, hits[0], hits[1:5])

    # ---- the full-screen radio
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("The full-screen radio needs a terminal. For scripts, see: shearadio --help", file=sys.stderr)
        return 2
    if not find_ffmpeg() and not args.demo:
        print(NO_FFMPEG + "\n\nOr look around without it:  shearadio --demo", file=sys.stderr)
        return 1
    from .engine import Engine
    from .term import Terminal
    from .themes import THEMES
    from .ui import App
    cfg = config.load()
    if args.theme:
        if args.theme not in THEMES:
            p.error(f"no theme called '{args.theme}' (see --list-themes)")
        cfg["theme"] = args.theme
    if args.dj:
        cfg["dj"] = True
    if args.picture:
        cfg["picture"] = args.picture
    if args.wallpaper:
        cfg["wallpaper"] = args.wallpaper.replace("none", "")
    if args.globe:
        from .globe import STYLES
        cfg["globe"] = next((g for g in STYLES if g.lower().replace(" ", "").startswith(args.globe.lower().replace(" ", "").replace("-", ""))), None) or p.error(f"globe styles: {', '.join(STYLES)}")
    if args.no_splash:
        cfg["splash"] = False
    if args.fps:
        cfg["fps"] = args.fps
    if args.volume is not None:
        cfg["volume"] = max(0, min(args.volume, 100)) / 100
    if args.speaker:
        cfg["speaker"], cfg["match_speaker"] = speaker(args.speaker), False
    engine = Engine(args.output or cfg.get("output", "auto"), args.device or cfg.get("device"), int(cfg.get("rewind_seconds", 180)))
    app = None
    try:
        term = Terminal(args.color or cfg.get("color", "auto"), not args.no_mouse)
        with term:
            app = App(term, engine, cat, cfg, sync=not args.no_update and not args.demo, painter=cfg.get("painter", True))
            if args.nerd:
                app.overlay = "nerd"
            if args.stage:
                want = args.stage.lower().replace("-", " ")
                low = [n.lower().replace("-", " ") for n in app.stages]
                i = next((i for test in (str.startswith, str.__contains__) for i, n in enumerate(low) if test(n, want)), None)
                if i is None:
                    raise SystemExit(f"no stage called '{args.stage}'. Choose from: {', '.join(app.stages)}")
                app.set_stage(i)
            engine.start()
            app.loop()
    except KeyboardInterrupt:
        pass
    finally:
        engine.shutdown()
        if app:
            app.close()
        if tmp:
            cat.db.close()
            tmp.cleanup()
    return 0
