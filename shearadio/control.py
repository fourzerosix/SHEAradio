"""Remote control for a running SHEAradio: media keys, tmux status lines, shell scripts.

  shearadio ctl pause | next | prev | random | mute | live | record | off | vol +5 | play jazz country:jp | send | ask something sad | talk | onair | status
"""
from __future__ import annotations

import json
import os
import queue
import socket
import threading

from .config import socket_path

COMMANDS = ("pause", "next", "prev", "random", "mute", "live", "record", "keep", "off", "vol", "play", "preset", "star", "send", "ask", "talk", "onair", "status")


class Server(threading.Thread):
    def __init__(self, status):
        super().__init__(name="control", daemon=True)
        self.queue, self.status, self.sock = queue.Queue(), status, None
        self.path = socket_path()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                try:
                    send("status")
                    return                                     # another SHEAradio already owns the remote
                except OSError:
                    self.path.unlink()
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            old = os.umask(0o177)
            try:
                s.bind(str(self.path))
            finally:
                os.umask(old)
            s.listen(4)
            self.sock = s
            self.start()
        except (OSError, AttributeError):
            pass

    def run(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            try:
                c.settimeout(2)
                words = c.recv(4096).decode("utf-8", "ignore").strip().split(None, 1)
                if words and words[0] in COMMANDS:
                    if words[0] != "status":
                        self.queue.put((words[0], words[1] if len(words) > 1 else ""))
                    c.sendall((json.dumps(self.status(), ensure_ascii=False) + "\n").encode())
                else:
                    c.sendall(b'{"error": "unknown command"}\n')
            except OSError:
                pass
            finally:
                c.close()

    def close(self):
        if self.sock:
            self.sock.close()
            try:
                self.path.unlink()
            except OSError:
                pass


def send(text: str) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(3)
        s.connect(str(socket_path()))
        s.sendall(text.encode() + b"\n")
        data = b""
        while True:
            d = s.recv(65536)
            if not d:
                break
            data += d
    return json.loads(data or b"{}")
