"""The effects rack, as a pedalboard: every box shows its real knob positions, the open one sits in front with big knobs."""
from __future__ import annotations

import math

from .gfx import C
from .radios import TAU, Radio
from .term import fit, rgb

PAINT = {"EQ": (62, 72, 92), "Turntable": (58, 58, 66), "Compressor": (44, 96, 168), "Overdrive": (60, 150, 74), "Bitcrusher": (120, 70, 168), "Megaphone": (206, 92, 44), "Karaoke": (214, 74, 130),
         "Phaser": (232, 128, 38), "Flanger": (178, 48, 52), "Chorus": (54, 142, 178), "Tremolo": (52, 128, 110), "Echo": (196, 160, 62), "Reverb": (92, 104, 186), "Stereo Widener": (140, 146, 158)}


class Rack(Radio):
    name = "Effects rack"

    def board(self, p, cx):
        w, h = p.w, p.h
        p.rect(0, 0, w, h, (34, 28, 26), (16, 13, 13))
        for i in range(0, h + 6, 6):                                                # planks
            p.rect(-3, i, w + 3, i + 5.4, (74, 52, 40), (52, 36, 28), r=0.6)
        p.a *= 0.75

    def pedal(self, p, cx, x0, y0, x1, y1, u, picked):
        on, c = u["on"] and not cx.rack["bypass"], C(PAINT.get(u["name"], (110, 114, 124)))
        s = (x1 - x0) / 12
        p.rect(x0 + 0.7, y0 + 1.0, x1 + 0.9, y1 + 1.2, (0, 0, 0), r=1.4, alpha=0.5)
        if picked:
            p.rect(x0 - 0.7, y0 - 0.7, x1 + 0.7, y1 + 0.7, cx.colors_rgb, r=1.8)
        k = 1.0 if on else 0.55
        p.rect(x0, y0, x1, y1, c * k * 1.12, c * k * 0.72, r=1.3, bevel=True)
        cxm = (x0 + x1) / 2
        n = min(len(u["knobs"]), 4)
        if u["name"] == "EQ":
            for i, g in enumerate(u["bars"]):                                         # ten tiny sliders
                x = x0 + 1.4 + (x1 - x0 - 2.8) * i / 9
                p.line(x, y0 + 1.6, x, y0 + (y1 - y0) * 0.40, (16, 18, 24), 0.35)
                yy = y0 + 1.6 + ((y1 - y0) * 0.40 - 1.6) * (0.5 - g / 24)
                p.rect(x - 0.5, yy - 0.35, x + 0.5, yy + 0.35, (238, 240, 244))
        else:
            kr = min((x1 - x0) / (n * 2 + 1.2), (y1 - y0) * 0.13, 1.7 * s)
            for i in range(n):
                a = (-135 + 270 * u["knobs"][i][1]) * math.pi / 180
                p.knob(x0 + (x1 - x0) * (i + 0.5) / n, y0 + (y1 - y0) * 0.22, kr, a, (214, 216, 222), (52, 54, 60), (30, 30, 34))
        ly = y0 + (y1 - y0) * 0.415
        led = C((255, 52, 44)) if on else C((74, 22, 22))
        if on:
            p.glow(cxm, ly, 3.4 * s, (255, 60, 40), 0.8)
        p.disc(cxm, ly, 0.55 * s, led, led * 0.6, bevel=True)
        p.disc(cxm, y1 - (y1 - y0) * 0.17, min(1.7 * s, (y1 - y0) * 0.11), (232, 234, 240), (92, 96, 106), bevel=True)      # the stomp switch

    def draw(self, cx):
        w, h, R = cx.w, cx.h * 2, cx.rack
        cx.colors_rgb = C(cx.colors.accent)
        p = self.cached(cx, self.board)
        us = R["units"]
        cols = 7 if w >= 70 else 5 if w >= 50 else 4
        rows = -(-len(us) // cols)
        big = max(min(h * 0.44, 34), 20)
        gy = (h - big - 4) / rows
        gap = 1.4
        pw = (w - gap * (cols + 1)) / cols
        spots = []
        for i, u in enumerate(us):
            x0, y0 = gap + (i % cols) * (pw + gap), 2 + (i // cols) * gy
            x1, y1 = x0 + pw, y0 + gy - 1.6
            self.pedal(p, cx, x0, y0, x1, y1, u, i == R["sel"])
            spots.append((x0, y0, x1, y1))
            cx.click(x0, y0, x1, y0 + (y1 - y0) * 0.62, f"unit-{i}")
            cx.click(x0, y0 + (y1 - y0) * 0.66, x1, y1, f"stomp-{i}")
        u = us[R["sel"]]
        on = u["on"] and not R["bypass"]
        c = C(PAINT.get(u["name"], (110, 114, 124)))
        y0, y1 = h - big, h - 3.5
        p.rect(2.6, y0 + 1.4, w - 0.6, y1 + 1.6, (0, 0, 0), r=2, alpha=0.5)
        p.rect(1.5, y0, w - 1.5, y1, c * (0.95 if on else 0.5), c * (0.55 if on else 0.3), r=2, bevel=True)
        p.rect(3, y0 + 4.6, w - 3, y1 - 1.6, (30, 32, 38), (18, 19, 23), r=1.2)
        for x in (3, w - 3):
            for y in (y0 + 2.2, y1 - 0.8):
                p.disc(x, y, 0.6, (196, 200, 206), (80, 84, 92), bevel=True)
        ky, words = (y0 + 4.6 + y1 - 1.6) / 2 - 1.8, []
        if u["name"] == "EQ":
            top, bot = y0 + 6.4, y1 - 6.4
            for i, g in enumerate(u["bars"]):
                x = 3 + (w - 6) * (i + 0.5) / 10
                p.rect(x - 0.35, top, x + 0.35, bot, (8, 9, 12), r=0.3)
                for q in range(9):
                    yy = top + (bot - top) * q / 8
                    p.line(x - 2.2, yy, x - 1.2, yy, (90, 94, 104), 0.22)
                    p.line(x + 1.2, yy, x + 2.2, yy, (90, 94, 104), 0.22)
                yy, mid = top + (bot - top) * (0.5 - g / 24), (top + bot) / 2
                p.rect(x - 0.3, min(yy, mid), x + 0.3, max(yy, mid), cx.colors_rgb)
                if i == R["knob"]:
                    p.glow(x, yy, 5, (120, 180, 240), 0.55)
                p.rect(x - 1.7, yy - 1.1, x + 1.7, yy + 1.1, (240, 242, 246), (130, 134, 144), r=0.5, bevel=True)
                p.line(x - 1.4, yy, x + 1.4, yy, (40, 42, 50), 0.3)
                words.append((x, u["knobs"][i][0], u["knobs"][i][2], i == R["knob"]))
                cx.click(x - 3, top - 1, x + 3, bot + 5, f"knob-{i}")
        else:
            n = len(u["knobs"])
            kr = min((y1 - y0 - 12) * 0.36, (w - 6) / n * 0.27)
            for i, (lab, v, txt) in enumerate(u["knobs"]):
                x = 3 + (w - 6) * (i + 0.5) / n
                for j in range(31):                                                    # a ring of little lamps
                    a = (-135 + 9 * j) * math.pi / 180
                    lit = j / 30 <= v + 0.01
                    p.disc(x + kr * 1.30 * math.sin(a), ky - kr * 1.30 * math.cos(a), max(kr * 0.055, 0.28), (cx.colors_rgb if on else C((150, 130, 110))) if lit else (58, 60, 70))
                if i == R["knob"]:
                    p.glow(x, ky, kr * 1.8, (110, 170, 235), 0.5)
                p.knob(x, ky, kr, (-135 + 270 * v) * math.pi / 180, (206, 210, 216), (48, 50, 56), (255, 112, 64), ridges=24)
                words.append((x, lab, txt, i == R["knob"]))
                cx.click(x - kr * 1.3, ky - kr * 1.3, x + kr * 1.3, y1 - 1.8, f"knob-{i}")
        if u.get("spin") is not None and w > 60:
            a = (cx.t * u["spin"] * 3.5) % TAU
            p.disc(w - 9, y0 + 2.4, 1.7, (20, 20, 24))
            p.disc(w - 9, y0 + 2.4, 0.7, (240, 180, 70))
            p.line(w - 9, y0 + 2.4, w - 9 + 1.5 * math.cos(a), y0 + 2.4 + 1.5 * math.sin(a), (200, 204, 212), 0.3)
        cx.avg = p.show(cx.scr, cx.y, cx.x)
        acc, white, soft = cx.colors.accent, rgb(248, 249, 252), rgb(196, 202, 214)
        for i, (x0, a, x1, b) in enumerate(spots):
            nm = us[i]["name"] if len(us[i]["name"]) <= pw else us[i]["short"]
            cx.text((x0 + x1) / 2, a + (b - a) * 0.56, fit(nm, int(pw), pad=False), white if us[i]["on"] else soft, center=True, bold=us[i]["on"])
        cx.text(4, y0 + 1.6, f"{u['name']}  {'on' if u['on'] else 'off'}", white, bold=True)
        side = f"scene: {R['scene']}" + ("   BYPASSED" if R["bypass"] else "")
        cx.text(w - 5 - len(side), y0 + 1.6, side, white)
        mid = fit(u["meter"] or u["desc"], max(w - 40 - len(side), 0), pad=False)
        cx.text(w * 0.45, y0 + 1.6, mid, soft, center=True)
        for x, lab, txt, hot in words:
            cx.text(x, y1 - 5.6, fit(lab, 9, pad=False), acc if hot else soft, center=True, bold=hot)
            cx.text(x, y1 - 3.6, txt, white if hot else soft, center=True)
        cx.text(2, h - 1.5, fit("Tab pedal   Left/Right knob   Up/Down turn   o stomp   p scene   b bypass   0 reset   x done", w - 4, pad=False), rgb(214, 204, 190))
