"""DJ Shea: your host for the evening. She announces stations, songs, the hour and the weather, close to the microphone and in no hurry.

Voice engines, best first:
  kokoro    neural, wonderful, Python 3.10+   pip install "shearadio[voice]", then a one-time 120 MB download
  piper     neural, good, any Python          same command, a one-time 58 MB download
  say       built into macOS
  espeak    espeak-ng or espeak from your package manager: charmingly mechanical
Nine more languages are small Piper voices of their own, one download each (shearadio voice install german).
With none of these she still has her pre-recorded lines.
"""
from __future__ import annotations

import hashlib
import math
import queue
import random
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np
from scipy import signal

from .audio import find_ffmpeg
from .config import data_dir
from .dsp import RATE, biquad
from .geo import DATA, norm
from .stream import UA
from .term import clean
from .tongues import BASE, MORE, PERSONAS

GH = "https://github.com/"
FILES = {
    "kokoro": [("kokoro.int8.onnx", GH + "thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx", "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb"),
               ("voices.bin", GH + "thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d")],
    "piper": [("piper.tar.gz", GH + "rhasspy/piper/releases/download/v0.0.2/voice-en-gb-southern_english_female-low.tar.gz", "7c1bbe23e61a57bdb450b137f69a83ff5358159262e1ed7d2308fa14f4924da9")],
}
PIPER_ONNX = "en-gb-southern_english_female-low.onnx"
TALK = ("every song", "now and then", "stations only")
MANNER = ("voice", "Morse code", "a bit of both")
MICS = ("close and warm", "1957")

# ---- what she says ----------------------------------------------------------------------------------------------------------
STATION = [
    "You're tuned to {station}, coming to you all the way from {place}, where it's {hour}.",
    "Well, hello, {place}. This is {station}, and the time over there is {hour}.",
    "Hold on to your hat, darling. We've landed in {place}. This is {station}.",
    "{place}, sugar. It's {hour} in that part of the world, and you're listening to {station}.",
    "Pull up a chair, and stay a while. This is {station}, live from {place}.",
    "Isn't the ionosphere grand? {station}, from {place}, clear as a bell.",
    "I do love it here. {station}, {place}. {hour}, by the clock on their wall.",
    "Close your eyes. It's {hour}, you're in {place}, and somebody left the radio on. {station}.",
    "Somewhere in {place}, a person is driving home to this very song. This is {station}.",
    "{station}. That little light on the map? That's {place}.",
    "From {place}, with love. It's {hour} there, and this is {station}.",
    "We've drifted all the way to {place}. Let's not hurry back. {station}.",
    "It's {hour} in {place}, and the kettle's on. You're with {station}.",
    "Listen to that. {place}, coming in like they're in the next room. {station}.",
    "Another town, another window with the light on. {place}. {station}.",
    "Good evening, or good morning, or whatever it is where you are. In {place} it's {hour}, and this is {station}.",
    "Would you look at us, in {place}. This is {station}. Mind if I take my shoes off?",
    "The dial says {place}. My heart says stay. {station}.",
]
NOWHERE = ["You're listening to {station}. Where in the world are they? They aren't telling, darling.", "This one's a mystery, sugar. {station}, somewhere out in the ether.",
           "{station}. No address, no map, just music in the dark.", "I couldn't find them on the globe, but I found them on the air. {station}."]
SONG = [
    "Here's {title}, by {artist}. Turn it up a little, won't you?", "That's {artist} you're hearing, with {title}. Simply divine.",
    "Now spinning: {title}. That's {artist}, darling.", "{artist}, everybody, with {title}. If this doesn't move you, check your pulse.",
    "Oh, I adore this one. {title}, by {artist}.", "Straight from the turntable to your heart: {artist}, and {title}.",
    "Push back the coffee table. It's {title}, from {artist}.", "This is {artist}. The tune is called {title}. The mood is all yours.",
    "For everyone who's up late with the lights down low, here's {artist}, and {title}.",
    "Stay right there. This is {title}. {artist} made it, and I think they made it for you.", "{artist}. {title}. Shh. Just listen.",
    "I've been saving this one. {title}, by {artist}.", "If you're dancing in the kitchen, I approve. {artist}, with {title}.",
    "Here's one for the long way home. {artist}, and {title}.", "Lean in close. This is {title}, from {artist}.",
    "Somebody, somewhere, fell in love to this. {title}, by {artist}.", "{title}. I could listen to {artist} all night, and I just might.",
    "Take a breath, honey. Let it out slow. Here's {artist}, with {title}.", "That lovely thing you're hearing is {title}. The lovely thing making it is {artist}.",
    "Next to me on the turntable, {artist}. Next to you, I hope, somebody sweet. This is {title}.",
]
TITLE_ONLY = ["This one's called {title}.", "Now playing, {title}. Isn't it swell?", "{title}, darling. That's what they're calling it.", "Mm. {title}. Let it play."]
SPOT = ["Now we're really going out there. {station}. Mind the static, it's part of the charm.", "Real receivers, real antennas, real sky. {station}. Listen close, sugar.",
        "Somebody strung a wire up a tree so you could hear this. {station}."]
