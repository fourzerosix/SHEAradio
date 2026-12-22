"""Weather for anywhere on Earth, from Open-Meteo.com (free for non-commercial use, CC BY 4.0, no key), and how to say it nicely."""
from __future__ import annotations

import json
import random
import threading
import time
from datetime import datetime

from .stream import UA

URL = ("https://api.open-meteo.com/v1/forecast?latitude={:.1f}&longitude={:.1f}&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,"
       "wind_speed_10m,wind_direction_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days=2&timezone=auto")
CODES = {0: "clear skies", 1: "mostly clear skies", 2: "a few clouds", 3: "overcast skies", 45: "fog", 48: "freezing fog", 51: "a light drizzle", 53: "drizzle", 55: "steady drizzle",
         56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow",
         77: "snow grains", 80: "passing showers", 81: "showers", 82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorms", 96: "thunderstorms and hail", 99: "thunderstorms and hail"}
FAHRENHEIT = {"US", "LR", "BS", "BZ", "KY", "PW", "FM", "MH", "PR", "GU", "VI"}
WINDS = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")
RAIN, SNOW, FOG = set(range(51, 68)) | {80, 81, 82, 95, 96, 99}, {71, 73, 75, 77, 85, 86}, {45, 48}


class Report:
    def __init__(self, d, cc=""):
        c, y = d["current"], d.get("daily") or {}
        self.f = cc in FAHRENHEIT
        try:
            self.time = datetime.fromisoformat(c.get("time", ""))
        except ValueError:
            self.time = datetime.now()
        self.code, self.temp, self.feels = int(c["weather_code"]), float(c["temperature_2m"]), float(c.get("apparent_temperature", c["temperature_2m"]))
        self.wind, self.dir, self.wet = float(c.get("wind_speed_10m") or 0), float(c.get("wind_direction_10m") or 0), int(c.get("relative_humidity_2m") or 0)
        self.high, self.low = (y.get("temperature_2m_max") or [None]), (y.get("temperature_2m_min") or [None])
        self.rain, self.next = (y.get("precipitation_probability_max") or [None]), (y.get("weather_code") or [None])

    def deg(self, t):
        return round(t * 9 / 5 + 32 if self.f else t)

    @property
    def sky(self):
        return CODES.get(self.code, "weather of some kind")

    @property
    def short(self):
        """'14 C, light rain'"""
        return f"{self.deg(self.temp)} {'F' if self.f else 'C'}, {self.sky.replace('a ', '', 1) if self.sky.startswith('a ') else self.sky}"

    def spoken(self, place):
        t = self.deg(self.temp)
        n = f"minus {-t}" if t < 0 else str(t)
        mood = ("Bundle up out there." if self.temp < 2 else "Snow days are the best days." if self.code in SNOW else "Keep an umbrella by the door." if self.code in RAIN
                else "Find some shade, and drink your water." if self.temp > 31 else random.choice(("Lovely weather for a long walk.", "Open a window, if you can.", "Not a bad day to be alive.")))
        return random.choice(("Out the window in {p}, it's {n} degrees, with {s}. {m}", "A little weather from {p}: {s}, and {n} degrees. {m}", "Right now in {p}: {n} degrees, {s}. {m}")).format(p=place, n=n, s=self.sky, m=mood)

    def bulletin(self, place, hour):
        """A whole weather broadcast, sentence by sentence."""
        say = lambda t: f"minus {-t}" if t < 0 else str(t)  # noqa: E731
        w, unit = (round(self.wind * 0.6214), "miles an hour") if self.f else (round(self.wind), "kilometers an hour")
        out = [f"This is Shea's world weather, for {place}, where it's {hour}.", f"Right now we have {self.sky}, and {say(self.deg(self.temp))} degrees {'Fahrenheit' if self.f else 'Celsius'}."]
        if abs(self.feels - self.temp) > 3:
            out.append(f"It feels more like {say(self.deg(self.feels))}.")
        out.append(f"The wind is from the {WINDS[int(self.dir / 45 + 0.5) % 8]}, at {w} {unit}." if w > 2 else "The air is perfectly still.")
        for i, day in enumerate(("Today", "Tomorrow")):
            if len(self.high) > i and self.high[i] is not None and self.low[i] is not None:
                s = f"{day}, {CODES.get(self.next[i], 'changeable weather')}, with a high of {say(self.deg(self.high[i]))}, and a low of {say(self.deg(self.low[i]))}."
                if len(self.rain) > i and self.rain[i]:
                    s += f" The chance of rain or snow is {self.rain[i]} percent."
                out.append(s)
        return out + [random.choice(("Wherever you are, dress for it, and come home safe.", "And whatever the sky is doing, somebody is glad you're under it.", "Take a walk if you can. The dog would like that."))]


class Desk:
    """Fetches in the background, remembers for half an hour, never raises."""

    def __init__(self):
        self.book, self.asked, self.lock = {}, {}, threading.Lock()

    @staticmethod
    def fetch(lat, lon, cc=""):
        import urllib.request
        with urllib.request.urlopen(urllib.request.Request(URL.format(lat, lon), headers={"User-Agent": UA}), timeout=15) as r:
            return Report(json.loads(r.read(200_000)), cc)

    def get(self, lat, lon, cc="", wait=False):
        """The report if we have it. Otherwise ask for it, and return None for now."""
        if lat is None:
            return None
        k = (round(lat, 1), round(lon, 1))
        with self.lock:
            at, rep = self.book.get(k, (0, None))
            if time.time() - at < 1800:
                return rep
            if time.time() - self.asked.get(k, 0) < 120 and not wait:
                return rep
            self.asked[k] = time.time()

        def work():
            try:
                self.book[k] = (time.time(), self.fetch(lat, lon, cc))
            except Exception:  # noqa: BLE001 - no weather is not a problem
                pass
        if wait:
            work()
            return self.book.get(k, (0, None))[1]
        threading.Thread(target=work, name="weather", daemon=True).start()
        return rep
