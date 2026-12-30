"""The drawing area of the molecule sketcher: atoms and bonds drawn with the mouse on a tkinter canvas.

Click on an empty place: an atom. Click on an atom: it becomes the chosen element, or, if it is that already, the next atom grows
on it. Drag from an atom: a bond in that direction or to the atom under the pointer. Click on a bond: the chosen order. Right
click: charge, hydrogens, bond kinds, delete. The drawing itself is core.structure.molecule.Sketch."""
from __future__ import annotations

import math
import tkinter as tk

from core.structure import molecule as mo
from services.i18n.i18n import t
from ui import theme
from ui.textsize import fnt

SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
KEYS = {"c": "C", "n": "N", "o": "O", "h": "H", "f": "F", "s": "S", "p": "P", "l": "Cl", "b": "Br", "i": "I"}


def element_colour(el: str, p: dict) -> str:
    return {"O": p["err"], "N": p["sky_ink"], "S": p["amber_ink"], "P": p["amber_ink"], "F": p["ok"], "Cl": p["ok"], "Br": p["ok"], "I": p["ok"]}.get(el, p["ink"])


class SketchCanvas(tk.Canvas):
    def __init__(self, master, px: float = 1.0) -> None:
        super().__init__(master, highlightthickness=0, bd=0, takefocus=1, cursor="crosshair")
        self.px = px
        self.sketch = mo.Sketch()
        self.tool = "el:C"                                    # el:<symbol> | piece:<key> | move | erase
        self.order: float = 1
        self.hydrogens: list[int] = []
        self.bad: tuple = ()                                  # atoms the check complains about
        self.anchor: int | None = None                        # the atom that points at the surface
        self.on_change = lambda: None
        self.on_error = lambda exc: None
        self.on_key = lambda what, value: None                # a letter or number chose an element or a bond order
        self.scale_px = 26.0 * px
        self.offset = [0.0, 0.0]                              # screen position of (0, 0) from the middle of the canvas
        self._press = None
        self._hover = None
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<ButtonPress-1>", self._down)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._up)
        self.bind("<ButtonPress-2>", self._pan_start)
        self.bind("<B2-Motion>", self._pan)
        self.bind("<ButtonRelease-3>", self._menu)
        self.bind("<Motion>", self._move)
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<MouseWheel>", lambda e: self.zoom(1.12 if e.delta > 0 else 0.89, e.x, e.y))
        self.bind("<Button-4>", lambda e: self.zoom(1.12, e.x, e.y))
        self.bind("<Button-5>", lambda e: self.zoom(0.89, e.x, e.y))
        self.bind("<Key>", self._key)
        for seq in ("<Control-z>", "<Control-Z>"):
            self.bind(seq, lambda _e: self.undo() or "break")
        for seq in ("<Control-y>", "<Control-Y>"):
            self.bind(seq, lambda _e: self.redo() or "break")

    # -------------------------------------------------------------------------------- positions
    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        return self.winfo_width() / 2 + self.offset[0] + x * self.scale_px, self.winfo_height() / 2 + self.offset[1] - y * self.scale_px

    def to_world(self, sx: float, sy: float) -> tuple[float, float]:
        return (sx - self.winfo_width() / 2 - self.offset[0]) / self.scale_px, -(sy - self.winfo_height() / 2 - self.offset[1]) / self.scale_px

    def zoom(self, k: float, sx: float | None = None, sy: float | None = None) -> None:
        sx = self.winfo_width() / 2 if sx is None else sx
        sy = self.winfo_height() / 2 if sy is None else sy
        x, y = self.to_world(sx, sy)
        self.scale_px = max(8.0, min(120.0, self.scale_px * k))
        a, b = self.to_screen(x, y)
        self.offset[0] += sx - a
        self.offset[1] += sy - b
        self.draw()

    def fit(self) -> None:
        """The whole drawing in view, not larger than the usual size."""
        p = self.sketch.xy()
        self.scale_px, self.offset = 26.0 * self.px, [0.0, 0.0]
        if len(p):
            lo, hi = p.min(axis=0), p.max(axis=0)
            w, h = max(1, self.winfo_width() - 90 * self.px), max(1, self.winfo_height() - 70 * self.px)
            self.scale_px = max(8.0, min(self.scale_px * 1.3, w / max(hi[0] - lo[0], 0.1), h / max(hi[1] - lo[1], 0.1)))
            mid = (lo + hi) / 2
            self.offset = [-mid[0] * self.scale_px, mid[1] * self.scale_px]
        self.draw()

    def hit(self, sx: float, sy: float):
        """("atom", index), ("bond", bond) or None."""
        best, r = None, max(9.0 * self.px, 0.4 * self.scale_px)
        for i, a in enumerate(self.sketch.atoms):
            x, y = self.to_screen(a.x, a.y)
            d = math.hypot(sx - x, sy - y)
            if d <= r:
                best, r = ("atom", i), d
        if best:
            return best
        r = 7.0 * self.px
        for b in self.sketch.bonds:
            (x1, y1), (x2, y2) = (self.to_screen(self.sketch.atoms[k].x, self.sketch.atoms[k].y) for k in (b.a, b.b))
            n = (x2 - x1) ** 2 + (y2 - y1) ** 2
            u = max(0.0, min(1.0, ((sx - x1) * (x2 - x1) + (sy - y1) * (y2 - y1)) / n)) if n else 0.0
            d = math.hypot(sx - x1 - u * (x2 - x1), sy - y1 - u * (y2 - y1))
            if d <= r:
                best, r = ("bond", b), d
        return best

    # -------------------------------------------------------------------------------- mouse
    def _down(self, e) -> None:
        self.focus_set()
        self._press = {"at": (e.x, e.y), "hit": self.hit(e.x, e.y), "moved": False, "marked": False, "off": list(self.offset)}

    def _drag(self, e) -> None:
        p = self._press
        if p is None:
            return
        if not p["moved"] and math.hypot(e.x - p["at"][0], e.y - p["at"][1]) < 5 * self.px:
            return
        p["moved"] = True
        kind = p["hit"][0] if p["hit"] else None
        if self.tool == "move":
            if kind == "atom":
                if not p["marked"]:
                    self.sketch.mark()
                    p["marked"] = True
                self.sketch.move(p["hit"][1], *self.to_world(e.x, e.y))
            else:
                self.offset = [p["off"][0] + e.x - p["at"][0], p["off"][1] + e.y - p["at"][1]]
            self.draw()
        elif self.tool.startswith("el:") and kind == "atom":
            self.draw()
            a = self.sketch.atoms[p["hit"][1]]
            x2, y2 = self._target(p["hit"][1], e.x, e.y)[1]
            self.create_line(*self.to_screen(a.x, a.y), x2, y2, fill=theme.palette()["accent"], width=2 * self.px, dash=(4, 3))

    def _target(self, i: int, sx: float, sy: float):
        """Where a dragged bond ends: (atom index or None, screen point, angle). Free ends snap to 30 degree steps."""
        h = self.hit(sx, sy)
        if h and h[0] == "atom" and h[1] != i:
            a = self.sketch.atoms[h[1]]
            return h[1], self.to_screen(a.x, a.y), 0.0
        a = self.sketch.atoms[i]
        x, y = self.to_world(sx, sy)
        ang = round(math.atan2(y - a.y, x - a.x) / (math.pi / 6)) * math.pi / 6
        return None, self.to_screen(a.x + mo.BOND * math.cos(ang), a.y + mo.BOND * math.sin(ang)), ang

    def _up(self, e) -> None:
        p, self._press = self._press, None
        if p is None:
            return
        if p["moved"]:
            if self.tool == "move":
                self._changed() if p["marked"] else None
            elif self.tool.startswith("el:") and p["hit"] and p["hit"][0] == "atom":
                i = p["hit"][1]
                j, _xy, ang = self._target(i, e.x, e.y)
                if j is None:
                    self.sketch.grow(i, self.tool[3:], self.order, ang)
                else:
                    self.sketch.connect(i, j, self.order)
                self._changed()
            else:
                self.draw()
            return
        self.click(e.x, e.y)

    def click(self, sx: float, sy: float) -> None:
        h, s = self.hit(sx, sy), self.sketch
        x, y = self.to_world(sx, sy)
        kind, what = h if h else (None, None)
        try:
            if self.tool == "erase":
                if kind is None:
                    return
                self.erase(h)
                return
            if self.tool == "move":
                return
            if self.tool.startswith("piece:"):
                key = self.tool[6:]
                if kind == "bond" and key in mo.RINGS:
                    s.fuse(key, what)
                else:
                    s.add_piece(key, x, y, atom=what if kind == "atom" else None)
            elif kind == "bond":
                s.click_bond(what, self.order)
            else:
                el = self.tool[3:]
                if kind is None:
                    s.add_atom(el, x, y)
                elif s.atoms[what].el != el:
                    s.set_element(what, el)
                else:
                    s.grow(what, el, self.order)
        except mo.MoleculeError as exc:
            self.draw()
            self.on_error(exc)
            return
        self._changed()

    def erase(self, h) -> None:
        if h[0] == "atom":
            self.sketch.delete_atom(h[1])
            if self.anchor is not None:
                self.anchor = None if self.anchor == h[1] else self.anchor - (self.anchor > h[1])
        else:
            self.sketch.delete_bond(h[1])
        self._hover = None
        self._changed()

    def _pan_start(self, e) -> None:
        self._panning = (e.x, e.y, *self.offset)

    def _pan(self, e) -> None:
        x, y, a, b = self._panning
        self.offset = [a + e.x - x, b + e.y - y]
        self.draw()

    def _move(self, e) -> None:
        self._set_hover(self.hit(e.x, e.y))

    def _set_hover(self, h) -> None:
        if h != self._hover:
            self._hover = h
            self._mark_hover()

    def _mark_hover(self) -> None:
        self.delete("hover")
        if not self._hover:
            return
        kind, what = self._hover
        c, s = theme.palette()["accent"], self.sketch
        if kind == "atom" and what < len(s.atoms):
            x, y = self.to_screen(s.atoms[what].x, s.atoms[what].y)
            r = max(9 * self.px, 0.38 * self.scale_px)
            self.create_oval(x - r, y - r, x + r, y + r, outline=c, width=max(1, 1.5 * self.px), tags="hover")
        elif kind == "bond" and any(b is what for b in s.bonds):
            pts = [self.to_screen(s.atoms[k].x, s.atoms[k].y) for k in (what.a, what.b)]
            x, y = (pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2
            r = 7 * self.px
            self.create_rectangle(x - r, y - r, x + r, y + r, outline=c, width=max(1, 1.5 * self.px), tags="hover")

    # -------------------------------------------------------------------------------- keys, undo
    def _key(self, e) -> str | None:
        if e.state & 0x4:                                     # Control
            return None
        k = (e.char or e.keysym or "").lower()
        if e.keysym in ("Delete", "BackSpace"):
            if self._hover:
                self.erase(self._hover)
        elif k in KEYS:
            self.on_key("el", KEYS[k])
        elif k in ("1", "2", "3", "4"):
            self.on_key("order", mo.ORDERS[int(k) - 1])
        else:
            return None
        return "break"

    def undo(self) -> None:
        if self.sketch.undo():
            self._changed()

    def redo(self) -> None:
        if self.sketch.redo():
            self._changed()

    def _changed(self) -> None:
        self._hover = None
        if self.anchor is not None and self.anchor >= len(self.sketch.atoms):
            self.anchor = None
        self.on_change()

    # -------------------------------------------------------------------------------- right-click menu
    def menu_for(self, h) -> tk.Menu | None:
        if not h:
            return None
        s, m = self.sketch, tk.Menu(self, tearoff=0)

        def do(fn, *a):
            return lambda: (fn(*a), self._changed())
        if h[0] == "atom":
            i = h[1]
            a = s.atoms[i]
            for text, q in ((t("mb_charge_up"), a.charge + 1), (t("mb_charge_down"), a.charge - 1), (t("mb_charge_none"), 0)):
                m.add_command(label=text, command=do(s.set_charge, i, q), state="disabled" if q == a.charge or abs(q) > 4 else "normal")
            sub = tk.Menu(m, tearoff=0)
            self._h_var = tk.StringVar(master=self, value="" if a.h is None else str(a.h))
            for text, n in [(t("mb_h_auto"), None)] + [(str(k), k) for k in range(5)]:
                sub.add_radiobutton(label=text, value="" if n is None else str(n), variable=self._h_var, command=do(s.set_hydrogens, i, n))
            m.add_cascade(label=t("mb_hydrogens"), menu=sub)
            m.add_separator()
            self._a_var = tk.BooleanVar(master=self, value=self.anchor == i)
            m.add_checkbutton(label=t("mb_anchor"), variable=self._a_var, command=lambda: self.set_anchor(None if self.anchor == i else i))
        else:
            b = h[1]
            self._o_var = tk.StringVar(master=self, value=f"{b.order:g}/{b.wedge}")
            for o, key in zip(mo.ORDERS, ("mb_single", "mb_double", "mb_triple", "mb_aromatic")):
                m.add_radiobutton(label=t(key), value=f"{o:g}/0", variable=self._o_var, command=do(s.connect, b.a, b.b, o))
            # the narrow end is at the atom with more neighbours: the stereocentre
            start = b.a if b.wedge or len(s.neighbours(b.a)) >= len(s.neighbours(b.b)) else b.b
            m.add_radiobutton(label=t("mb_wedge"), value="1/1", variable=self._o_var, command=do(s.set_wedge, b, 1, start))
            m.add_radiobutton(label=t("mb_hash"), value="1/-1", variable=self._o_var, command=do(s.set_wedge, b, -1, start))
        m.add_separator()
        m.add_command(label=t("mb_delete"), command=lambda: self.erase(h))
        return m

    def set_anchor(self, i: int | None) -> None:
        self.anchor = i
        self._changed()

    def _menu(self, e) -> None:
        m = self.menu_for(self.hit(e.x, e.y))
        if m is None:
            return
        p = theme.palette()
        for q in (m, *[m.nametowidget(m.entrycget(k, "menu")) for k in range(m.index("end") + 1) if m.type(k) == "cascade"]):
            q.configure(bg=p["surface"], fg=p["ink"], activebackground=p["sel"], activeforeground=p["ink"], disabledforeground=p["muted"], selectcolor=p["ink"])
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # -------------------------------------------------------------------------------- picture
    def label(self, i: int) -> tuple[str, str, str]:
        """(element, hydrogens, charge) as drawn; "" for the element: a plain corner of the carbon skeleton."""
        a = self.sketch.atoms[i]
        h = self.hydrogens[i] if i < len(self.hydrogens) else 0
        n = len(self.sketch.neighbours(i))
        if a.el == "C" and n >= 2 and not a.charge and a.h is None and i not in self.bad:
            return "", "", ""
        q = "" if not a.charge else (str(abs(a.charge)).translate(SUP) if abs(a.charge) > 1 else "") + ("⁺" if a.charge > 0 else "⁻")
        return a.el, ("H" + (str(h).translate(SUB) if h > 1 else "")) if h else "", q

    def draw(self) -> None:
        self.delete("all")
        p, s, w = theme.palette(), self.sketch, max(1.0, 1.6 * self.px)
        self.configure(bg=p["surface"])
        size = int(max(8, min(20, 11 * self.scale_px / (26.0 * self.px))))
        font = (theme.FONT, size)
        xy = [self.to_screen(a.x, a.y) for a in s.atoms]
        labels = [self.label(i) for i in range(len(s.atoms))]
        clear = size * float(self.tk.call("tk", "scaling")) * 0.75
        if not s.atoms:
            self.create_text(self.winfo_width() / 2, self.winfo_height() / 2, text=t("mb_empty"), fill=p["muted"], font=fnt(theme.FONT, 10), justify="center",
                             width=max(120, self.winfo_width() - 40))
        for b in s.bonds:
            (x1, y1), (x2, y2) = xy[b.a], xy[b.b]
            n = math.hypot(x2 - x1, y2 - y1) or 1.0
            ux, uy = (x2 - x1) / n, (y2 - y1) / n
            c1, c2 = (min(clear, 0.4 * n) if labels[k][0] else 0.0 for k in (b.a, b.b))
            x1, y1, x2, y2 = x1 + ux * c1, y1 + uy * c1, x2 - ux * c2, y2 - uy * c2
            vx, vy, gap = -uy, ux, max(3.0, 0.15 * self.scale_px)

            def line(off, short=0.0, **kw):
                self.create_line(x1 + vx * off + ux * short, y1 + vy * off + uy * short, x2 + vx * off - ux * short, y2 + vy * off - uy * short,
                                 fill=p["ink"], width=w, capstyle="round", **kw)
            if b.wedge > 0:
                g = 0.55 * gap
                self.create_polygon(x1, y1, x2 + vx * g, y2 + vy * g, x2 - vx * g, y2 - vy * g, fill=p["ink"], outline=p["ink"])
            elif b.wedge < 0:
                k_n = max(5, int(n / (4 * self.px)))
                for k in range(1, k_n + 1):
                    f = k / k_n
                    g, x, y = 0.55 * gap * f, x1 + (x2 - x1) * f, y1 + (y2 - y1) * f
                    self.create_line(x + vx * g, y + vy * g, x - vx * g, y - vy * g, fill=p["ink"], width=max(1.0, w * 0.8))
            elif b.order == 3:
                line(0)
                line(gap)
                line(-gap)
            elif b.order == 1:
                line(0)
            else:
                side = self._inner_side(b, xy, (vx, vy))
                dash = {"dash": (4, 3)} if b.order == 1.5 else {}
                if side == 0 and b.order == 2:
                    line(gap / 2)
                    line(-gap / 2)
                else:
                    line(0)
                    line(gap * (side or 1), 0.0 if labels[b.a][0] or labels[b.b][0] else 0.18 * self.scale_px, **dash)
        for i, (x, y) in enumerate(xy):
            el, h, q = labels[i]
            if i == self.anchor:
                r = 0.52 * self.scale_px
                self.create_oval(x - r, y - r, x + r, y + r, outline=p["accent"], width=w, dash=(2, 2))
            if i in self.bad:
                r = 0.42 * self.scale_px
                self.create_oval(x - r, y - r, x + r, y + r, outline=p["err"], width=w * 1.3)
            if not el:
                continue
            colour = element_colour(el, p)
            it = self.create_text(x, y, text=el, fill=colour, font=font)
            box = self.bbox(it)
            nb = [xy[j][0] - x for j, _b in s.neighbours(i)]
            left = bool(nb) and max(nb) > 0.3 * self.scale_px and min(nb) > -0.3 * self.scale_px      # bonds only to the right: HO–
            if h:
                self.create_text(*((box[0] + 1, y) if left else (box[2] - 1, y)), text=h, fill=colour, font=font, anchor="e" if left else "w")
            if q:
                right = box[2] if left or not h else self.bbox(self.find_all()[-1])[2]
                self.create_text(right - 1, y - 0.35 * size * self.px, text=q, fill=colour, font=font, anchor="w")
        self._mark_hover()

    def _inner_side(self, b, xy, v) -> int:
        """The side of a double bond its second line goes to: into the ring or towards more neighbours; 0: evenly."""
        s = self.sketch
        mid = ((xy[b.a][0] + xy[b.b][0]) / 2, (xy[b.a][1] + xy[b.b][1]) / 2)
        near = [j for k in (b.a, b.b) for j, _x in s.neighbours(k) if j not in (b.a, b.b)]
        ring = self._ring(b)
        pts = [xy[j] for j in (ring or near)]
        if not ring and (len(s.neighbours(b.a)) == 1 or len(s.neighbours(b.b)) == 1):
            return 0
        d = sum((x - mid[0]) * v[0] + (y - mid[1]) * v[1] for x, y in pts)
        return 0 if abs(d) < 1e-3 * self.scale_px else (1 if d > 0 else -1)

    def _ring(self, b) -> list[int]:
        """The other atoms of a smallest ring this bond is in; [] outside rings."""
        s, before, todo = self.sketch, {b.a: None}, [b.a]
        while todo:
            i = todo.pop(0)
            for j, x in s.neighbours(i):
                if x is b or j in before:
                    continue
                before[j] = i
                if j == b.b:
                    out, k = [], i
                    while k is not None and k != b.a:
                        out.append(k)
                        k = before[k]
                    return out
                todo.append(j)
        return []
