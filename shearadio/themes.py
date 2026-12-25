"""Color themes in 24-bit color. The first ones belong to SHEAradio, then SAMPire's two, then the whole DanEQ set.

a: gradient anchors for meters and visuals. accent, curve, bg: as in DanEQ.
land, sea, dot (optional): globe colors, derived from the gradient when missing.
"""
from __future__ import annotations

from .term import BOLD, mix, rgb

THEMES = {
    # Shea's own: black and white fur, ice blue eyes, warm porch light
    "shea": dict(a=[(26, 38, 62), (54, 96, 150), (112, 176, 226), (196, 228, 248), (255, 255, 255)], accent=(255, 176, 92),
                 curve=(126, 200, 255), bg=(9, 12, 19), border=(52, 72, 104), land=(98, 118, 146), sea=(12, 26, 50), dot=(255, 190, 112)),
    "first-snow": dict(a=[(70, 86, 120), (120, 146, 190), (176, 198, 226), (224, 234, 246), (255, 255, 255)], accent=(240, 84, 72),
                       curve=(200, 224, 255), bg=(18, 22, 32), border=(90, 104, 130), land=(206, 216, 232), sea=(40, 56, 88), dot=(255, 96, 78)),
    "dandelion": dict(a=[(18, 66, 20), (44, 124, 34), (120, 190, 50), (240, 210, 60), (255, 246, 190)], accent=(255, 214, 40),
                      curve=(140, 230, 90), bg=(8, 16, 9), border=(44, 92, 40), land=(66, 140, 48), sea=(12, 34, 34), dot=(255, 220, 60)),
    "golden-hour": dict(a=[(60, 40, 90), (150, 70, 110), (236, 120, 80), (255, 190, 90), (255, 244, 210)], accent=(255, 206, 110),
                        curve=(255, 150, 100), bg=(17, 13, 24), border=(100, 66, 84), land=(180, 130, 90), sea=(34, 30, 66), dot=(255, 226, 150)),
    "northern-lights": dict(a=[(10, 40, 60), (20, 130, 110), (70, 230, 150), (130, 160, 255), (220, 150, 255)], accent=(210, 130, 255),
                            curve=(90, 255, 180), bg=(5, 9, 18), border=(30, 76, 84), land=(50, 120, 116), sea=(8, 20, 44), dot=(214, 150, 255)),
    "recliner": dict(a=[(24, 34, 66), (48, 70, 128), (98, 128, 186), (214, 186, 130), (255, 240, 206)], accent=(240, 196, 120),
                     curve=(130, 164, 230), bg=(11, 14, 25), border=(56, 70, 112), land=(150, 132, 100), sea=(22, 34, 72), dot=(250, 210, 140)),
    # laboratory green, copper coils, lightning
    "laboratory": dict(a=[(16, 58, 34), (34, 130, 62), (110, 210, 74), (196, 255, 110), (240, 255, 214)], accent=(180, 120, 255),
                        curve=(120, 255, 130), bg=(8, 13, 11), border=(46, 92, 60), land=(58, 150, 78), sea=(10, 30, 38), dot=(208, 150, 255)),
    "planet": dict(a=[(20, 60, 140), (40, 130, 190), (80, 190, 150), (210, 210, 100), (255, 250, 220)], accent=(255, 206, 92),
                   curve=(110, 200, 255), bg=(5, 8, 18), border=(48, 70, 112), land=(74, 142, 82), sea=(12, 40, 88), dot=(255, 206, 92)),
    "tube-amp": dict(a=[(70, 22, 4), (150, 60, 8), (232, 120, 20), (255, 184, 70), (255, 236, 190)], accent=(255, 170, 60),
                     curve=(255, 140, 40), bg=(15, 9, 6), border=(104, 62, 30), land=(160, 98, 44), sea=(38, 22, 14), dot=(255, 226, 150)),
    "route-66": dict(a=[(0, 90, 96), (20, 160, 156), (240, 200, 120), (250, 120, 80), (255, 240, 220)], accent=(255, 112, 84),
                     curve=(64, 210, 200), bg=(9, 17, 21), border=(44, 104, 106), land=(214, 160, 98), sea=(10, 62, 74), dot=(255, 112, 84)),
    "vfd": dict(a=[(0, 60, 66), (0, 130, 130), (30, 210, 196), (130, 255, 234), (230, 255, 250)], accent=(255, 96, 72),
                curve=(60, 255, 226), bg=(4, 10, 12), border=(22, 74, 76), land=(20, 150, 142), sea=(4, 26, 30), dot=(255, 120, 90)),
    "sampire": dict(a=[(70, 0, 6), (150, 6, 14), (225, 18, 28), (255, 70, 64), (255, 255, 255)], accent=(255, 60, 60), curve=(255, 40, 48),
                    bg=(8, 8, 10), border=(150, 22, 30), text=(238, 238, 238), title=(255, 255, 255)),
    "blood-moon": dict(a=[(40, 0, 0), (110, 0, 0), (190, 10, 10), (255, 60, 40), (255, 200, 170)], accent=(255, 230, 220), curve=(255, 90, 70),
                       bg=(14, 2, 2), border=(120, 16, 16), text=(240, 220, 215), title=(255, 190, 170)),
    "sp404": dict(a=[(60, 30, 0), (170, 80, 0), (255, 130, 0), (255, 190, 60), (255, 245, 200)], accent=(255, 150, 20), curve=(255, 170, 40),
                  bg=(14, 12, 10), border=(120, 80, 20), text=(235, 225, 210), title=(255, 170, 40)),
    "classic": dict(a=[(0, 200, 70), (190, 220, 0), (255, 200, 0), (255, 60, 0)], accent=(255, 95, 215), curve=(0, 215, 255), bg=(12, 14, 20)),
    "ice": dict(a=[(20, 30, 120), (0, 120, 200), (0, 200, 230), (150, 240, 255), (255, 255, 255)], accent=(255, 255, 255), curve=(0, 215, 255), bg=(6, 14, 32)),
    "fire": dict(a=[(60, 0, 0), (180, 0, 0), (255, 90, 0), (255, 200, 0), (255, 255, 180)], accent=(255, 255, 100), curve=(255, 140, 0), bg=(20, 6, 4)),
    "synthwave": dict(a=[(60, 0, 120), (160, 0, 200), (255, 0, 170), (255, 110, 180), (255, 230, 120)], accent=(0, 255, 230), curve=(255, 60, 200), bg=(22, 6, 34)),
    "mono": dict(a=[(60, 60, 60), (120, 120, 120), (190, 190, 190), (255, 255, 255)], accent=(255, 255, 255), curve=(200, 200, 200), bg=(16, 16, 16)),
    "ocean": dict(a=[(0, 20, 80), (0, 90, 160), (0, 170, 190), (120, 230, 220), (230, 255, 250)], accent=(255, 200, 80), curve=(80, 220, 255), bg=(4, 14, 30)),
    "forest": dict(a=[(10, 60, 20), (20, 120, 30), (110, 180, 40), (200, 220, 60), (250, 250, 150)], accent=(255, 180, 60), curve=(120, 255, 120), bg=(6, 18, 10)),
    "sunset": dict(a=[(60, 0, 90), (170, 30, 110), (240, 80, 60), (255, 160, 40), (255, 230, 120)], accent=(120, 230, 255), curve=(255, 120, 80), bg=(24, 8, 26)),
    "vaporwave": dict(a=[(0, 220, 255), (110, 150, 255), (200, 100, 255), (255, 90, 200), (255, 170, 220)], accent=(255, 255, 120), curve=(0, 255, 220), bg=(16, 10, 34)),
    "matrix": dict(a=[(0, 40, 0), (0, 120, 20), (0, 200, 40), (120, 255, 120), (220, 255, 220)], accent=(255, 255, 255), curve=(0, 255, 70), bg=(0, 10, 0)),
    "gold": dict(a=[(70, 40, 0), (150, 100, 0), (230, 170, 20), (255, 215, 80), (255, 250, 210)], accent=(255, 255, 255), curve=(255, 200, 60), bg=(18, 13, 4)),
    "lava": dict(a=[(20, 0, 0), (120, 10, 0), (230, 40, 0), (255, 140, 0), (255, 240, 120)], accent=(255, 255, 255), curve=(255, 90, 30), bg=(16, 3, 3)),
    "aurora": dict(a=[(0, 80, 60), (0, 200, 110), (60, 230, 200), (120, 140, 255), (190, 90, 255)], accent=(255, 255, 150), curve=(90, 255, 200), bg=(4, 16, 18)),
    "candy": dict(a=[(255, 120, 190), (255, 170, 210), (170, 200, 255), (150, 255, 220), (255, 255, 200)], accent=(255, 255, 255), curve=(120, 200, 255), bg=(34, 22, 36)),
    "nord": dict(a=[(46, 52, 64), (94, 129, 172), (129, 161, 193), (136, 192, 208), (143, 188, 187), (235, 203, 139)], accent=(235, 203, 139), curve=(136, 192, 208), bg=(46, 52, 64)),
    "dracula": dict(a=[(68, 71, 90), (98, 114, 164), (189, 147, 249), (255, 121, 198), (80, 250, 123), (241, 250, 140)], accent=(241, 250, 140), curve=(139, 233, 253), bg=(40, 42, 54)),
    "gruvbox": dict(a=[(60, 56, 54), (204, 36, 29), (214, 93, 14), (215, 153, 33), (152, 151, 26), (184, 187, 38)], accent=(251, 241, 199), curve=(131, 165, 152), bg=(40, 40, 40)),
    "cyberpunk": dict(a=[(255, 230, 0), (255, 140, 0), (255, 0, 128), (160, 0, 255), (0, 240, 255)], accent=(0, 255, 200), curve=(255, 0, 128), bg=(10, 8, 22)),
    "rainbow": dict(a=[(255, 0, 0), (255, 160, 0), (255, 255, 0), (0, 220, 0), (0, 160, 255), (140, 0, 255)], accent=(255, 255, 255), curve=(255, 255, 255), bg=(10, 10, 10)),
    "thermal": dict(a=[(0, 0, 120), (0, 120, 255), (255, 255, 255), (255, 160, 0), (200, 0, 0)], accent=(255, 255, 255), curve=(255, 255, 0), bg=(8, 8, 26)),
    "tokyonight": dict(a=[(65, 72, 104), (122, 162, 247), (187, 154, 247), (247, 118, 142), (255, 158, 100), (224, 175, 104)], accent=(125, 207, 255), curve=(122, 162, 247), bg=(26, 27, 38)),
    "solarized": dict(a=[(7, 54, 66), (38, 139, 210), (42, 161, 152), (133, 153, 0), (181, 137, 0), (203, 75, 22)], accent=(220, 50, 47), curve=(42, 161, 152), bg=(0, 43, 54)),
    "monokai": dict(a=[(39, 40, 34), (102, 217, 239), (166, 226, 46), (253, 151, 31), (249, 38, 114), (174, 129, 255)], accent=(230, 219, 116), curve=(102, 217, 239), bg=(39, 40, 34)),
    "catppuccin": dict(a=[(69, 71, 90), (137, 180, 250), (203, 166, 247), (245, 194, 231), (250, 179, 135), (249, 226, 175)], accent=(166, 227, 161), curve=(137, 220, 235), bg=(30, 30, 46)),
    "everforest": dict(a=[(71, 82, 88), (127, 187, 179), (167, 192, 128), (219, 188, 127), (230, 152, 117), (230, 126, 128)], accent=(211, 198, 170), curve=(131, 192, 146), bg=(45, 53, 59)),
    "rosepine": dict(a=[(38, 35, 58), (49, 116, 143), (156, 207, 216), (196, 167, 231), (235, 188, 186), (246, 193, 119)], accent=(235, 111, 146), curve=(156, 207, 216), bg=(25, 23, 36)),
    "kanagawa": dict(a=[(54, 54, 70), (126, 156, 216), (149, 127, 184), (210, 126, 153), (255, 160, 102), (220, 165, 97)], accent=(230, 195, 132), curve=(127, 180, 202), bg=(31, 31, 40)),
    "sakura": dict(a=[(80, 30, 60), (200, 80, 130), (255, 130, 170), (255, 190, 205), (255, 230, 235)], accent=(255, 255, 255), curve=(255, 150, 185), bg=(30, 12, 24)),
    "toxic": dict(a=[(10, 40, 0), (60, 160, 0), (150, 240, 0), (220, 255, 40), (255, 255, 200)], accent=(190, 60, 255), curve=(150, 255, 0), bg=(8, 12, 4)),
    "bubblegum": dict(a=[(80, 60, 160), (255, 100, 180), (255, 160, 220), (120, 220, 255), (200, 255, 240)], accent=(255, 240, 90), curve=(255, 120, 200), bg=(24, 16, 44)),
}
THEME_ORDER = list(THEMES)
STEPS = 32


