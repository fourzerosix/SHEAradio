"""Three windows of the radio: Ask Shea (A), send this song (@) and our own station (o)."""
from __future__ import annotations

import random
import textwrap
import threading
import time

from . import booth, send
from .booth import Booth
from .catalog import make_station
from .dj import MORE, SPOKEN, install, oclock, tongue_ready
from .mind import OLLAMA
from .sources import shea_fm
from .term import BOLD, clean, fit, mix, text_width
from .tongues import PERSONAS


class Extras:
    # ---- Ask Shea -----------------------------------------------------------------------------------------------------
    def facts_now(self):
        """What is going on, for whoever has to say something about it."""
        c = self.cur
        if c is None or not self.on:
            return {}
        r = self.report() if c.src not in ("tape", "shea") else None
        return {"station": c.name, "place": self.place(c) if c.lat is not None else "", "song": self.eng.title, "local time there": oclock(self.world.local_time(c.tz)) if c.lat is not None else "", "weather there": r.short if r else ""}

    def open_ask(self):
        self.overlay, self.prompt, self.ptext = "ask", "ask", ""

    def ask(self, text):
        text = clean(text, 400).strip()
        if not text or self.thinking:
            return
        self.chat.append(("you", text))
        self.thinking = True
        facts = self.facts_now()

        def work():
            try:
                say, find = self.mind.ask(text, facts, self.dj.persona, self.world)
            except Exception as e:  # noqa: BLE001 - a conversation is never worth a crash
                say, find = f"I lost my train of thought. {clean(e, 60)}", ""
            self.q.put(("asked", (say, find)))
        threading.Thread(target=work, name="ask", daemon=True).start()

    def answered(self, say, find):
        self.thinking = False
        if find:
            rows = [s for s in self.cat.search(find)[:400] if s.uuid not in self.cat.dead and s.src != "spot"]
            if rows:
                pick = random.sample(rows[:60], min(6, len(rows), 60))
                self.query = find
                self.play(pick[0], rows, pick[1:])
            elif ":" not in find:                                               # not a station: perhaps somebody is playing it
                pool = [s for s in self.cat.stations if s.url.startswith("http") and s.uuid not in self.cat.dead][:400]
                self.hunt(find.replace('"', ""), pool)
                self.query, self.back = f'playing:"{find}"'.replace('""', '"'), 1
                self.set_tab(1)
                say += " No station by that name, so I'm asking around who's playing it. Watch the list."
            else:
                say += " Hm. Nobody in the book fits that, sweetheart. Try me with something a little wider."
        self.chat = self.chat[-40:] + [("shea", say)]
        if self.dj.on:
            self.dj.hush()
            self.dj.speak(say)
        else:
            self.speak_once(say)

    def speak_once(self, text):
        """Shea answers out loud even when she is not hosting."""
        def work():
            x = self.dj.render(text)
            if x is not None:
                self.dj.said = text
                self.eng.say(x)
        threading.Thread(target=work, name="answer", daemon=True).start()

    def draw_ask(self):
        s, c = self.scr, self.c
        y, x, h, w = self.window(min(22, s.h - 4), 76, "Ask Shea", "Esc closes")
        lines = []
        for who, t in self.chat or [("shea", "Hi, honey. Tell me what you're in the mood for, or just talk to me. \"Something sad from Brazil.\" \"Take me to Lisbon.\" \"Help me sleep.\"")]:
            for i, ln in enumerate(textwrap.wrap(t, max(w - 7, 10)) or [""]):
                lines.append(("Shea" if who == "shea" else "You" if who == "you" else "", ln) if i == 0 else ("", ln))
            lines.append(("", ""))
        if self.thinking:
            lines.append(("Shea", "." * (1 + int(self.t * 3) % 3)))
        for i, (who, ln) in enumerate(lines[-(h - 3):]):
            s.put(y + i, x, who, c.accent if who == "Shea" else c.curve)
            s.put(y + i, x + 6, ln, c.text)
        s.put(y + h - 2, x, "\u2500" * w, c.border)
        t = self.ptext
        while text_width(t) > w - 4:
            t = t[1:]
        s.put(y + h - 1, x, "> ", c.accent)
        s.put(y + h - 1, x + 2, t + "\u2588", c.text)
        if not self.ptext and w > 60:
            how = f"thinking with {self.cfg.get('mind_model') or 'a language model'}" if self.mind.on else "understands moods, places, genres and decades"
            s.put(y + h - 1, x + w - text_width(how), how, c.dim)

    # ---- her mind and her languages ------------------------------------------------------------------------------------------
    def mind_menu(self):
        def look():
            def work():
                try:
                    self.minds = self.mind.models()
                    self.mind.sick = 0.0
                    if self.minds and self.cfg.get("mind_model") not in self.minds:
                        self.cfg.pop("mind_model", None)
                        self.mind.model()
                    self.q.put(("msg", f"Shea thinks with {self.cfg.get('mind_model')}" if self.minds else "the server is there, but has no model yet: ollama pull llama3.2"))
                except (OSError, ValueError, KeyError, TypeError) as e:
                    self.q.put(("msg", f"no model server at {self.mind.url} ({clean(e, 60)}). Ollama is the easy way: ollama.com"))
            threading.Thread(target=work, name="models", daemon=True).start()

        def turn():
            self.cfg["mind"] = not self.cfg.get("mind")
            if self.cfg["mind"]:
                look()

        def other():
            if not self.minds:
                return look()
            m = self.cfg.get("mind_model")
            self.cfg["mind_model"] = self.minds[(self.minds.index(m) + 1) % len(self.minds)] if m in self.minds else self.minds[0]
        return [("Use a language model", "on" if self.cfg.get("mind") else "off", turn), ("Model", self.cfg.get("mind_model") or "look for one", other),
                ("Server", self.mind.url.split("//")[-1][:34], lambda: self.flash(f"change it with: shearadio mind ADDRESS   (this computer: {OLLAMA})", 9)),
                ("Ask her something", "A", lambda: (self.menu.clear(), self.open_ask()))]

    def tongue_menu(self):
        def fetch(k):
            def go():
                if tongue_ready(k):
                    return self.speak_tongue(k)
                if k not in MORE:
                    return self.flash("that one comes with her own voice: Esc > DJ Shea > Fetch her voice", 7)
                if self.sync_state:
                    return self.flash("one download at a time")
                self.sync_state = f"her {SPOKEN[k]}"

                def work():
                    try:
                        install(k, lambda f, a, b: self.q.put(("sync", f"Shea is learning {SPOKEN[k]}: {a / 1e6:.0f} of {b / 1e6:.0f} MB")))
                        self.q.put(("synced", 0))
                        self.speak_tongue(k)
                    except Exception as e:  # noqa: BLE001
                        self.q.put(("nosync", f"{SPOKEN[k]}: {clean(e, 80)}"))
                threading.Thread(target=work, name="voice", daemon=True).start()
            return go
        return [(name, "speaks it" if tongue_ready(k) else f"{MORE[k][5]} MB" if k in MORE else "with her own voice", fetch(k)) for k, name in sorted(SPOKEN.items(), key=lambda q: q[1])]

    def speak_tongue(self, k):
        from .dj import TONGUES

        def work():
            t = random.choice(TONGUES[k][3])
            x = self.dj.render(t, k)
            if x is None:
                return self.q.put(("msg", 'this needs: pip install "shearadio[languages]"'))
            self.dj.said = t
            self.eng.say(x)
        threading.Thread(target=work, name="tongue", daemon=True).start()

    def next_persona(self):
        p = list(PERSONAS)
        self.dj.persona = self.cfg["dj_persona"] = p[(p.index(self.dj.persona) + 1) % len(p)]

    # ---- send this song ------------------------------------------------------------------------------------------------------------
    def note_now(self):
        c = self.cur
        if c is None:
            return None
        return send.Note(self.eng.title, c.name, self.place(c) if c.lat is not None else "", c.homepage or c.url)

    def open_send(self):
        if self.cur is None:
            return self.flash("play something first, then I can send it")
        self.sending = self.note_now()                                    # the song as it was when you pressed the key
        self.menu = [["Send this song", self.send_menu, 0]]

    def send_menu(self):
        n = self.sending
        phone, mail = self.cfg.get("send_phone"), self.cfg.get("send_email") if self.cfg.get("smtp_host") else ""

        def show(rows, text):
            self.menu.clear()
            self.code, self.code_text, self.overlay = rows, text, "send"

        def push():
            if phone:
                return self.deliver(lambda: send.push(phone, n), "sent to your phone")
            self.cfg["send_phone"] = t = send.new_topic()
            show(send.code(t), ["Your phone, once:", "", "1. Install the free ntfy app", "   (App Store, Google Play or F-Droid).", "2. Scan this and subscribe, or type", "   the topic into the app yourself:", "", t.split("//")[1].split("/")[1], "",
                                "Nobody can guess that name, so keep", "it to yourself. Then press @ again."])

        def email():
            if mail:
                return self.deliver(lambda: send.mail(self.cfg, n), f"sent to {mail}")
            self.menu.clear()
            self.flash("email needs your mail server once: run  shearadio send setup  in another terminal, then start the radio again", 10)

        def program():
            self.menu.clear()
            self.flash("opened in your mail program" if send.open_mail(n) else "no mail program to open here; the code to scan works everywhere", 6)

        def copy():
            self.menu.clear()
            self.term.write(send.clipboard(f"{n.title}\n{n.body}"))
            self.flash("copied, if your terminal allows it")
        return [("Show a code to scan", "any phone", lambda: show(send.code(n.link), ["Point your phone's camera here.", "", *textwrap.wrap(n.title, 34)[:4], "", *textwrap.wrap("on " + n.station, 34)[:3]])),
                ("Push it to my phone", "ready" if phone else "set up", push), ("Email it to me", mail or "set up", email), ("Open my mail program", "", program), ("Copy it", "", copy)]

    def deliver(self, job, done):
        self.menu.clear()
        self.flash("sending...", 20)

        def work():
            try:
                job()
                self.q.put(("msg", done))
            except Exception as e:  # noqa: BLE001 - mail servers have a hundred ways to say no
                self.q.put(("msg", f"could not send it: {clean(e, 110)}"))
        threading.Thread(target=work, name="send", daemon=True).start()

    def send_quick(self):
        """From the remote control: whatever has been set up."""
        n = self.note_now()
        if n is None:
            return
        if self.cfg.get("send_phone"):
            self.deliver(lambda: send.push(self.cfg["send_phone"], n), "sent to your phone")
        elif self.cfg.get("smtp_host"):
            self.deliver(lambda: send.mail(self.cfg, n), f"sent to {self.cfg.get('send_email')}")
        else:
            self.flash("nowhere to send it yet: press @")

    def draw_send(self):
        s, c = self.scr, self.c
        rows = self.code
        n, side = len(rows), 40
        if s.w >= n + side + 6:
            y, x, h, w = self.window((n + 1) // 2 + 4, n + side + 6, "Send this song", "any key closes")
            send.draw_code(s, y + 1, x, rows)
            for i, t in enumerate(self.code_text[:h - 1]):
                s.put(y + 1 + i, x + n + 3, fit(t, side - 1, pad=False), c.text)
        elif s.h >= (n + 1) // 2 + 4 and s.w >= n + 6:
            y, x, h, w = self.window((n + 1) // 2 + 2, n + 4, "Scan me", "")
            send.draw_code(s, y, x, rows)
        else:
            y, x, h, w = self.window(5, s.w - 4, "Send this song", "any key closes")
            s.put(y, x, fit("this window is too small for the code: make it bigger", w, pad=False), c.warn)
            s.put(y + 1, x, fit(self.sending.link if self.sending else "", w, pad=False), c.text)

    # ---- our own station ---------------------------------------------------------------------------------------------------------------
    def start_booth(self):
        if self.booth is None:
            self.booth = self.eng.booth = Booth(self.cfg, lambda m: self.q.put(("msg", m)))
        return self.booth

    def open_booth(self):
        b = self.start_booth()
        self.overlay = "booth"
        self.crate, self.crate_at = booth.crate(self.cfg), 0
        if not (self.cur and self.cur.uuid == "sheafm" and self.on):
            s = self.cat.by_id.get("sheafm") or shea_fm(make_station, self.world)
            self.play(s, [s], fly=self.stage == 0)
        if not b.title:
            b.stopped = False

    def go_on_air(self, everybody=None):
        b = self.booth
        if b.live and everybody is None:
            b.off_air()
            self.air = ""
            return self.flash("off the air. Good show")
        self.everybody = bool(self.cfg.get("station_everybody")) if everybody is None else everybody
        self.cfg["station_everybody"] = self.everybody
        if everybody is not None and not b.live:
            return
        try:
            self.air = b.on_air(self.everybody)
            self.flash(f"on the air: {self.air}", 6)
        except OSError as e:
            self.air = ""
            self.flash(f"could not go on the air: {e.strerror or e}", 7)

    def shea_says(self, text=""):
        def work():
            x = self.dj.render(text) if text else booth.clip()
            if x is None:
                return self.q.put(("msg", 'she needs her voice for that: Esc > DJ Shea > Fetch her voice'))
            self.booth.say(x)
        threading.Thread(target=work, name="booth voice", daemon=True).start()

    def booth_key(self, k):
        b, n = self.booth, max(len(self.crate), 1)
        if k == " ":
            b.talk(not b.mic)
        elif k in ("up", "down", "pgup", "pgdn"):
            self.crate_at = max(0, min(self.crate_at + {"up": -1, "down": 1, "pgup": -8, "pgdn": 8}[k], n - 1))
        elif k == "enter" and self.crate:
            b.play(self.crate[self.crate_at][0])
        elif k == "+" or k == "a":
            if self.crate:
                b.queue.append(self.crate[self.crate_at][0])
                self.flash(f"up next: {self.crate[self.crate_at][1]}")
        elif k == "n":
            b.play(b.queue.popleft() if b.queue else "")
        elif k == "m":
            b.play() if b.stopped else b.stop_music()
        elif k == "s":
            self.shea_says()
        elif k == "t":
            self.prompt, self.ptext = "say", ""
        elif k == "l":
            self.go_on_air()
        elif k == "w":
            self.go_on_air(not (self.cfg.get("station_everybody")))
        elif k == "o":
            b.talk(False)
            self.overlay = ""
        else:
            return False
        return True

    def booth_mouse(self, kind, y, x):
        if kind in ("wheelup", "wheeldown"):
            return self.booth_key("up" if kind == "wheelup" else "down")
        if kind != "down":
            return True
        for y0, x0, x1, k in self.booth_hot:
            if y == y0 and x0 <= x < x1:
                if isinstance(k, int):
                    if k == self.crate_at:
                        self.booth.play(self.crate[k][0])
                    self.crate_at = k
                elif k == " " and not self.booth.mic:                                 # hold to talk, or click to leave it open
                    self.booth.talk(True)
                    self.holding = time.monotonic()
                else:
                    self.booth_key(k)
                return True
        r = self.booth_box
        if not (r[0] <= y < r[0] + r[2] and r[1] <= x < r[1] + r[3]):
            self.booth.talk(False)
            self.overlay = ""
        return True

    def draw_booth(self):
        s, c, b = self.scr, self.c, self.booth
        H = min(s.h - 4, 27)
        y, x, h, w = self.window(H, 86, self.cfg.get("station_name") or "Shea FM", "our own station")
        self.booth_box = (y - 1, x - 2, h + 2, w + 4)
        self.booth_hot = hot = []
        red = 0xE0302A | (1 << 24)
        on = b.live and (int(self.t * 1.6) % 4 != 3)
        sign = "  ON THE AIR  " if b.live else "  off the air  "
        s.put(y, x, sign, (0xFFFFFF | (1 << 24) | BOLD) if b.live else c.dim, red if on else mix(c.solid_bg, red, 0.45) if b.live else mix(c.solid_bg, c.border, 0.4))
        k = x + len(sign) + 2
        if b.mic:
            s.put(y, k, "YOUR MICROPHONE IS LIVE", red | BOLD)
        elif b.live:
            s.put(y, k, f"{b.listeners} listening", c.text)
        else:
            s.put(y, k, "only you can hear this", c.dim)
        who = "anybody on this network" if self.cfg.get("station_everybody") else "only this computer"
        s.put(y + 1, x, fit(f"Tune in at {self.air}" + (f"   Icecast: {b.cast_state}" if b.cast_state else "") if b.live else f"When you go on the air, {who} can tune in, with a browser or another SHEAradio.", w, pad=False), c.accent if b.live else c.dim)
        s.put(y + 3, x, fit("Now: " + (b.title or ("music off" if b.stopped else "putting a record on...")), w - 28, pad=False), c.text | BOLD)
        for i, (name, v) in enumerate((("music", b.level), ("mic", b.mic_level))):
            n = int(min((v * 3.2) ** 0.6, 1) * 16)
            s.put(y + 3 + i, x + w - 24, f"{name:>5} ", c.dim)
            s.put(y + 3 + i, x + w - 18, "\u25ae" * n, red if i and b.mic else c.curve)
            s.put(y + 3 + i, x + w - 18 + n, "\u25af" * (16 - n), c.border)
        if b.queue:
            names = dict(self.crate)
            s.put(y + 4, x, fit("Next: " + ", ".join(names.get(q, "?") for q in b.queue), w - 28, pad=False), c.dim)
        r, kx = y + 6, x
        for key, label, show in ((" ", "Talk" if not b.mic else "Stop talking", "Space"), ("n", "Next jam", "n"), ("m", "Music on" if b.stopped else "Music off", "m"), ("s", "Shea, say something", "s"), ("t", "Shea, say this...", "t"),
                                 ("l", "Go off the air" if b.live else "Go on the air", "l"), ("w", f"Who: {'my network' if self.cfg.get('station_everybody') else 'this computer'}", "w")):
            n = text_width(label) + text_width(show) + 5
            if kx + n > x + w:
                r, kx = r + 2, x
            face = red if key == " " and b.mic or key == "l" and b.live else mix(c.solid_bg, c.curve, 0.28)
            s.put(r, kx, " " * n, c.text, face)
            s.put(r, kx + 1, show, c.accent if face != red else 0xFFFFFF | (1 << 24), face)
            s.put(r, kx + 2 + text_width(show), label, (0xFFFFFF | (1 << 24)) if face == red else c.text, face)
            hot.append((r, kx, kx + n, key))
            kx += n + 1
        r += 2
        if self.prompt == "say":
            t = self.ptext
            s.put(r - 1, x, fit("Shea says: ", 11), c.accent)
            s.put(r - 1, x + 11, t[-(w - 13):] + "\u2588", c.text)
        rows = max(y + h - r - 2, 1)
        s.put(r, x, "Jams", c.title)
        s.put(r, x + 6, fit("Enter plays, a adds to the queue. Yours go in " + str(booth.jam_dir(self.cfg)).replace(str(booth.Path.home()), "~"), w - 6, pad=False), c.dim)
        top = max(0, min(self.crate_at - rows // 2, len(self.crate) - rows))
        for i in range(min(rows, len(self.crate) - top)):
            j = top + i
            key, t = self.crate[j]
            sel, now = j == self.crate_at, key == b.key and b.deck is not None
            if sel:
                s.put(r + 1 + i, x, " " * w, c.text, c.sel)
            s.put(r + 1 + i, x, "\u25b6 " if now else "  ", c.accent, c.sel if sel else None)
            s.put(r + 1 + i, x + 2, fit(t, w - 4, pad=False), c.text | (BOLD if sel else 0) if sel or now else c.dim, c.sel if sel else None)
            hot.append((r + 1 + i, x, x + w, j))
        s.put(y + h - 1, x, fit("House tunes are yours to broadcast. Other people's records usually need a licence.", w, pad=False), c.dim)
