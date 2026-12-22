"""The spinning globe: braille coastlines and stations over a sunlit, shaded sphere, one pixel-exact ray per dot."""
from __future__ import annotations

import math
import random
import time

import numpy as np

from .braille import WEIGHT
from .geo import RAD, World, sun_position
from .term import BOLD, mix, pack, text_width, unrgb

ZMIN, ZMAX = 0.7, 60.0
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
        self.lat_s = self.lon_s = np.zeros(0)
        self.xyz = np.zeros((0, 3))
        self._grid_key = self._grid = None
        self._img_key = self._img = None
        rnd = random.Random(1818)
        self.stars = [(rnd.random(), rnd.random(), rnd.random()) for _ in range(420)]
        self.city_xyz = self._unit(world.city_lat[:2500], world.city_lon[:2500])
        self.moved = 0.0                                    # when the view last moved

    @staticmethod
    def _unit(lat, lon):
        la, lo = np.asarray(lat) * RAD, np.asarray(lon) * RAD
        return np.stack((np.cos(la) * np.sin(lo), np.sin(la), np.cos(la) * np.cos(lo)), axis=-1)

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
        return min(w * 2, h * 4) * 0.47 * self.zoom

    def project(self, xyz, w, h):
        r, u, f = self.basis()
        R = self.radius(w, h)
        return w + xyz @ r * R, h * 2 - xyz @ u * R, xyz @ f

    def unproject(self, y, x, w, h):
        """Cell inside the drawing area -> (lat, lon) or None."""
        R = self.radius(w, h)
        px, py = (x * 2 + 1 - w) / R, (h * 2 - y * 4 - 2) / R
        q = px * px + py * py
        if q >= 1:
            return None
        r, u, f = self.basis()
        v = r * px + u * py + f * math.sqrt(1 - q)
        return math.asin(max(min(v[1], 1), -1)) / RAD, math.atan2(v[0], v[2]) / RAD

    # ---- drawing ------------------------------------------------------------------------------------
    def _dots(self, w, h, R):
        key = (w, h, round(R, 3))
        if self._grid_key != key:
            px = (np.arange(w * 2) + 0.5 - w) / R
            py = (h * 2 - np.arange(h * 4) - 0.5) / R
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
        land = ids > 0
        edge = np.zeros_like(land)
        coast = np.zeros_like(land)
        for ax in (0, 1):
            a = ids[1:] if ax == 0 else ids[:, 1:]
            b = ids[:-1] if ax == 0 else ids[:, :-1]
            diff = a != b
            sl0 = (slice(1, None),) if ax == 0 else (slice(None), slice(1, None))
            sl1 = (slice(None, -1),) if ax == 0 else (slice(None), slice(None, -1))
            coast[sl0] |= diff & (b == 0) & (a > 0)
            coast[sl1] |= diff & (a == 0) & (b > 0)
            edge[sl0] |= diff & (a > 0) & (b > 0)
        coast &= disc & (q < 0.992)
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
        bg = sea * (1 - landf[..., None]) + (ground * 0.36 + sea * 0.12) * landf[..., None]
        bg = bg + np.array(unrgb(c.accent)) * 0.16 * hi[..., None]
        bg = bg * light[..., None]
        air = np.exp(-np.clip(np.sqrt(avg(q)) - 1, 0, None) * 13)[..., None] * 0.55 if self.zoom < 2.2 else 0.0
        halo = back + (np.array(unrgb(mix(c.sea, c.curve, 0.45))) - back) * air
        bg = bg * cov[..., None] + halo * (1 - cov[..., None])
        stip = land & ((xx + yy) % 2 == 0) & ((yy % 2 == 0) | (lit > 0.5))
        line = _cells(coast | edge, h, w)
        bits = np.where(line > 0, line, 0)
        soft = _cells(stip, h, w)
        near = (line > 0)
        bits = np.where(near, bits, np.where(landf > 0.5, soft, _cells(grat, h, w)))
        cl = _cells(coast, h, w) > 0
        fgl = np.where(cl[..., None], ground * 1.45 + 18, np.where(near[..., None], ground * 0.95, ground * 0.62))
        fg = np.where((landf > 0.5)[..., None] | near[..., None], fgl, sea * 2.0 + 10)
        fg = fg + np.array(unrgb(c.accent)) * 0.35 * hi[..., None]
        fg = fg * (0.25 + 0.75 * light[..., None])
        outside = cov < 0.02
        return bits, fg, bg, outside, light

    def draw(self, scr, y0, x0, h, w, c, t=0.0, playing=-1, picked=-1, highlight="", stars=True, cross=True, labels=True, dots=True):
        if h < 2 or w < 4:
            return
        R = self.radius(w, h)
        hid = self.world.index.get(highlight, 0)
        key = (w, h, round(self.lat, 3), round(self.lon, 3), round(self.zoom, 4), c.theme, hid, int(time.time() / 60), len(self.xyz), dots)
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
        keep = outside & (not c.use_bg)
        scr.ch[ys, xs] = np.where(bits > 0, bits + 0x2800, 32)
        scr.fg[ys, xs] = fg
        scr.bg[ys, xs] = np.where(keep, 0, bg)
        if stars and self.zoom < 2.2:
            for a, b, s in self.stars[: h * w // 14]:
                r, k = int(a * h), int(b * w)
                if outside[r, k]:
                    tw = 0.35 + 0.45 * s + 0.25 * math.sin(t * (1 + 2 * s) + s * 40)
                    scr.put(y0 + r, x0 + k, "\u2801\u2802\u2804\u2820\u00b7"[int(s * 5)], mix(c.solid_bg, c.text, max(min(tw, 1), 0.1)))
        if labels:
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
            cy, cxx = y0 + h // 2, x0 + w // 2
            a = mix(c.solid_bg, c.text, 0.85)
            for dy, dx, s in ((0, -4, "\u2500\u2500"), (0, 3, "\u2500\u2500"), (-2, 0, "\u2502"), (2, 0, "\u2502")):
                scr.put(cy + dy, cxx + dx, s, a)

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

    def _labels(self, scr, y0, x0, h, w, c):
        if self.zoom < 1.7 or w < 40:
            return
        n = int(min(60 * self.zoom ** 1.5, len(self.city_xyz)))
        sx, sy, sz = self.project(self.city_xyz[:n], w, h)
        used, count = set(), 0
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
