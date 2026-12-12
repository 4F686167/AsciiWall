#!/usr/bin/env python3
"""
asciiwall - animated ASCII wallpaper for Linux (no browser).

Renders directly on the desktop background using GTK3 and Cairo.
Inspired by asciify-engine (asciify.org). See CREDITS.md for attribution and provenance status.

CPU effects: contour | rain | wave | stars | image
GPU effects: fluid | drift | halo | caustics | contour | ripple | mesh |
            interference | constellation | cascade | capillary | field
Cursor trail: rastro de caracteres/interacao com o campo, conforme o renderizador.

Dependencias: GTK3, PyGObject e PyCairo; NumPy para contour CPU e cursor trail CPU.

Exemplos:
  ./asciiwall.py --effect contour                    # contour CPU + trail
  ./asciiwall.py --effect caustics --palette ocean   # efeito OpenGL
  ./asciiwall.py --renderer gl --effect contour      # contour OpenGL
  ./asciiwall.py --effect rain --no-trail             # chuva CPU sem NumPy
  ./asciiwall.py --effect image --image ~/foto.jpg --color-mode full
  ./asciiwall.py --doctor                             # diagnostico
"""

import argparse
import base64
import fcntl
from functools import lru_cache
import json
import math
import os
import random
import signal
import shutil
import socket
import stat
import sys
import time
import threading

DEFAULT_CHARSET = " .:-=+*#%@"  # do mais vazio ao mais denso
DEFAULT_RAIN_CHARS = "01abcdefghijklmnopqrstuvwxyz$+-*/=%\"'#&_(),.;:?!\\|{}<>[]^~"


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------

def parse_color(s):
    s = s.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6 or any(c not in "0123456789abcdefABCDEF" for c in s):
        raise ValueError(f"Invalid hexadecimal color: {s!r}")
    return tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def lighten(color, amount):
    return tuple(c + (1.0 - c) * amount for c in color)


def rgba(color, alpha):
    return (round(color[0], 3), round(color[1], 3), round(color[2], 3), round(alpha, 2))


def need_numpy(what):
    try:
        import numpy as np
        return np
    except ImportError:
        if shutil.which("dnf"):
            install = "sudo dnf install python3-numpy"
        elif shutil.which("pacman"):
            install = "sudo pacman -S python-numpy"
        elif shutil.which("apt"):
            install = "sudo apt install python3-numpy"
        else:
            install = "install NumPy for Python 3 using your distribution package manager"
        raise SystemExit(f"'{what}' precisa de NumPy. Instale com: {install}")


class Metrics:
    """Tamanho da celula e mapa caractere -> indice de glifo do Cairo."""

    def __init__(self, glyph_fn, cell_w, cell_h, ascent):
        self._glyph_fn = glyph_fn
        self._cache = {}
        self.cell_w = cell_w
        self.cell_h = cell_h
        self.ascent = ascent

    def glyph(self, ch):
        g = self._cache.get(ch)
        if g is None:
            g = self._glyph_fn(ch)
            self._cache[ch] = g
        return g

    def pos(self, col, row):
        return col * self.cell_w, row * self.cell_h + self.ascent


def make_cairo_metrics(font, size):
    import cairo
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1)
    ctx = cairo.Context(surf)
    ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    fe = ctx.font_extents()  # (ascent, descent, height, max_x_adv, max_y_adv)
    cell_w = max(1.0, ctx.text_extents("M").x_advance)
    cell_h = max(1.0, fe[0] + fe[1])
    sf = ctx.get_scaled_font()

    def glyph_fn(ch):
        glyphs = sf.text_to_glyphs(0, 0, ch, False)
        return glyphs[0][0]

    return Metrics(glyph_fn, cell_w, cell_h, fe[0])


# --------------------------------------------------------------------------
# Cursor trail: campo de "rastro" por celula (1 no cursor, decai em < 1 s)
# --------------------------------------------------------------------------

class Trail:
    def __init__(self, cols, rows, m, args):
        np = need_numpy("cursor trail")
        self.np = np
        self.cols, self.rows, self.m = cols, rows, m
        self.radius = args.trail_radius
        self.tau = max(0.05, args.trail_fade)
        self.color = args.trail_rgb
        self.charset = args.charset
        self.gl = [m.glyph(c) for c in self.charset]
        self.W = np.zeros((rows, cols), np.float32)
        self.X = (np.arange(cols, dtype=np.float32) + 0.5) * m.cell_w
        self.Y = (np.arange(rows, dtype=np.float32) + 0.5) * m.cell_h
        self.last = None
        self.alive = False

    def update(self, pos, dt):
        if self.alive:
            self.W *= math.exp(-dt / self.tau)
        if pos is not None:
            if self.last is None:
                self._stamp(*pos)
            else:
                dx, dy = pos[0] - self.last[0], pos[1] - self.last[1]
                dist = math.hypot(dx, dy)
                if dist > 0.5:  # parado = nao estampa: o rastro some e a CPU descansa
                    steps = min(40, int(dist / (self.radius * 0.4)) + 1)
                    for i in range(1, steps + 1):
                        f = i / steps
                        self._stamp(self.last[0] + dx * f, self.last[1] + dy * f)
        self.last = pos
        self.W[self.W < 0.06] = 0.0
        self.alive = bool(self.W.any())

    def bbox(self):
        """(c0, r0, c1, r1) em celulas da area com rastro, ou None."""
        if not self.alive:
            return None
        np = self.np
        c = np.flatnonzero(self.W.any(axis=0))
        r = np.flatnonzero(self.W.any(axis=1))
        if c.size == 0:
            return None
        return int(c[0]), int(r[0]), int(c[-1]) + 1, int(r[-1]) + 1

    def _stamp(self, px, py):
        np = self.np
        R, m = self.radius, self.m
        c0 = max(0, int((px - R) / m.cell_w))
        c1 = min(self.cols, int((px + R) / m.cell_w) + 2)
        r0 = max(0, int((py - R) / m.cell_h))
        r1 = min(self.rows, int((py + R) / m.cell_h) + 2)
        if c0 >= c1 or r0 >= r1:
            return
        dx = (self.X[c0:c1] - px)[None, :]
        dy = (self.Y[r0:r1] - py)[:, None]
        d = np.sqrt(dx * dx + dy * dy)
        v = np.clip(1.0 - d / R, 0.0, 1.0) ** 1.5
        sub = self.W[r0:r1, c0:c1]
        np.maximum(sub, v, out=sub)

    def render(self):
        """-> (retangulos a apagar, {cor: [glifos]}). Mais denso perto do cursor."""
        np = self.np
        n = len(self.gl)
        idx = (self.W * (n - 1) + 0.5).astype(np.int32)
        rs, cs = np.nonzero(idx > 0)
        m = self.m
        rects, out = [], {}
        for r, c in zip(rs.tolist(), cs.tolist()):
            i = int(idx[r, c])
            w = float(self.W[r, c])
            rects.append((c * m.cell_w, r * m.cell_h, m.cell_w, m.cell_h, r, c))
            key = rgba(self.color, 0.3 + 0.7 * w)
            out.setdefault(key, []).append(
                (self.gl[i], c * m.cell_w, r * m.cell_h + m.ascent))
        return rects, out


# --------------------------------------------------------------------------
# Efeitos. Cada um devolve {(r,g,b,a): [(glifo, x, y), ...]} por frame.
# Agrupar por cor permite desenhar milhares de celulas com poucas chamadas.
# --------------------------------------------------------------------------

class Effect:
    static = False  # True => desenha uma vez so (sem custo de CPU depois)

    def frame(self, t, dt, wake=None):
        raise NotImplementedError


def box_blur(np, a, r, axis):
    """Media em janela (2r+1) ao longo de um eixo, via soma acumulada."""
    if r <= 0:
        return a
    if axis == 1:
        return box_blur(np, a.T, r, 0).T
    ap = np.pad(a, ((r + 1, r), (0, 0)), mode="edge")
    cs = np.cumsum(ap, axis=0, dtype=np.float32)
    n = a.shape[0]
    return (cs[2 * r + 1:2 * r + 1 + n] - cs[:n]) / (2 * r + 1)


class Contour(Effect):
    """Curvas de nivel de um terreno que deriva; o cursor levanta o terreno.

    style 'bands': faixas com densidade de caractere em degrade + glow (como no site)
    style 'lines': linhas finas de 1 celula
    """

    GLYPHS = "-\\|/"  # direcao da linha: horizontal, \, vertical, /

    def __init__(self, cols, rows, m, args):
        self.np = np = need_numpy("contour")
        self.cols, self.rows, self.m = cols, rows, m
        self.base = args.rgb
        self.accent = args.accent_rgb
        self.speed = args.speed
        self.style = args.style
        self.half_w = max(0.5, args.line_width) * m.cell_w
        self.glow_k = max(0.0, args.glow)
        self.glow_r = max(1, int(args.glow_radius))
        self.glow = None
        self.codes = None            # (linhas, colunas): 0 = vazio, senao classe*n + nivel
        self.want_batches = True     # o Wall pede so os codigos quando vai atualizar por diferenca
        self.supports_patch = args.style == "bands" and not args.no_patch
        self.want_glow = True   # o Wall desliga quando nao precisa do glow neste quadro
        self.min_level = max(1, args.min_level)
        self.charset = args.charset
        self.ramp = [m.glyph(c) for c in self.charset]
        self.ramp_np = np.array(self.ramp, dtype=np.int64)
        self.gl = np.array([m.glyph(c) for c in self.GLYPHS], dtype=np.int64)
        self.X = ((np.arange(cols, dtype=np.float32) + 0.5) * m.cell_w)[None, :]
        self.Y = ((np.arange(rows, dtype=np.float32) + 0.5) * m.cell_h)[:, None]
        rng = random.Random(args.seed)
        self.waves = []
        for i in range(9):
            lam = rng.uniform(170, 520) * args.scale
            ang = rng.uniform(0, math.tau)
            k = math.tau / lam
            amp = 1.0 / (i + 1) ** 0.15
            drift = rng.uniform(0.05, 0.20) * rng.choice((-1, 1))
            self.waves.append((k * math.cos(ang), k * math.sin(ang), amp,
                               rng.uniform(0, math.tau), drift))
        # gradiente tipico do terreno -> converte 'celulas' em unidades do campo
        g_rms = math.sqrt(sum((w[2] * math.hypot(w[0], w[1])) ** 2 for w in self.waves) / 2)
        self.spacing = max(1.0, args.spacing) * m.cell_w * g_rms
        self.warp = args.warp * self.spacing  # aneis levantados pelo cursor
        self.key_line = rgba(self.base, 0.42)
        self.key_index = rgba(self.accent, 0.95)

    def _terrain(self, tt, wake):
        np = self.np
        f = np.zeros((self.rows, self.cols), np.float32)
        for kx, ky, amp, ph, drift in self.waves:
            f += amp * np.sin(kx * self.X + ky * self.Y + (ph + drift * tt))
        if wake is not None and self.warp:
            f += self.warp * wake  # o cursor levanta o terreno: curvas fazem aneis
        return f

    def frame(self, t, dt, wake=None):
        tt = t * self.speed
        f = self._terrain(tt, wake)
        if self.style == "lines":
            self.glow = None
            self.codes = None
            return self._lines(f)
        return self._bands(f, tt)

    # ---- faixas com degrade de densidade + glow --------------------------
    def _bands(self, f, tt):
        np = self.np
        m, s = self.m, self.spacing
        gy, gx = np.gradient(f, m.cell_h, m.cell_w)
        gmag = np.maximum(np.hypot(gx, gy), 1e-5)
        level = np.rint(f / s)
        dist_px = np.abs(f - level * s) / gmag          # distancia a curva mais proxima, em px
        inten = np.clip(1.0 - dist_px / self.half_w, 0.0, 1.0)
        index = (level.astype(np.int32) % 5) == 0
        # linhas-mestras sempre densas; as demais variam devagar ao longo do traco
        mod = 0.5 + 0.5 * np.sin(self.X * 0.011 + self.Y * 0.017 + tt * 0.35)
        inten = inten * np.where(index, 1.0, 0.68 + 0.32 * mod)

        n = len(self.ramp)
        idx = (inten * (n - 1) + 0.5).astype(np.int32)
        # codigo da celula: 0 = vazio; senao (linha-mestra? n : 0) + nivel do degrade
        self.codes = np.where(idx >= self.min_level, index.astype(np.int32) * n + idx, 0)
        if self.glow_k > 0 and self.want_glow:
            self.glow = self._make_glow(inten)
        if not self.want_batches:
            return {}
        return self.batches(*np.nonzero(self.codes))

    def batches(self, rs, cs):
        """{cor: [(glifo, x, y)]} para as celulas (rs, cs), agrupadas por codigo."""
        np = self.np
        n = len(self.ramp)
        out = {}
        if rs.size == 0:
            return out
        cw, chh, asc = self.m.cell_w, self.m.cell_h, self.m.ascent
        code = self.codes[rs, cs]
        order = np.argsort(code, kind="stable")
        code, rs, cs = code[order], rs[order], cs[order]
        glyphs = self.ramp_np[code % n].tolist()
        xs = (cs * cw).tolist()
        ys = (rs * chh + asc).tolist()
        cuts = (np.flatnonzero(np.diff(code)) + 1).tolist()
        starts, ends = [0] + cuts, cuts + [int(code.size)]
        for lo, hi in zip(starts, ends):
            cls, lvl = divmod(int(code[lo]), n)
            key = rgba(self.accent if cls else self.base, 0.22 + 0.78 * lvl / (n - 1))
            out[key] = list(zip(glyphs[lo:hi], xs[lo:hi], ys[lo:hi]))
        return out

    def _make_glow(self, inten):
        """Camada pequena (1 pixel por celula) ARGB32 pre-multiplicada.
        Desenhada esticada com filtro bilinear = glow suave a quase custo zero."""
        np = self.np
        g = inten
        for _ in range(2):
            g = box_blur(np, box_blur(np, g, self.glow_r, 0), self.glow_r, 1)
        a = np.clip(g * self.glow_k, 0.0, 0.55)
        r, gr, b = self.base
        arr = (((a * 255).astype(np.uint32) << 24) |
               ((a * r * 255).astype(np.uint32) << 16) |
               ((a * gr * 255).astype(np.uint32) << 8) |
               (a * b * 255).astype(np.uint32))
        return np.ascontiguousarray(arr)

    # ---- linhas finas (estilo antigo) -------------------------------------
    def _lines(self, f):
        np = self.np
        b = np.floor(f / self.spacing).astype(np.int32)
        bR = np.empty_like(b); bR[:, :-1] = b[:, 1:]; bR[:, -1] = b[:, -1]
        bD = np.empty_like(b); bD[:-1, :] = b[1:, :]; bD[-1, :] = b[-1, :]
        line = (b != bR) | (b != bD)
        level = np.where(b != bR, np.maximum(b, bR), np.maximum(b, bD))
        index = line & (level % 5 == 0)

        gy, gx = np.gradient(f, self.m.cell_h, self.m.cell_w)
        theta = np.arctan2(gx, -gy)  # direcao da linha = perpendicular ao gradiente
        q = (((theta + math.pi / 8) % math.pi) / (math.pi / 4)).astype(np.int32) % 4

        out = {}
        cw, chh, asc = self.m.cell_w, self.m.cell_h, self.m.ascent
        for key, mask in ((self.key_line, line & ~index), (self.key_index, index)):
            rs, cs = np.nonzero(mask)
            if rs.size:
                g = self.gl[q[rs, cs]].tolist()
                xs = (cs * cw).tolist()
                ys = (rs * chh + asc).tolist()
                out[key] = list(zip(g, xs, ys))
        return out