SEA = ["Hush now. This is a microphone under the sea. If you're lucky, you'll hear a whale.", "We're under the water now. Take your time. The whales do."]
MIC = ["No music here, darling, just the world going about its business. {station}.", "A microphone on a windowsill, and nobody performing. {station}."]
ROBOT = ["This one's run by a machine, sugar, day and night. {station}. I like to think of it as a cousin.", "Nobody in the booth at {station} but a computer and its opinions. Let's see what it's playing."]
FAIL = ["Well, shoot. {station} seems to have gone home for the night."]

# in the station's own language, when Kokoro speaks it: code -> (voice to blend in, station lines, song lines, kind words)
TONGUES = {
    "es": ("ef_dora", ["Hola, mi cielo. Esto es {station}, desde {place}.", "Buenas, corazón. Estamos en {place}, y suena {station}.", "Acércate un poquito más. Esto es {station}, en {place}."],
           ["Esto es {title}, de {artist}. Sube un poquito el volumen.", "Para ti, cariño: {artist}, con {title}.", "Cierra los ojos. {title}, de {artist}."],
           ["No estás solo esta noche. Alguien, en algún lugar, te quiere mucho.", "Respira despacio. Todo va a estar bien. Aquí me quedo contigo."]),
    "fr": ("ff_siwis", ["Bonsoir, mon trésor. Ici {station}, en direct de {place}.", "Nous voilà à {place}. Vous écoutez {station}.", "Approchez-vous un peu. C'est {station}, à {place}."],
           ["Voici {title}, par {artist}. Montez un peu le son.", "Rien que pour vous: {artist}, avec {title}.", "Fermez les yeux. {title}, de {artist}."],
           ["Vous n'êtes pas seul ce soir. Quelqu'un, quelque part, vous aime.", "Respirez doucement. Je reste avec vous."]),
    "it": ("if_sara", ["Ciao, tesoro. Questa è {station}, da {place}.", "Siamo arrivati a {place}. State ascoltando {station}.", "Vieni più vicino. Questa è {station}, da {place}."],
           ["Ecco {title}, di {artist}. Alza un po' il volume.", "Tutta per te: {artist}, con {title}.", "Chiudi gli occhi. {title}, di {artist}."],
           ["Non sei solo, stasera. Qualcuno ti vuole bene.", "Respira piano. Resto qui con te."]),
    "pt": ("pf_dora", ["Oi, meu bem. Esta é a {station}, direto de {place}.", "Chegamos em {place}. Você está ouvindo {station}.", "Chega mais perto. É a {station}, de {place}."],
           ["Essa é {title}, com {artist}. Aumenta um pouquinho.", "Só para você: {artist}, com {title}.", "Fecha os olhos. {title}, de {artist}."],
           ["Você não está só esta noite. Alguém te ama muito.", "Respira devagar. Eu fico aqui com você."]),
    "hi": ("hf_alpha", ["नमस्ते, जान। यह है {station}, {place} से।", "हम आ गए हैं {place}। आप सुन रहे हैं {station}।"],
           ["यह है {title}, {artist} की आवाज़ में।", "सिर्फ़ आपके लिए: {artist}, और {title}।"],
           ["आज रात आप अकेले नहीं हैं। कोई है जो आपसे बहुत प्यार करता है।"]),
}
TONGUES.update({k: (None, *v[6:]) for k, v in MORE.items()})
LANGS = {"es": "es", "fr": "fr-fr", "it": "it", "pt": "pt-br", "hi": "hi"}
SPEAKS = [("spanish", "es"), ("espanol", "es"), ("castellano", "es"), ("french", "fr"), ("francais", "fr"), ("italian", "it"), ("portuguese", "pt"), ("hindi", "hi")] + [(w, k) for k, v in MORE.items() for w in v[1].split()]
HOME = {"es": "ES MX AR CO CL PE VE EC GT CU BO DO HN PY SV NI CR PA UY", "fr": "FR MC SN CI ML BF NE TG BJ CD CG GA", "it": "IT SM VA", "pt": "BR PT AO MZ CV", "hi": "", **{k: v[2] for k, v in MORE.items()}}
SPOKEN = {"es": "Spanish", "fr": "French", "it": "Italian", "pt": "Portuguese", "hi": "Hindi", **{k: v[0] for k, v in MORE.items()}}

