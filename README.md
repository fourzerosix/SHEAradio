![SHEAradio: Shea resting on the couch](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/shearadio-banner.jpg)

# SHEAradio

*All the world, on one dial.*

[![CI](https://github.com/fourzerosix/SHEAradio/actions/workflows/ci.yml/badge.svg)](https://github.com/fourzerosix/SHEAradio/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/shearadio)](https://pypi.org/project/shearadio/)
[![Docker](https://img.shields.io/docker/v/fourzerosix/shearadio?sort=semver&label=docker)](https://hub.docker.com/r/fourzerosix/shearadio)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-7ec8ff)](LICENSE)

Remember lying in the dark with a clock radio, nudging the dial a hair at a time, when a voice in a language you could not name came up
through the static and then sank again? This is that, for the whole planet, in a terminal window. **Spin a globe. Stop anywhere. Listen to
whatever is on the air there right now.**

**[Try the web version](https://fourzerosix.github.io/SHEAradio/)**, which is a real radio too.

![The globe](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-globe.png)

<sub>Screenshots show the built-in demo planet (`shearadio --demo`), so the station names in them are made up.</sub>

## Shea

This radio is named in memory of Shea, a Siberian husky with ice blue eyes. Shea trots through the city walk, runs the snowy trail, sleeps
by the campfire, and has the best seat in the studio. The photos live in [`assets/shea`](assets/shea).

| | | |
| --- | --- | --- |
| ![Shea on the couch with a toy](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/shea/shea-05-blue-eyes.jpg) | ![Shea running in a green field](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/shea/shea-04-running.jpg) | ![Shea in deep snow](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/shea/shea-07-snow.jpg) |

## Contents

1. [What it does](#what-it-does)
2. [Install](#install)
3. [Your first five minutes](#your-first-five-minutes)
4. [Stages](#stages)
5. [Finding stations, and songs](#finding-stations-and-songs)
6. [Scanners, hams, whales and weather](#scanners-hams-whales-and-weather)
7. [DJ Shea](#dj-shea)
8. [Sound: effects, speakers, rewind, tape](#sound-effects-speakers-rewind-tape)
9. [Keys and mouse](#keys-and-mouse)
10. [Without the big screen](#without-the-big-screen)
11. [Where the stations come from](#where-the-stations-come-from)
12. [What leaves your machine](#what-leaves-your-machine)
13. [Settings and files](#settings-and-files)
14. [How it works](#how-it-works)
15. [Troubleshooting](#troubleshooting)
16. [Development](#development)
17. [Roadmap](#roadmap)

## What it does

- **A globe you can spin**, with real coastlines, daylight where the sun is, and every station a dot. Let go and it tunes in what is under the cross.
- **Tens of thousands of stations**, searched instantly by name, country, town, genre, mood, decade, language, bitrate, distance or time of day.
- **Radio that is not a radio station**: ham operators, time signals and pilots through real shortwave receivers that *you* tune, police and fire scanners,
  weather radio, open microphones in forests and harbors, and hydrophones where the killer whales are.
- **31 stages** to watch while you listen, from a 1930s cathedral radio to a satellite, a campfire and a walk through the city.
- **DJ Shea**, who announces the station, the song and the hour in the manner of 1957. Offline, on your machine.
- **Pause and rewind live radio**, record it losslessly with a new file per song, or tape exactly what you hear.
- **An effects rack** with knobs, a 10-band equalizer, seven vintage speakers, and static between stations.
- **Song hunt**: ask up to 400 stations at once who is playing the song or artist you want.
- Presets, favorites, song log, scan, teleport, sleep timer, alarm clock, remote control, 44 themes, a btop-style `Esc` menu and full mouse support.

It is the third in the family, after [DanEQ](https://github.com/fourzerosix/DanEQ) and [SAMPire](https://github.com/fourzerosix/SAMPire). No account,
no telemetry, no GPU. Works over SSH and ThinLinc.

## Install

Python 3.9 or newer, Linux or macOS. No root needed.

```bash
pipx install "shearadio[ffmpeg,voice]"  # brings its own ffmpeg and the DJ's voice engine
shearadio voice install                 # optional: fetches her voice once (120 MB; 58 MB on Python 3.9)
shearadio --doctor                      # checks sound, ffmpeg, colors and network
shearadio
```

From a clone, in a private virtualenv:

```bash
git clone https://github.com/fourzerosix/SHEAradio.git && cd SHEAradio
scripts/install.sh                      # --uninstall takes it away again
```

| Where | Notes |
| --- | --- |
| Rocky, RHEL 9, Fedora | Works with the system Python 3.9. The `[ffmpeg]` extra avoids needing EPEL. Sound uses `pacat` from `pulseaudio-utils` |
| Debian, Ubuntu, Kubuntu | `sudo apt install ffmpeg pulseaudio-utils pipx` if you prefer system packages |
| ThinLinc | Sound goes through the session's PulseAudio to your client. On a slow link try `--fps 12` |
| macOS | Sound goes through PortAudio (`sounddevice`, installed automatically) |
| Docker | `docker run -it --rm fourzerosix/shearadio` opens the demo planet. See the [Dockerfile](Dockerfile) for real sound |
| Windows | Inside WSL |

The screen wants 24-bit color. If `COLORTERM` is not set (it often gets lost over SSH) it falls back to 256 colors; `shearadio --color truecolor`
overrides that. It adapts from 50x16 up, and looks best from about 120x36. A bigger terminal or a smaller font means a sharper picture.

## Your first five minutes

1. Run `shearadio`. It opens with about 14,000 stations; the full directory downloads in the background.
2. Hold an arrow key, let go, wait half a second. That is a radio station.
3. Press `r` a few times. Each one is a random country, then a random station in it.
4. Press `g`, type `lagos`, press Enter.
5. Press `v` to walk through the stages. On a radio, left and right turn the tuning knob, up and down the volume.
6. Press `J`. Say hello to DJ Shea.
7. Found a keeper? `*` makes it a favorite. `P` then `1` puts it on the first button.
8. Press `/`, type `genre:jazz country:japan`, press Enter twice.
9. Press `x` and turn some knobs.

No network handy? `shearadio --demo` builds a make-believe planet of synthesized stations.

## Stages

| | |
| --- | --- |
| ![Shea](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-shea.png) | ![City walk](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-city.png) |
| ![Shea's trail](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-trail.png) | ![Satellite](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-satellite.png) |
| ![Campfire](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-campfire.png) | ![Jukebox](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-jukebox.png) |
| ![On air](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-onair.png) | ![Car dash](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-dash.png) |

| Stage | What to look for |
| --- | --- |
| **Globe** | Arrows spin, `[` `]` or the wheel zoom, click to fly. `a` turns auto-tune on and off |
| **Shea** | All seven photos, slowly. Click for the next one |
| **Car dash** | The sky follows the real sun at the station, the road sign shows the town, bigger cities get bigger skylines, the paint depends on the country |
| **Cathedral** | The magic eye tube closes as the signal gets stronger |
| **Boombox** | The cones move with the bass, the cassette label shows the song, and the keys work |
| **Shortwave** | A waterfall and an S meter. With a real receiver on, this is its front panel |
| **Laboratory** | Tesla coils on the beat, a Jacob's ladder on the treble, a real oscilloscope |
| **Satellite** | Over the station's part of the Earth, with real daylight and city lights |
| **City walk** | Somebody with good taste, a big radio and a husky. Time of day is the station's |
| **Shea's trail** | Northern lights whose folds are the spectrum |
| **Campfire** | The fire breathes with the bass |
| **Jukebox** | Your presets are on the title cards. Click the record for a surprise |
| **Radio tower** | One ring per beat |
| **On air** | The sign lights when DJ Shea speaks. Click the microphone to call her in |
| **Scanner** | For the police and fire shelf. Every button works |
| **Deep sea** | For the hydrophones |

After those come Spectrum, Waterfall, Scope, Vectorscope, Radial, Vinyl, Reel-to-reel, Fire, Starfield, Ripples, Matrix, Tunnel, Plasma, Aurora and VU meters.
The frequency on the dash and the cathedral is theater: internet streams do not have one. The Shortwave dial is real when a receiver is on.

## Finding stations, and songs

The browser on the right has twelve shelves: **Near, Find, Lands, Towns, Genres, Moods, Langs, Air, Charts, Favs, Past, Songs**. Or press `/` and type. Plain
words match name, tags, country, town and language. Fields narrow it down and a minus sign excludes:

| Type | Get |
| --- | --- |
| `jazz country:japan` | Japanese stations with jazz anywhere in the listing |
| `genre:"hip hop" br:>=192` | A genre shelf (thousands of messy tags, sorted for you) at 192 kb/s or better |
| `mood:"rainy day"` `decade:80s` | A mood, a decade |
| `near:denver` `continent:africa` `city:lisbon` | Closest first within 800 km, or a region, or a town |
| `is:dawn` `is:night` `is:dusk` `is:day` | By the sun over the station |
| `air:ham` `air:"weather radio"` | The Air shelf |
| `tag:bebop -talk` `lang:portuguese` | One tag without talk, a language |
| `is:hifi` `codec:flac` `is:rising` `sort:votes` | Quality, popularity, order |
| `is:visited -is:fav` | Heard but never saved |

**Peek** (`k`) asks the stations on screen what they are playing. **Hunt** (`H`) asks up to 400 of them, eight at a time, and collects the ones playing
the song or artist you typed. Hunting inside a genre works better than hunting the world. Not every station announces titles.

Many directory entries carry no coordinates. Those are matched to a city or region by their listing or name, and as a last resort placed near one of the
country's bigger cities. `i` tells you which kind of position a station has.

## Scanners, hams, whales and weather

![The shortwave receiver](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-shortwave.png)

Open the **Air** shelf.

- **Ham radio, time signals, pilots and mysteries.** Hundreds of people share real shortwave receivers ([KiwiSDR](http://kiwisdr.com)) with the public. Pick one of 25
  listed frequencies and SHEAradio finds a receiver likely to hear it, or pick a receiver from the list yourself. Then the dial is yours: left and right tune, Shift goes faster,
  `M` changes mode, `g` takes a frequency such as `7200 lsb`. What you hear depends on the sun, the season and luck. Low bands work at night, high bands by day.
  These are volunteers with a handful of seats each: it takes one, says who it is, uses only receivers whose owners allow other programs, and leaves when you do.
- **Police, fire and scanner.** Whatever public directories list. The big scanner sites (Broadcastify, LiveATC) license or restrict their streams, so they are not included.
  Laws on listening differ from place to place. Know yours.
- **Weather radio** from the US and Canada, relayed by volunteers. Never rely on it for warnings.
- **Hydrophones** in the Salish Sea, from [Orcasound](https://www.orcasound.net). Mostly water and ships. Sometimes orcas.
- **Open microphones** from [Locus Sonus](https://locusonus.org/soundmap/): gardens, harbors, rooftops, dawn choruses.

## DJ Shea

Press `J`. With no extra download she has twenty recorded lines. With a voice installed she announces the station, the town, the hour there, and the songs, over the music, which ducks
politely. What she says also appears as text at the bottom of the screen.

| Voice | Where | Get it |
| --- | --- | --- |
| Kokoro | Python 3.10+ | `pip install "shearadio[voice]"`, then `shearadio voice install` |
| Piper | Python 3.9 | the same two commands |
| `say` | macOS | built in |
| espeak | Linux | from your package manager; charmingly mechanical |

`Esc` > DJ Shea chooses how much she talks: every song, now and then, or stations only. `shearadio voice test "Hello, sugar"` makes her say anything. It all runs on your
machine. Her lines are in [`dj.py`](shearadio/dj.py) and easy to add to.

## Sound: effects, speakers, rewind, tape

![The effects rack](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-fx.png)

- **Effects rack** (`x`): turntable, compressor, overdrive, bitcrusher, megaphone, karaoke, phaser, flanger, chorus, tremolo, echo, reverb, stereo width. Ten scenes on `p`:
  Chopped and screwed, Night drive, Stadium, Down the hall, Outer space, Dub plate, 8-bit, Bullhorn, Surf and Clean.
- **Turntable** slows live radio like a record. You fall behind live, and the rewind buffer makes room for that.
- **Equalizer** (`e`): the 10 bands from DanEQ, with presets including one for late nights.
- **Speakers** (`t`): Hi-Fi, Car dash, Transistor, Cathedral, Boombox, Shortwave, Gramophone. The speaker follows the stage until you choose one.
- **Rewind**: `,` and `.` jump 10 seconds, `L` returns to live, Space pauses while the station keeps buffering. About two minutes back.
- **Record** (`R`): MP3 and AAC exactly as sent, a new file per song, into `~/Music/SHEAradio/`. HLS and shortwave are saved as WAV.
- **Tape** (`O`): everything you hear as WAV, effects, static and DJ included.

Recording radio for yourself is legal in many places and not in others, and passing recordings on usually is not. Know your local rules.

## Keys and mouse

![Every key](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-help.png)

`?` shows every key. The mouse works everywhere: drag the globe, click a row to select it and again to play, turn knobs with the wheel, push the buttons on the radios,
drag the edge of the station list to resize it.

## Without the big screen

```bash
shearadio play kexp                                  # best match, plays until Ctrl-C
shearadio play "genre:ambient" --sleep 45            # drift off
shearadio play fip --at 07:00 --record               # alarm clock with a tape in it
shearadio hunt miles davis                           # who is playing him right now?
shearadio search country:iceland --json | jq .       # for scripts
shearadio songs --starred                            # the ones you meant to look up
shearadio import stations.m3u                        # from another player; export writes one
```

Control a running SHEAradio from anywhere on the same machine, for example from media keys or a tmux status line:

```bash
shearadio ctl pause          # next prev random mute live record off star
shearadio ctl vol +5
shearadio ctl play "country:mexico genre:rock"
shearadio ctl status --json
```

## Where the stations come from

| Source | What | When |
| --- | --- | --- |
| [Radio Browser](https://www.radio-browser.info) | The big one. In October 2026 it listed about 60,000 stations, roughly 53,000 of them passing its health check. Public domain | Weekly, or `u` |
| [IPRD](https://github.com/iprd-org/iprd) | About 15,700 streams its robot found working in December 2026. A snapshot ships with the program | Weekly |
| [KiwiSDR](http://kiwisdr.com) list | Public shortwave receivers | Daily |
| [wxradio.org](https://wxradio.org), [Orcasound](https://www.orcasound.net), [Locus Sonus](https://locusonus.org) | Weather, hydrophones, microphones | Daily |
| Icecast directory | Off by default. Experimental | With the weekly update |
| You | `shearadio import list.m3u`, or better, add the station to Radio Browser so everybody gets it | Any time |

Duplicate streams are merged. Bigger numbers advertised elsewhere belong to sites without an official public API, so SHEAradio does not scrape them.
Stations come and go: if one will not play, SHEAradio says why, dims it for three days, and moves on.

## What leaves your machine

- Requests to the sources above for their lists.
- One "play" count to Radio Browser when you play a station from it. The project asks apps to do this because it is how popularity is measured. Turn it off in the menu.
- The connection to the station or receiver itself, which like any website sees your IP address. Peek and hunt connect briefly to each station they ask.
- Votes, only when you choose "Vote for this station". Voice downloads from GitHub, only when you ask.

That is all. There is no SHEAradio server.

## Settings and files

| Path | What |
| --- | --- |
| `~/.config/shearadio/config.json` | Settings. Everything in the menu, plus `record_dir`, `rewind_seconds` (180), `update_days` (7), `fps`, `color`, `output`, `device`, `remote`, `splash` |
| `~/.local/share/shearadio/` | Station book, favorites, presets, history, songs (SQLite), and voices |
| `~/Music/SHEAradio/` | Recordings |

`XDG_CONFIG_HOME` and `XDG_DATA_HOME` are respected. `SHEA_FFMPEG` points to a specific ffmpeg. `SHEA_API` points to your own Radio Browser mirror. If you ran the first version,
FREQenstein, your favorites and settings come along by themselves.

## How it works

```
station  -> own HTTP/ICY client (titles, raw recording) -> ffmpeg -+
receiver -> own KiwiSDR client (websocket, ADPCM) -----------------+-> 3 minute ring buffer -> turntable
         -> leveler -> equalizer -> speaker -> effects -> static -> DJ Shea -> pacat / pw-cat / aplay / PortAudio
```

| File | Job |
| --- | --- |
| `term.py` | Terminal layer: 24-bit cells, diffed output, keyboard and mouse. No curses |
| `gfx.py` | Drawing at 2x4 samples per cell, then the best block glyph and two colors for every cell |
| `radios.py`, `scenes.py`, `visuals.py` | Front panels, places, and the DanEQ visuals |
| `geo.py`, `globe.py` | Countries, cities, time zones, sun; one ray per braille dot |
| `catalog.py`, `sources.py` | Station book, search, shelves, hunt; everything that fetches lists |
| `stream.py`, `kiwi.py` | Icecast, SHOUTcast, playlists; shortwave receivers |
| `engine.py`, `dsp.py`, `effects.py` | Receiver, rewind, recording, speakers, equalizer, effects |
| `dj.py` | DJ Shea |
| `ui.py`, `cli.py`, `control.py` | Interface, commands, remote control |

## Troubleshooting

| Symptom | Try |
| --- | --- |
| Anything at all | `shearadio --doctor` and `shearadio --selftest` |
| No sound, header says `silent` | Linux: install `pulseaudio-utils` and check `pactl info`. It retries every few seconds |
| Colors look coarse | `--color truecolor`, or set `COLORTERM=truecolor` in your shell |
| Pictures look blocky | Make the font smaller or the window bigger, and `f` for full screen |
| Thin lines between blocks | Your terminal adds line spacing. Set it to 1.0, or turn on its built-in box drawing |
| Choppy over a slow connection | `--fps 12`, or a quieter stage. The globe sends the least |
| Boxes or question marks | Use a UTF-8 locale and a font with braille and block characters (DejaVu Sans Mono, JetBrains Mono, most Nerd Fonts) |
| Behind a company proxy | Set `http_proxy` and `https_proxy`. Song titles and shortwave are not available through a proxy |
| Shortwave: "full" or "no answer" | It tries up to six receivers. Press Enter on the frequency again for a different draw |
| A station will not play | Press `i` for its address and the reason. Some stations only serve their own country |

## Development

```bash
make dev && make check
shearadio --demo --stage campfire
make art                                # photos, banner and screenshots; needs Pillow and DejaVu Sans Mono
```

The tests run a small fake radio industry on localhost (SHOUTcast, chunked AAC, HLS, a shortwave receiver, stations that hang up) and drive the real program in a
pseudo-terminal. See [CONTRIBUTING.md](CONTRIBUTING.md) and [RELEASING.md](RELEASING.md).

## Roadmap

- Media keys and "now playing" on the desktop through MPRIS, without needing `ctl`
- Send the signal straight into DanEQ, and grab a sample straight into SAMPire
- Real pixels where the terminal can do them (kitty graphics, sixel), starting with Shea's photos
- A listening map: everywhere you have been, lit up on the globe
- A little weather: rain on the windshield when it rains at the station

GPL-3.0-only, except the photos of Shea. Credits are in [NOTICE](NOTICE).