class Rain(Effect):
    LEVELS = 10

    def __init__(self, cols, rows, m, args):
        self.cols, self.rows, self.m = cols, rows, m
        self.base = args.rgb
        self.speed = args.speed
        self.density = max(0.05, min(1.0, args.density))
        chars = args.rain_chars or DEFAULT_RAIN_CHARS
        self.gl = [m.glyph(c) for c in chars]
        self.grid = [[random.randrange(len(self.gl)) for _ in range(rows)]
                     for _ in range(cols)]
        self.drops = [self._spawn(initial=True) for _ in range(cols)]

    def _spawn(self, initial=False):
        length = random.randint(max(4, self.rows // 5), max(6, int(self.rows * 0.7)))
        v = random.uniform(6.0, 16.0)
        gap = random.uniform(0, self.rows * (1.0 / self.density - 1.0 + 0.5))
        y = random.uniform(-self.rows, self.rows) if initial else -gap
        return [y, v, length]

    def frame(self, t, dt, wake=None):
        out = {}
        L = self.LEVELS
        head_key = rgba((1.0, 1.0, 1.0), 0.95)
        for c, d in enumerate(self.drops):
            d[0] += d[1] * dt * self.speed
            if d[0] - d[2] > self.rows:
                self.drops[c] = d = self._spawn()
            head = int(d[0])
            length = d[2]
            col_grid = self.grid[c]
            for k in range(length):
                r = head - k
                if r < 0 or r >= self.rows:
                    continue
                if random.random() < 0.015:
                    col_grid[r] = random.randrange(len(self.gl))
                if k == 0:
                    key = head_key
                else:
                    lv = int((1.0 - k / length) * (L - 1))
                    key = rgba(self.base, 0.12 + 0.78 * lv / (L - 1))
                x, y = self.m.pos(c, r)
                out.setdefault(key, []).append((self.gl[col_grid[r]], x, y))
        return out


class Wave(Effect):
    def __init__(self, cols, rows, m, args):
        self.cols, self.rows, self.m = cols, rows, m
        self.base = args.rgb
        self.speed = args.speed
        self.charset = args.charset
        self.gl = [m.glyph(c) for c in self.charset]

    def frame(self, t, dt, wake=None):
        t *= self.speed
        cols, rows = self.cols, self.rows
        n = len(self.gl)
        a1 = [math.sin(c * 0.09 + t * 0.9) for c in range(cols)]
        sa = [math.sin(c * 0.045 + t * 1.3) for c in range(cols)]
        ca = [math.cos(c * 0.045 + t * 1.3) for c in range(cols)]
        b1 = [math.sin(r * 0.17 - t * 0.7) for r in range(rows)]
        sb = [math.sin(r * 0.09) for r in range(rows)]
        cb = [math.cos(r * 0.09) for r in range(rows)]
        out = {}
        keys = [rgba(self.base, 0.1 + 0.9 * i / (n - 1)) for i in range(n)]
        for r in range(rows):
            y = r * self.m.cell_h + self.m.ascent
            for c in range(cols):
                v = (a1[c] + b1[r] + sa[c] * cb[r] + ca[c] * sb[r]) * 0.25 + 0.5
                idx = int(v * (n - 1) + 0.5)
                if idx <= 0:
                    continue
                if idx >= n:
                    idx = n - 1
                out.setdefault(keys[idx], []).append((self.gl[idx], c * self.m.cell_w, y))
        return out


class Stars(Effect):
    CHARS = ".+*"

    def __init__(self, cols, rows, m, args):
        self.cols, self.rows, self.m = cols, rows, m
        self.base = args.rgb
        self.speed = args.speed
        self.gl = [m.glyph(c) for c in self.CHARS]
        count = max(20, int(cols * rows * 0.035 * max(0.2, args.density * 2)))
        self.stars = [[random.uniform(0, cols), random.uniform(0, rows),
                       random.random(), random.random() * 6.28]
                      for _ in range(count)]

    def frame(self, t, dt, wake=None):
        out = {}
        for s in self.stars:
            s[0] -= (0.4 + s[2] * 5.0) * dt * self.speed
            if s[0] < 0:
                s[0] = self.cols - 1e-3
                s[1] = random.uniform(0, self.rows)
                s[2] = random.random()
            c, r = int(s[0]), int(s[1])
            if r >= self.rows:
                continue
            tw = 0.75 + 0.25 * math.sin(t * 2.0 + s[3])
            gi = 0 if s[2] < 0.5 else (1 if s[2] < 0.85 else 2)
            key = rgba(self.base, (0.25 + 0.75 * s[2]) * tw)
            x, y = self.m.pos(c, r)
            out.setdefault(key, []).append((self.gl[gi], x, y))
        return out


class ImageAscii(Effect):
    def __init__(self, cols, rows, m, args, px_w, px_h):
        from gi.repository import GdkPixbuf
        self.cols, self.rows, self.m = cols, rows, m
        self.base = args.rgb
        self.charset = args.charset
        self.gl = [m.glyph(c) for c in self.charset]
        self.invert = args.invert
        self.full = args.color_mode == "full"
        self.shimmer = args.shimmer
        self.speed = args.speed
        self.static = self.shimmer <= 0
        self._cache = None

        pb = GdkPixbuf.Pixbuf.new_from_file(args.image)
        iw, ih = pb.get_width(), pb.get_height()
        scale = max(px_w / iw, px_h / ih)  # "cover"
        sw, sh = max(1, int(iw * scale + 0.5)), max(1, int(ih * scale + 0.5))
        pb = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
        ox, oy = max(0, (sw - px_w) // 2), max(0, (sh - px_h) // 2)
        pb = pb.new_subpixbuf(ox, oy, min(px_w, sw), min(px_h, sh))
        pb = pb.scale_simple(cols, rows, GdkPixbuf.InterpType.HYPER)

        data = pb.get_pixels()
        stride, nch = pb.get_rowstride(), pb.get_n_channels()
        self.lum, self.rgbq = [], []
        for r in range(rows):
            lrow, crow = [], []
            for c in range(cols):
                i = r * stride + c * nch
                R, G, B = data[i], data[i + 1], data[i + 2]
                l = (0.2126 * R + 0.7152 * G + 0.0722 * B) / 255.0
                lrow.append(1.0 - l if self.invert else l)
                crow.append(((R >> 5) / 7.0, (G >> 5) / 7.0, (B >> 5) / 7.0))
            self.lum.append(lrow)
            self.rgbq.append(crow)

    def frame(self, t, dt, wake=None):
        if self._cache is not None:
            return self._cache
        n = len(self.gl)
        out = {}
        tt = t * self.speed
        amp = self.shimmer
        cw, chh, asc = self.m.cell_w, self.m.cell_h, self.m.ascent
        for r in range(self.rows):
            y = r * chh + asc
            lrow, crow = self.lum[r], self.rgbq[r]
            sr = math.sin(r * 0.11 - tt * 0.8) if amp > 0 else 0.0
            for c in range(self.cols):
                l = lrow[c]
                if amp > 0:
                    l += amp * (math.sin(c * 0.07 + tt) + sr) * 0.5
                idx = int(l * (n - 1) + 0.5)
                if idx <= 0:
                    continue
                if idx >= n:
                    idx = n - 1
                if self.full:
                    key = rgba(crow[c], 0.35 + 0.65 * idx / (n - 1))
                else:
                    key = rgba(self.base, 0.15 + 0.85 * idx / (n - 1))
                out.setdefault(key, []).append((self.gl[idx], c * cw, y))
        if self.static:
            self._cache = out
        return out


def make_effect(args, cols, rows, m, px_w, px_h):
    if args.effect == "contour":
        return Contour(cols, rows, m, args)
    if args.effect == "rain":
        return Rain(cols, rows, m, args)
    if args.effect == "wave":
        return Wave(cols, rows, m, args)
    if args.effect == "stars":
        return Stars(cols, rows, m, args)
    if args.effect == "image":
        return ImageAscii(cols, rows, m, args, px_w, px_h)
    raise SystemExit(f"efeito desconhecido: {args.effect}")


# --------------------------------------------------------------------------
# Posicao global do mouse (um wallpaper normalmente nao recebe eventos)
# --------------------------------------------------------------------------

def hypr_socket():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if not sig or sig in (".", "..") or "/" in sig:
        return None
    rt = os.environ.get("XDG_RUNTIME_DIR")
    for base in ([f"{rt}/hypr/{sig}"] if rt else []) + [os.path.join("/tmp", "hypr", sig)]:
        p = os.path.join(base, ".socket.sock")
        try:
            directory = os.lstat(base)
            endpoint = os.lstat(p)
            if (stat.S_ISDIR(directory.st_mode) and directory.st_uid == os.getuid()
                    and not directory.st_mode & 0o022
                    and stat.S_ISSOCK(endpoint.st_mode) and endpoint.st_uid == os.getuid()):
                return p
        except OSError:
            continue
    return None


class HyprPointer:
    name = "hyprland"
    global_pos = True

    def __init__(self, path):
        self.path = path

    def poll(self):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(0.05)
                s.connect(self.path)
                # Linux peer credentials verify the connected endpoint, not just its path.
                import struct
                _, uid, _ = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
                if uid != os.getuid():
                    return None
                s.sendall(b"j/cursorpos")
                data = b""
                deadline = time.monotonic() + 0.05
                while len(data) <= 16384:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    s.settimeout(remaining)
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                if len(data) > 16384:
                    return None
            j = json.loads(data)
            return float(j["x"]), float(j["y"])
        except (OSError, ValueError, KeyError):
            return None


class X11Pointer:
    name = "x11"
    global_pos = True

    def __init__(self, display):
        self.ptr = display.get_default_seat().get_pointer()

    def poll(self):
        _screen, x, y = self.ptr.get_position()
        return float(x), float(y)


class EventsPointer:
    """Wayland generico: so ha eventos quando o mouse esta sobre o wallpaper."""
    name = "events"
    global_pos = False

    def poll(self):
        return None


def display_is_wayland(display):
    """Detecta o backend realmente usado pelo GDK (nao apenas a sessao)."""
    name = type(display).__name__.lower()
    return "wayland" in name or name.startswith("gdkwayland")


def make_pointer(args, display):
    mode = args.pointer
    if mode == "none" or not args.trail:
        return None
    if mode in ("auto", "hyprland"):
        path = hypr_socket()
        if path:
            return HyprPointer(path)
        if mode == "hyprland":
            raise SystemExit("--pointer hyprland: Hyprland socket not found")
    if mode in ("auto", "x11") and "x11" in type(display).__name__.lower():
        return X11Pointer(display)
    if mode == "x11":
        raise SystemExit("--pointer x11: session is not X11")
    if mode == "events":
        return EventsPointer()
    if mode == "auto" and display_is_wayland(display):
        # Wayland generico nao oferece leitura global e portavel do mouse.
        # O modo automatico prioriza nao capturar cliques da area de trabalho.
        return None
    return EventsPointer()


def warn_layer_support(layer, display, args):
    """Explica quando a janela GTK nao pode ser colocada na camada de wallpaper."""
    if layer is None and display_is_wayland(display) and not args.no_layer:
        print("aviso: o backend Wayland nao disponibilizou wlr-layer-shell. "
              "No GNOME/Mutter isso e esperado: o compositor nao implementa esse protocolo. "
              "O fallback DESKTOP nao garante uma janela atras dos icones; o programa pode "
              "nao funcionar como wallpaper real nesta sessao. --no-layer nao contorna essa limitacao.",
              file=sys.stderr)
    if args.pointer == "events":
        print("aviso: --pointer events usa eventos locais da janela; ela pode interceptar "
              "cliques enquanto o ponteiro estiver sobre o wallpaper. Use apenas se aceitar isso.",
              file=sys.stderr)


def warn_pointer_fallback(pointer, display, args):
    if pointer is None and args.pointer == "auto" and args.trail and display_is_wayland(display):
        print("aviso: o modo automatico nao encontrou uma fonte global do mouse; "
              "rastro do cursor desativado para preservar os cliques do desktop. "
              "--pointer events habilita eventos locais, mas pode capturar cliques.",
              file=sys.stderr)


# --------------------------------------------------------------------------
# Janela GTK (uma por monitor)
# --------------------------------------------------------------------------

GLOW_DT = 0.4  # segundos entre atualizacoes do glow (muda muito devagar)
SIM_FPS = {"contour": 20.0, "rain": 30.0, "wave": 20.0, "stars": 30.0, "image": 20.0}


def run_gtk(args):
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gtk, Gdk, GLib
    import cairo

    layer = None
    try:
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell as layer
        if not layer.is_supported():
            layer = None
    except (ValueError, ImportError):
        layer = None
    if args.no_layer:
        layer = None
    warn_layer_support(layer, Gdk.Display.get_default(), args)

    metrics = make_cairo_metrics(args.font, args.font_size)
    display = Gdk.Display.get_default()
    pointer = make_pointer(args, display)
    warn_pointer_fallback(pointer, display, args)
    use_events = isinstance(pointer, EventsPointer)
    sim_fps = args.sim_fps or SIM_FPS.get(args.effect, 20.0)
    min_dt = 0.75 / max(1.0, args.fps)
    sim_dt = 0.85 / max(1.0, sim_fps)  # 0.85: nao perder o quadro por jitter do vsync

    fopts = cairo.FontOptions()
    fopts.set_antialias(cairo.ANTIALIAS_NONE if args.aa == "none" else cairo.ANTIALIAS_GRAY)

    shared = {"t": 0.0, "pos": None}

    def poll_pointer(now):
        if pointer is None or not pointer.global_pos:
            return None
        if now - shared["t"] >= 0.004:
            shared["pos"] = pointer.poll()
            shared["t"] = now
        return shared["pos"]

    def setup_font(c):
        c.set_font_options(fopts)
        c.select_font_face(args.font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        c.set_font_size(args.font_size)

    class Wall(Gtk.Window):
        def __init__(self, monitor, geo):
            super().__init__(type=Gtk.WindowType.TOPLEVEL)
            self.geo = geo
            self.monitor_name = (monitor.get_model() or "Display") + f" ({geo.x}, {geo.y})"
            self.set_title("asciiwall")
            self.set_decorated(False)
            self.set_app_paintable(True)
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_accept_focus(False)
            self.set_can_focus(False)

            if layer:
                layer.init_for_window(self)
                layer.set_layer(self, layer.Layer.BACKGROUND)
                layer.set_monitor(self, monitor)
                for edge in (layer.Edge.TOP, layer.Edge.BOTTOM,
                             layer.Edge.LEFT, layer.Edge.RIGHT):
                    layer.set_anchor(self, edge, True)
                layer.set_exclusive_zone(self, -1)
                layer.set_namespace(self, "asciiwall")
                if hasattr(layer, "set_keyboard_mode"):
                    layer.set_keyboard_mode(self, layer.KeyboardMode.NONE)
                else:
                    layer.set_keyboard_interactivity(self, False)
            else:
                self.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
                self.set_default_size(geo.width, geo.height)
                self.move(geo.x, geo.y)
                self.stick()
                self.set_keep_below(True)

            self.area = Gtk.DrawingArea()
            self.add(self.area)
            self.area.connect("draw", self.on_draw)
            self.connect("realize", self.on_realize)
            self.connect("map", self.on_map)
            if use_events:
                self.area.add_events(Gdk.EventMask.POINTER_MOTION_MASK |
                                     Gdk.EventMask.LEAVE_NOTIFY_MASK)
                self.area.connect("motion-notify-event", self.on_motion)
                self.area.connect("leave-notify-event", self.on_leave)

            self.size = None
            self.effect = None
            self.trail = None
            self.local = None
            self.cache = None       # quadro pronto (backdrop + caracteres)
            self.backdrop = None    # fundo + glow (atualizado devagar)
            self.backdrop_t = 0.0
            self.glow_rgb = None    # cor do glow por celula, para o rastro "apagar" sem buraco
            self.dirty = True
            self.prev_bb = None     # area do rastro no quadro anterior
            self.prev_codes = None  # celulas desenhadas no cache (atualizacao por diferenca)
            self.sim_cost = 0.0     # media movel do custo de um quadro de fundo
            self.last_sim = 0.0
            self.last_tick = 0.0
            self.t0 = time.monotonic()
            self.st = {"draws": 0, "draw": 0.0, "sims": 0, "sim": 0.0, "fx": 0.0,
                       "gl": 0.0, "bd": 0.0, "bds": 0, "patch": 0, "chg": 0.0, "t": self.t0}

        # ---- eventos ------------------------------------------------------
        def on_realize(self, _w):
            if not use_events:  # posicao global: a janela fica transparente a cliques
                self.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

        def on_map(self, _w):
            # tick sincronizado com o monitor (vsync), em vez de um timer
            self.area.add_tick_callback(self.on_tick, None)

        def on_motion(self, _w, ev):
            self.local = (ev.x, ev.y)
            return False

        def on_leave(self, _w, _ev):
            self.local = None
            return False

        def set_global_pointer(self, gpos):
            if gpos is None:
                self.local = None
                return
            x, y = gpos[0] - self.geo.x, gpos[1] - self.geo.y
            inside = 0 <= x < self.geo.width and 0 <= y < self.geo.height
            self.local = (x, y) if inside else None

        def sim_gap(self):
            return max(sim_dt, 3.0 * self.sim_cost)

        def on_tick(self, widget, _clock, _data):
            now = time.monotonic()
            if now - self.last_tick < min_dt:
                return True
            dt = min(0.25, now - self.last_tick) if self.last_tick else 1.0 / 60
            self.last_tick = now
            if pointer is not None and pointer.global_pos:
                self.set_global_pointer(poll_pointer(now))
            region = None
            if self.trail is not None:
                self.trail.update(self.local, dt)
                bb = self.trail.bbox()
                prev, self.prev_bb = self.prev_bb, bb
                boxes = [x for x in (prev, bb) if x is not None]
                if boxes:
                    region = (min(x[0] for x in boxes), min(x[1] for x in boxes),
                              max(x[2] for x in boxes), max(x[3] for x in boxes))
            eff = self.effect
            if eff is None:
                widget.queue_draw()
                return True
            sim_due = (not eff.static) and (now - self.last_sim >= self.sim_gap())
            if self.dirty or sim_due:
                widget.queue_draw()
            elif region is not None:
                # so o retangulo do rastro (anterior + atual): bem menos pixels por quadro
                c0, r0, c1, r1 = region
                x = max(0, int(c0 * metrics.cell_w) - 3)
                y = max(0, int(r0 * metrics.cell_h) - 3)
                widget.queue_draw_area(x, y, int((c1 - c0) * metrics.cell_w) + 6,
                                       int((r1 - r0) * metrics.cell_h) + 6)
            return True

        # ---- desenho --------------------------------------------------------
        def build_backdrop(self, now):
            """Fundo + glow (camada cara). Atras dos caracteres, com OVER (caminho rapido)."""
            t0 = time.perf_counter()
            c = cairo.Context(self.backdrop)
            c.set_source_rgb(*args.bg_rgb)
            c.paint()
            glow = getattr(self.effect, "glow", None)
            if glow is not None:
                import numpy as np
                gh, gw = glow.shape
                surf = cairo.ImageSurface.create_for_data(
                    glow, cairo.FORMAT_ARGB32, gw, gh, gw * 4)
                c.save()
                c.scale(metrics.cell_w, metrics.cell_h)
                c.set_source_surface(surf, 0, 0)
                pat = c.get_source()
                pat.set_filter(cairo.FILTER_BILINEAR)
                pat.set_extend(cairo.EXTEND_PAD)
                c.paint()
                c.restore()
                # cor final por celula (para o rastro apagar sem deixar buraco escuro)
                a = ((glow >> 24) & 255).astype(np.float32) / 255.0
                rgb = np.stack([(glow >> 16) & 255, (glow >> 8) & 255, glow & 255],
                               axis=-1).astype(np.float32) / 255.0
                bgv = np.array(args.bg_rgb, np.float32)
                self.glow_rgb = np.clip(rgb + bgv * (1.0 - a)[..., None], 0.0, 1.0)
            else:
                self.glow_rgb = None
            self.backdrop_t = now
            self.st["bd"] += time.perf_counter() - t0
            self.st["bds"] += 1

        def patch_cache(self, eff, changed):
            """Atualiza so as celulas que mudaram: restaura o fundo nelas e redesenha os glifos novos."""
            import numpy as np
            c = cairo.Context(self.cache)
            rs, cs = np.nonzero(changed)
            cw, chh = metrics.cell_w, metrics.cell_h
            for r, col in zip(rs.tolist(), cs.tolist()):
                x0, y0 = math.floor(col * cw), math.floor(r * chh)   # alinhado a pixel: sem bordas borradas
                c.rectangle(x0, y0, math.ceil((col + 1) * cw) - x0, math.ceil((r + 1) * chh) - y0)
            c.clip()
            c.set_operator(cairo.OPERATOR_SOURCE)
            c.set_source_surface(self.backdrop, 0, 0)
            c.paint()
            c.reset_clip()
            c.set_operator(cairo.OPERATOR_OVER)
            setup_font(c)
            keep = eff.codes[rs, cs] > 0
            for key, glyphs in eff.batches(rs[keep], cs[keep]).items():
                c.set_source_rgba(*key)
                c.show_glyphs(glyphs)

        def render_cache(self, now, dt_sim):
            import numpy as np
            t0 = time.perf_counter()
            eff = self.effect
            wake_on = self.trail is not None and self.trail.alive
            has_glow = getattr(eff, "glow_k", 0) > 0
            bd_every = 0.1 if wake_on else GLOW_DT
            need_bd = self.dirty or (has_glow and now - self.backdrop_t >= bd_every)
            # por diferenca: so quando o fundo (backdrop) nao mudou neste quadro
            patch_ok = (getattr(eff, "supports_patch", False) and
                        self.prev_codes is not None and not need_bd)
            if hasattr(eff, "want_glow"):
                eff.want_glow = need_bd      # glow caro: so recalcula quando vai ser usado
            if hasattr(eff, "want_batches"):
                eff.want_batches = not patch_ok
            wake = self.trail.W if wake_on else None
            t1 = time.perf_counter()
            frames = eff.frame(now - self.t0, dt_sim, wake)
            t2 = time.perf_counter()
            if need_bd:
                self.build_backdrop(now)

            changed = None
            if patch_ok:
                changed = eff.codes != self.prev_codes
                frac = float(changed.mean())
                if frac > 0.35:              # mudou muito: refazer tudo sai mais barato
                    patch_ok = False
                    frames = eff.batches(*np.nonzero(eff.codes))
                else:
                    self.st["chg"] += frac
            t3 = time.perf_counter()
            if patch_ok:
                if changed.any():
                    self.patch_cache(eff, changed)
                self.st["patch"] += 1
            else:
                c = cairo.Context(self.cache)
                c.set_operator(cairo.OPERATOR_SOURCE)
                c.set_source_surface(self.backdrop, 0, 0)
                c.paint()
                c.set_operator(cairo.OPERATOR_OVER)
                setup_font(c)
                for key, glyphs in frames.items():
                    c.set_source_rgba(*key)
                    c.show_glyphs(glyphs)
            if getattr(eff, "codes", None) is not None:
                self.prev_codes = eff.codes
            t4 = time.perf_counter()
            cost = t4 - t0
            self.sim_cost = cost if self.sim_cost == 0.0 else 0.8 * self.sim_cost + 0.2 * cost
            self.st["sims"] += 1
            self.st["sim"] += cost
            self.st["fx"] += t2 - t1
            self.st["gl"] += t4 - t3

        def on_draw(self, widget, ctx):
            t0 = time.perf_counter()
            w, h = widget.get_allocated_width(), widget.get_allocated_height()
            sf = widget.get_scale_factor()
            if (w, h, sf) != self.size:
                self.size = (w, h, sf)
                cols = max(1, int(w / metrics.cell_w))
                rows = max(1, int(h / metrics.cell_h))
                self.effect = make_effect(args, cols, rows, metrics, w, h)
                self.trail = Trail(cols, rows, metrics, args) if pointer else None
                self.cache = cairo.ImageSurface(cairo.FORMAT_RGB24, int(w * sf), int(h * sf))
                self.cache.set_device_scale(sf, sf)
                self.backdrop = cairo.ImageSurface(cairo.FORMAT_RGB24, int(w * sf), int(h * sf))
                self.backdrop.set_device_scale(sf, sf)
                self.prev_codes = None
                self.dirty = True

            now = time.monotonic()
            eff = self.effect
            if self.dirty or ((not eff.static) and now - self.last_sim >= self.sim_gap()):
                dt_sim = min(0.25, now - self.last_sim) if self.last_sim else 1.0 / 30
                self.render_cache(now, dt_sim)
                self.last_sim = now
                self.dirty = False

            # 1) camada de fundo pronta: so uma copia
            ctx.set_operator(cairo.OPERATOR_SOURCE)
            ctx.set_source_surface(self.cache, 0, 0)
            ctx.paint()
            ctx.set_operator(cairo.OPERATOR_OVER)

            # 2) rastro do cursor: redesenhado a cada quadro
            tr = self.trail
            if tr is not None and tr.alive:
                setup_font(ctx)
                rects, batches = tr.render()
                if rects:
                    grgb = self.glow_rgb
                    bg = args.bg_rgb
                    for x, y, rw, rh, r, c in rects:
                        if grgb is not None:
                            col = grgb[r, c]
                            ctx.set_source_rgb(float(col[0]), float(col[1]), float(col[2]))
                        else:
                            ctx.set_source_rgb(*bg)
                        ctx.rectangle(x, y, rw, rh)
                        ctx.fill()
                    for key, glyphs in batches.items():
                        ctx.set_source_rgba(*key)
                        ctx.show_glyphs(glyphs)

            self.st["draws"] += 1
            self.st["draw"] += time.perf_counter() - t0
            if now - self.st["t"] >= 1.0:
                st = self.st
                el = now - st["t"]
                ns = max(1, st["sims"])
                perf_sample(self, "CPU / Cairo", st["draws"] / el, st["draw"] / max(1, st["draws"]) * 1000, w, h)
                if args.stats: print(f"[stats {w}x{h}] quadros={st['draws'] / el:.0f}/s "
                      f"draw={st['draw'] / max(1, st['draws']) * 1000:.1f}ms | "
                      f"fundo {st['sims'] / el:.0f}/s: total={st['sim'] / ns * 1000:.1f}ms "
                      f"(efeito={st['fx'] / ns * 1000:.1f} glifos={st['gl'] / ns * 1000:.1f}) "
                      f"por-diferenca={st['patch'] * 100 // ns}% mudou={st['chg'] / max(1, st['patch']) * 100:.1f}% | "
                      f"glow {st['bds'] / el:.1f}/s: {st['bd'] / max(1, st['bds']) * 1000:.1f}ms",
                      file=sys.stderr)
                st.update(draws=0, draw=0.0, sims=0, sim=0.0, fx=0.0, gl=0.0,
                          bd=0.0, bds=0, patch=0, chg=0.0, t=now)
            return False

    walls = []
    for i in range(display.get_n_monitors()):
        mon = display.get_monitor(i)
        if args.monitor_layout == "primary":
            if mon != (display.get_primary_monitor() or display.get_monitor(0)):
                continue
        elif args.monitor is not None and args.monitor_layout != "extended" and i != args.monitor:
            continue
        wall = Wall(mon, mon.get_geometry())
        wall.show_all()
        walls.append(wall)
    if not walls:
        raise SystemExit("no monitor found (check --monitor)")

    def apply_live_cpu(new):
        nonlocal metrics
        apply_to_args(args, new)
        metrics = make_cairo_metrics(args.font, args.font_size)
        for w in walls:
            w.size = None                       # recria o efeito com as opcoes novas
            w.dirty = True

    start_live_watch(GLib, False, apply_live_cpu)

    try:
        gi.require_version("GLibUnix", "2.0")
        from gi.repository import GLibUnix
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)
    except (ValueError, ImportError, AttributeError):
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)

    mode = ("layer-shell (Wayland)" if layer else
            ("fallback Wayland (sem layer-shell)" if display_is_wayland(display) else "janela DESKTOP (X11)"))
    ptr = pointer.name if pointer else "desligado"
    print(f"asciiwall: efeito={args.effect} modo={mode} mouse={ptr} "
          f"monitores={len(walls)} cursor={args.fps:.0f}fps fundo={sim_fps:.0f}fps",
          file=sys.stderr)
    if isinstance(pointer, EventsPointer):
        print("aviso: neste compositor o trail so reage com o mouse sobre o "
              "wallpaper (area de trabalho visivel).", file=sys.stderr)
    GLib.timeout_add(1000, perf_publish)
    Gtk.main()


# ==========================================================================
# MODO GPU (OpenGL): 15 fundos do site, cursores, conjuntos de caracteres, paletas
# ==========================================================================
import ctypes as C
import unicodedata
from ctypes import byref, c_float, c_int, c_uint, c_void_p, c_char_p, POINTER

from ctypes import c_ubyte

GL_SIGS = {
    "glCreateShader": (c_uint, [c_uint]),
    "glShaderSource": (None, [c_uint, c_int, POINTER(c_char_p), POINTER(c_int)]),
    "glCompileShader": (None, [c_uint]),
    "glGetShaderiv": (None, [c_uint, c_uint, POINTER(c_int)]),
    "glGetShaderInfoLog": (None, [c_uint, c_int, POINTER(c_int), c_char_p]),
    "glDeleteShader": (None, [c_uint]),
    "glCreateProgram": (c_uint, []),
    "glAttachShader": (None, [c_uint, c_uint]),
    "glDetachShader": (None, [c_uint, c_uint]),
    "glLinkProgram": (None, [c_uint]),
    "glGetProgramiv": (None, [c_uint, c_uint, POINTER(c_int)]),
    "glGetProgramInfoLog": (None, [c_uint, c_int, POINTER(c_int), c_char_p]),
    "glUseProgram": (None, [c_uint]),
    "glDeleteProgram": (None, [c_uint]),
    "glGetUniformLocation": (c_int, [c_uint, c_char_p]),
    "glUniform1i": (None, [c_int, c_int]),
    "glUniform1f": (None, [c_int, c_float]),
    "glUniform2f": (None, [c_int, c_float, c_float]),
    "glUniform3f": (None, [c_int, c_float, c_float, c_float]),
    "glUniform4f": (None, [c_int, c_float, c_float, c_float, c_float]),
    "glUniform4fv": (None, [c_int, c_int, POINTER(c_float)]),
    "glGenVertexArrays": (None, [c_int, POINTER(c_uint)]),
    "glBindVertexArray": (None, [c_uint]),
    "glDeleteVertexArrays": (None, [c_int, POINTER(c_uint)]),
    "glDrawArrays": (None, [c_uint, c_int, c_int]),
    "glGenTextures": (None, [c_int, POINTER(c_uint)]),
    "glBindTexture": (None, [c_uint, c_uint]),
    "glDeleteTextures": (None, [c_int, POINTER(c_uint)]),
    "glTexImage2D": (None, [c_uint, c_int, c_int, c_int, c_int, c_int, c_uint, c_uint, c_void_p]),
    "glTexParameteri": (None, [c_uint, c_uint, c_int]),
    "glActiveTexture": (None, [c_uint]),
    "glPixelStorei": (None, [c_uint, c_int]),
    "glGenFramebuffers": (None, [c_int, POINTER(c_uint)]),
    "glBindFramebuffer": (None, [c_uint, c_uint]),
    "glDeleteFramebuffers": (None, [c_int, POINTER(c_uint)]),
    "glFramebufferTexture2D": (None, [c_uint, c_uint, c_uint, c_uint, c_int]),
    "glCheckFramebufferStatus": (c_uint, [c_uint]),
    "glViewport": (None, [c_int, c_int, c_int, c_int]),
    "glClearColor": (None, [c_float, c_float, c_float, c_float]),
    "glClear": (None, [c_uint]),
    "glGetIntegerv": (None, [c_uint, POINTER(c_int)]),
    "glEnable": (None, [c_uint]),
    "glDisable": (None, [c_uint]),
    "glGetError": (c_uint, []),
    "glReadPixels": (None, [c_int, c_int, c_int, c_int, c_uint, c_uint, c_void_p]),
    "glGetString": (c_char_p, [c_uint]),
}

GL_VERTEX_SHADER, GL_FRAGMENT_SHADER = 0x8B31, 0x8B30
GL_COMPILE_STATUS, GL_LINK_STATUS, GL_INFO_LOG_LENGTH = 0x8B81, 0x8B82, 0x8B84
GL_TEXTURE_2D, GL_TEXTURE0, GL_TEXTURE1, GL_TEXTURE2 = 0x0DE1, 0x84C0, 0x84C1, 0x84C2
GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER = 0x2801, 0x2800
GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T = 0x2802, 0x2803
GL_NEAREST, GL_LINEAR, GL_CLAMP_TO_EDGE = 0x2600, 0x2601, 0x812F
GL_RGBA8, GL_RGBA, GL_R8, GL_RED, GL_UNSIGNED_BYTE = 0x8058, 0x1908, 0x8229, 0x1903, 0x1401
GL_UNPACK_ALIGNMENT = 0x0CF5
GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_FRAMEBUFFER_COMPLETE = 0x8D40, 0x8CE0, 0x8CD5
GL_FRAMEBUFFER_BINDING = 0x8CA6
GL_TRIANGLES, GL_COLOR_BUFFER_BIT = 0x0004, 0x4000
GL_BLEND, GL_DEPTH_TEST, GL_SCISSOR_TEST, GL_CULL_FACE = 0x0BE2, 0x0B71, 0x0C11, 0x0B44
GL_VERSION, GL_RENDERER = 0x1F02, 0x1F01


class GL:
    """Carrega funcoes via eglGetProcAddress / glXGetProcAddress (contexto atual)."""

    def __init__(self):
        self._fn = {}
        self._getproc = []
        for lib, sym in (("libEGL.so.1", "eglGetProcAddress"), ("libGL.so.1", "glXGetProcAddressARB"),
                         ("libGL.so.1", "glXGetProcAddress")):
            try:
                f = getattr(C.CDLL(lib), sym)
                f.restype, f.argtypes = c_void_p, [c_char_p]
                self._getproc.append(f)
            except (OSError, AttributeError):
                pass
        self._libs = []
        for lib in ("libGLESv2.so.2", "libGL.so.1"):
            try:
                self._libs.append(C.CDLL(lib))
            except OSError:
                pass
        if not self._getproc and not self._libs:
            raise RuntimeError("no OpenGL library found (libEGL/libGL)")

    def _load(self, name):
        ret, args = GL_SIGS[name]
        addr = None
        for gp in self._getproc:
            addr = gp(name.encode())
            if addr:
                break
        if addr:
            fn = C.CFUNCTYPE(ret, *args)(addr)
        else:
            fn = None
            for lib in self._libs:
                try:
                    fn = getattr(lib, name)
                    fn.restype, fn.argtypes = ret, args
                    break
                except AttributeError:
                    continue
            if fn is None:
                raise RuntimeError(f"funcao OpenGL indisponivel: {name}")
        return fn

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        fn = self._fn.get(name)
        if fn is None:
            fn = self._fn[name] = self._load(name)
        setattr(self, name, fn)
        return fn

    # ---- helpers ----
    def compile_program(self, vs_src, fs_src):
        def sh(kind, src):
            shader = self.glCreateShader(kind)
            try:
                buf = C.c_char_p(src.encode())
                self.glShaderSource(shader, 1, byref(buf), None)
                self.glCompileShader(shader)
                ok = c_int(0)
                self.glGetShaderiv(shader, GL_COMPILE_STATUS, byref(ok))
                if not ok.value:
                    n = c_int(0)
                    self.glGetShaderiv(shader, GL_INFO_LOG_LENGTH, byref(n))
                    log = C.create_string_buffer(max(1, n.value))
                    self.glGetShaderInfoLog(shader, n.value, None, log)
                    raise RuntimeError("shader error:\n" + log.value.decode(errors="replace"))
                return shader
            except Exception:
                if shader:
                    self.glDeleteShader(shader)
                raise

        vertex = fragment = program = 0
        try:
            vertex = sh(GL_VERTEX_SHADER, vs_src)
            fragment = sh(GL_FRAGMENT_SHADER, fs_src)
            program = self.glCreateProgram()
            self.glAttachShader(program, vertex)
            self.glAttachShader(program, fragment)
            self.glLinkProgram(program)
            ok = c_int(0)
            self.glGetProgramiv(program, GL_LINK_STATUS, byref(ok))
            if not ok.value:
                log = C.create_string_buffer(4096)
                self.glGetProgramInfoLog(program, 4096, None, log)
                raise RuntimeError("link error:\n" + log.value.decode(errors="replace"))
            # Linked executables do not require the original shader objects.
            self.glDetachShader(program, vertex)
            self.glDetachShader(program, fragment)
            return program
        except Exception:
            if program:
                self.glDeleteProgram(program)
            raise
        finally:
            if vertex:
                self.glDeleteShader(vertex)
            if fragment:
                self.glDeleteShader(fragment)



# --------------------------------------------------------------------------
# Conjuntos de caracteres (do mais vazio ao mais denso) - os do site
# --------------------------------------------------------------------------
BOURKE70 = " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
CHARSETS = {
    "standard": " .:-=+*#%@",
    "asciify": " .:-=+YCIFSA#@",
    "minimal": " .:+",
    "detailed": " .,:;-~=+*xX#%@",
    "letters": " .liLTYCFSAWM",
    "technical": " ._:;+/>=]{}*$",
    "dense": " .'`,:;il!I><~+_-?]}1)|/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"[::4] + "@",
    "geometry": " ·◈▣█",
    "blocks": " ░▒▓█",
    "bullets": " ·•●",
    "binary": " 01",
    "code": " .;/{}",
    "fish": " .;<>{(S@",
    "kanji": " 一中間霧",
    "matrix": " ･ﾊﾐﾋｰ75ﾎ",
    "katakana": " ･ｲﾂﾎ",
    "stars": " ·☆✷✺",
    "circuit": " ╶─╪╬",
    "math": " ·≈∑∏",
    "bars": " ▁▃▆█",
    "quadrants": " ▗▚▙█",
    "numbers": " 7260",
    "terminal": " .=o@",
    "braille": " ⠁⠇⣧⣿",
    "levels70": BOURKE70,
    "dots-fine": " ·∙•○◎◉●",
    "geometric": " ·◦▫△◇○□◎▪▲◆◉●■",
    "bars-fine": " ▁▂▃▄▅▆▇█",
    "braille-fine": " ⠁⠃⠇⡇⣇⣧⣷⣿",
    "circuit-fine": " ╶┈╌─│═┼╪╫╋╬",
    "math-fine": " ·∶∴÷×≈∞∫±≠≡∑∈⊕∀∇∏",
}
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def resolve_charset(value):
    """Nome de conjunto pronto ou texto livre (do mais vazio ao mais denso)."""
    if value is None:
        return CHARSETS["standard"]
    if value in CHARSETS:
        return CHARSETS[value]
    return value if value.startswith(" ") else " " + value


PALETTES = {  # (tinta, destaque, fundo)
    "violet": ("#8b7df0", "#d6d0ff", "#0b0b0a"),
    "graphite": ("#a9a9a0", "#f2f2ea", "#0b0b0a"),
    "ember": ("#ff8a4c", "#ffd9bd", "#0d0806"),
    "forest": ("#6fcf86", "#d9ffe0", "#060a07"),
    "ocean": ("#52c0ff", "#d6f2ff", "#050a0e"),
    "rose": ("#ff7aa8", "#ffd6e5", "#0d0709"),
    "amber": ("#ffc247", "#fff0c9", "#0c0904"),
    "mono": ("#d8d8d8", "#ffffff", "#000000"),
    "paper": ("#2b2b2b", "#000000", "#efeee8"),
    "crimson": ("#ef4444", "#ffc1c1", "#100507"),
    "mint": ("#45e0c5", "#d1fff4", "#04100e"),
    "lavender": ("#c69af4", "#f4e3ff", "#10091a"),
}

BLUE_NOISE_R8 = base64.b64decode(
    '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'
)  # Adapted from asciify-engine src/studio/blue-noise.ts (MIT).

FINISHES = ("legacy", "plain", "chars", "hybrid", "grain", "grad", "bayer", "dots", "blue-noise")
GRADIENT_PALETTES = {
    'matrix': ('#090b10', '#008f11', '#00ff41', '#b6ffb6'),
    'retrowave': ('#090b10', '#7028e4', '#ff2975', '#ff901f', '#ffd319'),
    'cyberpunk': ('#090b10', '#00d9ff', '#a600ff', '#ff005c', '#fcee09'),
    'vaporwave': ('#090b10', '#b967ff', '#ff71ce', '#01cdfe', '#05ffa1'),
    'miami': ('#090b10', '#00c9b7', '#55efff', '#ff79c6', '#ff467e'),
    'aurora': ('#090b10', '#4056f4', '#00c9a7', '#8dff85'),
    'inferno': ('#090b10', '#9d174d', '#f12711', '#ff8800', '#ffe259'),
    'glacier': ('#090b10', '#3454d1', '#00b4d8', '#90e0ef', '#e0fbfc'),
    'toxic': ('#090b10', '#6929c4', '#c5ff00', '#fff94c'),
    'nebula': ('#090b10', '#4338ca', '#9333ea', '#e879f9', '#fdba74'),
    'deep-ocean': ('#090b10', '#1649a8', '#008dab', '#00e5b0'),
    'dracula': ('#090b10', '#bd93f9', '#ff79c6', '#ff5555', '#ffb86c'),
    'nord': ('#090b10', '#5e81ac', '#88c0d0', '#a3be8c', '#ebcb8b'),
    'solarized': ('#090b10', '#268bd2', '#2aa198', '#859900', '#b58900', '#cb4b16'),
    'autumn': ('#090b10', '#728c45', '#d4a017', '#e76f51', '#9b2226'),
    'prism': ('#090b10', '#ff4040', '#ffb000', '#dfff00', '#00e5a0', '#008cff', '#a855f7'),
}
GRADIENT_ALIASES = {'thermal-violet': 'nebula', 'thermal-lime': 'toxic', 'thermal-prism': 'prism', 'wrapped-hyper': 'cyberpunk', 'wrapped-sunset': 'retrowave', 'wrapped-cyan': 'glacier', 'wrapped-aura': 'nebula', 'wrapped-acid': 'cyberpunk', 'wrapped-solar': 'retrowave', 'ember': 'inferno', 'cobalt': 'glacier', 'cyanotype': 'glacier', 'riso-vermilion': 'inferno', 'phosphor': 'matrix', 'editorial-ink': 'nord', 'wcag-cobalt': 'solarized', 'wcag-amber': 'retrowave', 'wcag-teal': 'deep-ocean', 'wcag-paper': 'solarized'}

def normalize_gradient(value):
    return GRADIENT_ALIASES.get(value, value)


PRESETS = ["fluid", "drift", "halo", "caustics", "contour", "ripple", "mesh",
           "interference", "constellation", "cascade", "capillary",
           "aurora", "topographic", "ribbon", "field"]
# preset com resposta propria do cursor (cursor "auto")
OWN_CURSOR = {"ripple", "capillary"}
CURSOR_MODES = {"off": 0, "trail": 1, "fluid": 2, "lantern": 3, "own": 4, "ripple": 5, "resonance": 5, "wake": 5, "gravity": 6}

# --------------------------------------------------------------------------
# Shaders
# --------------------------------------------------------------------------
VS = """
out vec2 vUv;
void main(){
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  vUv = p;
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

FIELD_FS = r"""
uniform vec2  uGrid;
uniform vec4 uView;
uniform float uAspect;
uniform float uTime;
uniform float uQuiet;
uniform float uStorage;
uniform float uBpm;         // sincronizacao ritmica manual; 0 = desligada
uniform int   uCursor;       // 0 off, 1 trail, 2 fluid, 3 lantern, 4 own
uniform vec4  uTrail[24];    // x, y (espaco q), idade (s), valido
uniform vec3  uPtr;          // x, y (espaco q), ativo
uniform float uRadius;       // raio do cursor (espaco q)
uniform float uFade;         // decaimento por segundo
uniform sampler2D uWord;
in vec2 vUv;
out vec4 oColor;

float hash11(float p){ p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }
float hash21(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
vec2  hash22(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973)); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.xx + p3.yz) * p3.zy); }
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
             mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p){
  float s = 0.0, a = 0.5; mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
  for (int i = 0; i < 4; i++){ s += a * vnoise(p); p = m * p; a *= 0.5; }
  return s / 0.9375;
}