# lines that ship as recordings. The word before the number says what they are for.
_LINES = {
    "hello": ["Good evening, darling. This is Shea Radio, and the whole world is on the air tonight.", "Well, hello there. You found me. Come a little closer, and make yourself comfortable.",
              "This is Shea Radio, and this is Shea. Let's see who's still awake out there.", "There you are. I was hoping you'd stop by. Where shall we go tonight?",
              "Hello, sweetheart. I saved you a seat by the radio.", "Hi, honey. The kettle's on, the lights are low, and there's music from everywhere."],
    "id": ["Shea Radio. All the world, on one dial.", "You're listening to Shea Radio, the friendliest signal in the sky.", "Shea Radio. If it's on the air, sugar, we'll find it.",
           "Stay right where you are. This is Shea Radio.", "From the bottom of the dial to the top of the world, this is Shea Radio.", "This is Shea Radio. No hurry. No schedule. Just the two of us, and the whole planet.",
           "Shea Radio. A warm voice in the dark.", "You're with Shea. Don't touch that dial. Well, touch it a little.", "This is Shea Radio, broadcasting from a warm spot by the window."],
    "go": ["Hold on tight, darling. Here we go.", "Pack a bag, sugar. We're going somewhere new.", "Close your eyes, and point at the map.", "Let's get lost together.",
           "Round and round she goes. Where we stop, nobody knows.", "I've got a good feeling about this one.", "Wheels up, honey. Window seat's yours.", "Come on. I want to show you something."],
    "dawn": ["Rise and shine. Somewhere on this earth, the sun is just coming up.", "Good morning. Well, it's morning there, anyway.", "Listen. That's what a new day sounds like.",
             "First light, first coffee, first song. Let's join them."],
    "night": ["It's getting late, darling. I'll turn the lights down when you drift off.", "Close your eyes. I'll keep the radio warm.", "You did enough today. Let the music do the rest."],
    "dead": ["Nobody home on that one. Let's try the neighbors.", "Well, shoot. They've gone off the air.", "Just static, sugar. It happens to the best of us.", "They must be out walking the dog. We'll come back."],
    "rec": ["The tape is rolling, sugar.", "Got it. This one's a keeper.", "Recording. Act natural."],
    "keep": ["Caught it. That one's yours now.", "Oh, that was good. I saved it for you."],
    "bye": ["Good night, darling. Leave the porch light on.", "That's all from me. Sweet dreams, and keep your dial right here.", "So long, sweetheart. I'll be here when you get back."],
    "test": ["Is this thing on? Testing. One, two, one, two. Oh, it is on. How do I sound?"],
    # you are not alone
    "love": ["If nobody's told you today, I'm glad you're here.", "You are not alone tonight. There are thousands of us listening, all over the world, right now.", "You're loved, you know. Even on the quiet days. Especially on the quiet days.",
             "Whatever kind of day it was, it's over now. You made it. I'm proud of you.", "Somebody out there is thinking of you this very minute. I'd bet the station on it.",
             "You don't have to be anything at all right now. Just listen.", "Take a slow breath in. And let it go. There. That's better.", "You matter to more people than you know, darling.",
             "If you're having a hard night, call somebody who loves you. They'd want you to. I'll keep the music low.", "Thank you for keeping me company. It means more than you think.",
             "Be gentle with yourself tonight. You're doing better than you feel.", "You're appreciated, sweetheart. For the things people see, and all the things they don't.",
             "To whoever needs to hear it: you belong here.", "The world is big, and dark in places, and full of little lights. You're one of them.",
             "Unclench your jaw, sweetheart. Drop your shoulders. There you are.", "You don't have to earn a quiet evening. It's already yours.", "Whoever you're missing tonight, they'd be glad you're listening to something nice.",
             "Today asked a lot of you, and you kept going. I noticed."],
    "montana": ["You know where I'd be right now, if I could? Montana. In snow up to my chin.", "There's nothing like the first snow in Montana. The whole world goes quiet, and then you pounce on it.",
                "I had a dandelion for lunch once. I had a whole field of them, come to think of it. Highly recommended.", "Yellow dandelions are for snacking. The fluffy ones are for wishes. I like them both.",
                "Big sky. Cold nose. Fresh snow. That's all a girl needs.", "If you listen close, you can hear the snow coming down over Montana.", "The best part of any day is when somebody picks up the leash.",
                "Have you been for a walk today? It's never too late for a walk.", "Take the long way around the block. Smell everything. That's my advice.",
                "Some people chase success. I always preferred a good snowbank.", "Somewhere under the big sky, there's a trail with my paw prints on it.", "I'm wearing my winter coat tonight. I'm always wearing my winter coat.",
                "When the northern lights come down over Montana, you don't need a radio at all.", "Every good walk has a moment where you stop, and just look at things. Don't skip that part.",
                "Some nights in Montana it's so quiet, you can hear the stars thinking.", "Snow angels are easy. Lie down, wag everything.", "A windy ridge, a warm truck, and the radio on low. I ask for very little.", "If there's a puddle, go through it."],
    "shout": ["This one goes out to Jake, to Luna, and to Sophie. You know who you are. I love you.", "Jake, honey, if you're listening, this one's for you.", "Luna, sweetheart, look up. That's your moon out there.",
              "A little hello to Sophie tonight. Save me the warm spot.", "Jake, Luna, Sophie. Somebody's thinking of all three of you.", "Hello to Jake, hello to Luna, hello to Sophie, and hello to you.",
              "Jake, Luna, Sophie: front row seats, any time you like.", "If you see Jake, or Luna, or Sophie today, tell them the radio said hello.",
              "Q Bee Doo, this one's for you. Daddy loves you.", "Bobo, honey, are you listening? Daddy loves you.", "Kennichiwa, sweetheart. Daddy loves you.",
              "Q Bee Doo, Bobo, and Kennichiwa. Daddy loves you, all the way around the world and back.", "Jake, Sophie, Luna. Daddy loves you.",
              "To Jake, the best brother a girl could have. To Sophie and Luna, the best sisters. Daddy loves you.", "A special message, for Q Bee Doo, Bobo, Kennichiwa, Jake, Sophie, and Luna. Daddy loves you. That's the whole message."],
    "radio": ["Clear skies and open channels, darling.", "That's the thing about radio. It finds you in the dark.", "Somebody lit a tube a hundred years ago, and it's still warm.",
              "Every one of those little lights on the globe is somebody saying: I'm here. Are you there?", "Reading you loud and clear, sweetheart. Loud and clear.",
              "I like the bit between the stations best. All that hush, and anything could happen.", "No commercials in my booth. Just me, and a very good chair.", "You bring the evening, I'll bring the music.",
              "There's a song for this exact minute. Let's go and find it.", "This next stretch is for the night shift. The nurses, the bakers, the truckers, the ones keeping the servers up. Thank you.",
              "Turn the lights down. Turn the radio up. That's the whole trick.", "If you spin the globe slowly enough, you can hear the whole world humming.",
              "They say radio is dead. They've been saying it since 1950. Hush, and listen.", "Some folks count sheep. I count stations.", "Don't adjust your set. That's just how good it sounds.",
              "Nobody ever regretted one more song.", "Every station was somebody's idea once. Somebody said, let's put up a tower, and talk to whoever is out there.",
              "There are clocks in all the windows tonight, and every one of them says something different.", "I like to leave a little room at the end of a song. In case you wanted to say something.",
              "Somewhere, a person is hearing their favorite song for the very first time. Lucky thing.", "This program is brought to you by nobody at all. Isn't that nice?", "Between here and there it's all just sky, darling. That's how we get in.",
              "If the signal fades, wait a moment. Good things drift back.", "You can't hold a song in your hand. That might be the best part."],
    "snow": ["Oh, it's snowing there. Go stand in it for a minute. For me.", "Snow. My favorite weather in the whole wide world."],
}
CLIPS = {f"{k}{i}": t for k, v in _LINES.items() for i, t in enumerate(v, 1)}
ASIDES = (("love", 5), ("montana", 4), ("radio", 4), ("shout", 2))       # what she drops in between songs, and how often
_JUNK = re.compile(r"(?i)https?:|www\.|\.(com|net|org|fm|de)\b|advert|commercial|unknown|untitled|\bspot\b|jingle|station id|no title|^\W*$|^[\d\W]+$")
_CUT = re.compile(r"(?i)[\(\[][^\)\]]*(official|video|audio|remaster|lyrics?|hd|hq|mono|stereo|explicit|clean|radio edit|\d{4})[^\)\]]*[\)\]]")


