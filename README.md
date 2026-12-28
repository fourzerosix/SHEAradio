![SHEAradio: Shea resting on the couch](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/shearadio-banner.jpg)

# SHEAradio

*All the world, on one dial.*

[![CI](https://img.shields.io/github/actions/workflow/status/fourzerosix/SHEAradio/ci.yml?branch=main&label=ci&logo=githubactions&logoColor=white)](https://github.com/fourzerosix/SHEAradio/actions/workflows/ci.yml)
[![Pages](https://img.shields.io/github/actions/workflow/status/fourzerosix/SHEAradio/static.yml?branch=main&label=pages&logo=github)](https://fourzerosix.github.io/SHEAradio/)
[![PyPI](https://img.shields.io/pypi/v/shearadio?label=pypi&logo=pypi&logoColor=white&color=7ec8ff)](https://pypi.org/project/shearadio/)
[![Docker](https://img.shields.io/docker/v/fourzerosix/shearadio?sort=semver&label=docker&logo=docker&logoColor=white&color=7ec8ff)](https://hub.docker.com/r/fourzerosix/shearadio)
[![Python](https://img.shields.io/badge/python-3.9%2B-7ec8ff?logo=python&logoColor=white)](https://pypi.org/project/shearadio/)
[![OS](https://img.shields.io/badge/os-linux%20%7C%20macos-ffb05c)](#install)
[![Docs](https://img.shields.io/badge/docs-github%20pages-ffb05c)](https://fourzerosix.github.io/SHEAradio/docs.html)
[![License](https://img.shields.io/badge/license-GPL--3.0-ffb05c)](LICENSE)

Remember lying in the dark with a clock radio, nudging the dial a hair at a time, when a voice in a language you could not name came up
through the static and then sank again? This is that, for the whole planet, in a terminal window. **Spin a globe. Stop anywhere. Listen to
whatever is on the air there right now.**

**[Try the web version](https://fourzerosix.github.io/SHEAradio/)**, which is a real radio too.

![The globe](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-globe.png)

<sub>Screenshots show the built-in demo planet (`shearadio --demo`), so the station names in them are made up.</sub>

## Shea

> To my first best friend, my winter warrior, my dandelion eating sweet blue-eyed girl - pouncing through the Montana snow. You taught me how to be selfless and love unconditionally and without reason. We miss you Shea Bay - we love you Mama Bear.

Shea trots through the city walk, runs the snowy trail, sleeps by the campfire, and has the best seat in the studio. The photos live in [`assets/shea`](assets/shea),
and turn on [her Rolodex](https://fourzerosix.github.io/SHEAradio/#shea) on the website.

| | | |
| --- | --- | --- |
| ![Shea on the couch with a toy](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/shea/shea-05-blue-eyes.jpg) | ![Shea running in a green field](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/shea/shea-04-running.jpg) | ![Shea in deep snow](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/shea/shea-07-snow.jpg) |

Four prints made from her photos, big enough for paper, are in [`assets/art`](assets/art):

| | | | |
| --- | --- | --- | --- |
| ![On the air](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/art/on-the-air.jpg) | ![Carrier wave](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/art/carrier-wave.jpg) | ![Every light is a station](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/art/every-light.jpg) | ![The long way home](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/art/the-long-way-home.jpg) |

## Contents

1. [What it does](#what-it-does)
2. [Install](#install)
3. [Your first five minutes](#your-first-five-minutes)
4. [Stages](#stages)
5. [Finding stations, and songs](#finding-stations-and-songs)
6. [Scanners, hams, whales and weather](#scanners-hams-whales-and-weather)
7. [DJ Shea](#dj-shea)
8. [Our own station](#our-own-station)
9. [Send this song](#send-this-song)
10. [Sound: effects, speakers, rewind, tape](#sound-effects-speakers-rewind-tape)
11. [Nerd mode](#nerd-mode)
12. [Keys and mouse](#keys-and-mouse)
13. [Without the big screen](#without-the-big-screen)
14. [Where the stations come from](#where-the-stations-come-from)
15. [What leaves your machine](#what-leaves-your-machine)
16. [Settings and files](#settings-and-files)
17. [How it works](#how-it-works)
18. [Troubleshooting](#troubleshooting)
19. [Development](#development)
20. [Roadmap](#roadmap)

## What it does

- **A globe you can spin**, with real coastlines, rivers, borders and mountains, daylight where the sun is, and every station a dot. Let go and it tunes in what is under the cross. Five styles, including topography and a snow globe that swirls when you spin it.
- **Tens of thousands of stations**, searched instantly by name, country, town, genre, mood, decade, language, bitrate, distance or time of day.
- **Radio that is not a radio station**: ham operators, time signals and pilots through real shortwave receivers that *you* tune, police and fire scanners, stations run by AI agents,
  a satellite turned into sound, a beehive, a pond, and hydrophones where the killer whales are.
- **Weather for the whole world**: spoken forecasts for 280 cities, pilot weather broadcasts from four continents, and rain on the windshield when it rains at the station.
- **Real pictures** in terminals that can show pixels, and a wall of tiny lamps everywhere else. 31 stages to watch while you listen.
- **DJ Shea**, close to the microphone and in no hurry. She announces stations and songs, reads the weather, speaks fifteen languages, and knows Morse code. Ask her for something sad from Brazil and she finds it. Offline, on your machine.
- **Your own station**: a talk button, a stack of jams, and an address other people can tune in to.
- **Send this song** to your phone or your mailbox.
- **Pause and rewind live radio**, record it losslessly with a new file per song, keep the last minute after the fact, and export to MP3, FLAC, WAV or OGG.
- **An effects pedalboard** with 13 pedals and a 10-band equalizer, seven vintage speakers, and static between stations.
- **Nerd mode**: the whole signal path with live numbers.
- **Song hunt**: ask up to 400 stations at once who is playing the song or artist you want.
- Interesting facts, presets, favorites, song log, scan, teleport, sleep timer, alarm clock, remote control, 44 themes, a btop-style `Esc` menu and full mouse support.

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
6. Press `J`. Say hello to DJ Shea. Press `d` whenever you would like a kind word.
7. Found a keeper? `*` makes it a favorite. `P` then `1` puts it on the first button.
8. Press `/`, type `genre:jazz country:japan`, press Enter twice.
9. Press `x` and turn some knobs.
10. Press `G` until you find the snow globe. Then spin it.
11. Press `A` and type *something sad from Brazil*. Press `@` to send yourself the song.
12. Press `o`. You have a radio station now.

No network handy? `shearadio --demo` builds a make-believe planet of synthesized stations.

## Stages

| | |
| --- | --- |
| ![City walk, in the rain](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-city.png) | ![Shea's trail](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-trail.png) |
| ![On air](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-onair.png) | ![Car dash, in light snow](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-dash.png) |
| ![Jukebox](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-jukebox.png) | ![Campfire](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-campfire.png) |
| ![Satellite](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-satellite.png) | ![Deep sea](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-deepsea.png) |

### Pixels, dots or blocks

`I` changes how pictures are drawn. The default is the best your terminal can do.

| Style | Where | Looks like |
| --- | --- | --- |
| `pixels` | kitty, Ghostty, WezTerm, Konsole, and others that speak the [kitty graphics protocol](https://sw.kovidgoyal.net/kitty/graphics-protocol/) | A real picture, up to 8 samples for every character column. Tested in kitty and Konsole |
| `dots` | everywhere, including ThinLinc, tmux and macOS Terminal | Two by four lamps per character, like the globe |
| `mosaic` | terminals that draw sextant blocks themselves (GNOME Terminal, Xfce Terminal, foot, kitty) | Crisp solid blocks, two by three per character |
| `blocks` | anywhere | The simplest |

![The studio in dots, for terminals without pixels](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-dots-onair.png)

Over SSH the default is dots, because real pixels need several megabytes a second. If your network does not mind: `shearadio --picture pixels`.

### Wallpaper

![The spectrum in front of Shea and Momma on the ocean](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-wallpaper.png)

`y` hangs a picture behind the whole radio: Shea and Momma on the ocean, in color or in black and white, or Shea at sunrise. It is at its best behind the Spectrum and the other meters. `Esc` > Wallpaper
also sets how bright it is, and `shearadio --wallpaper ocean` starts with it. Terminals with real pixels show the photo itself, the others show it in dots or blocks.

### Globes

![Montana, its rivers and its neighbors](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-montana.png)

Zoom in with `]` and the map fills in: state and province lines, rivers, lakes, mountain ranges, peaks and the names of the seas.

![Topography](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-topography.png)

`G` turns through **Map**, **Topography** (relief, contour lines and hill shading), **City lights**, **Snow globe** and **Blueprint**. The little plate in the corner always shows latitude and longitude.

![Snow globe](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-snowglobe.png)

### Who does what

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

- **AI agents and robots.** [Andon FM](https://andonlabs.com/radio) gave four AI models a radio station each and let them run it: they choose the music, talk, and answer the phone. Two more stations here are machine-made from end to end.
  They can say strange things. That is rather the point.
- **World weather.** *Shea's World Weather* reads a forecast for the largest city of every country, every other very large city, and a few towns in Montana (it needs her voice installed). NOAA weather radio covers the US.
  Volmet stations read airport weather to pilots on shortwave from Europe, North America, Asia, the Pacific and Africa, and Australia reads its marine forecast day and night.
  Canada closed its weather radio network in March 2026. **Never rely on any of this for warnings.**
- **Ham radio, time signals, pilots and mysteries.** Hundreds of people share real shortwave receivers ([KiwiSDR](http://kiwisdr.com)) with the public. Pick one of 37
  listed frequencies and SHEAradio finds a receiver likely to hear it, or pick a receiver from the list yourself. Then the dial is yours: left and right tune, Shift goes faster,
  `M` changes mode, `g` takes a frequency such as `7200 lsb`. What you hear depends on the sun, the season and luck. Low bands work at night, high bands by day.
  These are volunteers with a handful of seats each: it takes one, says who it is, uses only receivers whose owners allow other programs, and leaves when you do.
- **Sound art and nature.** From [Wave Farm](https://wavefarm.org/) in New York: a weather satellite as music, a radio that sings when the sun is out, a pond, a beehive, and traffic turned into saxophone. From
  [Locus Sonus](https://locusonus.org/soundmap/): open microphones in gardens, harbors and forests.
- **Hydrophones** in the Salish Sea, from [Orcasound](https://www.orcasound.net). Mostly water and ships. Sometimes orcas.
- **Police, fire and scanner.** Whatever public directories list. The big scanner sites (Broadcastify, LiveATC) license or restrict their streams, so they are not included.
  Laws on listening differ from place to place. Know yours.

## DJ Shea

Press `J`. With no extra download she has 120 recorded lines. With a voice installed she announces the station, the town, the hour there, and the songs, over the music, which ducks
politely. Between songs she might mention the weather at the station, tell you something about radio, remember Montana, or remind you that you are not alone. What she says also appears as text at the bottom of the screen.

| Key | |
| --- | --- |
| `J` | in or out of the booth |
| `d` | a word from Shea, right now |
| `W` | the weather where the station is |

`Esc` > DJ Shea has the rest: how much she talks, whether she uses her voice, Morse code or a bit of both, a close warm microphone or a 1957 ribbon one, and her personality (Sweetheart, Night owl, Trail guide, Mission control or Storyteller), and whether she greets
stations in their own language.

| Voice | Where | Get it |
| --- | --- | --- |
| Kokoro | Python 3.10+ | `pip install "shearadio[voice]"`, then `shearadio voice install` |
| Piper | Python 3.9 | the same two commands. English only |
| `say` | macOS | built in |
| espeak | Linux | from your package manager; charmingly mechanical |

`shearadio voice test "Hello, sugar"` makes her say anything. It all runs on your machine. Her lines are in [`dj.py`](shearadio/dj.py) and easy to add to.

### Her languages

With the Kokoro voice she speaks English, Spanish, French, Italian, Portuguese and Hindi. Nine more are small voices of their own, 19 to 59 MB each: German, Dutch, Norwegian, Icelandic, Ukrainian,
Greek, Catalan, Polish and Russian. Pick them under `Esc` > DJ Shea > Languages, or:

```bash
pipx inject shearadio "piper-tts<2"     # once; with pip: pip install "shearadio[languages]"
shearadio voice install german
```

### Ask Shea

![Ask Shea](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-ask.png)

`A` opens a conversation. Out of the box she understands moods, places, genres and decades: *something sad from Brazil*, *80s music*, *take me to Lisbon*, *help me sleep*, *can I hear the whales*.
If you ask for a song or a band, she asks around who is playing it.

Give her a language model and she can really talk, and she writes her own introductions instead of using her lines. Any server that speaks the OpenAI chat format will do:

```bash
ollama pull llama3.2 && shearadio mind on        # Ollama on this computer (ollama.com)
shearadio mind http://gpu01:8000/v1              # or another machine: vLLM, llama.cpp, LM Studio
SHEA_MIND_KEY=... shearadio                      # if the server wants a key
shearadio ask something for a long drive         # also works without the big screen
```

It is off until you turn it on. If the model is slow or gone, she goes back to her own lines and the music never waits. A language model can make things up, so do not quote her.

## Our own station

![Shea FM](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-booth.png)

`o` opens the booth of Shea FM, in Helena, Montana. Four original jams come with it, played by the house band, The Sled Dogs. Put your own in `~/Music/SHEAradio/Jams` (MP3, FLAC, OGG, M4A, WAV).

| Key | |
| --- | --- |
| `Space` | talk. With the mouse, hold the button down while you speak. The music makes room for you |
| `Enter`, `a`, `n`, `m` | play this jam, queue it, next one, music off |
| `s`, `t` | DJ Shea says something, or says exactly what you type |
| `l` | go on the air. The window shows the address to give to people: it opens in any browser, and in any SHEAradio |
| `w` | who can tune in: only this computer (the default) or your whole network |

The microphone is only open while you talk, and you do not hear yourself, so nothing howls. To reach people outside your network, add your Icecast server to the settings:
`"station_icecast": "http://source:password@radio.example.org:8000/shea.mp3"`. The house tunes are free to broadcast. For other people's records you usually need a licence.

## Send this song

`@` sends what you are hearing, with the station, the time and a link to find it again.

- **A code to scan** works right away with any phone camera.
- **Push to your phone** uses [ntfy](https://ntfy.sh), a free app without an account. The first time, SHEAradio makes up a private channel for you and shows a code for it.
- **Email** goes through your own mail server: run `shearadio send setup` once. Or let `@` open your mail program with the message written.

`shearadio send` does the same from another terminal, and `shearadio ctl send` from a hotkey.

## Sound: effects, speakers, rewind, tape

![The effects pedalboard](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-fx.png)

- **Pedalboard** (`x`): turntable, compressor, overdrive, bitcrusher, megaphone, karaoke, phaser, flanger, chorus, tremolo, echo, reverb, stereo width. Stomp with `o` or a click, turn knobs with the arrows, the wheel or by dragging.
  Ten scenes on `p`: Chopped and screwed, Night drive, Stadium, Down the hall, Outer space, Dub plate, 8-bit, Bullhorn, Surf and Clean.
- **Turntable** slows live radio like a record. You fall behind live, and the rewind buffer makes room for that.
- **Equalizer** (`e`, the first pedal): the 10 bands from DanEQ, with presets including one for late nights.
- **Speakers** (`t`): Hi-Fi, Car dash, Transistor, Cathedral, Boombox, Shortwave, Gramophone. The speaker follows the stage until you choose one.
- **Rewind**: `,` and `.` jump 10 seconds, `L` returns to live, Space pauses while the station keeps buffering. About two minutes back.

### Recording and exporting

| Key | What it does |
| --- | --- |
| `R` | Records the station: MP3 and AAC exactly as sent, a new file per song. HLS and shortwave become WAV. Press again to stop |
| `K` | Keeps the last minute you heard, after the fact |
| `O` | Tapes everything you hear as WAV: effects, static and DJ included |
| `E` | Your tapes: play one, export it as MP3, FLAC, WAV or OGG with artist and title filled in, or open the folder |

Recordings live in `~/Music/SHEAradio/`, a folder per station. Exports go to `~/Downloads`. From the command line:

```bash
shearadio tapes                       # a numbered list, newest first
shearadio tapes play 1
shearadio tapes export 1              # MP3 into Downloads
shearadio tapes export 1 flac ~/Desktop
```

Recording radio for yourself is legal in many places and not in others, and passing recordings on usually is not. Know your local rules.

## Nerd mode

![Nerd mode](https://raw.githubusercontent.com/fourzerosix/SHEAradio/main/assets/images/screenshot-nerd.png)

`N`, or `shearadio --nerd`. The signal path from the air to your ears with live values, graphs of processor load, network, level and frame rate, everything the station's server says about itself, buffer, latency, loudness and
stereo correlation, the picture painter, sound server streams and devices, and every process involved. The collector comes from DanEQ.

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
shearadio weather helena, us                         # what is it like out there?
shearadio songs --starred                            # the ones you meant to look up
shearadio import stations.m3u                        # from another player; export writes one
```

Control a running SHEAradio from anywhere on the same machine, for example from media keys or a tmux status line:

```bash
shearadio ctl pause          # next prev random mute live record keep off star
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
| [Andon FM](https://andonlabs.com/radio), [Wave Farm](https://wavefarm.org/) and others | AI stations and sound art. Built in | - |
| [Open-Meteo](https://open-meteo.com/) | Weather, CC BY 4.0. Free for non-commercial use | When a station starts, at most every half hour |
| Icecast directory | Off by default. Experimental | With the weekly update |
| You | `shearadio import list.m3u`, or better, add the station to Radio Browser so everybody gets it | Any time |

Duplicate streams are merged. Bigger numbers advertised elsewhere belong to sites without an official public API, so SHEAradio does not scrape them.
Stations come and go: if one will not play, SHEAradio says why, dims it for three days, and moves on.

## What leaves your machine

- Requests to the sources above for their lists.
- One "play" count to Radio Browser when you play a station from it. The project asks apps to do this because it is how popularity is measured. Turn it off in the menu.
- The connection to the station or receiver itself, which like any website sees your IP address. Peek and hunt connect briefly to each station they ask.
- The station's position, rounded to about 10 km, to Open-Meteo for the weather. Never yours. Turn it off in the menu.
- Votes, only when you choose "Vote for this station". Voice downloads from GitHub, only when you ask.

- Only if you turn them on: what is playing, the station, its town and time, and what you type to Shea, to the language model server *you* chose; a song you send, to your ntfy channel or your mail server;
  and Shea FM, to whoever you let tune in. All three are off by default.

That is all. There is no SHEAradio server.

## Settings and files

| Path | What |
| --- | --- |
| `~/.config/shearadio/config.json` | Settings. Everything in the menu, plus `record_dir`, `rewind_seconds` (180), `keep_seconds` (60), `export_dir`, `sync_ms` (0), `update_days` (7), `fps`, `picture`, `wallpaper`, `station_name`, `station_port` (8406), `station_icecast`, `jam_dir`, `send_phone`, `send_email`, `mind_url`, `mind_model`, `color`, `output`, `device`, `remote`, `splash` |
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
| `gfx.py` | Smooth shapes, light and shadow, then pixels, dots or blocks |
| `painter.py` | Draws the pictures in a separate process, so they never hold up the music or the meters |
| `radios.py`, `scenes.py`, `rack.py`, `visuals.py` | Front panels, places, and the DanEQ visuals |
| `geo.py`, `globe.py` | Countries, cities, time zones, sun; one ray per braille dot |
| `catalog.py`, `sources.py` | Station book, search, shelves, hunt; everything that fetches lists |
| `stream.py`, `kiwi.py` | Icecast, SHOUTcast, playlists; shortwave receivers |
| `engine.py`, `dsp.py`, `effects.py` | Receiver, rewind, recording, speakers, equalizer, effects |
| `dj.py`, `tongues.py`, `mind.py`, `weather.py`, `facts.py` | DJ Shea, her languages and personalities, what she thinks with and what she knows |
| `booth.py`, `jams.py` | Our own station: mixer, microphone, stream server; the house band |
| `send.py`, `extras.py` | Sending songs; the windows for all of this |
| `tapes.py`, `nerd.py` | Recordings and export; nerd mode |
| `ui.py`, `cli.py`, `control.py` | Interface, commands, remote control |

## Troubleshooting

| Symptom | Try |
| --- | --- |
| Anything at all | `shearadio --doctor` and `shearadio --selftest` |
| No sound, header says `silent` | Linux: install `pulseaudio-utils` and check `pactl info`. It retries every few seconds |
| Colors look coarse | `--color truecolor`, or set `COLORTERM=truecolor` in your shell |
| Pictures look blocky | Use a terminal with real pixels (see [Stages](#stages)), press `I` for another style, or make the font smaller |
| Pictures stay in dots in a capable terminal | You are in tmux or over SSH. Try `--picture pixels`; tmux cannot pass pictures on |
| Meters early or late | Set `sync_ms` in the settings: positive if the bars run ahead of the sound |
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
python scripts/build_prints.py          # the posters; needs cairocffi and opencv-python-headless too
```

**Adding photos of Shea to the website:** put them in `assets/shea` and push. Each new one gets a card at the end of the Rolodex. To give it a caption, a tab, or a place on
a card with other prints of the same moment, add it to `site/photos.json`. File names under `hide` there stay off the site. The site gets smaller copies without camera data or location.

The tests run a small fake radio industry on localhost (SHOUTcast, chunked AAC, HLS, a shortwave receiver, stations that hang up) and drive the real program in a
pseudo-terminal. See [CONTRIBUTING.md](CONTRIBUTING.md) and [RELEASING.md](RELEASING.md).

## Roadmap

- Media keys and "now playing" on the desktop through MPRIS, without needing `ctl`
- Send the signal straight into DanEQ, and grab a sample straight into SAMPire
- Real pixels for more terminals (sixel, iTerm2)
- A listening map: everywhere you have been, lit up on the globe
- Lightning and whistlers from the VLF natural radio network

GPL-3.0-only, except the photos of Shea. Credits are in [NOTICE](NOTICE).