// Pulso curto no inicio de cada batida. Nao captura audio: usa apenas --bpm.
float beatPulse(float t){
  if (uBpm <= 0.0) return 0.0;
  float phase = fract(t * uBpm / 60.0);
  return exp(-phase * 9.0);
}

// Matriz Bayer ordenada 8x8 (64 niveis), indexada por celula.
float bayer8(vec2 cell){
  vec2 p = mod(floor(cell), 8.0);
  float rank = 0.0;
  float place = 16.0;
  for (int i = 0; i < 3; i++){
    vec2 bit = mod(floor(p / exp2(float(i))), 2.0);
    float v;
    if (bit.y < 0.5) v = bit.x < 0.5 ? 0.0 : 2.0;
    else              v = bit.x < 0.5 ? 3.0 : 1.0;
    rank += v * place;
    place *= 0.25;
  }
  return (rank + 0.5) / 64.0;
}

// rastro do cursor: 1 no cursor, some com a idade e a distancia
float wakeAt(vec2 q){
  float m = 0.0;
  for (int i = 0; i < 24; i++){
    vec4 p = uTrail[i];
    if (p.w < 0.5) continue;
    float d = length(q - p.xy);
    float a = exp(-p.z * uFade);
    float f = 1.0 - smoothstep(0.0, uRadius, d);
    m = max(m, a * f * f);
  }
  return m;
}
vec2 wakeGrad(vec2 q){
  float e = 1.5 / uGrid.y;
  return vec2(wakeAt(q + vec2(e, 0.0)) - wakeAt(q - vec2(e, 0.0)),
              wakeAt(q + vec2(0.0, e)) - wakeAt(q - vec2(0.0, e))) / (2.0 * e);
}