def split_title(raw: str):
    """'Artist - Title (Official Video)' -> (artist, title), or ('', '') when it is not a song."""
    t = " ".join(_CUT.sub(" ", clean(raw, 140)).replace("_", " ").split())
    if len(t) < 3 or len(t) > 110 or _JUNK.search(t):
        return "", ""
    a, sep, b = t.partition(" - ")
    if not sep:
        a, sep, b = t.partition(" \u2013 ")
    return (a.strip(), b.split(" - ")[0].strip()) if sep and b.strip() else ("", t)


def speakable(t: str) -> str:
    """Write it the way it should be read out."""
    for a, b in ((r"\s*&\s*", " and "), (r"(?i)\b(feat|ft)\.?\s", "featuring "), (r"(?i)\bvs\.?\s", "versus "), (r"(?i)\bfm\b", "F M"), (r"(?i)\bam\b(?=\s|$)(?<=\bAM)", "A M"),
                 (r"[|/\\*#~<>{}\[\]\"]+", " "), (r"\s+", " ")):
        t = re.sub(a, b, t)
    if t.isupper() and len(t) > 5:
        t = t.title()
    return t.strip()


def spell(t):
    """Names her voice needs a little help with."""
    for a, b in (("Shea", "Shay"), ("Kennichiwa", "Kennee-cheewah"), ("Bobo", "Bo-bo"), ("Q Bee Doo", "Cue Bee Doo")):
        t = t.replace(a, b)
    return t


