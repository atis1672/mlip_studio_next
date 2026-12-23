"""The 3D picture of the laboratories: glowing tracks and points on a dark background, drawn with Pillow (no OpenGL needed).

Tracks appear in the order of the laboratory clock. While the camera rests only what is new is drawn, so a shower of ten
thousand pieces still runs smoothly; turning the view draws everything again."""
from __future__ import annotations

import math
import tkinter as tk

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageTk

BG = (9, 11, 18)


def _font(size):
    for name in ("segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


class View3D(tk.Canvas):
    def __init__(self, master, on_error=None, **kw):
        super().__init__(master, bg="#%02x%02x%02x" % BG, highlightthickness=0, width=640, height=360, **kw)
        self.yaw, self.pitch, self.zoom, self.pan = -0.5, 0.35, 1.0, [0.0, 0.0]
        self.center, self.radius = np.zeros(3), 1.0
        self.image = None                     # a flat picture (PIL) in the middle, behind everything else
        self.frames: list[tuple] = []         # wire: (points n x 3, colour, width, closed)
        self.faces: list[tuple] = []          # translucent quads: (4 x 3 points, colour, alpha)
        self.lines = None                     # dict(a, b, col, w) sorted by time
        self.shown = 0                        # lines drawn so far (0 .. n)
        self.dots = None                      # (points, colours, sizes in px, ring?) drawn fresh every time
        self.labels: list[tuple] = []         # (point, text)
        self.caption: list[str] = []          # text in the upper left corner
        self.legend: list[tuple] = []         # (colour, text) lower left
        self.glow = True
        self.soft = 1.0                       # strength of the glow (a crowded picture needs less)
        self.spin = False
        self._base = self._layer = None
        self._drawn = 0
        self._key = None
        self._photo = None
        self._item = self.create_image(0, 0, anchor="nw")
        self._drag = None
        self.on_pick = None                   # called with x, y after a click that did not move the camera
        self.bind("<ButtonPress-1>", lambda e: self._start(e, "turn"))
        self.bind("<ButtonPress-3>", lambda e: self._start(e, "pan"))
        self.bind("<ButtonPress-2>", lambda e: self._start(e, "pan"))
        for b in (1, 2, 3):
            self.bind(f"<B{b}-Motion>", self._move)
            self.bind(f"<ButtonRelease-{b}>", self._release)
        self.bind("<Double-Button-1>", lambda _e: self.fit())
        self.bind("<MouseWheel>", lambda e: self.zoom_by(1.1 if e.delta > 0 else 1 / 1.1))
        self.bind("<Button-4>", lambda _e: self.zoom_by(1.1))
        self.bind("<Button-5>", lambda _e: self.zoom_by(1 / 1.1))
        self.bind("<Configure>", lambda _e: self.draw())

    # ------------------------------------------------------------------ camera
    def _start(self, e, mode):
        self._drag, self._moved = (e.x, e.y, mode), False
        self.focus_set()

    def _release(self, e):
        if self._drag is not None and not self._moved and self._drag[2] == "turn" and self.on_pick is not None:
            self.on_pick(e.x, e.y)
        self._drag = None

    def _move(self, e):
        if self._drag is None:
            return
        x, y, mode = self._drag
        self._moved = True
        if mode == "turn":
            self.yaw += (e.x - x) * 0.008
            self.pitch = max(-1.55, min(1.55, self.pitch + (e.y - y) * 0.008))
        else:
            self.pan[0] += e.x - x
            self.pan[1] += e.y - y
        self._drag = (e.x, e.y, mode)
        self.draw()

    def zoom_by(self, f):
        self.zoom = max(0.2, min(30.0, self.zoom * f))
        self.pan = [self.pan[0] * f, self.pan[1] * f]
        self.draw()

    def fit(self):
        self.zoom, self.pan = 1.0, [0.0, 0.0]
        self.draw()

    def turn_by(self, degrees):
        self.yaw += math.radians(degrees)
        self.draw()

    def look(self, yaw, pitch, center, radius):
        self.yaw, self.pitch, self.center, self.radius = yaw, pitch, np.asarray(center, float), float(radius)
        self.zoom, self.pan, self._key = 1.0, [0.0, 0.0], None

    def project(self, p, w, h):
        """Screen x, y and depth (larger is nearer) of points; x to the right, z up at yaw = pitch = 0."""
        q = (np.asarray(p, float) - self.center) / self.radius
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        x, d = c * q[..., 0] - s * q[..., 1], s * q[..., 0] + c * q[..., 1]
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        z, d = cp * q[..., 2] + sp * d, -cp * d + sp * q[..., 2]
        f = 4.0 / np.maximum(4.0 - d, 0.4)
        k = 0.46 * min(w, h * 1.35) * self.zoom * f
        return w / 2 + self.pan[0] + k * x, h / 2 + self.pan[1] - k * z, d

    # ----------------------------------------------------------------- content
    def set_lines(self, a, b, col, width=1):
        """Straight pieces in the order they appear; col n x 3 (0-255)."""
        n = len(a)
        self.lines = {"a": np.asarray(a, float), "b": np.asarray(b, float), "col": np.asarray(col, np.uint8).reshape(n, 3),
                      "w": np.broadcast_to(np.asarray(width), (n,))}
        self.shown, self._drawn, self._key = 0, 0, None

    def clear(self):
        self.lines = self.dots = self.image = None
        self.shown = self._drawn = 0
        self.labels, self.caption = [], []
        self.soft = 1.0
        self._key = None

    # ----------------------------------------------------------------- drawing
    def _background(self, w, h, k):
        img = Image.new("RGB", (w, h), BG)
        if self.image is not None:
            s = max(8, int(0.94 * min(w, h) * self.zoom))
            iw, ih = self.image.size
            s, t = (s, max(1, s * ih // iw)) if iw >= ih else (max(1, s * iw // ih), s)
            img.paste(self.image.resize((s, t), 2), (int((w - s) / 2 + self.pan[0]), int((h - t) / 2 + self.pan[1])))
        for pts, col, alpha in self.faces:
            x, y, _d = self.project(pts, w, h)
            over = Image.new("L", (w, h), 0)
            ImageDraw.Draw(over).polygon(list(zip(x.tolist(), y.tolist())), fill=int(alpha * 255))
            img.paste(Image.new("RGB", (w, h), tuple(int(c) for c in col)), (0, 0), over)
        dr = ImageDraw.Draw(img)
        for pts, col, width, closed in self.frames:
            x, y, _d = self.project(pts, w, h)
            xy = list(zip(x.tolist(), y.tolist()))
            dr.line(xy + ([xy[0]] if closed else []), fill=tuple(int(c) for c in col), width=max(1, int(width * k)))
        return img

    def _draw_lines(self, layer, lo, hi, w, h, k):
        ln = self.lines
        ax, ay, _ = self.project(ln["a"][lo:hi], w, h)
        bx, by, _ = self.project(ln["b"][lo:hi], w, h)
        keep = (np.maximum(ax, bx) >= 0) & (np.minimum(ax, bx) <= w) & (np.maximum(ay, by) >= 0) & (np.minimum(ay, by) <= h)
        dr = ImageDraw.Draw(layer)
        for x0, y0, x1, y1, c, wd in zip(ax[keep].tolist(), ay[keep].tolist(), bx[keep].tolist(), by[keep].tolist(),
                                         ln["col"][lo:hi][keep].tolist(), ln["w"][lo:hi][keep].tolist()):
            dr.line((x0, y0, x1, y1), fill=(c[0], c[1], c[2]), width=max(1, int(wd * k)))

    def render(self, w, h, k=1.0, cached=False):
        """The picture as a PIL image; k scales line widths and text (saved pictures)."""
        key = (w, h, self.yaw, self.pitch, self.zoom, *self.pan, self.radius, *self.center.tolist())
        n = min(int(self.shown), len(self.lines["a"])) if self.lines is not None else 0
        if not cached or key != self._key or self._base is None or n < self._drawn:
            base, layer, drawn = self._background(w, h, k), Image.new("RGB", (w, h)), 0
        else:
            base, layer, drawn = self._base, self._layer, self._drawn
        if n > drawn:
            self._draw_lines(layer, drawn, n, w, h, k)
        if cached:
            self._base, self._layer, self._drawn, self._key = base, layer, n, key
        top = layer
        if self.dots is not None and len(self.dots[0]):
            top = layer.copy()
            pts, col, size, ring = self.dots
            x, y, d = self.project(pts, w, h)
            size = np.broadcast_to(np.asarray(size, float), x.shape) * k * np.clip(1 + 0.25 * d, 0.5, 1.6)
            dr = ImageDraw.Draw(top)
            for i in np.argsort(d).tolist():
                r = float(size[i])
                c = tuple(int(v) for v in col[i])
                box = (x[i] - r, y[i] - r, x[i] + r, y[i] + r)
                if ring is not None and ring[i]:
                    dr.ellipse(box, outline=c, width=max(1, int(1.6 * k)))
                elif r > 2.5:                                         # a ball with a light side
                    dr.ellipse(box, fill=tuple(int(v * 0.55) for v in c))
                    q = 0.68 * r
                    dr.ellipse((x[i] - q - 0.18 * r, y[i] - q - 0.18 * r, x[i] + q - 0.18 * r, y[i] + q - 0.18 * r), fill=c)
                else:
                    dr.ellipse(box, fill=c)
        img = ImageChops.lighter(base, top)
        if self.glow:
            s = 4
            small = top.resize((max(1, w // s), max(1, h // s)), Image.BILINEAR if hasattr(Image, "BILINEAR") else 2)
            soft = small.filter(ImageFilter.GaussianBlur(1.6 * k)).resize((w, h), 2)
            img = ImageChops.add(img, soft if self.soft >= 1 else soft.point(lambda q, k=self.soft: int(q * k)))
        dr = ImageDraw.Draw(img)
        f = _font(int(13 * k))
        for pt, text in self.labels:
            x, y, _d = self.project(np.asarray(pt, float), w, h)
            dr.text((float(x) + 5 * k, float(y) - 8 * k), text, fill=(205, 212, 225), font=f)
        for i, text in enumerate(self.caption):
            dr.text((12 * k, (8 + 18 * i) * k), text, fill=(235, 238, 245) if i == 0 else (165, 174, 192), font=f)
        for i, (c, text) in enumerate(reversed(self.legend)):
            y = h - (22 + 17 * i) * k
            dr.ellipse((12 * k, y + 4 * k, 20 * k, y + 12 * k), fill=tuple(int(v) for v in c))
            dr.text((26 * k, y), text, fill=(190, 198, 212), font=f)
        return img

    def show_image(self, img):
        self.image, self._key = img, None

    def draw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40 or h < 40:
            return
        self._photo = ImageTk.PhotoImage(self.render(w, h, cached=True), master=self)
        self.itemconfigure(self._item, image=self._photo)


def box_edges(lo, hi):
    """The twelve edges of a box as four closed/open lines."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    a = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    b = [(x, y, z1) for x, y, _z in a]
    return [(np.array(a, float), True), (np.array(b, float), True)] + [(np.array([p, q], float), False) for p, q in zip(a, b)]


def circle(r, z, n=72, axis="z"):
    f = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s, k = r * np.cos(f), r * np.sin(f), np.full(n, float(z))
    return np.column_stack([k, c, s] if axis == "x" else [c, s, k])


class Plot(tk.Canvas):
    """A small graph: bars, lines, points with error bars, scatter, vertical marks."""

    def __init__(self, master, pal, **kw):
        super().__init__(master, bg=pal["surface"], highlightbackground=pal["line"], highlightthickness=1, height=170, width=260, **kw)
        self.pal, self.spec = pal, None
        self.bind("<Configure>", lambda _e: self.redraw())

    def show(self, title, series=(), xlabel="", ylabel="", logx=False, logy=False, xlim=None, ylim=None, marks=(), note="", xticks=None):
        """series: (kind, x, y, colour, name[, error]) with kind bars | line | points | scatter; bars take edges as x."""
        self.spec = dict(title=title, series=list(series), xlabel=xlabel, ylabel=ylabel, logx=logx, logy=logy, xlim=xlim, ylim=ylim, marks=marks, note=note, xticks=xticks)
        self.redraw()

    def blank(self):
        self.spec = None
        self.delete("all")

    def redraw(self):
        self.delete("all")
        w, h, p, s = self.winfo_width(), self.winfo_height(), self.pal, self.spec
        if s is None or w < 80 or h < 60:
            return
        small = ("TkDefaultFont", 8)
        self.create_text(8, 11, anchor="w", text=s["title"], fill=p["ink"], font=("TkDefaultFont", 9, "bold"))
        x0, x1, y0, y1 = 46, w - 10, 24 + (13 if s["note"] else 0), h - 30
        if s["note"]:
            self.create_text(8, 26, anchor="w", text=s["note"], fill=p["muted"], font=small)
        fx = np.log10 if s["logx"] else (lambda v: np.asarray(v, float))
        fy = np.log10 if s["logy"] else (lambda v: np.asarray(v, float))
        xs = np.concatenate([np.asarray(q[1], float).ravel() for q in s["series"]] or [np.array([0.0, 1.0])])
        ys = np.concatenate([np.asarray(q[2], float).ravel() for q in s["series"]] or [np.array([0.0, 1.0])])
        if not len(xs) or not len(ys):
            return
        if s["logx"]:
            xs = xs[xs > 0]
        if s["logy"]:
            ys = ys[ys > 0]
        xa, xb = s["xlim"] or (float(xs.min()), float(xs.max()))
        ya, yb = s["ylim"] or (float(ys.min()) if s["logy"] or any(q[0] in ("scatter", "points") for q in s["series"]) else min(0.0, float(ys.min())), float(ys.max()))
        a, b, c, d = float(fx(xa)), float(fx(xb)), float(fy(ya)), float(fy(yb))
        b, d = b if b > a else a + 1, d if d > c else c + 1
        if not s["ylim"]:
            d += 0.06 * (d - c)
        X = lambda v: x0 + (fx(v) - a) / (b - a) * (x1 - x0)  # noqa: E731
        Y = lambda v: y1 - np.clip((fy(v) - c) / (d - c), -0.02, 1.02) * (y1 - y0)  # noqa: E731
        for v, lab in s["xticks"] or self._ticks(a, b, s["logx"], max(3, (x1 - x0) // 70)):
            x = x0 + (v - a) / (b - a) * (x1 - x0)
            if not s["xticks"]:
                self.create_line(x, y0, x, y1, fill=p["line"])
            self.create_text(x, y1 + 8, text=lab, fill=p["muted"], font=small)
        for v, lab in self._ticks(c, d, s["logy"], max(2, (y1 - y0) // 32)):
            y = y1 - (v - c) / (d - c) * (y1 - y0)
            self.create_line(x0, y, x1, y, fill=p["line"])
            self.create_text(x0 - 4, y, anchor="e", text=lab, fill=p["muted"], font=small)
        self.create_text(x1, h - 8, anchor="e", text=s["xlabel"], fill=p["muted"], font=small)
        self.create_text(x1, 11, anchor="e", text=s["ylabel"], fill=p["muted"], font=small)
        with np.errstate(divide="ignore", invalid="ignore"):
            for q in s["series"]:
                kind, x, y, col = q[0], np.asarray(q[1], float), np.asarray(q[2], float), q[3]
                if not len(y):
                    continue
                if kind == "bars":
                    base = float(Y(max(10 ** c, 1e-300) if s["logy"] else max(0.0, c)))
                    yy = Y(np.maximum(y, 1e-300)) if s["logy"] else Y(y)
                    for xl, xr, t, v in zip(X(x[:-1]).tolist(), X(x[1:]).tolist(), yy.tolist(), y.tolist()):
                        if v > 0:
                            self.create_rectangle(xl, t, max(xr, xl + 1), base, fill=col, outline="")
                elif kind == "line":
                    k = np.isfinite(y) & ((y > 0) if s["logy"] else True) & ((x > 0) if s["logx"] else True)
                    if k.sum() > 1:
                        self.create_line(*np.column_stack([X(x[k]), Y(y[k])]).ravel().tolist(), fill=col, width=1.8)
                else:
                    r = 1 if kind == "scatter" else 3
                    px, py = np.atleast_1d(X(x)), np.atleast_1d(Y(y))
                    if len(q) > 5:
                        for u, v0, v1 in zip(px.tolist(), np.atleast_1d(Y(y - q[5])).tolist(), np.atleast_1d(Y(y + q[5])).tolist()):
                            self.create_line(u, v0, u, v1, fill=col)
                    for u, v in zip(px.tolist(), py.tolist()):
                        if x0 - 2 <= u <= x1 + 2:
                            self.create_oval(u - r, v - r, u + r, v + r, fill=col, outline="")
        for v, col, text in s["marks"]:
            if xa <= v <= xb:
                x = float(X(v))
                self.create_line(x, y0, x, y1, fill=col, dash=(3, 2))
                self.create_text(x + (3 if x < x1 - 60 else -3), y0 + 7, anchor="w" if x < x1 - 60 else "e", text=text, fill=col, font=small)
        names = [(q[3], q[4]) for q in s["series"] if q[4]]
        for i, (col, name) in enumerate(names):
            y = y0 + 8 + 13 * i
            self.create_text(x1 - 4, y, anchor="e", text=name, fill=col, font=small)

    @staticmethod
    def _ticks(a, b, log, n):
        if log:
            lo, hi = math.ceil(a - 1e-9), math.floor(b + 1e-9)
            k = max(1, math.ceil((hi - lo + 1) / n))
            if hi - lo >= 1:
                return [(v, f"{10.0 ** v:g}" if -3 <= v <= 4 else f"1e{v}") for v in range(lo, hi + 1, k)]
            return [(v, f"{10 ** v:.3g}" if -3 < v < 4 else f"{10 ** v:.1e}".replace("e+", "e")) for v in (a, b)]
        raw = (b - a) / max(n, 1)
        mag = 10 ** math.floor(math.log10(raw))
        st = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw * 0.999)
        v, out = math.ceil(a / st - 1e-9) * st, []
        while v <= b + 1e-9 * st:
            out.append((v, f"{0.0 if abs(v) < 1e-9 * st else v:.6g}"))
            v += st
        return out
