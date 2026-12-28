"""The spinning globe: braille coastlines and stations over a sunlit, shaded sphere, one pixel-exact ray per dot."""
from __future__ import annotations

import math
import random
import time

import numpy as np

from .braille import WEIGHT
from .geo import RAD, World, sun_position, unit
from .term import BOLD, mix, pack, text_width, unrgb

ZMIN, ZMAX = 0.7, 90.0
CLOSE = 1.6                                             # from here on, borders are lines instead of the edge between two colors
RIVER = {"Blueprint": np.array((120.0, 180, 255)), "City lights": np.array((40.0, 72, 120)), "Topography": np.array((96.0, 176, 240)), "Snow globe": np.array((150.0, 190, 235))}
STYLES = ("Map", "Topography", "City lights", "Snow globe", "Blueprint")
RAMP = np.array([(34, 92, 60), (70, 128, 66), (138, 156, 76), (190, 166, 96), (170, 122, 78), (138, 98, 80), (196, 190, 190), (255, 255, 255)], np.float32)     # lowland to summit
_W = WEIGHT[None, :, None, :]


def _cells(mask, h, w):
    return (mask.reshape(h, 4, w, 2) * _W).sum(axis=(1, 3)).astype(np.uint32)


class Globe:
    def __init__(self, world: World):
        self.world = world
        self.lat, self.lon, self.zoom = 20.0, -30.0, 1.0
        self.vlat = self.vlon = 0.0
        self.target = None                                  # (lat0, lon0, z0, lat1, lon1, z1, start, seconds)
        self.auto = False
        self.style = STYLES[0]
        self.flakes, self.stir, self.was = None, 0.0, 0.0
        self.lat_s = self.lon_s = np.zeros(0)
        self.xyz = np.zeros((0, 3))
        self._grid_key = self._grid = None
        self._img_key = self._img = None
        rnd = random.Random(1818)
        self.stars = [(rnd.random(), rnd.random(), rnd.random()) for _ in range(420)]
        self.city_xyz = self._unit(world.city_lat[:2500], world.city_lon[:2500])
        self.moved = 0.0                                    # when the view last moved

    _unit = staticmethod(unit)

    def set_stations(self, lat, lon):
        self.lat_s, self.lon_s = np.nan_to_num(np.asarray(lat, float), nan=-999), np.nan_to_num(np.asarray(lon, float))
        self.xyz = self._unit(self.lat_s, self.lon_s)
        self.xyz[self.lat_s < -90] = 0.0
        self._img_key = None

    # ---- motion --------------------------------------------------------------------------------
    def fly(self, lat, lon, zoom=None, secs=1.6):
        lon = self.lon + ((lon - self.lon + 180) % 360 - 180)
        self.target = (self.lat, self.lon, self.zoom, lat, lon, zoom or self.zoom, time.monotonic(), secs)
        self.vlat = self.vlon = 0.0

    def push(self, dlat, dlon):
        self.target = None
        k = 1.0 / max(self.zoom, 0.6)
        self.vlat = max(min(self.vlat + dlat * k, 200 * k), -200 * k)
        self.vlon = max(min(self.vlon + dlon * k, 260 * k), -260 * k)
        self.moved = time.monotonic()

    def drag(self, dy, dx, radius):
        """Move by screen dots, as if the surface stuck to the pointer."""
        self.target = None
        k = 57.3 / max(radius, 1)
        self.lat = max(min(self.lat + dy * k, 89.0), -89.0)
        self.lon -= dx * k / max(math.cos(self.lat * RAD), 0.25)
        self.vlat, self.vlon = dy * k * 6, -dx * k * 6
        self.moved = time.monotonic()

    def zoom_by(self, f):
        self.target = None
        self.zoom = max(min(self.zoom * f, ZMAX), ZMIN)
        self.moved = time.monotonic()

    @property
    def moving(self):
        return self.target is not None or abs(self.vlat) + abs(self.vlon) > 0.4 / self.zoom

    def step(self, dt):
        if self.target:
            la0, lo0, z0, la1, lo1, z1, t0, secs = self.target
            p = min((time.monotonic() - t0) / secs, 1.0)
            s = p * p * (3 - 2 * p)
            dist = math.hypot(la1 - la0, lo1 - lo0)
            dip = 1.0 - min(dist / 160.0, 0.6) * math.sin(math.pi * p) if max(z0, z1) > 1.3 else 1.0   # pull back on long hops
            self.lat, self.lon = la0 + (la1 - la0) * s, lo0 + (lo1 - lo0) * s
            self.zoom = max(math.exp(math.log(z0) + (math.log(z1) - math.log(z0)) * s) * dip, ZMIN)
            if p >= 1:
                self.target = None
                self.moved = time.monotonic() - 10
        else:
            self.lat = max(min(self.lat + self.vlat * dt, 89.0), -89.0)
            self.lon += self.vlon * dt
            f = math.exp(-dt * 3.2)
            self.vlat *= f
            self.vlon *= f
            if self.auto and abs(self.vlon) < 1:
                self.lon += dt * 5.0
        self.lon = (self.lon + 180) % 360 - 180 if not self.target else self.lon

    # ---- projection ------------------------------------------------------------------------------
    def basis(self):
        la, lo = self.lat * RAD, self.lon * RAD
        fwd = np.array((math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)))
        right = np.array((math.cos(lo), 0.0, -math.sin(lo)))
        up = np.cross(fwd, right)
        return right, up, fwd

    def radius(self, w, h):
        return min(w * 2, h * 4) * (0.47 if self.style != "Snow globe" else 0.33) * self.zoom

    def middle(self, h):
        """Dot row of the center of the planet. The snow globe leaves room for its stand."""
        return h * 2 - (h * 4 * 0.075 if self.style == "Snow globe" else 0)

    def cycle(self, d=1):
        self.style = STYLES[(STYLES.index(self.style) + d) % len(STYLES)]
        self._img_key = self._grid_key = None
        if self.style == "Snow globe":
            self.zoom, self.target, self.stir = min(self.zoom, 1.0), None, 1.0

    def project(self, xyz, w, h):
        r, u, f = self.basis()
        R = self.radius(w, h)
        return w + xyz @ r * R, self.middle(h) - xyz @ u * R, xyz @ f

    def unproject(self, y, x, w, h):
        """Cell inside the drawing area -> (lat, lon) or None."""
        R = self.radius(w, h)
        px, py = (x * 2 + 1 - w) / R, (self.middle(h) - y * 4 - 2) / R
        q = px * px + py * py
        if q >= 1:
            return None
        r, u, f = self.basis()
        v = r * px + u * py + f * math.sqrt(1 - q)
        return math.asin(max(min(v[1], 1), -1)) / RAD, math.atan2(v[0], v[2]) / RAD

    # ---- drawing ------------------------------------------------------------------------------------
    def _dots(self, w, h, R):
        key = (w, h, round(R, 3), self.style == "Snow globe")
        if self._grid_key != key:
            px = (np.arange(w * 2) + 0.5 - w) / R
            py = (self.middle(h) - np.arange(h * 4) - 0.5) / R
            X, Y = np.meshgrid(px, py)
            q = X * X + Y * Y
            Z = np.sqrt(np.clip(1 - q, 0, None))
            self._grid = (X.astype(np.float32), Y.astype(np.float32), Z.astype(np.float32), q < 1, q.astype(np.float32))
            self._grid_key = key
        return self._grid

    def _surface(self, w, h, R, c, highlight):
        """Everything that only changes when the view moves: bits, foreground, background."""
        X, Y, Z, disc, q = self._dots(w, h, R)
        r, u, f = (b.astype(np.float32) for b in self.basis())
        vx = X * r[0] + Y * u[0] + Z * f[0]
        vy = X * r[1] + Y * u[1] + Z * f[1]
        vz = X * r[2] + Y * u[2] + Z * f[2]
        wd = self.world
        lat = np.arcsin(np.clip(vy, -1, 1))
        lon = np.arctan2(vx, vz)
        iy = np.clip(((0.5 - lat / math.pi) * wd.gh).astype(np.int32), 0, wd.gh - 1)
        ix = ((lon / (2 * math.pi) + 0.5) * wd.gw).astype(np.int32) % wd.gw
        ids = np.where(disc, wd.grid[iy, ix], 0)
        land = wd.land(lat, lon) & disc
        ids = np.where(land, ids, 0)
        edge = np.zeros_like(land)
        coast = np.zeros_like(land)
        for ax in (0, 1):
            a = ids[1:] if ax == 0 else ids[:, 1:]
            b = ids[:-1] if ax == 0 else ids[:, :-1]
            diff = a != b
            sl0 = (slice(1, None),) if ax == 0 else (slice(None), slice(1, None))
            sl1 = (slice(None, -1),) if ax == 0 else (slice(None), slice(None, -1))
            la_, lb_ = (land[1:], land[:-1]) if ax == 0 else (land[:, 1:], land[:, :-1])
            coast[sl0] |= la_ & ~lb_
            coast[sl1] |= lb_ & ~la_
            if self.zoom < CLOSE:
                edge[sl0] |= diff & (a > 0) & (b > 0)
        coast &= disc & (q < 0.992)
        state = river = np.zeros_like(land)
        if self.zoom >= CLOSE:
            edge, state, river = self._lines(w, h, R)
            edge, river = edge & (land | (ids > 0)), river & ~edge
            state = state & land & ~edge & ~river
        # latitude and longitude lines, only over water
        step = 15.0 if self.zoom < 3 else 5.0 if self.zoom < 12 else 1.0
        g1, g2 = np.floor(lat / RAD / step).astype(np.int32), np.floor(lon / RAD / step).astype(np.int32)
        grat = np.zeros_like(land)
        grat[1:] |= g1[1:] != g1[:-1]
        grat[:, 1:] |= g2[:, 1:] != g2[:, :-1]
        yy, xx = np.ogrid[: h * 4, : w * 2]
        grat &= disc & ~land & ((xx + yy) % 3 == 0)
        # sunlight
        sl, so = sun_position()
        sun = self._unit(sl, so).astype(np.float32)
        lit = np.clip((vx * sun[0] + vy * sun[1] + vz * sun[2]) * 4.0 + 0.5, 0, 1)
        limb = np.where(disc, 0.45 + 0.55 * np.sqrt(np.clip(Z, 0, 1)), 0) if self.zoom < 2.5 else np.where(disc, 1.0, 0.0)

        def avg(a):
            return a.reshape(h, 4, w, 2).mean(axis=(1, 3))

        cov, landf = avg(disc.astype(np.float32)), avg(land.astype(np.float32))
        light = avg(np.where(disc, (0.40 + 0.60 * lit) * limb, 0)) / np.maximum(cov, 1e-3)
        landf = landf / np.maximum(cov, 1e-3)
        hi = avg((ids == highlight) & (highlight > 0)).astype(np.float32)
        sea, ground, back = (np.array(unrgb(k), float) for k in (c.sea, c.land, c.solid_bg))
        style, tint = self.style, None
        if style == "Snow globe":
            sea, ground = np.array((52.0, 92, 140)), np.array((226.0, 234, 246))
        elif style == "Blueprint":
            sea, ground = np.array((16.0, 44, 104)), np.array((190.0, 216, 250))
        elif style == "City lights":
            sea, ground = np.array((5.0, 8, 18)), np.array((52.0, 58, 78))
        bg = sea * (1 - landf[..., None]) + (ground * (0.36 if style != "Snow globe" else 0.80) + sea * 0.12) * landf[..., None]
        if style in ("Topography", "City lights"):
            ry, rx = np.clip((iy * (720 / wd.gh)).astype(np.int32), 0, 719), (ix * (1440 / wd.gw)).astype(np.int32) % 1440
        if style == "Topography":
            if self.zoom < 5:
                z, sh = (np.where(land, a[ry, rx], 0) for a in wd.relief)
            else:                                                                 # close up: slopes instead of steps
                fy, fx = np.clip((0.5 - lat / math.pi) * 720 - 0.5, 0, 718.99), (lon / (2 * math.pi) + 0.5) * 1440 - 0.5
                y0_, x0_ = fy.astype(np.int32), np.floor(fx).astype(np.int32)
                ty, tx, x1_ = fy - y0_, fx - x0_, (x0_ + 1) % 1440
                z, sh = (np.where(land, (a[y0_, x0_ % 1440] * (1 - tx) + a[y0_, x1_] * tx) * (1 - ty) + (a[y0_ + 1, x0_ % 1440] * (1 - tx) + a[y0_ + 1, x1_] * tx) * ty, 0) for a in wd.relief)
            zc, shc = avg(z) / np.maximum(landf, 1e-3), avg(sh) / np.maximum(landf, 1e-3)
            lv = np.clip(zc * 1.5, 0, 1) ** 0.7 * (len(RAMP) - 1.001)
            k = lv.astype(int)
            tint = RAMP[k] + (RAMP[k + 1] - RAMP[k]) * (lv - k)[..., None]
            ice = np.clip((np.abs(avg(lat)) / RAD - 66) / 8, 0, 1)[..., None]
            tint = tint * (1 - ice) + np.array((222, 232, 242)) * ice
            tint = np.clip(tint * (1 + 1.1 * shc[..., None]), 0, 255)
            sea = np.array((14.0, 44, 84))
            lit = np.maximum(lit, 0.62)
            bg = sea * (1 - landf[..., None]) + tint * 0.62 * landf[..., None]
        elif style == "City lights":
            glow = np.where(land, wd.lights[ry, rx], 0)
            gl = avg(glow)[..., None]
            bg = bg + np.array((255, 170, 74)) * gl * 0.85
            lit = np.full_like(lit, 0.9)
        elif style == "Blueprint":
            lit = np.full_like(lit, 1.0)
        if style in ("Topography", "City lights", "Blueprint"):
            light = avg(np.where(disc, (0.40 + 0.60 * lit) * limb, 0)) / np.maximum(cov, 1e-3)
        bg = bg + np.array(unrgb(c.accent)) * (0.16 if style == "Map" else 0.07) * hi[..., None]
        bg = bg * light[..., None]
        air = np.exp(-np.clip(np.sqrt(avg(q)) - 1, 0, None) * 13)[..., None] * 0.55 if self.zoom < 2.2 else 0.0
        halo = back + (np.array(unrgb(mix(c.sea, c.curve, 0.45))) - back) * air
        bg = bg * cov[..., None] + halo * (1 - cov[..., None])
        stip = land & ((xx + yy) % 2 == 0) & ((yy % 2 == 0) | (lit > 0.5))
        line = _cells(coast | edge | state | river, h, w)
        bits = np.where(line > 0, line, 0)
        soft = _cells(stip, h, w)
        near = (line > 0)
        if style == "Topography":                                            # contour lines instead of stipple
            n = np.floor(z * (9 if self.zoom < 4 else 16)).astype(np.int32)
            con = np.zeros_like(land)
            con[1:] |= n[1:] != n[:-1]
            con[:, 1:] |= n[:, 1:] != n[:, :-1]
            soft = _cells(con & land, h, w)
        elif style == "City lights":
            rng = np.random.default_rng(5).random(land.shape)
            soft = _cells(glow > 0.10 + rng * 0.7, h, w)
        elif style == "Blueprint":
            soft = _cells(land & ((xx + yy) % 6 == 0), h, w)
        bits = np.where(near, bits, np.where(landf > 0.5, soft, _cells(grat, h, w)))
        cl = _cells(coast, h, w) > 0
        fgl = np.where(cl[..., None], ground * 1.45 + 18, np.where(near[..., None], ground * 0.95, ground * 0.62))
        if style == "Topography":
            fgl = np.where(cl[..., None], tint * 0.9 + 60, np.where(near[..., None], tint * 0.55, tint * 0.80 + np.where(shc[..., None] > 0, 40, -10)))
        elif style == "City lights":
            fgl = np.where((soft > 0)[..., None] & ~near[..., None], np.array((255, 222, 160)) * (0.55 + 0.45 * np.clip(gl * 2, 0, 1)), fgl * 0.9)
        elif style == "Snow globe":
            fgl = np.where(cl[..., None], np.array((255.0, 255, 255)), np.array((170.0, 188, 216)))
        if self.zoom >= CLOSE:                                              # rivers blue, state lines quieter than borders
            main, wet, st = cl | (_cells(edge, h, w) > 0), _cells(river, h, w) > 0, _cells(state, h, w) > 0
            fgl = np.where((wet & ~main)[..., None], RIVER[style] if style in RIVER else np.array((84.0, 158, 226)), np.where((st & ~main & ~wet)[..., None], ground * 0.86 + (10, 4, 0), np.where((main & ~cl)[..., None], ground * 1.2 + (34, 18, -6), fgl)))
        fg = np.where((landf > 0.5)[..., None] | near[..., None], fgl, sea * 2.0 + 10)
        fg = fg + np.array(unrgb(c.accent)) * 0.35 * hi[..., None]
        fg = fg * (0.25 + 0.75 * light[..., None])
        outside = cov < 0.02
        return bits, fg, bg, outside, light

    def _lines(self, w, h, R):
        """Borders, state lines and rivers as three masks of dots."""
        lv = sum(57.3 / R < t for t in (0.30, 0.10, 0.03))                      # degrees per dot
        near = 1.0 + 1.45 * math.log2(self.zoom)
        a, b, kind = self.world.lines.pick(lv, round(near + 1.6))
        ax, ay, az = self.project(a, w, h)
        bx, by, bz = self.project(b, w, h)
        out = [np.zeros((h * 4, w * 2), bool) for _ in range(3)]
        ok = (az > 0.1) & (bz > 0.1) & (np.maximum(ax, bx) >= 0) & (np.minimum(ax, bx) < w * 2) & (np.maximum(ay, by) >= 0) & (np.minimum(ay, by) < h * 4)
        ax, ay, bx, by, kind = ax[ok], ay[ok], bx[ok], by[ok], kind[ok]
        n = np.minimum(np.maximum(np.abs(bx - ax), np.abs(by - ay)).astype(int) + 1, 2000)
        i = np.repeat(np.arange(len(n)), n)
        t = (np.arange(len(i)) - np.repeat(np.cumsum(n) - n, n)) / n[i]
        x, y, k = (ax[i] + (bx - ax)[i] * t).astype(int), (ay[i] + (by - ay)[i] * t).astype(int), kind[i]
        ok = (x >= 0) & (x < w * 2) & (y >= 0) & (y < h * 4)
        for j in range(3):
            m = ok & (k == j)
            out[j][y[m], x[m]] = True
        return out

    def draw(self, scr, y0, x0, h, w, c, t=0.0, playing=-1, picked=-1, highlight="", stars=True, cross=True, labels=True, dots=True, name=""):
        if h < 2 or w < 4:
            return
        R = self.radius(w, h)
        hid = self.world.index.get(highlight, 0)
        key = (w, h, round(self.lat, 3), round(self.lon, 3), round(self.zoom, 4), c.theme, self.style, hid, int(time.time() / 60), len(self.xyz), dots)
        if self._img_key != key:
            bits, fg, bg, outside, light = self._surface(w, h, R, c, hid)
            if dots and len(self.xyz):
                sx, sy, sz = self.project(self.xyz, w, h)
                ok = (sz > 0.03) & (sx >= 0) & (sx < w * 2) & (sy >= 0) & (sy < h * 4)
                ix, iy = sx[ok].astype(int), sy[ok].astype(int)
                m = np.zeros((h * 4, w * 2), bool)
                m[iy, ix] = True
                n = np.bincount(iy // 4 * w + ix // 2, minlength=h * w).reshape(h, w)
                sb = _cells(m, h, w)
                has = n > 0
                heat = np.clip(np.log1p(n) / 5.0, 0, 1)[..., None]
                dot = np.array(unrgb(c.dot), float)
                sc = dot * (0.62 + 0.38 * heat) + (np.array((255, 255, 255)) - dot) * np.clip(heat - 0.35, 0, 1)
                sc = sc * (0.80 + 0.20 * light[..., None])
                line = np.where(self.zoom > 3, bits, 0)
                bits = np.where(has, sb | (line * (n < 2)), bits)
                fg = np.where(has[..., None], sc, fg)
                bg = bg + dot * 0.16 * heat * (1.4 - light[..., None])
            self._img = bits, pack(fg), pack(bg), outside
            self._img_key = key
        bits, fg, bg, outside = self._img
        ys, xs = slice(y0, y0 + h), slice(x0, x0 + w)
        keep = outside & (not c.use_bg or c.papered)
        scr.ch[ys, xs] = np.where(bits > 0, bits + 0x2800, 32)
        scr.fg[ys, xs] = fg
        scr.bg[ys, xs] = np.where(keep, 0, bg)
        if self.style == "Snow globe" and stars:
            self._glass(scr, y0, x0, h, w, c, R, t, name)
        if stars and self.zoom < 2.2 and self.style != "Snow globe":
            for a, b, s in self.stars[: h * w // 14]:
                r, k = int(a * h), int(b * w)
                if outside[r, k]:
                    tw = 0.35 + 0.45 * s + 0.25 * math.sin(t * (1 + 2 * s) + s * 40)
                    scr.put(y0 + r, x0 + k, "\u2801\u2802\u2804\u2820\u00b7"[int(s * 5)], mix(c.solid_bg, c.text, max(min(tw, 1), 0.1)))
        if labels and self.style != "Snow globe":
            self._labels(scr, y0, x0, h, w, c)
        for idx, col, pulse in ((picked, c.text, False), (playing, c.accent, True)):
            if 0 <= idx < len(self.xyz):
                sx, sy, sz = self.project(self.xyz[idx], w, h)
                if sz > 0 and 0 <= sx < w * 2 and 0 <= sy < h * 4:
                    if pulse:
                        rr = (t * 0.9) % 1.0
                        self._ring(scr, y0, x0, h, w, sx, sy, 3 + rr * min(9, h * 0.8), mix(col, c.solid_bg, rr))
                    scr.put(y0 + int(sy) // 4, x0 + int(sx) // 2, "\u25c9" if pulse else "\u25cb", col | BOLD)
        if cross:
            cy, cxx = y0 + int(self.middle(h)) // 4, x0 + w // 2
            a = mix(c.solid_bg, c.text, 0.85)
            for dy, dx, s in ((0, -4, "\u2500\u2500"), (0, 3, "\u2500\u2500"), (-2, 0, "\u2502"), (2, 0, "\u2502")):
                scr.put(cy + dy, cxx + dx, s, a)

    def _glass(self, scr, y0, x0, h, w, c, R, t, name):
        """A dome of glass, a wooden stand, and snow that remembers how hard you shook it."""
        G, cy = R * 1.30, self.middle(h)
        dt, self.was = min(max(t - self.was, 0), 0.2), t
        self.stir = max(self.stir * math.exp(-dt * 0.55), min((abs(self.vlat) + abs(self.vlon)) * self.zoom / 90, 1.0))
        n = 260
        if self.flakes is None:
            r = np.random.default_rng(24)
            self.flakes = np.stack((r.uniform(-1, 1, n), r.uniform(-1, 1, n), r.random(n), r.random(n) * 6.28), 1)
        f = self.flakes
        s = self.stir
        a = np.arctan2(f[:, 1], f[:, 0])
        f[:, 0] += dt * (np.sin(t * 0.8 + f[:, 3]) * 0.07 - np.sin(a) * s * 1.5 * (0.4 + f[:, 2]))
        f[:, 1] += dt * ((0.05 + 0.13 * f[:, 2]) * (1 - s) + np.cos(a) * s * 1.5 * (0.4 + f[:, 2]) + s * np.sin(t * 5 + f[:, 3]) * 0.6)
        q = np.hypot(f[:, 0], f[:, 1])
        far = q > 0.97
        f[far, :2] *= (0.96 / q[far])[:, None]
        down = (f[:, 1] > 0) & far & (s < 0.25)                                 # landed: start again at the top
        k = int(down.sum())
        if k:
            r = np.random.default_rng(int(t * 1000) % 99991)
            f[down, 0] = r.uniform(-0.8, 0.8, k)
            f[down, 1] = -np.sqrt(1 - f[down, 0] ** 2) * 0.95
        cells = {}

        def dot(x, y, col):
            x, y = int(x), int(y)
            if 0 <= x < w * 2 and 0 <= y < h * 4:
                k = (y // 4, x // 2)
                old = cells.get(k, (0, col))
                cells[k] = (old[0] | int(WEIGHT[y % 4, x % 2]), col)
        glass = mix(c.solid_bg, 0xCFE6FF, 0.62)
        for an in np.linspace(0, 2 * math.pi, int(G * 5)):
            dot(w + G * math.cos(an), cy + G * math.sin(an), glass)
        for r_, a0, a1 in ((0.93, 3.5, 4.35), (0.89, 3.6, 4.0), (0.93, 0.35, 0.7)):      # light on the glass
            for an in np.linspace(a0, a1, int(G * 1.6)):
                dot(w + G * r_ * math.cos(an), cy + G * r_ * math.sin(an), mix(c.solid_bg, 0xFFFFFF, 0.9))
        for i in range(-int(G), int(G) + 1):                                      # the drift at the bottom
            lim = math.sqrt(max(G * G - i * i, 0)) - 1
            top = G * (0.80 + 0.025 * math.sin(i * 0.23) + 0.02 * math.sin(i * 0.61 + 1))
            for j in range(int(top), int(lim) + 1):
                dot(w + i, cy + j, mix(0x9FB6D8, 0xFFFFFF, 0.75))
        for x, y in zip(f[:, 0].tolist(), f[:, 1].tolist()):
            dot(w + x * G, cy + y * G, 0xFFFFFF | (1 << 24))
        for (r_, k), (b, col) in cells.items():
            old = int(scr.ch[y0 + r_, x0 + k])
            scr.put(y0 + r_, x0 + k, chr((old if 0x2800 <= old < 0x2900 else 0x2800) | b), col)
        top = int((cy + G * 0.93) // 4)
        for i, r_ in enumerate(range(top, h)):                                     # turned walnut
            half = int(G * (0.44 + 0.05 * min(i, 4)) * (1.06 if i in (0, h - top - 1) else 1)) // 1
            x1, wd = w // 2 - half // 2 - 2, half + 4
            f_ = 0.35 + 0.65 * abs(math.sin((i + 0.6) * 1.1))
            for j in range(wd):
                shade = 1 - abs(j / max(wd - 1, 1) - 0.38) * 1.1
                scr.put(y0 + r_, x0 + x1 + j, " ", 0, mix(0x241208, 0xA8683A, max(f_ * shade, 0)))
        if h - top >= 3:
            s_ = f" {name or 'SHEAradio'} "[: max(int(G * 0.44), 8)]
            scr.put(y0 + top + (h - top) // 2, x0 + w // 2 - len(s_) // 2, s_, mix(0x2A1608, 0xFFE2A0, 0.95) | BOLD, mix(0x2A1608, 0xC89A4A, 0.42))

    @staticmethod
    def _ring(scr, y0, x0, h, w, sx, sy, r, col):
        a = np.linspace(0, 2 * math.pi, 48, endpoint=False)
        xs, ys = (sx + r * np.cos(a)).astype(int), (sy + r * np.sin(a)).astype(int)
        cells = {}
        for x, y in zip(xs.tolist(), ys.tolist()):
            if 0 <= x < w * 2 and 0 <= y < h * 4:
                k = (y // 4, x // 2)
                cells[k] = cells.get(k, 0) | int(WEIGHT[y % 4, x % 2])
        for (r_, k), b in cells.items():
            old = int(scr.ch[y0 + r_, x0 + k])
            scr.put(y0 + r_, x0 + k, chr((old if 0x2800 <= old < 0x2900 else 0x2800) | b), col)

    def _places(self, scr, y0, x0, h, w, c, used):
        """Names of seas, ranges, peaks and states, a few at a time and quieter than the cities."""
        name, xyz, kind, near = self.world.names
        z = 1.6 + math.log2(self.zoom)
        n = int(np.searchsorted(near, z))
        sx, sy, sz = self.project(xyz[:n], w, h)
        left = {"s": 5, "m": 3, "d": 3, "p": 3, "a": 7}
        sea, ground = mix(c.sea, 0x9FD0FF, 0.62), mix(c.land, c.text, 0.32)
        for i in np.nonzero((sz > 0.35) & (sx > 2) & (sx < w * 2 - 2) & (sy > 4) & (sy < h * 4 - 4))[0].tolist():
            k, s = kind[i], name[i]
            if not left[k] or k == "a" and self.zoom < 3.2:
                continue
            s = s if k in "pa" else s.upper() if k == "m" else s
            ln, r = text_width(s), int(sy[i]) // 4
            x = int(sx[i]) // 2 - ln // 2
            if abs(r - h // 2) < 3 and k == "a":  # make way for the crosshair, but keep the name of the state it is on
                r = h // 2 + (3 if r >= h // 2 else -3)
            if x < 1 or x + ln >= w or abs(r - h // 2) < 2 or any((r + d, q) in used for d in (-1, 0, 1) for q in range(x - 1, x + ln + 1, 2)):
                continue
            used.update((r, q) for q in range(x - 1, x + ln + 2))
            scr.put(y0 + r, x0 + x, s, sea if k == "s" else mix(c.land, c.text, 0.5) if k == "p" else ground)
            left[k] -= 1

    def _labels(self, scr, y0, x0, h, w, c):
        if self.zoom < 1.7 or w < 40:
            return
        n = int(min(60 * self.zoom ** 1.5, len(self.city_xyz)))
        sx, sy, sz = self.project(self.city_xyz[:n], w, h)
        used, count = set(), 0
        self._places(scr, y0, x0, h, w, c, used)
        for i in np.nonzero((sz > 0.25) & (sx > 2) & (sx < w * 2 - 8) & (sy > 4) & (sy < h * 4 - 4))[0].tolist():
            name = self.world.cities[i].name
            r, k = int(sy[i]) // 4, int(sx[i]) // 2 + 1
            ln = text_width(name)
            if k + ln >= w or abs(r - h // 2) < 1 or any((r + d, q) in used for d in (-1, 0, 1) for q in range(k - 1, k + ln + 1, 2)):
                continue
            used.update((r, q) for q in range(k - 1, k + ln + 2))
            scr.put(y0 + r, x0 + k, name, mix(c.land, c.text, 0.6))
            count += 1
            if count >= 16:
                break