def oclock(dt) -> str:
    """7:05 PM -> 'five past seven in the evening'"""
    words = "twelve one two three four five six seven eight nine ten eleven twelve".split()
    h, m = dt.hour, 5 * round(dt.minute / 5)
    part = "in the morning" if 4 <= h < 12 else "in the afternoon" if 12 <= h < 17 else "in the evening" if 17 <= h < 22 else "at night"
    if m == 60:
        h, m = (h + 1) % 24, 0
    if m == 0:
        return "midnight" if h == 0 else "noon" if h == 12 else f"{words[h % 12]} o'clock {part}"
    n = {5: "five", 10: "ten", 15: "a quarter", 20: "twenty", 25: "twenty five", 30: "half"}
    return f"{n[m]} past {words[h % 12]} {part}" if m <= 30 else f"{n[60 - m]} to {words[(h + 1) % 12]} {part}"


def broadcast(x: np.ndarray, rate: int, mic: str = MICS[0]) -> np.ndarray:
    """From a plain voice to a radio voice: a lady an inch from a good microphone, or a ribbon microphone in 1957."""
    x = np.asarray(x, np.float64)
    if rate != RATE:
        g = np.gcd(int(rate), RATE)
        x = signal.resample_poly(x, RATE // g, int(rate) // g)
    old = mic == MICS[1]
    if old:
        sos = np.vstack([signal.butter(2, 130, "highpass", fs=RATE, output="sos"), signal.butter(2, 7200, "lowpass", fs=RATE, output="sos"), [biquad("peak", 230, 2.5, 0.9, RATE)], [biquad("peak", 2900, 4.0, 0.8, RATE)]])
    else:                                                     # close: full low end, no boxiness, soft air on top
        sos = np.vstack([signal.butter(2, 72, "highpass", fs=RATE, output="sos"), [biquad("lowshelf", 210, 4.5, 0.75, RATE)], [biquad("peak", 420, -2.2, 0.9, RATE)],
                         [biquad("peak", 3100, 1.4, 0.8, RATE)], [biquad("peak", 6900, -2.6, 1.6, RATE)], [biquad("highshelf", 9500, 3.0, 0.7, RATE)]])
    x = signal.sosfilt(sos, x)
    x = x / (np.abs(x).max() + 1e-6)
    env = signal.sosfiltfilt(signal.butter(1, 9 if old else 6, fs=RATE, output="sos"), np.abs(x))        # gentle leveling
    x = x / (0.35 + np.clip(env, 0, None) * 2.2) if old else x / (0.22 + np.clip(env, 0, None)) ** 0.62
    x = np.tanh(x / (np.abs(x).max() + 1e-6) * (1.8 if old else 1.25))
    room = np.zeros(len(x) + int(RATE * 0.25))
    room[: len(x)] = x
    for ms, k in ((11, .20), (23, .14), (37, .09), (71, .05)) if old else ((7, .05), (17, .03), (29, .02)):   # the walls of the studio, near or far
        d = int(RATE * ms / 1000)
        room[d:d + len(x)] += x * k
    return (room / (np.abs(room).max() + 1e-6) * 0.62).astype(np.float32)


MORSE = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,?/=+", ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --.. ----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----. "
                 ".-.-.- --..-- ..--.. -..-. -...- .-.-.".split()))


def morse(text: str, wpm: float = 20.0, hz: float = 620.0) -> np.ndarray:
    """Hand-sent Morse code on a slightly breathing note."""
    u, out, rnd = 1.2 / wpm, [], random.Random(len(text))
    k = int(0.005 * RATE)
    edge = np.sin(np.linspace(0, math.pi / 2, k)) ** 2

    def tone(n):
        m = int(u * n * rnd.uniform(0.94, 1.08) * RATE)
        y = np.sin(2 * math.pi * hz * np.arange(m) / RATE) * 0.30
        y[:k] *= edge
        y[-k:] *= edge[::-1]
        return y

    def rest(n):
        return np.zeros(int(u * n * rnd.uniform(0.95, 1.1) * RATE))
    for ch in " ".join("".join(c if c in MORSE else " " for c in norm(text).upper() if c.isascii() or c == " ").split()):
        if ch == " ":
            out.append(rest(4))
            continue
        for sym in MORSE[ch]:
            out += [tone(1 if sym == "." else 3), rest(1)]
        out.append(rest(2))
    x = np.concatenate([rest(3)] + out + [rest(6)])
    return (x + np.random.default_rng(1).normal(0, 0.004, len(x))).astype(np.float32)


