"""Opening radio streams: a tiny HTTP client that speaks Icecast and SHOUTcast, playlists, and song titles.

Python's http.client chokes on servers that answer "ICY 200 OK", and going through ffmpeg would hide the
song titles and the original audio bytes (which we want for lossless recording). So this does it by hand.
"""
from __future__ import annotations

import re
import socket
import ssl
import time
import urllib.request
from urllib.parse import urljoin, urlsplit

from . import __version__
from .config import HOME_URL

UA = f"SHEAradio/{__version__} (+{HOME_URL})"
PLAYLIST_TYPES = ("audio/x-mpegurl", "audio/mpegurl", "application/x-mpegurl", "application/vnd.apple.mpegurl",
                  "audio/x-scpls", "application/pls+xml", "video/x-ms-asf", "application/xspf+xml", "video/x-ms-wax", "audio/x-ms-wax")
PLAYLIST_EXT = (".m3u", ".m3u8", ".pls", ".asx", ".xspf", ".wax")


class StreamError(RuntimeError):
    pass


def ok_url(u: str) -> bool:
    """Only plain web addresses. Station lists are user-submitted, so file:, concat: and friends are refused."""
    try:
        p = urlsplit(u)
        return p.scheme in ("http", "https") and bool(p.hostname) and not re.search(r"[\x00-\x20\x7f]", u)
    except ValueError:
        return False


def quote_url(u: str) -> str:
    return re.sub(r"[^\x21-\x7e]", lambda m: "".join("%%%02X" % b for b in m[0].encode()), u.strip())


def uses_proxy(url: str) -> bool:
    p = urlsplit(url)
    return bool(urllib.request.getproxies().get(p.scheme)) and not urllib.request.proxy_bypass(p.hostname or "")


def parse_playlist(text: str, base: str):
    """URLs out of m3u, pls, asx or xspf."""
    out = []
    for line in text.replace("\r", "\n").split("\n"):
        s = line.strip()
        m = re.match(r"(?i)file\d+\s*=\s*(\S.*)", s)
        if m:
            out.append(m[1].strip())
        elif re.match(r"(?i)https?://\S+$", s):
            out.append(s)
    out += re.findall(r'(?i)<ref\s+href\s*=\s*["\']([^"\']+)', text) + re.findall(r"(?i)<location>\s*([^<\s]+)", text)
    if not out:
        out = [urljoin(base, s.strip()) for s in text.splitlines()
               if s.strip() and not s.lstrip().startswith(("#", "<", "[")) and "=" not in s[:12]][:5]
    seen = []
    for u in out:
        u = quote_url(re.sub(r"(?i)^icyx?://", "http://", u))
        if ok_url(u) and u not in seen:
            seen.append(u)
    return seen


def decode_title(raw: bytes) -> str:
    m = re.search(rb"StreamTitle='(.*?)';", raw, re.S) or re.search(rb"StreamTitle='(.*)'", raw, re.S)
    if not m:
        return ""
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            return m[1].decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


class Response:
    """An open stream. read() returns audio bytes; on_title(str) fires when the song changes."""

    def __init__(self, sock, buf, headers, url, on_title=None):
        self.sock, self.buf, self.headers, self.url, self.on_title = sock, buf, headers, url, on_title
        self.chunked = "chunked" in headers.get("transfer-encoding", "").lower()
        self.left = 0
        self.first = True
        try:
            self.metaint = max(int(headers.get("icy-metaint", "0") or 0), 0)
        except ValueError:
            self.metaint = 0
        self.until = self.metaint
        self.body = b""

    @property
    def ctype(self):
        return self.headers.get("content-type", "").split(";")[0].strip().lower()

    def _recv(self) -> bytes:
        if self.buf:
            d, self.buf = self.buf, b""
            return d
        return self.sock.recv(16384)

    def _line(self) -> bytes:
        while b"\n" not in self.buf:
            d = self.sock.recv(4096)
            if not d or len(self.buf) > 65536:
                raise StreamError("the server broke off")
            self.buf += d
        line, self.buf = self.buf.split(b"\n", 1)
        return line.strip()

    def _payload(self) -> bytes:
        if not self.chunked:
            return self._recv()
        if self.left == 0:
            if not self.first:
                self._line()
            self.first = False
            try:
                self.left = int(self._line().split(b";")[0] or b"0", 16)
            except ValueError:
                raise StreamError("bad chunk from the server")
            if self.left == 0:
                return b""
        d = self._recv()
        take, self.buf = d[: self.left], d[self.left:]
        self.left -= len(take)
        return take

    def _need(self, n: int) -> bytes:
        while len(self.body) < n:
            d = self._payload()
            if not d:
                raise StreamError("the station went off the air")
            self.body += d
        out, self.body = self.body[:n], self.body[n:]
        return out

    def read(self) -> bytes:
        if not self.metaint:
            d, self.body = self.body, b""
            return d or self._payload()
        if self.until == 0:
            n = self._need(1)[0] * 16
            if n:
                title = decode_title(self._need(n))
                if self.on_title:
                    self.on_title(title)
            self.until = self.metaint
        if not self.body:
            self.body = self._payload()
            if not self.body:
                return b""
        out, self.body = self.body[: self.until], self.body[self.until:]
        self.until -= len(out)
        return out

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


