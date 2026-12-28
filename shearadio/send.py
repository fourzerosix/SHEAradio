"""Send the song you are hearing to your phone or your mailbox.

  a code to scan       works right away, with any phone camera, no accounts
  push to the phone    through ntfy (ntfy.sh, or your own server): install the free app, scan once, done
  email                through your own mail server, or by opening your mail program
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import shutil
import smtplib
import ssl
import subprocess
import sys
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from urllib.parse import quote, quote_plus, urlsplit

from .config import data_dir
from .stream import UA
from .term import clean

NTFY = "https://ntfy.sh"
MAIL = re.compile(r"[^@\s<>,;:\"]+@[^@\s<>,;:\"]+\.[^@\s<>,;:\".]+")


class Note:
    """What there is to say about this moment."""

    def __init__(self, song, station, place="", url="", when=None):
        self.song, self.station, self.place = clean(song, 200).strip(), clean(station, 120), clean(place, 120)
        self.when = when or datetime.now()
        q = self.song or self.station
        self.link = "https://www.google.com/search?q=" + quote_plus(q + (" song" if self.song else " radio"))
        self.url = url if re.match(r"https?://", url or "") else ""

    @property
    def title(self):
        return self.song or self.station

    @property
    def body(self):
        out = [f"Heard on {self.station}" + (f" ({self.place})" if self.place else "") if self.song else self.place, f"{self.when:%A, %B} {self.when.day}, {self.when:%Y at %H:%M}", f"Find it: {self.link}"]
        return "\n".join(x for x in out + ([f"The station: {self.url}"] if self.url else []) + ["", "Sent from SHEAradio"] if x is not None and (x or x == ""))

    @property
    def mailto(self):
        return f"mailto:?subject={quote(self.title)}&body={quote(self.body)}"


# ---- a code to scan -------------------------------------------------------------------------------------------------
def code(text):
    """A QR code as rows of 0 and 1 (1 is dark), with its quiet zone."""
    import segno
    return [list(r) for r in segno.make(text, error="l", micro=False).matrix_iter(border=3)]


def draw_code(scr, y, x, rows, dark=0x10141C, light=0xFFFFFF):
    from .term import HAS
    for i in range(0, len(rows), 2):
        low = rows[i + 1] if i + 1 < len(rows) else [0] * len(rows[0])
        for j, a in enumerate(rows[i]):
            scr.put(y + i // 2, x + j, "\u2580", (dark if a else light) | HAS, (dark if low[j] else light) | HAS)


# ---- to the phone ------------------------------------------------------------------------------------------------------
def new_topic():
    """A private channel: anybody who knows its name can read it, so nobody should be able to guess it."""
    return f"{NTFY}/shea-{secrets.token_urlsafe(15).replace('_', 'x').replace('-', 'y')}"


def push(address, note):
    p = urlsplit(address)
    topic = p.path.strip("/")
    if p.scheme not in ("http", "https") or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", topic):
        raise ValueError("a phone address looks like https://ntfy.sh/some-private-name")
    h = {"User-Agent": UA, "Content-Type": "application/json"}
    if os.environ.get("SHEA_NTFY_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["SHEA_NTFY_TOKEN"]
    body = {"topic": topic, "title": note.title[:200], "message": note.body, "click": note.link, "tags": ["radio"]}
    with urllib.request.urlopen(urllib.request.Request(f"{p.scheme}://{p.netloc}/", json.dumps(body).encode(), h), timeout=15) as r:
        r.read(100_000)


# ---- to the mailbox --------------------------------------------------------------------------------------------------------
def _secret():
    return data_dir() / "smtp-password"


def set_password(pw):
    p = _secret()
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(pw)


def password():
    if os.environ.get("SHEA_SMTP_PASSWORD"):
        return os.environ["SHEA_SMTP_PASSWORD"]
    try:
        return _secret().read_text().strip()
    except OSError:
        return ""


def mail(cfg, note):
    """Through your own mail server. Settings: send_email, smtp_host, smtp_port (587), smtp_user."""
    to, host, port = cfg.get("send_email", ""), cfg.get("smtp_host", ""), int(cfg.get("smtp_port") or 587)
    if not MAIL.fullmatch(to) or not host:
        raise ValueError("not set up yet: shearadio send setup")
    user = cfg.get("smtp_user", "")
    m = EmailMessage()
    m["Subject"], m["To"] = note.title, to
    m["From"] = user if MAIL.fullmatch(user) else to
    m.set_content(note.body)
    ctx, local = ssl.create_default_context(), host in ("localhost", "127.0.0.1", "::1")
    s = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx) if port == 465 else smtplib.SMTP(host, port, timeout=20)
    with s:
        if port != 465:
            s.ehlo()
            if s.has_extn("starttls") and not local:
                s.starttls(context=ctx)
                s.ehlo()
            elif user and not local:
                raise OSError("that mail server offers no encryption, so I will not send your password to it")
        if user:
            s.login(user, password())
        s.send_message(m)


def open_mail(note):
    """Your mail program, with the message written. False when there is none to open (over SSH, say)."""
    exe = "open" if sys.platform == "darwin" else shutil.which("xdg-open")
    if not exe or sys.platform != "darwin" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    try:
        subprocess.Popen([exe, note.mailto], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def clipboard(text):
    """The escape sequence that puts text on the clipboard of the terminal you are sitting at, also over SSH."""
    return f"\x1b]52;c;{base64.b64encode(text.encode()).decode()}\x07"


# ---- shearadio send ------------------------------------------------------------------------------------------------------------
def setup(cfg, ask=input, hidden=None, show=print):
    """Questions and answers. Returns True when something is ready to use."""
    show("Send songs to yourself. Press Enter to skip a question.\n")
    if ask("Push to your phone with the free ntfy app? [y/N] ").strip().lower().startswith("y"):
        cfg["send_phone"] = cfg.get("send_phone") or new_topic()
        show(f"\n  1. Install ntfy from your phone's app store (Android or iPhone).\n  2. In the app, subscribe to this topic:  {urlsplit(cfg['send_phone']).path[1:]}\n     It is private because nobody can guess it. Do not post it anywhere.\n")
    to = ask("Your email address: ").strip()
    if to:
        if not MAIL.fullmatch(to):
            show("That does not look like an email address, so I left email alone.")
        else:
            cfg["send_email"] = to
            known = {"gmail.com": "smtp.gmail.com", "icloud.com": "smtp.mail.me.com", "me.com": "smtp.mail.me.com", "yahoo.com": "smtp.mail.yahoo.com", "fastmail.com": "smtp.fastmail.com"}
            guess = known.get(to.split("@")[1].lower(), "")
            cfg["smtp_host"] = ask(f"Mail server [{guess}]: ").strip() or guess
            if cfg["smtp_host"]:
                port = ask("Port [587]: ").strip()
                cfg["smtp_port"] = int(port) if port.isdigit() else 587
                cfg["smtp_user"] = ask(f"User name [{to}] (a single - for none): ").strip() or to
                if cfg["smtp_user"] == "-":
                    cfg["smtp_user"] = ""
                else:
                    show("Gmail, iCloud and Yahoo want an app password here, not your normal one.")
                    if hidden is None:
                        from getpass import getpass as hidden
                    pw = hidden("Password (kept in a file only you can read): ")
                    if pw:
                        set_password(pw)
    return bool(cfg.get("send_phone") or cfg.get("smtp_host"))