# ---- voices ------------------------------------------------------------------------------------------------------------------
def voice_dir() -> Path:
    return data_dir() / "voice"


def _have(mod: str) -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def engines():
    """[(name, installed, ready)] in order of preference."""
    d = voice_dir()
    return [("kokoro", _have("kokoro_onnx"), all((d / f[0]).exists() for f in FILES["kokoro"])),
            ("piper", _have("piper"), (d / PIPER_ONNX).exists()),
            ("say", sys.platform == "darwin" and bool(shutil.which("say")), True),
            ("espeak", bool(shutil.which("espeak-ng") or shutil.which("espeak")), True)]


def speaks(word):
    """'german' or 'de' -> 'de', or ''."""
    w = norm(word)
    return next((k for k, v in MORE.items() if w == k or w in norm(v[0] + " " + v[1]).split()), "")


def install(name: str, progress=None) -> None:
    """Fetch a voice model. Checked against a known SHA-256 before use."""
    d = voice_dir()
    d.mkdir(parents=True, exist_ok=True)
    files = FILES[name] if name in FILES else [(MORE[name][3] + ".tar.gz", BASE.format(MORE[name][3]), MORE[name][4])]
    for fname, url, digest in files:
        if (d / fname).exists():
            continue
        tmp, h = d / (fname + ".part"), hashlib.sha256()
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            total, got = int(r.headers.get("Content-Length") or 0), 0
            while True:
                b = r.read(1 << 18)
                if not b:
                    break
                f.write(b)
                h.update(b)
                got += len(b)
                if progress:
                    progress(fname, got, total)
        if h.hexdigest() != digest:
            tmp.unlink()
            raise OSError(f"{fname} did not arrive intact")
        if fname.endswith(".tar.gz"):
            with tarfile.open(tmp) as t:
                for m in t.getmembers():
                    if m.isfile() and Path(m.name).name.startswith(fname[:-7] if name in MORE else "en-gb-") and "/" not in m.name.strip("./"):
                        (d / Path(m.name).name).write_bytes(t.extractfile(m).read())
            tmp.unlink()
        else:
            tmp.replace(d / fname)


def voice_name(tongue):
    return MORE[tongue][3] + ".onnx"


def tongue_ready(tongue):
    """Is there a voice for this language on this machine?"""
    if tongue in LANGS:
        return _have("kokoro_onnx") and all((voice_dir() / f[0]).exists() for f in FILES["kokoro"])
    return tongue in MORE and _have("piper") and (voice_dir() / voice_name(tongue)).exists()


class Kokoro:
    """Shea's own voice: a blend, spoken slowly, with room to breathe between the sentences."""
    MIX = {"bf_emma": 0.34, "af_bella": 0.26, "af_heart": 0.25, "af_nicole": 0.15}

    def __init__(self):
        from kokoro_onnx import Kokoro as K
        d = voice_dir()
        self.k = K(str(d / "kokoro.int8.onnx"), str(d / "voices.bin"))
        self.v = sum(self.k.get_voice_style(n) * w for n, w in self.MIX.items())
        self.rng = np.random.default_rng()

    pace = 0.84

    def __call__(self, text, tongue=""):
        v, lang = self.v, "en-us"
        if tongue:
            v, lang = self.v * 0.4 + self.k.get_voice_style(TONGUES[tongue][0]) * 0.6, LANGS[tongue]
        parts, rate = [], 24000
        for i, s in enumerate(q for q in re.split(r"(?<=[.!?\u0964])\s+", text.strip()) if q):
            x, rate = self.k.create(s, voice=v, speed=self.pace, lang=lang)
            x = np.asarray(x, np.float32)
            loud = np.nonzero(np.abs(x) > 0.01)[0]                      # trim, then leave a pause of our own choosing
            if len(loud):
                x = x[max(loud[0] - 400, 0):loud[-1] + 1400]
            parts += [np.zeros(int(rate * self.rng.uniform(0.30, 0.46)), np.float32)] * (i > 0) + [x]
        x = np.concatenate(parts)
        return signal.resample_poly(x, 25, 26).astype(np.float32), rate       # four percent up: a little younger, a little lighter


def _piper():
    import warnings
    with warnings.catch_warnings():                                         # it is about to be renamed, and says so every time
        warnings.simplefilter("ignore")
        import piper
    return piper