// Fluid: bounded, smooth radial waves; no brightness injection.
vec2 fluidWarp(vec2 q){
  float r = max(uRadius, 4.0 / uGrid.y);
  vec2 sum = vec2(0.0);
  float weights = 0.0;
  for (int i = 0; i < 24; i++){
    vec4 p = uTrail[i];
    if (p.w < 0.5) continue;
    vec2 delta = q - p.xy;
    float d = length(delta);
    float x = d / r;
    float age = p.z;
    float envelope = exp(-age * uFade) * (1.0 - smoothstep(0.0, 1.0, x));
    float wave = sin(6.2831853 * (x - age * 1.25));
    sum += delta / max(d, r * 0.25) * wave * envelope;
    weights += envelope;
  }
  return sum / max(1.0, weights) * min(r * 0.16, 0.012);
}

// ---------------------------------------------------------------- cenas
void sceneFluid(vec2 q, float t, out float T, out float A){
  vec2 w = q * 2.4;
  for (int i = 0; i < 4; i++){
    float fi = float(i);
    w += 0.55 * vec2(sin(w.y * 1.25 + t * 0.33 + fi * 1.7), sin(w.x * 1.05 - t * 0.27 + fi * 2.3));
  }
  float f = 0.5 + 0.5 * sin(w.x * 1.5 + w.y * 1.0 + t * 0.2);
  float g = 0.5 + 0.5 * sin(w.y * 2.2 - w.x * 0.7 - t * 0.15);
  float v = f * 0.7 + g * 0.3;
  T = smoothstep(0.30, 0.95, v);
  A = smoothstep(0.85, 1.0, v);
}


void sceneDrift(vec2 q, float t, out float T, out float A){
  float n = fbm(q * 1.8 + vec2(t * 0.05, -t * 0.03) + 2.5 * fbm(q * 0.9 - t * 0.02));
  T = smoothstep(0.40, 0.78, n);
  A = smoothstep(0.72, 0.92, n);
}

void sceneHalo(vec2 q, float t, out float T, out float A){
  float r = length(q);
  float ang = atan(q.y, q.x);
  float R = 0.30 + 0.025 * sin(t * 0.6) + 0.02 * sin(ang * 3.0 + t * 0.4) + 0.015 * sin(ang * 5.0 - t * 0.7);
  float d = (r - R) / 0.075;
  float n = fbm(vec2(ang * 1.6 + t * 0.15, r * 7.0 - t * 0.25));
  T = exp(-d * d) * (0.55 + 0.55 * n);
  float d2 = (r - R - 0.22) / 0.16;
  T += 0.16 * exp(-d2 * d2) * n;
  T *= smoothstep(0.10, 0.20, r);
  T = clamp(T, 0.0, 1.0);
  A = smoothstep(0.8, 1.0, T);
}

float causticFn(vec2 uv, float t){
  const float TAU = 6.28318530718;
  vec2 p = mod(uv * TAU, TAU) - 250.0;
  vec2 i = p;
  float c = 1.0;
  float inten = 0.005;
  for (int n = 0; n < 5; n++){
    float tt = t * (1.0 - (3.5 / float(n + 1)));
    i = p + vec2(cos(tt - i.x) + sin(tt + i.y), sin(tt - i.y) + cos(tt + i.x));
    float sx = max(abs(sin(i.x + tt)), 0.025) / inten;
    float cy = max(abs(cos(i.y + tt)), 0.025) / inten;
    float denom = max(length(vec2(p.x / sx, p.y / cy)), 1e-4);
    c += 1.0 / denom;
  }
  c /= 5.0;
  c = 1.17 - pow(c, 1.4);
  return pow(abs(c), 8.0);
}
void sceneCaustics(vec2 q, float t, out float T, out float A){
  float c = causticFn(q * 0.9 + 0.5, t * 0.5 + 23.0);
  T = clamp(c * 2.1, 0.0, 1.0);
  A = smoothstep(0.7, 1.0, T);
}

float terrain(vec2 p, float t){
  float f = fbm(p * 1.7 + vec2(t * 0.035, t * 0.02)) * 2.0;
  if (uCursor == 1 || uCursor == 2) f += 0.55 * wakeAt(p);   // o cursor levanta o terreno
  return f;
}
void sceneContour(vec2 q, float t, out float T, out float A){
  float e = 1.0 / uGrid.y;
  float f = terrain(q, t);
  float gx = (terrain(q + vec2(e, 0.0), t) - terrain(q - vec2(e, 0.0), t)) / (2.0 * e);
  float gy = (terrain(q + vec2(0.0, e), t) - terrain(q - vec2(0.0, e), t)) / (2.0 * e);
  float g = max(length(vec2(gx, gy)), 1e-3);
  float s = 0.20;
  float lv = floor(f / s + 0.5);
  float dist = abs(f - lv * s) / g;
  float I = clamp(1.0 - dist / (1.7 * e), 0.0, 1.0);
  bool idx = mod(lv, 5.0) < 0.5;
  T = I * (idx ? 1.0 : 0.62);
  A = idx ? I : 0.0;
}

void sceneRipple(vec2 q, float t, out float T, out float A){
  float v = 0.0;
  for (int i = 0; i < 6; i++){
    float fi = float(i);
    float P = 4.5 + hash11(fi * 3.1) * 3.0;
    float l = t / P + hash11(fi * 7.7);
    float k = floor(l);
    float age = fract(l) * P;
    vec2 c = (vec2(hash21(vec2(fi, k)), hash21(vec2(k, fi + 9.0))) - 0.5) * vec2(uAspect * 0.9, 0.9);
    float d = length(q - c);
    float r = age * 0.17;
    float a1 = (d - r) / 0.022, a2 = (d - r * 0.62) / 0.022;
    v += 1.5 * (exp(-a1 * a1) + 0.55 * exp(-a2 * a2)) * exp(-age * 0.45);
  }
  if (uCursor == 4){                                   // o ponteiro solta as proprias gotas
    for (int i = 0; i < 24; i++){
      vec4 p = uTrail[i];
      if (p.w < 0.5) continue;
      float a = (length(q - p.xy) - p.z * 0.2) / 0.02;
      v += 0.30 * exp(-a * a) * exp(-p.z * 1.3);
    }
  }
  T = clamp(v, 0.0, 1.0);
  A = smoothstep(0.7, 1.0, T);
}

void sceneMesh(vec2 q, float t, out float T, out float A){
  vec2 c0 = vec2(0.30 * uAspect * sin(t * 0.31), 0.30 * cos(t * 0.27));
  vec2 c1 = vec2(0.28 * uAspect * cos(t * 0.23 + 1.0), 0.28 * sin(t * 0.29 + 2.0));
  vec2 c2 = vec2(0.25 * uAspect * sin(t * 0.19 + 3.0), 0.32 * cos(t * 0.21 + 0.5));
  vec2 c3 = vec2(0.33 * uAspect * cos(t * 0.17 + 4.0), 0.22 * sin(t * 0.25 + 1.3));
  float v = 0.80 / (1.0 + pow(length(q - c0) / 0.26, 2.0))
          + 0.80 / (1.0 + pow(length(q - c1) / 0.30, 2.0))
          + 0.80 / (1.0 + pow(length(q - c2) / 0.24, 2.0))
          + 0.80 / (1.0 + pow(length(q - c3) / 0.32, 2.0));
  T = smoothstep(0.02, 1.15, v) * 0.95;
  A = smoothstep(0.85, 1.2, v);
}

void sceneInterference(vec2 q, float t, out float T, out float A){
  vec2 c1 = 0.22 * vec2(cos(t * 0.21), sin(t * 0.27)) - vec2(0.12, 0.0);
  vec2 c2 = 0.22 * vec2(cos(t * 0.25 + 2.0), sin(t * 0.19 + 1.0)) + vec2(0.12, 0.0);
  float v = 0.5 * (sin(length(q - c1) * 70.0) + sin(length(q - c2) * 70.0));
  T = smoothstep(0.05, 1.0, v);
  A = smoothstep(0.85, 1.0, v);
}

void sceneConstellation(vec2 q, float t, out float T, out float A){
  // Local lattice: bounded work per cell, independent of desktop aspect ratio.
  vec2 p = q * 4.0;
  vec2 base = floor(p);
  vec2 P[9];
  float v = 0.0, core = 0.0;
  float width = clamp(4.0 / max(uGrid.y, 1.0) * 0.65, 0.025, 0.16);
  for (int i = 0; i < 9; i++){
    vec2 id = base + vec2(float(i % 3 - 1), float(i / 3 - 1));
    float h = hash21(id);
    vec2 phase = vec2(h, hash21(id + vec2(17.0, 31.0))) * 6.2831853;
    P[i] = id + 0.5 + 0.38 * sin(phase + t * vec2(0.27, 0.21));
    float d = length(p - P[i]);
    float twinkle = 0.72 + 0.28 * sin(t * (0.6 + h) + phase.x);
    float star = (1.0 - smoothstep(width * 0.35, width * 1.7, d)) * twinkle;
    core = max(core, star);
    v = max(v, max(star, 0.24 * exp(-d*d / 0.035) * twinkle));
  }
  for (int i = 0; i < 9; i++){
    for (int j = i + 1; j < 9; j++){
      vec2 ab = P[j] - P[i];
      float l2 = dot(ab, ab);
      float reach = uStorage < 0.0 ? 1.2 : mix(0.35, 1.2, uStorage);
      if (l2 > reach*reach || l2 < 0.000001) continue;
      float h = clamp(dot(p-P[i], ab)/l2, 0.0, 1.0);
      float d = length(p-P[i]-ab*h);
      float fade = 1.0 - smoothstep(reach*0.458333, reach, sqrt(l2));
      v = max(v, 0.78 * fade * (1.0-smoothstep(width*0.2, width, d)));
    }
  }
  T = clamp(v, 0.0, 1.0);
  A = core;
}

void sceneCascade(vec2 q, vec2 cell, float t, out float T, out float A){
  T = 0.0; A = 0.0;
  float rows = uGrid.y;
  for (int l = 0; l < 3; l++){
    float fl = float(l);
    float col = floor(cell.x / (1.0 + (2.0 - fl) * 0.7));
    float h = hash21(vec2(col, fl * 13.0 + 1.0));
    if (h < 0.45) continue;
    float sp = mix(3.0, 9.0, hash21(vec2(col + 17.0, fl))) * (0.55 + 0.45 * fl);
    float len = rows * mix(0.18, 0.45, hash21(vec2(col, fl + 31.0)));
    float period = rows * 1.7;
    float pos = mod(t * sp + hash21(vec2(col, fl + 5.0)) * period - cell.y, period);
    if (pos < len){
      float k = 1.0 - pos / len;
      T = max(T, pow(k, 1.6) * (0.45 + 0.275 * fl));
      if (pos < 1.0) A = max(A, 0.6 + 0.2 * fl);
    }
  }
}


float veinField(vec2 p, float t){
  vec2 g = p * 5.0;
  vec2 ip = floor(g), fp = fract(g);
  float F1 = 8.0, F2 = 8.0;
  for (int y = -1; y <= 1; y++){
    for (int x = -1; x <= 1; x++){
      vec2 o = vec2(float(x), float(y));
      vec2 r = hash22(ip + o);
      r = 0.5 + 0.45 * sin(t * 0.25 + 6.2831 * r);
      vec2 d = o + r - fp;
      float dd = dot(d, d);
      if (dd < F1){ F2 = F1; F1 = dd; } else if (dd < F2){ F2 = dd; }
    }
  }
  return 1.0 - smoothstep(0.0, 0.10, sqrt(F2) - sqrt(F1));
}
void sceneCapillary(vec2 q, float t, out float T, out float A){
  float vein = veinField(q, t);
  float lit = 0.0;
  if (uCursor == 4){
    for (int i = 0; i < 24; i++){
      vec4 p = uTrail[i];
      if (p.w < 0.5) continue;
      float r = 0.07 + p.z * 0.30;
      float d = length(q - p.xy);
      lit = max(lit, exp(-p.z * 1.1) * (1.0 - smoothstep(r - 0.03, r + 0.10, d)));
    }
  }
  for (int i = 0; i < 2; i++){                                    // pulsos que correm pelas veias
    float fi = float(i);
    float P = 6.5 + 2.5 * hash11(fi + 2.0);
    float l = t / P + fi * 0.5;
    float k = floor(l), age = fract(l) * P;
    vec2 c = (vec2(hash21(vec2(k, fi)), hash21(vec2(fi + 3.0, k))) - 0.5) * vec2(uAspect * 0.8, 0.8);
    float r = 0.05 + age * 0.22;
    float d = length(q - c);
    lit = max(lit, exp(-age * 0.7) * exp(-pow((d - r) / 0.07, 2.0)));
  }
  T = clamp(vein * (0.24 + 0.95 * lit), 0.0, 1.0);
  A = vein * lit;
}