def _connect(url: str, timeout: float):
    p = urlsplit(url)
    port = p.port or (443 if p.scheme == "https" else 80)
    sock = socket.create_connection((p.hostname, port), timeout)
    sock.settimeout(timeout)
    if p.scheme == "https":
        try:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=p.hostname)
        except ssl.SSLCertVerificationError:
            # Plenty of stations let certificates lapse. We send no secrets and receive public audio, so play it anyway.
            sock.close()
            ctx = ssl.create_default_context()
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
            sock = ctx.wrap_socket(socket.create_connection((p.hostname, port), timeout), server_hostname=p.hostname)
            sock.settimeout(timeout)
    host = p.hostname if ":" not in p.hostname else f"[{p.hostname}]"
    if p.port:
        host += f":{p.port}"
    path = quote_url(p.path or "/") + ("?" + quote_url(p.query) if p.query else "")
    sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: {UA}\r\nAccept: */*\r\n"
                  "Icy-MetaData: 1\r\nConnection: close\r\n\r\n").encode("ascii", "ignore"))
    buf = b""
    while b"\r\n\r\n" not in buf and b"\n\n" not in buf:
        d = sock.recv(4096)
        if not d:
            break
        buf += d
        if len(buf) > 65536:
            raise StreamError("that is not a radio station")
    m = re.search(rb"\r?\n\r?\n", buf)
    if not m:
        raise StreamError("no answer from the server")
    head, body = buf[: m.start()].decode("latin-1"), buf[m.end():]
    lines = head.splitlines()
    st = re.match(r"(?:HTTP/\S+|ICY)\s+(\d+)\s*(.*)", lines[0] if lines else "")
    if not st:
        raise StreamError("the server does not speak radio")
    headers = {}
    for ln in lines[1:]:
        k, _, v = ln.partition(":")
        headers[k.strip().lower()] = v.strip()
    return sock, int(st[1]), st[2], headers, body


def orca_playlist(url: str, timeout: float) -> str:
    """Orcasound hydrophones start a new playlist every few hours. A small text file says which one is current."""
    m = re.fullmatch(r"orca:([a-z0-9.-]+)/([A-Za-z0-9_-]+)", url)
    if not m:
        raise StreamError("bad hydrophone address")
    base = f"https://{m[1]}.s3.amazonaws.com/{m[2]}"
    try:
        req = urllib.request.Request(base + "/latest.txt", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            stamp = r.read(64).decode("ascii", "ignore").strip()
    except OSError as e:
        raise StreamError(f"the hydrophone is not answering ({getattr(e, 'code', '') or 'no connection'})")
    if not stamp.isdigit():
        raise StreamError("the hydrophone is asleep")
    return f"{base}/hls/{stamp}/live.m3u8"


def peek_title(url: str, timeout: float = 5.0) -> str:
    """What is playing on a station right now, by listening just long enough to catch the first title."""
    got = []
    if not ok_url(quote_url(url)):
        return ""
    try:
        kind, r = open_stream(url, got.append, timeout)
    except StreamError:
        return ""
    if kind != "http":
        return ""
    end, seen = time.monotonic() + timeout, 0
    try:
        while r.metaint and not got and seen < 200000 and time.monotonic() < end:
            seen += len(r.read())
    except (OSError, StreamError):
        pass
    finally:
        r.close()
    return got[0] if got else ""


def open_stream(url: str, on_title=None, timeout: float = 10.0, _depth: int = 0):
    """Follow redirects and playlists. Returns ("http", Response) or ("hls", url) or ("ffmpeg", url)."""
    if url.startswith("orca:"):
        url = orca_playlist(url, timeout)
    url = quote_url(url)
    if not ok_url(url):
        raise StreamError("unsupported address")
    if _depth > 8:
        raise StreamError("too many redirects")
    if uses_proxy(url):
        return "ffmpeg", url                                 # ffmpeg knows how to use http_proxy
    try:
        sock, code, reason, headers, body = _connect(url, timeout)
    except socket.gaierror:
        raise StreamError("no such server")
    except (socket.timeout, TimeoutError):
        raise StreamError("timed out")
    except (OSError, ValueError) as e:
        raise StreamError(str(getattr(e, "strerror", "") or e).lower()[:80] or "connection failed")
    if code in (301, 302, 303, 307, 308) and headers.get("location"):
        sock.close()
        return open_stream(urljoin(url, headers["location"]), on_title, timeout, _depth + 1)
    if code not in (200, 206):
        sock.close()
        raise StreamError(f"the server said {code} {reason}".strip())
    r = Response(sock, body, headers, url, on_title)
    path = urlsplit(url).path.lower()
    if r.ctype in PLAYLIST_TYPES or (path.endswith(PLAYLIST_EXT) and not r.ctype.startswith("audio/mp")):
        text = b""
        try:
            while len(text) < 200000:
                d = r.read()
                if not d:
                    break
                text += d
        except (OSError, StreamError):
            pass
        r.close()
        s = text.decode("utf-8", "replace")
        if "#EXT-X-" in s:
            return "hls", url
        err = StreamError("empty playlist")
        for u in parse_playlist(s, url)[:4]:
            if u == url:
                continue
            try:
                return open_stream(u, on_title, timeout, _depth + 3)
            except StreamError as e:
                err = e
        raise err
    if r.ctype.startswith("text/html"):
        r.close()
        raise StreamError("that is a web page, not a stream")
    return "http", r