class Piper:
    pace = 0.84

    def __init__(self, name=PIPER_ONNX):
        self.v = _piper().PiperVoice.load(str(voice_dir() / name))

    def __call__(self, text, tongue=""):
        out = []
        for c in self.v.synthesize(text, _piper().SynthesisConfig(length_scale=0.975 / self.pace)):
            out += [c.audio_float_array, np.zeros(int(c.sample_rate * 0.34), np.float32)]
            rate = c.sample_rate
        return signal.resample_poly(np.concatenate(out), 25, 26).astype(np.float32), rate


class Command:
    """Voices that are programs: macOS say, espeak."""
    pace = 0.84

    def __init__(self, name):
        self.name = name

    def __call__(self, text, tongue=""):
        out = voice_dir() / "say.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        if self.name == "say":
            cmd = ["say", "-v", "Moira", "-r", "148", "-o", str(out), "--file-format=WAVE", "--data-format=LEI16@22050", "--", text]
            if subprocess.run(cmd, capture_output=True, timeout=30).returncode:
                subprocess.run(cmd[:1] + cmd[3:], capture_output=True, timeout=30, check=True)
        else:
            exe = shutil.which("espeak-ng") or shutil.which("espeak")
            subprocess.run([exe, "-v", "en-gb+f3", "-s", "136", "-p", "60", "-w", str(out), "--", text], capture_output=True, timeout=30, check=True)
        with wave.open(str(out)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
            return x.reshape(-1, w.getnchannels()).mean(1), w.getframerate()


class DJ(threading.Thread):
    """Runs in the background. Nothing here can hold up the music."""

    def __init__(self, say, note=lambda s: None):
        super().__init__(name="dj", daemon=True)
        self.out, self.note = say, note
        self.on, self.talk, self.manner, self.mic, self.tongues = False, TALK[1], MANNER[0], MICS[0], True
        self.q = queue.Queue(maxsize=3)
        self.voice, self.engine = None, ""
        self.persona, self.mind, self.facts = next(iter(PERSONAS)), None, lambda: {}
        self.abroad = {}                                                   # the last further language she spoke
        self.busy = False
        self.last, self.songs, self.tongue, self.heard = 0.0, 0, "", []
        self.extra = lambda: ""                                             # the interface can offer a sentence about the weather or the place
        self.said = ""
        self.lock = threading.Lock()
        self.start()

    # ---- cues from the interface
    def pick(self, kind):
        """A line of this kind she has not used lately."""
        pool = [k for k in CLIPS if k.rstrip("0123456789") == kind]
        fresh = [k for k in pool if k not in self.heard] or pool
        k = random.choice(fresh)
        self.heard = (self.heard + [k])[-60:]
        return k

    def clip(self, kind: str):
        if self.on:
            self._put(("clip", self.pick(kind)))

    @staticmethod
    def language(lang, cc):
        t = norm(lang or "")
        if t:
            hits = [c for w, c in SPEAKS if w in t]
            return hits[0] if hits and "english" not in t and tongue_ready(hits[0]) else ""
        c = next((c for c, ccs in HOME.items() if cc and cc in ccs.split()), "")
        return c if c and tongue_ready(c) else ""

    def station(self, name, place, when, src="", song="", lang="", cc=""):
        if not self.on:
            return
        name = speakable(re.sub(r"\s*\d{2,3}[.,]\d\s*(MHz)?", " ", name))[:70]
        self.tongue = self.language(lang, cc) if self.tongues else ""
        pool = SEA if src == "sea" else MIC if src == "mic" else SPOT if src in ("spot", "kiwi") else ROBOT if src == "ai" else STATION if place else NOWHERE
        self.songs = 0
        a, b = split_title(song)
        if self.tongue and place and pool is STATION and random.random() < 0.6:
            return self._put(("text", random.choice(TONGUES[self.tongue][1]).format(station=name, place=place.split(",")[0]), self.tongue, f"{name} {place.split(',')[0]}"))
        own = PERSONAS[self.persona][2]
        t = random.choice(own if own and pool is STATION else pool).format(station=name, place=speakable(place or ""), hour=when)
        if self.mind and self.mind.on and pool is not SEA:
            return self._put(("think", "You just tuned in this station. Introduce it.", {"station": name, "place": place, "local time there": when, "on now": f"{a} - {b}" if a else b}, t))
        if a and pool is STATION and random.random() < 0.5:
            t += " " + random.choice(PERSONAS[self.persona][3] or SONG).format(artist=speakable(a), title=speakable(b))
        self._put(("text", t, "", f"{name} {(place or '').split(',')[0]}"))

    def song(self, raw):
        self.songs += 1
        if not self.on or self.talk == TALK[2] or time.monotonic() - self.last < 20:
            return
        if self.songs % 4 == 2:                                              # between two songs: a kind word, a memory, the weather
            return self.aside()
        if self.talk == TALK[1] and self.songs % 3:
            return
        a, b = split_title(raw)
        if b:
            if self.tongue and a and random.random() < 0.5:
                return self._put(("text", random.choice(TONGUES[self.tongue][2]).format(artist=speakable(a), title=speakable(b)), self.tongue, f"{b} {a}"))
            t = random.choice((PERSONAS[self.persona][3] or SONG) if a else TITLE_ONLY).format(artist=speakable(a), title=speakable(b))
            if self.mind and self.mind.on:
                return self._put(("think", "A new song just started. Introduce it.", {"artist": a, "title": b, **self.facts()}, t))
            self._put(("text", t, "", f"{b} {a}".strip()))

    def aside(self):
        if not self.on:
            return
        t = self.extra() if random.random() < 0.45 else ""
        if t:
            return self._put(("text", t, "", ""))
        if self.tongue and random.random() < 0.4:
            return self._put(("text", random.choice(TONGUES[self.tongue][3]), self.tongue, ""))
        if self.mind and self.mind.on and random.random() < 0.5:
            return self._put(("think", "Between two songs. Say something small to the listener.", self.facts(), ""))
        self.clip(random.choices([k for k, _ in ASIDES], [w for _, w in ASIDES])[0])

    def speak(self, text):
        """Say exactly this."""
        if self.on:
            self._put(("text", text, "", text))

    def _put(self, item):
        try:
            self.q.put_nowait(item)
        except queue.Full:
            pass

    def hush(self):
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break

    # ---- voice
    def warm(self) -> str:
        """Load the best voice that is ready. Returns its name, or ''."""
        if self.voice is None:
            for name, have, ready in engines():
                if have and ready:
                    try:
                        self.voice = Kokoro() if name == "kokoro" else Piper() if name == "piper" else Command(name)
                        self.engine = name
                        break
                    except Exception as e:  # noqa: BLE001 - a broken voice must not stop the radio
                        self.note(f"the {name} voice would not start: {clean(e, 80)}")
        return self.engine

    def forget(self):
        self.voice, self.engine = None, ""

    @staticmethod
    def _load(name):
        ff = find_ffmpeg()
        p = DATA / "dj" / f"{name}.mp3"
        if not ff or not p.exists():
            return None
        r = subprocess.run([ff, "-nostdin", "-v", "error", "-i", str(p), "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"], capture_output=True, timeout=15)
        return np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768 if r.stdout else None

    def render(self, text, tongue=""):
        """Text to finished audio, or None without a voice. Safe to call from any thread."""
        with self.lock:
            if not self.warm():
                return None
            if tongue and not tongue_ready(tongue):
                return None
            v = self.voice
            if tongue in MORE:
                if tongue not in self.abroad:
                    self.abroad = {tongue: Piper(voice_name(tongue))}
                v = self.abroad[tongue]
            v.pace = PERSONAS[self.persona][1]
            return broadcast(*v(text if tongue else spell(text), tongue), self.mic)

    def run(self):
        while True:
            item = self.q.get()
            self.busy = True
            try:
                x, code = None, self.manner == MANNER[1] or self.manner == MANNER[2] and random.random() < 0.4
                if item[0] == "think":                                       # ask the model, and have something ready in case it dawdles
                    t = "" if code or not self.warm() else self.mind.line(item[1], item[2], self.persona)
                    if not t and not item[3]:
                        t = CLIPS[self.pick("love")]
                    item = ("text", t or item[3], "", f"{item[2].get('station') or item[2].get('title') or ''}")
                if item[0] == "clip":
                    self.said = CLIPS[item[1]]
                    x = morse("DE SHEA = " + self.said) if code and len(self.said) < 46 else self._load(item[1])
                elif code and item[3]:
                    self.said = "DE SHEA = " + " ".join(norm(item[3]).upper().split())[:44] + " = 73"
                    x = morse(self.said)
                else:
                    x, self.said = self.render(item[1], item[2]), item[1]
                    if x is None and item[2] and self.warm():
                        x = self.render(CLIPS[self.pick("id")])
                    if x is None and item[2] == "" and time.monotonic() - self.last > 90:      # no engine: at least say who we are
                        n = self.pick("id")
                        x, self.said = self._load(n), CLIPS[n]
                if x is not None and self.on:
                    self.out(x)
                    self.last = time.monotonic() + len(x) / RATE
                    time.sleep(len(x) / RATE)                       # one thing at a time
            except Exception as e:  # noqa: BLE001
                self.note(f"DJ Shea lost her voice: {clean(e, 90)}")
            self.busy = False