void sceneAurora(vec2 q, float t, out float T, out float A){
  // Cortinas boreais: cristas horizontais lentas com dobras verticais animadas.
  float x = q.x / max(uAspect, 0.001);
  float ridge = 0.10 + 0.15 * sin(x * 3.1 + t * 0.12)
              + 0.055 * sin(x * 7.2 - t * 0.10);
  float y = q.y - ridge;
  float curtain = exp(-pow(y / 0.34, 2.0));
  float fold1 = sin(x * 5.0 + t * 0.20 + sin(q.y * 5.0 - t * 0.17) * 1.1);
  float fold2 = sin(x * 8.4 - t * 0.15 + sin(q.y * 3.2 + t * 0.11) * 0.7);
  float bands = 0.5 + 0.5 * sin(fold1 * 1.8 + fold2 + q.y * 3.5);
  float n = fbm(vec2(x * 2.2 + t * 0.025, q.y * 3.8 - t * 0.035));
  float texture = smoothstep(0.16, 0.92, bands) * (0.58 + 0.62 * n);
  float lower = smoothstep(-0.48, -0.12, q.y);
  T = clamp(curtain * texture * lower, 0.0, 1.0);
  A = smoothstep(0.62, 0.98, T);
}

// Smooth, low-frequency terrain; avoid high-frequency FBM aliasing on glyph grid.
float topoHeight(vec2 q, float t){
  vec2 p = q * 2.0 + vec2(t * 0.025, -t * 0.018);
  vec2 w = vec2(vnoise(p * 0.85 + vec2(3.1, 1.7)),
                vnoise(p * 0.85 + vec2(-2.4, 5.2))) - 0.5;
  p += w * 1.15;
  return 0.68 * vnoise(p) + 0.24 * vnoise(p * 1.85 + 4.0)
       + 0.08 * vnoise(p * 3.1 - 2.0);
}
void sceneTopographic(vec2 q, vec2 cell, float t, out float T, out float A){
  float h = topoHeight(q, t);
  float z = h * 13.0;
  float nearest = floor(z + 0.5);
  // Derivative-based width keeps contours connected across adjacent cells.
  float width = clamp(fwidth(z), 0.045, 0.65);
  float major = 1.0 - step(0.5, mod(nearest, 4.0));
  float line = 1.0 - smoothstep(width * 0.30, width * (1.25 + major * 0.35), abs(z - nearest));
  // Ordered dithering affects the subtle fill only, never contour geometry.
  float level = floor(clamp(h, 0.0, 1.0) * 63.0 + bayer8(cell)) / 63.0;
  float fill = 0.09 + 0.30 * level + 0.07 * smoothstep(0.1, 0.9, fract(z));
  float pulse = beatPulse(t);
  T = clamp(max(fill, line * (0.78 + 0.20 * major)) + pulse * line * 0.06, 0.0, 1.0);
  A = line * (0.28 + 0.72 * major);
}

void sceneRibbon(vec2 q, float t, out float T, out float A){
  // Dobras fluidas: campo domain-warped com vincos finos como gravura ASCII.
  float pulse = beatPulse(t);
  vec2 p = q * vec2(3.0, 3.8);
  float n1 = fbm(p + vec2(t * 0.055, -t * 0.035));
  float n2 = fbm(p * 1.65 + vec2(4.7, -2.3) - t * 0.025);
  float flow = q.y * 5.5 + (n1 - 0.5) * 2.6 + sin(q.x * 4.1 + t * 0.12) * 0.34;
  flow += (n2 - 0.5) * 0.85;
  float fold = 0.5 + 0.5 * cos(flow * 5.2);
  float ribbon = smoothstep(0.15, 0.92, fold) * (0.58 + 0.42 * n2);
  float crease = 1.0 - smoothstep(0.025, 0.15, abs(fract(flow * 2.6) - 0.5));
  float etch = 0.5 + 0.5 * sin((p.x + p.y * 0.72) * 24.0 + n1 * 8.0);
  float engraving = crease * (0.5 + 0.5 * etch);
  T = clamp(0.08 + ribbon * 0.50 + engraving * 0.48 + pulse * (0.10 + crease * 0.16), 0.0, 1.0);
  A = clamp(engraving * 0.88 + ribbon * smoothstep(0.68, 0.96, etch) * 0.28 + pulse * crease * 0.20, 0.0, 1.0);
}


void sceneField(vec2 q, vec2 uvTop, float t, out float T, out float A){
  float flow = fbm(q * 2.2 + vec2(t * 0.08, -t * 0.05));
  float m = texture(uWord, uvTop).r;
  T = m * (0.45 + 0.55 * smoothstep(0.25, 0.8, flow)) + (1.0 - m) * 0.10 * smoothstep(0.45, 0.9, flow);
  A = m * smoothstep(0.7, 0.9, flow);
}

void main(){
  // vUv.y cresce para cima; o espaco do campo cresce para baixo (linha 0 = topo)
  vec2 localUv = vec2(vUv.x, 1.0 - vUv.y);
  vec2 uv = uView.xy + localUv * uView.zw;
  vec2 cell = floor(uv * uGrid);
  vec2 q = (uv - 0.5) * vec2(uAspect, 1.0);
  float t = uTime;
  float T = 0.0, A = 0.0;

  float W = 0.0;
  float cursorRing = 0.0;
  if (uCursor == 1) W = wakeAt(q);
  vec2 qs = q;
  if (uCursor == 2) qs += fluidWarp(q);
  if (uCursor == 5) {
    float radius = max(uRadius, 0.0001);
    vec2 displacement = vec2(0.0);
    for (int i = 0; i < 24; ++i) {
      vec4 p = uTrail[i];
      if (p.w <= 0.0) break;
      vec2 delta = q - p.xy;
      float r = length(delta);
      float age = p.z;
      float lifetime = clamp(0.55 / uFade * 3.0, 0.3, 3.0);
      float fade = 1.0 - smoothstep(0.0, lifetime, age);
      float d = r / radius - age * 5.0;
      if (abs(d) > 2.5 || fade <= 0.0) continue;
      float envelope = exp(-d*d*0.85) * fade * p.w;
      float wave = cos(d * 4.5) * envelope;
      displacement += delta / max(r, 0.0001) * wave * radius * 0.48;
      cursorRing += max(0.0, wave) * 0.38;
    }
    qs += clamp(displacement, vec2(-radius*1.4), vec2(radius*1.4));
    cursorRing = clamp(cursorRing, 0.0, 1.0);
  }

#if PRESET == 0
  sceneFluid(qs, t, T, A);
#elif PRESET == 1
  sceneDrift(qs, t, T, A);
#elif PRESET == 2
  sceneHalo(qs, t, T, A);
#elif PRESET == 3
  sceneCaustics(qs, t, T, A);
#elif PRESET == 4
  sceneContour(qs, t, T, A);
#elif PRESET == 5
  sceneRipple(qs, t, T, A);
#elif PRESET == 6
  sceneMesh(qs, t, T, A);
#elif PRESET == 7
  sceneInterference(qs, t, T, A);
#elif PRESET == 8
  sceneConstellation(qs, t, T, A);
#elif PRESET == 9
  sceneCascade(qs, cell, t, T, A);
#elif PRESET == 10
  sceneCapillary(qs, t, T, A);
#elif PRESET == 11
  sceneAurora(qs, t, T, A);
#elif PRESET == 12
  sceneTopographic(qs, cell, t, T, A);
#elif PRESET == 13
  sceneRibbon(qs, t, T, A);
#else
  sceneField(qs, localUv + (qs - q) / vec2(uAspect, 1.0), t, T, A);
#endif

  if (uCursor == 1){ T = max(T, W * 0.95); A = max(A, W * 0.85); }
  if (uCursor == 5){
    T = max(T, cursorRing * 0.75);
    A = max(A, cursorRing * 0.85);
  }
  if (uCursor == 3){
    float d = length(q - uPtr.xy) / (uRadius * 2.4);
    float L = exp(-d * d) * uPtr.z;
    T = T * (1.0 + 0.25 * L) + 0.10 * L;
    A = max(A, L * 0.6);
  }
  T *= mix(1.0, smoothstep(0.08, 0.40, length(q * vec2(0.75, 1.5))), uQuiet);
  oColor = vec4(clamp(T, 0.0, 1.0), clamp(A, 0.0, 1.0), 0.0, 1.0);
}
"""

DISPLAY_FS = r"""
uniform sampler2D uField;
uniform sampler2D uAtlas;
uniform vec2  uRes;       // pixels do framebuffer
uniform vec2  uCell;      // pixels por celula
uniform vec2  uGrid;
uniform int uFinish;
uniform sampler2D uBlueNoise;
uniform float uFinishIntensity;
uniform int uFinishMix;
uniform float uMixAmount;
uniform int uGradient;
uniform vec3 uStop0, uStop1, uStop2, uStop3, uStop4;
uniform int   uMark;      // 0 caractere, 1 ponto
uniform int   uTexture;   // 0 degrade, 1 letras
uniform int   uN;         // niveis do degrade
uniform int   uNL;        // letras
uniform vec3  uInk;
uniform vec3  uAccent;
uniform vec3  uBg;
uniform float uOpacity;
uniform float uGlow;
uniform vec3 uGravityPtr;
uniform float uGravityRadius, uGravityStrength, uGravityHorizon, uGravityRing;
in vec2 vUv;
out vec4 oColor;

float hash21(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }

uniform int uStopCount;
uniform vec3 uStop5;
uniform vec3 uStop6;
vec3 gradientInk(float t){
  float x = clamp(t, 0.0, 1.0)*float(uStopCount-1);
  if(x < 1.0) return mix(uStop0,uStop1,x);
  if(x < 2.0) return mix(uStop1,uStop2,x-1.0);
  if(x < 3.0 || uStopCount == 4) return mix(uStop2,uStop3,clamp(x-2.0,0.0,1.0));
  if(x < 4.0 || uStopCount == 5) return mix(uStop3,uStop4,clamp(x-3.0,0.0,1.0));
  if(x < 5.0 || uStopCount == 6) return mix(uStop4,uStop5,clamp(x-4.0,0.0,1.0));
  return mix(uStop5,uStop6,clamp(x-5.0,0.0,1.0));
}
float bayer4(ivec2 p){
  int x=p.x & 3, y=p.y & 3;
  int a=((x & 1) ^ (y & 1))*2+(y & 1);
  int b=(((x >> 1) & 1) ^ ((y >> 1) & 1))*2+((y >> 1) & 1);
  return (float(a*4+b)+0.5)/16.0;
}
void main(){
  vec2 p = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y);          // pixels, topo = 0
  float ring = 0.0;
  vec2 originalP = p;
  if (uGravityPtr.z > 0.0) {
    vec2 delta = p - uGravityPtr.xy;
    float radius = max(uGravityRadius, 1.0);
    float r = length(delta) / radius;
    float h = uGravityHorizon;
    float edge = max(1.5 / radius, 0.008);
    float falloff = 1.0 - smoothstep(h, 1.0, r);
    float bend = uGravityStrength * 0.32 * falloff * falloff / max(r + h, 0.15);
    p += delta * bend * uGravityPtr.z;
    // Inverse radial sampling compresses the actual ASCII content, not a black mask.
    float core = 1.0 - smoothstep(0.0, h, r);
    float compression = 1.0 + 12.0 * h * core * core * uGravityPtr.z;
    p += delta * (compression - 1.0);
    float band = (r-h-edge*2.0) / max(0.045, edge);
    ring = exp(-band*band) * uGravityRing * uGravityPtr.z;
  }
  vec2 gridPx = uGrid * uCell;
  if (uGravityPtr.z > 0.0 && (ring > 0.0 || any(notEqual(p, originalP)))) p = clamp(p, vec2(0.0), max(vec2(0.0), gridPx - vec2(0.01)));
  vec3 col = uBg;
  if (p.x < gridPx.x && p.y < gridPx.y){
    ivec2 c = ivec2(floor(p / uCell));
    vec4 f = texelFetch(uField, ivec2(c.x, int(uGrid.y) - 1 - c.y), 0);
    float tone = f.r;
    vec3 ink = mix(uInk, uAccent, f.g);
    float gt = texture(uField, vec2(p.x / gridPx.x, 1.0 - p.y / gridPx.y)).r;   // tom suavizado -> glow
    if(uGradient == 1) ink = gradientInk(tone);
    col += ink * pow(gt, 1.6) * uGlow;

    ivec2 cs = ivec2(uCell);
    ivec2 lp = clamp(ivec2(floor(p - vec2(c) * uCell)), ivec2(0), cs - 1);
    float cov = 0.0, al = 1.0;
    if (uFinish == 7 || (uFinish == 0 && uMark == 1)){
      vec2 d = (vec2(lp) + 0.5) - 0.5 * uCell;
      float rad = 0.5 * min(uCell.x, uCell.y) * sqrt(tone) * 0.95;
      cov = 1.0 - smoothstep(rad - 0.7, rad + 0.7, length(d));
      if (tone < 0.04) cov = 0.0;
    } else if (uFinish == 1 || uFinish == 5){
      cov = gt;
      if(uFinish == 5 && uGradient == 1) ink = gradientInk(gt);
    } else if (uFinish == 4){
      cov = clamp(gt + (hash21(floor(p))-0.5)*0.35,0.0,1.0);
    } else if (uFinish == 6){
      cov = step(bayer4(ivec2(p)),gt);
    } else if (uFinish == 8){
      cov = step((texelFetch(uBlueNoise, ivec2(p) & ivec2(127), 0).r*255.0+0.5)/256.0, gt);
    } else if (uTexture == 1){
      int li = int(floor(hash21(vec2(c)) * float(uNL)));
      li = clamp(li, 0, uNL - 1);
      cov = texelFetch(uAtlas, ivec2(li * cs.x + lp.x, cs.y + lp.y), 0).r;
      al = pow(tone, 0.8);
      if (tone < 0.04) cov = 0.0;
    } else {
      int idx = int(floor(tone * float(uN - 1) + 0.5));
      if (idx > 0) cov = texelFetch(uAtlas, ivec2(idx * cs.x + lp.x, lp.y), 0).r;
      al = 0.5 + 0.5 * tone;
    }
    if(uFinish == 3) cov = max(cov * al, gt * 0.35);
    float coverage = cov * (uFinish == 3 ? 1.0 : al);
    if (uFinish != 0) coverage = mix(gt, coverage, uFinishIntensity);
    if (uFinishMix != 0 && uMixAmount > 0.0) {
      float overlay = uFinishMix == 1 ? step(bayer4(ivec2(p)), gt) :
        step((texelFetch(uBlueNoise, ivec2(p) & ivec2(127), 0).r*255.0+0.5)/256.0, gt);
      coverage = mix(coverage, overlay, uMixAmount);
    }
    col = mix(col, ink, clamp(coverage * uOpacity, 0.0, 1.0));
  }
  if (uGravityPtr.z > 0.0) {
    vec3 ringInk = uGradient == 1 ? gradientInk(0.85) : uAccent;
    col = mix(col, ringInk, ring * 0.8 * uOpacity);
  }
  oColor = vec4(col, 1.0);
}
"""


def shader_header(es):
    return ("#version 300 es\nprecision highp float;\nprecision highp int;\nprecision highp sampler2D;\n"
            if es else "#version 330 core\n")


# --------------------------------------------------------------------------
# Atlas de glifos
# --------------------------------------------------------------------------
def is_wide(text):
    return any(unicodedata.east_asian_width(c) in ("W", "F") for c in text)


def build_atlas(ramp, letters, cw, ch, glyph_fn):
    """Atlas R8: linha 0 = degrade, linha 1 = letras. glyph_fn(char) -> bytes de cw*ch (cobertura 0..255)."""
    n = max(len(ramp), len(letters))
    width, height = n * cw, 2 * ch
    buf = bytearray(width * height)
    glyphs = {}
    for row, text in enumerate((ramp, letters)):
        for i, c in enumerate(text):
            if c == " ":
                continue
            if c not in glyphs:
                glyphs[c] = glyph_fn(c)
            g = glyphs[c]
            for y in range(ch):
                start = (row * ch + y) * width + i * cw
                buf[start:start + cw] = g[y * cw:(y + 1) * cw]
    return bytes(buf), width, height


# --------------------------------------------------------------------------
# Renderer
# --------------------------------------------------------------------------
def hex_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


class GLRenderer:
    def __init__(self, cfg, es=False):
        """cfg: dict com preset, cursor, charset, mark, texture, ink, accent, bg, glow, opacity,
        speed, quiet, radius_px, fade, word."""
        self.cfg = cfg
        self.es = es
        self.gl = GL()
        self.ready = False
        self.trail_buffer = (c_float * 96)()
        self.view = None
        self._locs = {}
        self._uniform_values = {}
        self._trail_active = None
        self._field_static = self._display_static = None
        self._framebuffer_binding = c_int()
        self.field_prog = self.disp_prog = 0
        self.atlas_tex = self.word_tex = self.field_tex = self.noise_tex = 0
        self.fbo = self.vao = 0

    # ---- util ----
    def _loc(self, prog, name):
        key = (prog, name)
        v = self._locs.get(key)
        if v is None:
            v = self._locs[key] = self.gl.glGetUniformLocation(prog, name.encode())
        return v

    def _uniform(self, setter, prog, name, *values):
        # Uniform values persist until the program is relinked or deleted.
        key = (prog, name)
        if self._uniform_values.get(key) == values:
            return
        loc = self._loc(prog, name)
        if loc >= 0:
            getattr(self.gl, setter)(loc, *values)
        self._uniform_values[key] = values

    def _tex(self, w, h, fmt_internal, fmt, data, linear):
        gl = self.gl
        t = C.c_uint()
        gl.glGenTextures(1, byref(t))
        gl.glBindTexture(GL_TEXTURE_2D, t.value)
        f = GL_LINEAR if linear else GL_NEAREST
        gl.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, f)
        gl.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, f)
        gl.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        gl.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)
        gl.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        buf = C.c_char_p(data) if data is not None else None
        gl.glTexImage2D(GL_TEXTURE_2D, 0, fmt_internal, w, h, 0, fmt, GL_UNSIGNED_BYTE,
                        C.cast(buf, C.c_void_p) if buf is not None else None)
        return t.value

    # ---- setup ----
    def setup(self, w_px, h_px, cw, ch, glyph_fn, word_fn=None, atlas_data=None):
        """w_px/h_px: framebuffer; cw/ch: celula em px (int); glyph_fn: char -> bytes cw*ch;
        word_fn(cols, rows) -> bytes (R8, topo primeiro) para o preset 'field'."""
        gl, cfg = self.gl, self.cfg
        # setup pode ser repetido depois de uma falha parcial; libera ids anteriores.
        release_renderer(self)
        self._locs.clear()
        self.ready = False
        self.w_px, self.h_px, self.cw, self.ch = w_px, h_px, cw, ch
        self.cols, self.rows = max(1, w_px // cw), max(1, h_px // ch)
        hdr = shader_header(self.es)
        preset = PRESETS.index(cfg["preset"])
        self.field_prog = gl.compile_program(hdr + VS, hdr + "#define PRESET %d\n" % preset + FIELD_FS)
        self.disp_prog = gl.compile_program(hdr + VS, hdr + DISPLAY_FS)

        self.ramp = cfg["charset"]
        self.letters = LETTERS
        atlas, aw, ah = atlas_data if atlas_data is not None else build_atlas(self.ramp, self.letters, cw, ch, glyph_fn)
        self.atlas_tex = self._tex(aw, ah, GL_R8, GL_RED, atlas, False)

        word = word_fn(self.cols, self.rows) if (word_fn and cfg["preset"] == "field") else b"\0"
        ww, wh = (self.cols, self.rows) if word_fn and cfg["preset"] == "field" else (1, 1)
        self.word_tex = self._tex(ww, wh, GL_R8, GL_RED, word, True)

        self.noise_tex = self._tex(128, 128, GL_R8, GL_RED, BLUE_NOISE_R8, False)
        self.field_tex = self._tex(self.cols, self.rows, GL_RGBA8, GL_RGBA, None, True)
        fbo = C.c_uint()
        gl.glGenFramebuffers(1, byref(fbo))
        self.fbo = fbo.value
        prev = c_int()
        gl.glGetIntegerv(GL_FRAMEBUFFER_BINDING, byref(prev))
        gl.glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)
        gl.glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, self.field_tex, 0)
        status = gl.glCheckFramebufferStatus(GL_FRAMEBUFFER)
        gl.glBindFramebuffer(GL_FRAMEBUFFER, prev.value)
        if status != GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError("incomplete field framebuffer (0x%x)" % status)
        vao = C.c_uint()
        gl.glGenVertexArrays(1, byref(vao))
        self.vao = vao.value
        self.ready = True

    # ---- quadro ----
    def render(self, t, trail, ptr, w_logical, h_logical):
        """t: segundos; trail: lista de (x_px, y_px, idade) em px logicos (topo=0);
        ptr: (x_px, y_px) ou None."""
        gl, cfg = self.gl, self.cfg
        if not self.ready:
            return
        prev = self._framebuffer_binding
        gl.glGetIntegerv(GL_FRAMEBUFFER_BINDING, byref(prev))
        for cap in (GL_BLEND, GL_DEPTH_TEST, GL_SCISSOR_TEST, GL_CULL_FACE):
            gl.glDisable(cap)
        gl.glBindVertexArray(self.vao)

        ox, oy, total_w, total_h = self.view or (0, 0, w_logical, h_logical)
        aspect = total_w / float(total_h)
        arr = self.trail_buffer
        if trail or self._trail_active is not False:
            C.memset(arr, 0, C.sizeof(arr))
            for i, point in enumerate(trail[:24]):
                x, y, age = point[:3]
                strength = point[3] if len(point) > 3 else 1.0
                arr[i * 4:i * 4 + 4] = (((x + ox) / total_w - 0.5) * aspect, (y + oy) / total_h - 0.5, age, strength)
        px, py, pon = 0.0, 0.0, 0.0
        if ptr is not None:
            px, py, pon = ((ptr[0] + ox) / total_w - 0.5) * aspect, (ptr[1] + oy) / total_h - 0.5, 1.0

        # passe 1: campo
        gl.glBindFramebuffer(GL_FRAMEBUFFER, self.fbo)
        gl.glViewport(0, 0, self.cols, self.rows)
        p = self.field_prog
        gl.glUseProgram(p)
        field_key = (ox, oy, total_w, total_h, w_logical, h_logical, cfg["quiet"], cfg["bpm"], cfg["cursor"], cfg["radius_px"], cfg["fade"])
        if field_key != self._field_static:
            self._uniform("glUniform2f", p, "uGrid", self.cols * total_w / w_logical, self.rows * total_h / h_logical)
            self._uniform("glUniform4f", p, "uView", ox / total_w, oy / total_h, w_logical / total_w, h_logical / total_h)
            self._uniform("glUniform1f", p, "uAspect", aspect)
            self._uniform("glUniform1f", p, "uQuiet", cfg["quiet"])
            self._uniform("glUniform1f", p, "uBpm", cfg["bpm"])
            self._uniform("glUniform1i", p, "uCursor", cfg["cursor"])
            self._uniform("glUniform1f", p, "uRadius", cfg["radius_px"] / float(total_h))
            self._uniform("glUniform1f", p, "uFade", cfg["fade"])
            self._uniform("glUniform1i", p, "uWord", 2)
            self._field_static = field_key
        self._uniform("glUniform1f", p, "uTime", t * cfg["speed"])
        self._uniform("glUniform1f", p, "uStorage", cfg.get("storage_level", -1.0))
        if trail or self._trail_active is not False:
            loc = self._loc(p, "uTrail")
            if loc >= 0:
                gl.glUniform4fv(loc, 24, arr)
            self._trail_active = bool(trail)
        self._uniform("glUniform3f", p, "uPtr", px, py, pon)
        gl.glActiveTexture(GL_TEXTURE2)
        gl.glBindTexture(GL_TEXTURE_2D, self.word_tex)
        gl.glDrawArrays(GL_TRIANGLES, 0, 3)

        # passe 2: caracteres
        gl.glBindFramebuffer(GL_FRAMEBUFFER, prev.value)
        gl.glViewport(0, 0, self.w_px, self.h_px)
        d = self.disp_prog
        gl.glUseProgram(d)
        gl.glActiveTexture(GL_TEXTURE0)
        gl.glBindTexture(GL_TEXTURE_2D, self.field_tex)
        gl.glActiveTexture(GL_TEXTURE1)
        gl.glBindTexture(GL_TEXTURE_2D, self.atlas_tex)
        gl.glActiveTexture(GL_TEXTURE2)
        gl.glBindTexture(GL_TEXTURE_2D, self.noise_tex)
        gravity_on = cfg["cursor"] == 6 and ptr is not None
        if gravity_on:
            target = (ptr[0] + ox, ptr[1] + oy)
            old = getattr(self, "_gravity_position", None)
            last = getattr(self, "_gravity_time", t)
            tau = cfg["gravity_smoothness"]
            alpha = 1.0 if old is None or tau <= 0 else 1.0 - math.exp(-max(0.0, t-last)/tau)
            self._gravity_position = target if old is None else tuple(a+(b-a)*alpha for a,b in zip(old,target))
            self._gravity_time = t
            gx, gy = self._gravity_position
            self._uniform("glUniform3f", d, "uGravityPtr", (gx-ox)*self.w_px/w_logical, (gy-oy)*self.h_px/h_logical, 1.0)
            self._uniform("glUniform1f", d, "uGravityRadius", cfg["radius_px"]*self.h_px/h_logical)
            for key, uniform in (("gravity_strength","uGravityStrength"),("gravity_horizon","uGravityHorizon"),("gravity_ring","uGravityRing")):
                self._uniform("glUniform1f", d, uniform, cfg[key])
        else:
            self._gravity_position = None
            self._uniform("glUniform3f", d, "uGravityPtr", 0.0, 0.0, 0.0)
        display_key = (cfg["finish_intensity"], cfg["finish_mix"], cfg["mix_amount"], cfg["finish"], cfg["gradient"], cfg["mark"], cfg["texture"], cfg["ink"], cfg["accent"], cfg["bg"], cfg["opacity"], cfg["glow"])
        if display_key != self._display_static:
            self._uniform("glUniform1i", d, "uBlueNoise", 2)
            self._uniform("glUniform1f", d, "uFinishIntensity", cfg["finish_intensity"])
            self._uniform("glUniform1i", d, "uFinishMix", ("off", "bayer", "blue-noise").index(cfg["finish_mix"]))
            self._uniform("glUniform1f", d, "uMixAmount", cfg["mix_amount"])
            self._uniform("glUniform1i", d, "uField", 0)
            self._uniform("glUniform1i", d, "uAtlas", 1)
            self._uniform("glUniform2f", d, "uRes", float(self.w_px), float(self.h_px))
            self._uniform("glUniform2f", d, "uCell", float(self.cw), float(self.ch))
            self._uniform("glUniform2f", d, "uGrid", float(self.cols), float(self.rows))
            self._uniform("glUniform1i", d, "uFinish", FINISHES.index(cfg["finish"]))
            self._uniform("glUniform1i", d, "uGradient", int(cfg["gradient"] is not None))
            if cfg["gradient"] is not None:
                self._uniform("glUniform1i", d, "uStopCount", len(cfg["gradient"]))
                for i, color in enumerate(cfg["gradient"]):
                    self._uniform("glUniform3f", d, "uStop" + str(i), *color)
            self._uniform("glUniform1i", d, "uMark", 1 if cfg["mark"] == "dot" else 0)
            self._uniform("glUniform1i", d, "uTexture", 1 if cfg["texture"] == "letters" else 0)
            self._uniform("glUniform1i", d, "uN", len(self.ramp))
            self._uniform("glUniform1i", d, "uNL", len(self.letters))
            self._uniform("glUniform3f", d, "uInk", *cfg["ink"])
            self._uniform("glUniform3f", d, "uAccent", *cfg["accent"])
            self._uniform("glUniform3f", d, "uBg", *cfg["bg"])
            self._uniform("glUniform1f", d, "uOpacity", cfg["opacity"])
            self._uniform("glUniform1f", d, "uGlow", cfg["glow"])
            self._display_static = display_key
        gl.glDrawArrays(GL_TRIANGLES, 0, 3)
        if cfg.get("debug"):
            err = gl.glGetError()
            if err and err != getattr(self, "_last_err", 0):
                print(f"[gpu] erro OpenGL 0x{err:x} no fundo '{cfg['preset']}'", file=sys.stderr)
            self._last_err = err



def release_renderer(r):
    """Libera recursos GPU mesmo quando setup() failed no meio da inicializacao."""
    if r is None or not hasattr(r, "gl"):
        return
    gl = r.gl
    textures = [int(getattr(r, name, 0) or 0)
                for name in ("atlas_tex", "word_tex", "field_tex", "noise_tex")]
    textures = [x for x in textures if x]
    if textures:
        arr = (c_uint * len(textures))(*textures)
        gl.glDeleteTextures(len(textures), arr)
    for attr, fn in (("fbo", gl.glDeleteFramebuffers), ("vao", gl.glDeleteVertexArrays)):
        value = int(getattr(r, attr, 0) or 0)
        if value:
            fn(1, byref(c_uint(value)))
        setattr(r, attr, 0)
    for attr in ("field_prog", "disp_prog"):
        value = int(getattr(r, attr, 0) or 0)
        if value:
            gl.glDeleteProgram(value)
        setattr(r, attr, 0)
    r.atlas_tex = r.word_tex = r.field_tex = r.noise_tex = 0
    r._locs.clear()
    r._uniform_values.clear()
    r._trail_active = None
    r._field_static = r._display_static = None
    r.ready = False


@lru_cache(maxsize=4)
def cached_atlas(font, size_px, cw, ch, ramp, letters):
    return build_atlas(ramp, letters, cw, ch, make_atlas_glyph_fn(font, size_px, cw, ch))


def make_atlas_glyph_fn(font, size_px, cw, ch):
    """char -> bytes (cw*ch, cobertura 0..255). Pango (com fallback de fonte p/ kanji, braille...)
    e, se faltar, a API simples do Cairo."""
    import cairo
    pango = None
    try:
        import gi
        gi.require_version("Pango", "1.0")
        gi.require_version("PangoCairo", "1.0")
        from gi.repository import Pango, PangoCairo
        desc = Pango.FontDescription()
        desc.set_family(font)
        desc.set_absolute_size(size_px * Pango.SCALE)
        pango = (Pango, PangoCairo, desc)
    except Exception:
        pango = None

    def tight(surf):
        surf.flush()
        data, stride = surf.get_data(), surf.get_stride()
        return b"".join(bytes(data[y * stride:y * stride + cw]) for y in range(ch))

    def via_pango(c):
        Pango, PangoCairo, desc = pango
        surf = cairo.ImageSurface(cairo.FORMAT_A8, cw, ch)
        ctx = cairo.Context(surf)
        ctx.set_source_rgba(0, 0, 0, 1)
        layout = PangoCairo.create_layout(ctx)
        layout.set_font_description(desc)
        layout.set_text(c, -1)
        _ink, logical = layout.get_pixel_extents()
        lw = max(1, logical.width)
        sx = min(1.0, cw / float(lw))                      # glifo largo demais: comprime p/ caber
        ctx.translate((cw - lw * sx) / 2.0 - logical.x * sx, (ch - logical.height) / 2.0 - logical.y)
        ctx.scale(sx, 1.0)
        PangoCairo.show_layout(ctx, layout)
        return tight(surf)

    def via_toy(c):
        surf = cairo.ImageSurface(cairo.FORMAT_A8, cw, ch)
        ctx = cairo.Context(surf)
        ctx.set_source_rgba(0, 0, 0, 1)
        ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(size_px)
        fe = ctx.font_extents()
        te = ctx.text_extents(c)
        ctx.move_to((cw - te.x_advance) / 2.0, (ch - (fe[0] + fe[1])) / 2.0 + fe[0])
        ctx.show_text(c)
        return tight(surf)

    state = {"pango": pango is not None}

    def glyph(c):
        if state["pango"]:
            try:
                out = via_pango(c)
                if len(out) == cw * ch:
                    return out
            except Exception as e:  # noqa: BLE001
                print(f"warning: Pango failed ({e}); using the basic Cairo API", file=sys.stderr)
                state["pango"] = False
        try:
            out = via_toy(c)
            if len(out) == cw * ch:
                return out
        except Exception:  # noqa: BLE001
            pass
        return bytes(cw * ch)

    return glyph


def make_word_fn(font, word, cw, ch):
    """Mascara (cols x rows, R8, topo primeiro) com a palavra centralizada, p/ o fundo 'field'."""
    import cairo

    def fn(cols, rows):
        surf = cairo.ImageSurface(cairo.FORMAT_A8, cols, rows)
        ctx = cairo.Context(surf)
        ctx.scale(1.0 / cw, 1.0 / ch)                      # desenhar em pixels, gravar por celula
        ctx.set_source_rgba(0, 0, 0, 1)
        W, H = cols * cw, rows * ch
        ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        size = H * 0.55
        ctx.set_font_size(size)
        te = ctx.text_extents(word)
        if te.width > W * 0.82:
            size *= W * 0.82 / te.width
            ctx.set_font_size(size)
            te = ctx.text_extents(word)
        ctx.move_to((W - te.width) / 2.0 - te.x_bearing, (H - te.height) / 2.0 - te.y_bearing)
        ctx.show_text(word)
        surf.flush()
        data, stride = surf.get_data(), surf.get_stride()
        return b"".join(bytes(data[y * stride:y * stride + cols]) for y in range(rows))

    return fn


class TrailHistory:
    """Pontos recentes do mouse (px logicos, topo=0), espacados por distancia."""

    def __init__(self, spacing_px, max_age):
        self.spacing, self.max_age = max(2.0, spacing_px), max_age
        self.pts, self.last = [], None

    def update(self, pos, now):
        if pos is not None:
            if self.last is None:
                self.pts.append((pos[0], pos[1], now))
            else:
                dx, dy = pos[0] - self.last[0], pos[1] - self.last[1]
                dist = math.hypot(dx, dy)
                if dist >= self.spacing:
                    steps = min(24, int(dist / self.spacing))
                    for i in range(1, steps + 1):
                        f = i / steps
                        self.pts.append((self.last[0] + dx * f, self.last[1] + dy * f, now))
                else:
                    return
            self.last = pos
        else:
            self.last = None
        self.pts = [p for p in self.pts if now - p[2] < self.max_age][-24:]

    def prune(self, now):
        self.pts = [p for p in self.pts if now - p[2] < self.max_age][-24:]

    def snapshot(self, now):
        return [(x, y, now - t) for (x, y, t) in reversed(self.pts)][:24]


class WakeHistory:
    def __init__(self):
        self.points = []
        self.last = None
        self.last_emit = -1e9

    def update(self, pos, now, radius):
        self.points = [p for p in self.points if now-p[2] < 3.0][-24:]
        if pos is None:
            self.last = None
            return
        if self.last is None:
            self.last = (*pos, now)
            return
        x, y, t = self.last
        distance = math.hypot(pos[0]-x, pos[1]-y)
        if distance >= max(4.0, radius*0.28) and now-self.last_emit >= 0.085:
            speed = distance / max(0.016, now-t)
            strength = min(1.0, 0.25 + speed/1000.0)
            self.points.append((*pos, now, strength))
            self.points = self.points[-24:]
            self.last_emit = now
            self.last = (*pos, now)
        elif distance < 1.0:
            self.last = (*pos, now)

    def snapshot(self, now, ox=0, oy=0):
        return [(x-ox, y-oy, now-t, strength) for x,y,t,strength in reversed(self.points) if now-t < 3.0]


def pick_cursor(args):
    if args.cursor == "off" or not args.trail:
        return 0
    if args.cursor == "auto":
        if args.effect in OWN_CURSOR:
            return CURSOR_MODES["own"]
        return {"contour": 1, "fluid": 2}.get(args.effect, 1)
    return CURSOR_MODES[args.cursor]


def storage_usage(mode, selected="/"):
    """Capacity-weighted usage of mounted local filesystems, or None."""
    if mode in ("system", "selected"):
        path = "/" if mode == "system" else selected
        try:
            if not os.path.ismount(path) and path != "/":
                # Btrfs subvolume mounts may not satisfy ismount().
                if path not in [m[1] for m in local_storage_mounts()]:
                    return None
            st = os.statvfs(path)
            return (st.f_blocks - st.f_bfree) / st.f_blocks if st.f_blocks else None
        except OSError:
            return None
    total = used = 0
    seen = set()
    for device, path in local_storage_mounts():
        try:
            st = os.statvfs(path)
            key = (device, st.f_fsid)
            if key in seen or not st.f_blocks:
                continue
            seen.add(key)
            total += st.f_blocks * st.f_frsize
            used += (st.f_blocks - st.f_bfree) * st.f_frsize
        except OSError:
            continue
    return used / total if total else None


def local_storage_mounts():
    import re
    result = []
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as f:
            for line in f:
                left, right = line.rstrip().split(" - ", 1)
                fields, fs = left.split(), right.split()
                decode = lambda x: re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), x)
                path, source = decode(fields[4]), decode(fs[1])
                if not source.startswith("/dev/") or fs[0] in ("vfat", "msdos", "squashfs", "iso9660"):
                    continue
                if path.startswith(("/boot", "/run/", "/media/")):
                    continue
                device = os.path.realpath(source)
                if device.startswith("/dev/loop"):
                    continue
                sysdev = os.path.realpath("/sys/dev/block/" + fields[2])
                if any(os.path.isfile(os.path.join(d, "removable")) and storage_device_removable(d) for d in (sysdev, os.path.dirname(sysdev))):
                    continue
                result.append((device, path))
    except (OSError, ValueError, IndexError):
        pass
    return result


def storage_device_removable(path):
    try:
        with open(os.path.join(path, "removable")) as f:
            return f.read().strip() == "1"
    except OSError:
        return False


def make_gl_cfg(args):
    return dict(
        preset=args.effect, cursor=pick_cursor(args),
        charset=args.charset_gl, mark=args.mark, texture=args.texture,
        finish=args.finish, gradient=args.gradient_rgb,
        finish_intensity=args.finish_intensity, finish_mix=args.finish_mix, mix_amount=args.mix_amount,
        ink=args.rgb, accent=args.accent_rgb, bg=args.bg_rgb,
        glow=0.8 * args.glow, opacity=max(0.0, min(1.0, args.opacity)),
        speed=args.speed, bpm=max(0.0, min(300.0, args.bpm)), quiet=max(0.0, min(1.0, args.quiet)),
        radius_px=args.trail_radius, fade=1.0 / max(0.05, args.trail_fade) * 0.55, word=args.word,
        gravity_strength=args.gravity_strength,
        gravity_horizon=args.gravity_horizon,
        gravity_ring=args.gravity_ring,
        gravity_smoothness=args.gravity_smoothness,
        debug=args.stats)


def run_gtk_gl(args):
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gtk, Gdk, GLib
    import cairo

    layer = None
    try:
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell as layer
        if not layer.is_supported():
            layer = None
    except (ValueError, ImportError):
        layer = None
    if args.no_layer:
        layer = None

    display = Gdk.Display.get_default()
    warn_layer_support(layer, display, args)
    pointer = make_pointer(args, display)
    warn_pointer_fallback(pointer, display, args)
    use_events = isinstance(pointer, EventsPointer)
    cfg = make_gl_cfg(args)
    storage = {"key": None, "target": -1.0, "level": -1.0, "next": 0.0, "worker": None, "last": time.monotonic()}

    def update_storage():
        now = time.monotonic()
        key = (args.storage_mode, args.storage_path, args.storage_interval) if cfg["preset"] == "constellation" else ("static", "", 30)
        if key != storage["key"]:
            storage.update(key=key, target=-1.0, level=-1.0, next=0.0)
        if key[0] == "static":
            cfg["storage_level"] = -1.0
            storage["last"] = now
            return True
        worker = storage["worker"]
        if key[0] != "static" and now >= storage["next"] and (worker is None or not worker.is_alive()):
            storage["next"] = now + key[2]
            def sample():
                result = storage_usage(key[0], key[1])
                def publish():
                    if storage["key"] == key:
                        storage["target"] = -1.0 if result is None else max(0.0, min(1.0, result))
                    return False
                GLib.idle_add(publish)
            storage["worker"] = threading.Thread(target=sample, daemon=True)
            storage["worker"].start()
        dt = now - storage["last"]
        storage["last"] = now
        target = storage["target"]
        if target < 0 or storage["level"] < 0:
            storage["level"] = target
        else:
            storage["level"] += (target - storage["level"]) * (1 - math.exp(-dt / 2))
        cfg["storage_level"] = storage["level"]
        return True

    GLib.timeout_add(100, update_storage)
    min_dt = 0.75 / max(1.0, args.fps)
    shared = {"t": 0.0, "pos": None}
    epoch = time.monotonic()
    resonance = WakeHistory()
    geos = [display.get_monitor(i).get_geometry() for i in range(display.get_n_monitors())]
    left = min(g.x for g in geos); top = min(g.y for g in geos)
    total_w = max(g.x + g.width for g in geos) - left
    total_h = max(g.y + g.height for g in geos) - top
    failed = {"msg": None}
    live = {"prev": None}

    def poll_pointer(now):
        if pointer is None or not pointer.global_pos:
            return None
        if now - shared["t"] >= 0.004:
            shared["pos"] = pointer.poll()
            shared["t"] = now
        return shared["pos"]

    class GLWall(Gtk.Window):
        def __init__(self, monitor, geo):
            super().__init__(type=Gtk.WindowType.TOPLEVEL)
            self.geo = geo
            self.monitor_name = (monitor.get_model() or "Display") + f" ({geo.x}, {geo.y})"
            self.set_title("asciiwall")
            self.set_decorated(False)
            self.set_app_paintable(True)
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_accept_focus(False)
            self.set_can_focus(False)
            if layer:
                layer.init_for_window(self)
                layer.set_layer(self, layer.Layer.BACKGROUND)
                layer.set_monitor(self, monitor)
                for edge in (layer.Edge.TOP, layer.Edge.BOTTOM, layer.Edge.LEFT, layer.Edge.RIGHT):
                    layer.set_anchor(self, edge, True)
                layer.set_exclusive_zone(self, -1)
                layer.set_namespace(self, "asciiwall")
                if hasattr(layer, "set_keyboard_mode"):
                    layer.set_keyboard_mode(self, layer.KeyboardMode.NONE)
                else:
                    layer.set_keyboard_interactivity(self, False)
            else:
                self.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
                self.set_default_size(geo.width, geo.height)
                self.move(geo.x, geo.y)
                self.stick()
                self.set_keep_below(True)

            self.area = Gtk.GLArea()
            self.area.set_auto_render(False)
            self.area.set_has_alpha(False)
            self.area.set_has_depth_buffer(False)
            self.area.set_has_stencil_buffer(False)
            if args.gl_es:
                self.area.set_use_es(True)
                self.area.set_required_version(3, 0)
            else:
                self.area.set_required_version(3, 3)
            self.add(self.area)
            self.area.connect("realize", self.on_gl_realize)
            self.area.connect("render", self.on_render)
            self.connect("realize", self.on_realize)
            self.connect("map", self.on_map)
            self.connect("unmap", self.stop_frame_source)
            self.connect("destroy", self.stop_frame_source)
            if use_events:
                self.area.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
                self.area.connect("motion-notify-event", self.on_motion)
                self.area.connect("leave-notify-event", self.on_leave)

            self.renderer = None
            self.size = None
            self.local = None
            self.resonance = WakeHistory()
            self.hist = TrailHistory(cfg["radius_px"] * 0.35, 1.6)
            self.tick_id = None
            self.gaming_timer_id = None
            self.gaming_paused = False
            self.gaming_limited = False
            self.last_tick = 0.0
            self.t0 = epoch
            self.st = {"n": 0, "cpu": 0.0, "t": self.t0}

        def on_realize(self, _w):
            if not use_events:
                self.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

        def on_map(self, _w):
            self.sync_frame_source()

        def stop_frame_source(self, *_args):
            if self.tick_id is not None:
                self.area.remove_tick_callback(self.tick_id)
                self.tick_id = None
            if self.gaming_timer_id is not None:
                GLib.source_remove(self.gaming_timer_id)
                self.gaming_timer_id = None

        def sync_frame_source(self):
            self.stop_frame_source()
            if self.gaming_paused or not self.get_mapped():
                return
            if self.gaming_limited:
                self.gaming_timer_id = GLib.timeout_add(
                    max(200, math.ceil(min_dt * 1000)), self.on_limited_tick)
            else:
                self.tick_id = self.area.add_tick_callback(self.on_tick, None)

        def on_limited_tick(self):
            if self.gaming_paused or not self.gaming_limited or not self.get_mapped():
                self.gaming_timer_id = None
                return False
            return self.on_tick(self.area, None, None)

        def set_gaming(self, paused, limited):
            changed = self.gaming_paused != paused or self.gaming_limited != limited
            self.gaming_paused, self.gaming_limited = paused, limited
            if changed:
                self.sync_frame_source()
                self.st.update(n=0, cpu=0.0, t=time.monotonic())
                if not paused:
                    self.last_tick = 0.0
                    self.on_tick(self.area, None, None)

        def on_motion(self, _w, ev):
            self.local = (ev.x, ev.y)
            shared["pos"] = (self.geo.x + ev.x, self.geo.y + ev.y)
            return False

        def on_leave(self, _w, _ev):
            if self.local is not None and shared["pos"] == (self.geo.x + self.local[0], self.geo.y + self.local[1]):
                shared["pos"] = None
            self.local = None
            return False

        def set_global_pointer(self, gpos):
            if gpos is None:
                self.local = None
                return
            x, y = gpos[0] - self.geo.x, gpos[1] - self.geo.y
            inside = 0 <= x < self.geo.width and 0 <= y < self.geo.height
            self.local = (x, y) if inside else None

        def on_gl_realize(self, area):
            area.make_current()
            err = area.get_error()
            if err is not None:
                failed["msg"] = f"could not create OpenGL context: {err.message}"
                GLib.idle_add(Gtk.main_quit)
                return
            try:
                self.renderer = GLRenderer(cfg, es=args.gl_es)
            except Exception as e:  # noqa: BLE001
                failed["msg"] = f"falha ao carregar o OpenGL: {e}"
                GLib.idle_add(Gtk.main_quit)

        def on_tick(self, widget, _clock, _data):
            now = time.monotonic()
            if self.gaming_paused:
                return True
            if not self.gaming_limited and now - self.last_tick < min_dt:
                return True
            self.last_tick = now
            if cfg["cursor"] and pointer is not None and pointer.global_pos:
                self.set_global_pointer(poll_pointer(now))
            if cfg["cursor"] in (1, 2, 4):
                self.hist.update(self.local, now)
                if self.local is None:
                    self.hist.prune(now)
            if cfg["cursor"] == 5:
                if args.monitor_layout == "extended" and cfg["preset"] != "field":
                    resonance.update(shared["pos"], now, cfg["radius_px"])
                else:
                    self.resonance.update(self.local, now, cfg["radius_px"])
            self.area.queue_render()
            return True

        def on_render(self, area, _gl_ctx):
            t_cpu = time.perf_counter()
            if self.renderer is None or (self.gaming_paused and self.size is not None):
                return True
            w, h = area.get_allocated_width(), area.get_allocated_height()
            sf = area.get_scale_factor()
            if (w, h, sf) != self.size:
                try:
                    m = make_cairo_metrics(args.font, args.font_size * sf)
                    ch = max(6, int(round(m.cell_h)))
                    cw = ch if is_wide(cfg["charset"]) else max(4, int(round(m.cell_w)))
                    atlas_data = cached_atlas(args.font, args.font_size * sf, cw, ch, cfg["charset"], LETTERS)
                    word_fn = make_word_fn(args.font, cfg["word"], cw, ch) if cfg["preset"] == "field" else None
                    self.renderer.setup(w * sf, h * sf, cw, ch, None, word_fn, atlas_data=atlas_data)
                    self.size = (w, h, sf)
                except Exception as e:  # noqa: BLE001
                    self.size = None
                    if rollback_live(str(e).strip().splitlines()[0] if str(e).strip() else "erro"):
                        return True
                    failed["msg"] = f"erro ao preparar o renderer GPU:\n{e}"
                    GLib.idle_add(Gtk.main_quit)
                    return True
                live["prev"] = None                  # a troca live deu certo
            now = time.monotonic()
            trail = self.hist.snapshot(now) if cfg["cursor"] in (1, 2, 4) else []
            ptr = self.local if cfg["cursor"] else None
            extended = args.monitor_layout == "extended" and cfg["preset"] != "field"
            if cfg["cursor"] == 5:
                trail = resonance.snapshot(now, self.geo.x, self.geo.y) if extended else self.resonance.snapshot(now)
            self.renderer.view = (self.geo.x-left, self.geo.y-top, total_w, total_h) if extended else None
            if extended and cfg["cursor"] and shared["pos"] is not None:
                ptr = (shared["pos"][0]-self.geo.x, shared["pos"][1]-self.geo.y)
            try:
                self.renderer.render(now - self.t0, trail, ptr, float(w), float(h))
            except Exception as e:  # noqa: BLE001
                if rollback_live(str(e)):
                    return True
                if not failed["msg"]:
                    failed["msg"] = f"erro ao desenhar:\n{e}"
                    GLib.idle_add(Gtk.main_quit)
                return True
            if True:
                st = self.st
                st["n"] += 1
                st["cpu"] += time.perf_counter() - t_cpu
                if now - st["t"] >= 1.0:
                    el = now - st["t"]
                    perf_sample(self, "GPU / OpenGL ES" if args.gl_es else "GPU / OpenGL", st["n"] / el, st["cpu"] / max(1, st["n"]) * 1000, w, h)
                    if args.stats: print(f"[gpu {w}x{h} x{sf}] quadros={st['n'] / el:.0f}/s "
                          f"cpu={st['cpu'] / max(1, st['n']) * 1000:.2f}ms/quadro "
                          f"grade={self.renderer.cols}x{self.renderer.rows}", file=sys.stderr)
                    st.update(n=0, cpu=0.0, t=now)
            return True

    walls = []
    for i in range(display.get_n_monitors()):
        mon = display.get_monitor(i)
        if args.monitor_layout == "primary":
            if mon != (display.get_primary_monitor() or display.get_monitor(0)):
                continue
        elif args.monitor is not None and args.monitor_layout != "extended" and i != args.monitor:
            continue
        wall = GLWall(mon, mon.get_geometry())
        wall.show_all()
        walls.append(wall)
    if not walls:
        raise SystemExit("no monitor found (check --monitor)")

    from asciiwall_gaming import Gaming
    gaming = Gaming(args, walls, GLib)

    def apply_live_gl(new):
        live["prev"] = (dict(cfg), dict(vars(args)))          # para voltar se algo falhar
        old_cursor = cfg["cursor"]
        old_resources = (cfg["preset"], cfg["charset"], cfg["word"], args.font, args.font_size)
        apply_to_args(args, new)
        gaming.sync()
        cfg.clear()
        cfg.update(make_gl_cfg(args))
        if old_cursor != cfg["cursor"]:
            resonance.__init__()
            for w in walls:
                w.resonance = WakeHistory()
        for w in walls:
            if old_resources != (cfg["preset"], cfg["charset"], cfg["word"], args.font, args.font_size):
                w.size = None
            w.hist.spacing = max(2.0, cfg["radius_px"] * 0.35)

    def rollback_live(reason):
        """Troca live failed: volta para a configuracao anterior em vez de ficar preto."""
        prev = live["prev"]
        live["prev"] = None
        if prev is None:
            return False
        print(f"[live] could not apply ({reason}); restoring previous configuration",
              file=sys.stderr)
        cfg.clear()
        cfg.update(prev[0])
        vars(args).clear()
        vars(args).update(prev[1])
        gaming.sync()
        for w in walls:
            w.size = None
        return True

    start_live_watch(GLib, True, apply_live_gl)

    try:
        gi.require_version("GLibUnix", "2.0")
        from gi.repository import GLibUnix
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)
    except (ValueError, ImportError, AttributeError):
        for sig in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)

    mode = ("layer-shell (Wayland)" if layer else
            ("fallback Wayland (sem layer-shell)" if display_is_wayland(display) else "janela DESKTOP (X11)"))
    ptr = pointer.name if pointer else "desligado"
    print(f"asciiwall[GPU]: fundo={args.effect} cursor={args.cursor} modo={mode} mouse={ptr} "
          f"monitores={len(walls)} {args.fps:.0f}fps {'GLES' if args.gl_es else 'OpenGL'}", file=sys.stderr)
    if isinstance(pointer, EventsPointer) and cfg["cursor"]:
        print("aviso: neste compositor o cursor so reage com o mouse sobre o wallpaper "
              "(area de trabalho visivel).", file=sys.stderr)
    def gaming_perf_publish():
        for wall in walls:
            if wall.gaming_paused:
                perf_sample(wall, "GPU / OpenGL ES" if args.gl_es else "GPU / OpenGL", 0.0, 0.0, wall.geo.width, wall.geo.height)
        return perf_publish(gaming.status())
    GLib.timeout_add(1000, gaming_perf_publish)
    try:
        Gtk.main()
    finally:
        gaming.close()
    if failed["msg"]:
        raise SystemExit(f"asciiwall: {failed['msg']}\nTente: --gl-es   ou   --renderer cpu")




# --------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(description="Native animated ASCII wallpaper.")
    p.add_argument("--effect", choices=["contour", "rain", "wave", "stars", "image"] +
                   [x for x in PRESETS if x != "contour"], default="contour",
                   help="effect. GPU: " + ", ".join(PRESETS) + " | CPU: rain, wave, stars, image")
    p.add_argument("--gaming-resume-delay", type=int, choices=(0,1,3,5), default=1, help="Seconds before resuming rendering")
    p.add_argument("--gaming-mode", choices=["off", "monitor", "all", "reduce"], default="off", help="Experimental KWin GPU fullscreen behavior")
    p.add_argument("--renderer", choices=["auto", "gl", "cpu"], default="auto",
                   help="gl = OpenGL; cpu = Cairo; auto selects the backend by effect")
    p.add_argument("--palette", choices=sorted(PALETTES), default="violet",
                   help="built-in palettes (--color/--accent/--bg override them)")
    p.add_argument("--cursor", choices=["auto", "trail", "fluid", "lantern", "wake", "gravity", "resonance", "ripple", "off"], default="lantern",
                   help="mouse response (GL): trail, fluid, lantern, wake, gravity (resonance and ripple are legacy aliases)")
    p.add_argument("--gravity-strength", type=float, default=1.0, help="Gravity: strength (0 to 2)")
    p.add_argument("--gravity-horizon", "--gravity-core-compression", dest="gravity_horizon", type=float, default=0.22, help="Gravity: core compression and extent (0.05 to 0.5)")
    p.add_argument("--gravity-ring", type=float, default=0.65, help="Gravity: ring (0 to 1)")
    p.add_argument("--gravity-smoothness", type=float, default=0.08, help="Gravity: smoothness (0 to 0.3)")
    p.add_argument("--finish", choices=FINISHES, default="legacy", help="GPU drawing style; legacy respects --mark")
    p.add_argument("--finish-intensity", type=float, default=1.0, help="GPU finish strength (0 to 1)")
    p.add_argument("--finish-mix", choices=["off", "bayer", "blue-noise"], default="off", help="Optional GPU dithering overlay")
    p.add_argument("--mix-amount", type=float, default=0.0, help="GPU overlay strength (0 to 1)")
    p.add_argument("--gradient", type=normalize_gradient, choices=["off", *sorted(GRADIENT_PALETTES)], default="off", help="GPU multicolor intensity ramp; overrides ink and accent")
    p.add_argument("--mark", choices=["glyph", "dot"], default="glyph",
                   help="GL: characters or halftone dots")
    p.add_argument("--texture", choices=["ramp", "letters"], default="ramp",
                   help="GL: character ramp or scattered letters lit by intensity")
    p.add_argument("--opacity", type=float, default=1.0, help="GL: ink opacity (0 to 1)")
    p.add_argument("--quiet", type=float, default=0.0,
                   help="GL: 0 to 1, reduces density at the screen center")
    p.add_argument("--word", default="ASCII", help="GL field effect: background word")
    p.add_argument("--gl-es", action="store_true", help="GL: use OpenGL ES instead of OpenGL")
    p.add_argument("--no-gl-es", dest="gl_es", action="store_false", help="disable OpenGL ES")
    p.set_defaults(gl_es=False)
    p.add_argument("--list", action="store_true", help="list effects, character sets and palettes")
    p.add_argument("--doctor", action="store_true", help="check dependencies, graphics backend and compositor")
    p.add_argument("--set", nargs="*", metavar="KEY=VALUE", default=None,
                   help="change settings in the running engine (and save): --set effect=caustics palette=ocean; "
                        "--set reset clears settings; --set alone lists saved settings")
    p.add_argument("--image", help="source image (image effect)")
    p.add_argument("--color", default=None, help="primary color (hex)")
    p.add_argument("--accent", default=None, help="contour: major contour line color")
    p.add_argument("--bg", default=None, help="background color (hex)")
    p.add_argument("--color-mode", choices=["accent", "full"], default="accent",
                   help="image: accent uses --color; full uses image colors")
    p.add_argument("--charset", default=None,
                   help="name (" + ", ".join(sorted(CHARSETS)) + ") or custom text, from least to most dense")
    p.add_argument("--rain-chars", default=None, help="rain characters")
    p.add_argument("--font", default="monospace")
    p.add_argument("--font-size", type=float, default=13.0)
    p.add_argument("--fps", type=float, default=60.0,
                   help="maximum cursor/trail frame rate")
    p.add_argument("--sim-fps", type=float, default=None,
                   help="background update rate (default: 15, rain/stars 30)")
    p.add_argument("--no-patch", action="store_true",
                   help="disable differential updates if visual artifacts occur")
    p.add_argument("--patch", dest="no_patch", action="store_false",
                   help="enable differential updates")
    p.set_defaults(no_patch=False)
    p.add_argument("--aa", choices=["gray", "none"], default="gray",
                   help="text antialiasing: none gives a pixelated appearance")
    p.add_argument("--stats", action="store_true",
                   help="periodically print drawing times (diagnostics)")
    p.add_argument("--no-stats", dest="stats", action="store_false", help="disable statistics")
    p.set_defaults(stats=False)
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--bpm", type=float, default=0.0,
                   help="manual beat timing for topographic/ribbon; 0 disables it, e.g. 120")
    p.add_argument("--storage-mode", choices=("static", "combined", "system", "selected"), default="static")
    p.add_argument("--storage-path", default="/", help="Mounted filesystem path for selected storage mode")
    p.add_argument("--storage-interval", type=int, choices=(5,15,30,60), default=30)
    p.add_argument("--density", type=float, default=0.55)
    p.add_argument("--seed", type=int, default=7, help="contour: terrain seed")
    p.add_argument("--style", choices=["bands", "lines"], default="bands",
                   help="contour: bands (bands and glow) or lines")
    p.add_argument("--spacing", type=float, default=11.0,
                   help="contour: average contour spacing in cells")
    p.add_argument("--line-width", type=float, default=1.6,
                   help="contour/bands: band half-width in cells")
    p.add_argument("--glow", type=float, default=1.0,
                   help="contour/bands: background glow intensity (0 = off)")
    p.add_argument("--min-level", type=int, default=2,
                   help="contour/bands: minimum ramp level (1 includes faint dots; slower)")
    p.add_argument("--glow-radius", type=int, default=2,
                   help="contour/bands: glow radius in cells")
    p.add_argument("--scale", type=float, default=1.0,
                   help="contour: terrain feature scale (higher = larger features)")
    p.add_argument("--warp", type=float, default=2.5,
                   help="contour: cursor-induced terrain rings (0 = off)")
    p.add_argument("--shimmer", type=float, default=0.12,
                   help="image: shimmer (0 = static image)")
    p.add_argument("--invert", action="store_true", help="image: invert luminance")
    p.add_argument("--no-invert", dest="invert", action="store_false", help="do not invert the image")
    p.set_defaults(invert=False)
    p.add_argument("--trail", action=argparse.BooleanOptionalAction, default=True,
                   help="character cursor trail (--no-trail disables it)")
    p.add_argument("--trail-color", default=None, help="trail color (hex)")
    p.add_argument("--trail-radius", type=float, default=95.0, help="radius in pixels")
    p.add_argument("--trail-fade", type=float, default=0.4,
                   help="fade time constant in seconds")
    p.add_argument("--pointer", choices=["auto", "hyprland", "x11", "events", "none"],
                   default="auto", help="mouse: auto (safe), hyprland, x11, events (may capture clicks), or none")
    p.add_argument("--no-layer", action="store_true",
                   help="disable layer-shell (regular/DESKTOP window; X11 fallback)")
    p.add_argument("--layer", dest="no_layer", action="store_false",
                   help="allow layer-shell (default)")
    p.set_defaults(no_layer=False)
    p.add_argument("--monitor-layout", choices=["independent", "extended", "primary"], default="independent", help="monitor layout (extended: GPU except Field)")
    p.add_argument("--monitor", type=int, default=None,
                   help="monitor index (default: all)")
    return p


GL_ONLY = set(PRESETS) - {"contour"}
CPU_ONLY = {"rain", "wave", "stars", "image"}
ORIG_ARGV = []
# opcoes que nao mudam com o programa aberto (janela, modo, taxa de quadros...)
LIVE_IMMUTABLE = {"monitor_layout", "renderer", "no_layer", "monitor", "pointer", "gl_es", "fps", "sim_fps", "stats",
                  "list", "doctor", "set", "aa", "no_patch"}


def print_catalog():
    print("GPU effects:  " + ", ".join(PRESETS))
    print("CPU effects:  contour, rain, wave, stars, image")
    print("Cursor:        auto, trail, fluid, lantern, wake, gravity, off")
    print("Finishes:      " + ", ".join(FINISHES))
    print("Gradients:     off, " + ", ".join(sorted(GRADIENT_PALETTES)))
    print("Dither overlay: off, bayer, blue-noise")
    print("Palettes:       " + ", ".join(sorted(PALETTES)))
    print("Characters:")
    for name in sorted(CHARSETS):
        print(f"  {name:10s} {CHARSETS[name].strip()[:40]}")


def validate_numeric_args(args):
    """Falha cedo com mensagens claras para valores que poderiam quebrar o desenho."""
    for key in ("finish_intensity", "mix_amount"):
        if not 0 <= getattr(args, key) <= 1:
            raise SystemExit(f"{key} must be between 0 and 1")
    if not 0 <= args.gravity_strength <= 2:
        raise SystemExit("--gravity-strength must be between 0 and 2")
    if not 0.05 <= args.gravity_horizon <= 0.5:
        raise SystemExit("--gravity-horizon must be between 0.05 and 0.5")
    if not 0 <= args.gravity_ring <= 1:
        raise SystemExit("--gravity-ring must be between 0 and 1")
    if not 0 <= args.gravity_smoothness <= 0.3:
        raise SystemExit("--gravity-smoothness must be between 0 and 0.3")
    positive = {
        "--font-size": args.font_size,
        "--fps": args.fps,
        "--trail-radius": args.trail_radius,
        "--trail-fade": args.trail_fade,
    }
    if args.sim_fps is not None:
        positive["--sim-fps"] = args.sim_fps
    for option, value in positive.items():
        if value <= 0:
            raise SystemExit(f"{option} precisa ser maior que zero")
    if args.glow_radius < 1:
        raise SystemExit("--glow-radius must be at least 1")
    if args.min_level < 1:
        raise SystemExit("--min-level must be at least 1")
    if args.spacing <= 0 or args.scale <= 0 or args.line_width <= 0:
        raise SystemExit("--spacing, --scale and --line-width must be greater than zero")
    if not math.isfinite(args.bpm) or not 0.0 <= args.bpm <= 300.0:
        raise SystemExit("--bpm must be between 0 and 300 (0 disables timing)")


def finalize_args(args):
    """Valida e resolve cores/caracteres. Devolve True se o modo e GPU."""
    if args.cursor in ("ripple", "resonance", "fluid"):
        args.cursor = "wake"
    if args.cursor not in ("off", "lantern", "wake", "gravity"):
        args.cursor = "lantern"
    if args.cursor in ("lantern", "wake", "gravity"):
        args.trail = True
    validate_numeric_args(args)
    if args.effect == "image" and not args.image:
        raise SystemExit("the image effect requires --image path.jpg")
    use_gl = args.renderer == "gl" or (args.renderer == "auto" and args.effect in GL_ONLY)
    if use_gl and args.effect in CPU_ONLY:
        raise SystemExit(f"o fundo '{args.effect}' so existe no modo cpu (--renderer cpu)")
    if not use_gl and args.effect in GL_ONLY:
        raise SystemExit(f"o fundo '{args.effect}' so existe no modo gl (--renderer gl)")

    pal_ink, pal_accent, pal_bg = PALETTES[args.palette]
    try:
        args.gradient_rgb = tuple(map(parse_color, GRADIENT_PALETTES[args.gradient])) if use_gl and args.gradient != "off" else None
        if args.gradient_rgb is not None and not args.bg:
            pal_bg = GRADIENT_PALETTES[args.gradient][0]
        args.rgb = parse_color(args.color or pal_ink)
        args.bg_rgb = parse_color(args.bg or pal_bg)
        if args.accent:
            args.accent_rgb = parse_color(args.accent)
        elif args.color:
            args.accent_rgb = lighten(args.rgb, 0.55)
        else:
            args.accent_rgb = parse_color(pal_accent)
        args.trail_rgb = (parse_color(args.trail_color) if args.trail_color
                          else lighten(args.rgb, 0.75))
    except ValueError as e:
        raise SystemExit(str(e))

    if not use_gl and args.monitor_layout == "extended":
        print("warning: extended mode unavailable on CPU; using independent displays", file=sys.stderr)
        args.monitor_layout = "independent"
    if not use_gl:
        args.trail = False
        args.warp = 0
    if use_gl:
        args.charset_gl = resolve_charset(args.charset)
        if len(args.charset_gl) < 2:
            raise SystemExit("--charset requires at least one nonblank character")
    else:
        args.charset = CHARSETS.get(args.charset, args.charset) if args.charset else DEFAULT_CHARSET
        if len(args.charset) < 2:
            raise SystemExit("--charset requires at least two characters")
        if args.effect == "contour" or args.trail:
            need_numpy("contour/trail (use --no-trail com outro efeito)")
    return use_gl


# ---------- mudancas live: ~/.config/asciiwall/live.conf ----------
def live_conf_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "asciiwall", "live.conf")


def read_live_pairs():
    """[(chave, valor)] salvos, na ordem."""
    try:
        with open(live_conf_path(), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            key, value = k.strip(), v.strip()
            if key.lstrip("-") == "effect":
                value = {"swell": "fluid", "estuary": "fluid", "shockwave": "ripple", "zine": "topographic"}.get(value, value)
            out.append((key, value))
    return out


def pairs_to_tokens(pairs):
    parser = build_parser()
    tokens = []
    for key, val in pairs:
        key = key.strip().lstrip("-").replace("_", "-")
        flag = "--" + key
        if key == "trail":
            normalized = val.lower()
            if normalized in ("on", "1", "true", "sim", "yes", "ativado"):
                tokens.append("--trail")
            elif normalized in ("off", "0", "false", "nao", "não", "no", "desativado"):
                tokens.append("--no-trail")
            else:
                raise ValueError("trail accepts only on/off (or true/false)")
            continue
        act = parser._option_string_actions.get(flag)
        if act is None:
            raise ValueError(f"opcao desconhecida: {key}")
        if isinstance(act, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
            truth = val.lower() in ("on", "1", "true", "sim", "yes", "ativado")
            falsehood = val.lower() in ("off", "0", "false", "nao", "não", "no", "desativado")
            if not (truth or falsehood):
                raise ValueError(f"{key} aceita apenas on/off (ou true/false)")
            wants_store_true = isinstance(act, argparse._StoreTrueAction)
            if truth == wants_store_true:
                tokens.append(flag)
            else:
                inverse = {
                    "gl-es": "--no-gl-es", "invert": "--no-invert", "no-layer": "--layer",
                    "stats": "--no-stats", "no-patch": "--patch",
                }
                neg = inverse.get(key)
                if neg is None:
                    raise ValueError(f"cannot disable {key} ao vivo")
                tokens.append(neg)
            continue
        tokens += [flag, val]
    return tokens


def live_set(items):
    """--set: grava as mudancas; o programa em execucao as aplica sozinho em ~0,5 s."""
    path = live_conf_path()
    if not items:
        cur = read_live_pairs()
        print(f"arquivo: {path}")
        print("\n".join(f"  {k}={v}" for k, v in cur) if cur else "  (empty)")
        print("\nUsage: --set effect=caustics palette=ocean charset=matrix | --set reset")
        return
    if items == ["reset"]:
        try:
            os.remove(path)
        except OSError:
            pass
        print("OK: saved settings cleared (command-line defaults restored)")
        return
    new = []
    for it in items:
        if "=" not in it:
            raise SystemExit(f"use CHAVE=VALOR (recebi '{it}'). Exemplo: effect=caustics")
        k, v = it.split("=", 1)
        key = k.strip().lstrip("-").replace("_", "-")
        if key.replace("-", "_") in LIVE_IMMUTABLE:
            raise SystemExit(f"{key} requires an engine restart; not a live option")
        new.append((key, v.strip()))
    merged = dict(read_live_pairs())
    merged.update(dict(new))
    try:
        toks = pairs_to_tokens(list(merged.items()))
        p = build_parser()
        p.exit_on_error = False
        candidate = p.parse_args(ORIG_ARGV + toks)
        finalize_args(candidate)                 # valida cores, combinacoes e limites antes de salvar
    except (ValueError, argparse.ArgumentError, SystemExit) as e:
        raise SystemExit(f"valor invalido: {e}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("# asciiwall: mudancas live (apagar com: asciiwall.py --set reset)\n")
        f.write("".join(f"{k}={v}\n" for k, v in merged.items()))
    print("OK, saved: " + " ".join(f"{k}={v}" for k, v in new))
    print("(the running engine will apply these shortly)")


def start_live_watch(GLib, use_gl, apply_cb):
    path = live_conf_path()

    def mtime():
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0.0

    state = {"m": mtime()}

    def check():
        m = mtime()
        if m == state["m"]:
            return True
        state["m"] = m
        try:
            tokens = pairs_to_tokens(read_live_pairs())
            parser = build_parser()
            parser.exit_on_error = False
            new = parser.parse_args(ORIG_ARGV + tokens)
            new_gl = finalize_args(new)
        except (ValueError, argparse.ArgumentError, SystemExit) as e:
            print(f"[live] configuracao invalida, mantendo a atual: {e}", file=sys.stderr)
            return True
        if new_gl != use_gl:
            print("[live] trocar entre os modos gpu e cpu exige reiniciar o asciiwall "
                  "(pkill -f asciiwall.py)", file=sys.stderr)
            return True
        apply_cb(new)
        print("[live] applied: " + (" ".join(tokens) or "(default)"), file=sys.stderr)
        return True

    GLib.timeout_add(500, check)


def apply_to_args(args, new, extra_keep=()):
    keep = {k: getattr(args, k) for k in (LIVE_IMMUTABLE | set(extra_keep))}
    vars(args).update(vars(new))
    vars(args).update(keep)


def run_doctor():
    """Diagnostico sem iniciar a janela do wallpaper."""
    import ctypes.util
    import importlib.util
    import platform

    print("asciiwall - diagnostics")
    print(f"Python: {platform.python_version()} ({sys.executable})")
    for module, label in (("gi", "PyGObject"), ("cairo", "PyCairo"), ("numpy", "NumPy")):
        try:
            available = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            available = False
        print(f"{label}: {'OK' if available else 'missing'}")

    print(f"Session: XDG_SESSION_TYPE={os.environ.get('XDG_SESSION_TYPE', '(not set)')}")
    print(f"Desktop: XDG_CURRENT_DESKTOP={os.environ.get('XDG_CURRENT_DESKTOP', '(not set)')}")
    print(f"Wayland: {'set' if os.environ.get('WAYLAND_DISPLAY') else 'not set'}; "
          f"X11 DISPLAY: {'set' if os.environ.get('DISPLAY') else 'not set'}")

    try:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gtk, Gdk
        display = Gdk.Display.get_default()
        print(f"GTK: {Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}")
        print(f"Backend GDK: {type(display).__name__ if display is not None else 'no graphical display'}")
        try:
            gi.require_version("GtkLayerShell", "0.1")
            from gi.repository import GtkLayerShell
            supported = display is not None and GtkLayerShell.is_supported()
            print(f"GTK Layer Shell: {'supported in this session' if supported else 'library present, protocol unavailable'}")
        except (ImportError, ValueError):
            print("GTK Layer Shell: typelib/library missing (optional)")
    except Exception as exc:
        print(f"GTK3: failed ({exc})")

    for lib in ("GL", "EGL", "GLESv2"):
        print(f"lib{lib}: {ctypes.util.find_library(lib) or 'not found'}")
    print("\nNote: detecting OpenGL does not confirm that the GPU can create a 3.3 context. "
          "The actual test occurs when starting a GPU effect.")


# Lightweight per-monitor telemetry; no GPU synchronization or frame readback.
_perf_samples = {}

def perf_sample(wall, renderer, fps, ms, w, h):
    _perf_samples[id(wall)] = dict(renderer=renderer, fps=fps, ms=ms,
                                  width=w, height=h, name=getattr(wall, "monitor_name", "Display"), timestamp=time.monotonic())

def perf_publish(gaming_status="Unsupported (CPU)"):
    path = os.path.join(os.path.dirname(live_conf_path()), "performance.json")
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(pid=os.getpid(), timestamp=time.monotonic(),
                           monitors=list(_perf_samples.values()), gaming_status=gaming_status), f)
        os.replace(tmp, path)
    except OSError:
        pass
    return True

def instance_lock():
    path = os.path.join(os.path.dirname(live_conf_path()), "wallpaper.lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lock = open(path, "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise SystemExit("AsciiWall is already running.")
    return lock


def main():
    global ORIG_ARGV
    ORIG_ARGV = sys.argv[1:]
    parser = build_parser()
    pre = parser.parse_args(ORIG_ARGV)
    if pre.list:
        print_catalog()
        return
    if pre.doctor:
        run_doctor()
        return
    if pre.set is not None:
        live_set(pre.set)
        return
    try:
        tokens = pairs_to_tokens(read_live_pairs())
    except ValueError as e:
        print(f"warning: ignoring {live_conf_path()} ({e})", file=sys.stderr)
        tokens = []
    args = parser.parse_args(ORIG_ARGV + tokens)
    if tokens:
        print(f"[live] using saved changes in {live_conf_path()}: {' '.join(tokens)}", file=sys.stderr)
    use_gl = finalize_args(args)
    with instance_lock():
        if use_gl:
            run_gtk_gl(args)
        else:
            run_gtk(args)


if __name__ == "__main__":
    main()