class Colors:
    """The current theme as ready-to-use packed colors. Attribute names match DanEQ, so its visuals run unchanged."""

    papered = False                                          # a wallpaper hangs behind everything

    def __init__(self, theme="shea", use_bg=True):
        self.use_bg = bool(use_bg)
        self.set_theme(theme)

    def set_theme(self, name):
        self.theme = name if name in THEMES else THEME_ORDER[0]
        th = THEMES[self.theme]
        self.solid_bg = rgb(th["bg"])                       # always a real color, for blending
        self.bg = self.solid_bg if self.use_bg else 0        # 0 = the terminal's own background shows through
        anchors = th["a"]
        n = len(anchors) - 1
        self.grad = []
        for i in range(STEPS):
            pos = i / (STEPS - 1) * n
            k = min(int(pos), n - 1)
            self.grad.append(rgb(*(anchors[k][j] + (anchors[k + 1][j] - anchors[k][j]) * (pos - k) for j in range(3))))
        white = rgb(236, 238, 236)
        self.text = rgb(th["text"]) if "text" in th else mix(white, self.grad[-1], 0.18)
        self.dim = mix(self.solid_bg, self.text, 0.52)
        self.faint = mix(self.solid_bg, self.text, 0.24)
        self.border = rgb(th["border"]) if "border" in th else mix(self.solid_bg, self.grad[STEPS // 2], 0.45)
        self.accent = rgb(th["accent"]) | BOLD
        self.curve = rgb(th["curve"]) | BOLD
        self.title = (rgb(th["title"]) if "title" in th else mix(self.text, self.curve, 0.35)) | BOLD
        self.ok = rgb(110, 230, 120)
        self.warn = rgb(255, 84, 72) | BOLD
        self.sel = mix(self.solid_bg, self.accent, 0.30)      # background of the selected row
        self.land = rgb(th["land"]) if "land" in th else mix(self.grad[STEPS // 2], self.solid_bg, 0.25)
        self.sea = rgb(th["sea"]) if "sea" in th else mix(self.solid_bg, self.grad[STEPS // 4], 0.28)
        self.dot = rgb(th["dot"]) if "dot" in th else self.accent & ~BOLD

    def set_use_bg(self, flag):
        self.use_bg = bool(flag)
        self.set_theme(self.theme)

    def at(self, frac):
        return self.grad[int(min(max(frac, 0.0), 1.0) * (STEPS - 1) + 0.5)]
