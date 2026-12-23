"""Tab 4: layered films; spectra, angles, the field inside; own n, k data from a file."""
from __future__ import annotations

from tkinter import filedialog

import numpy as np

from lab_common.page import C1, C2, C3, C4
from optics_lab import materials as M
from optics_lab import thinfilm as T
from optics_lab.pages.base import OpticsPage, box

STACKS = {"ar": "MgF2 q", "ar2": "MgF2 q; TiO2 h; Al2O3 q", "mirror": "(TiO2 q; SiO2 q)x8; TiO2 q", "filter": "(TiO2 q; SiO2 q)x4; TiO2 h; (SiO2 q; TiO2 q)x4", "gold": "Au 20"}
COLOURS = [(255, 170, 90), (110, 180, 255), (140, 230, 160), (230, 130, 230), (240, 225, 110), (150, 160, 255)]


class FilmPage(OpticsPage):
    key, kinds, seconds = "film", ("ar", "ar2", "mirror", "filter", "gold", "own"), 5.0

    def build(self):
        self.stack, self.loaded = STACKS["ar"], []
        super().build()

    def form(self, kind):
        self.stack = STACKS.get(kind, self.stack)
        self.wide("stack", "stack", self.stack)
        self.pair("around", ("front", "air"), ("back", "BK7"))
        self.field("lam0", "lam0", 550 if kind != "gold" else 600)
        self.pair("range", ("from", 440), ("to", 800))
        self.field("angle", "incidence", 0)
        self.field("pol", "pol", "u", {"u": self.t("pol_u"), "s": "s", "p": "p"})
        self.button("load_nk", self.load)

    def load(self, path=None):
        path = path or filedialog.askopenfilename(parent=self.app.root, filetypes=[("n, k", "*.csv *.txt *.dat *.nk"), ("*", "*.*")])
        if not path:
            return
        try:
            t = M.load_table(path)
        except (ValueError, OSError) as exc:
            raise ValueError(self.t("bad_table", e=exc)) from None
        self.loaded.append(t.name)
        lo, hi = 1000 * t.lam[0], 1000 * t.lam[-1]
        self.app.say(self.t("loaded", n=t.name, a=lo, b=hi, k=len(t.lam)))
        self.app.set_info(self.t("loaded_d", n=t.name, a=lo, b=hi, k=len(t.lam)))

    def compute(self):
        t, pl = self.t, self.app.plots
        lam0 = self.lam("lam0")
        front, back, text = self.get("front").strip(), self.get("back").strip(), self.get("stack")
        try:
            layers = T.parse_stack(text, lam0)
            for m in (front, back):
                M.complex_index(m, np.array([lam0]))
        except M.OutOfRange:
            raise
        except KeyError as exc:
            raise ValueError(t("bad_material", m=exc.args[0], k=", ".join(list(M.MATERIALS) + list(M.TABLES)))) from None
        except ValueError as exc:
            raise ValueError(t("bad_stack", s=exc)) from None
        if abs(complex(M.complex_index(front, np.array([lam0]))[0]).imag) > 0:
            raise ValueError(t("bad_front"))
        self.stack = text
        a, b = self.num("from", "range", 150, 20000) / 1000, self.num("to", "range", 150, 20000) / 1000
        if b <= a:
            raise ValueError(t("bad", f=t("range")))
        th, pol = np.radians(self.num("angle", "incidence", 0, 89.5)), self.get("pol")
        lam = np.linspace(a, b, 500)
        s = T.spectrum(front, layers, back, lam, th, pol)
        s["A"] = np.where(abs(s["A"]) < 1e-9, 0.0, s["A"])                 # rounding of 1 - R - T
        ser = [("line", 1000 * lam, 100 * s["R"], C1, "R"), ("line", 1000 * lam, 100 * s["T"], C3, "T")] + ([("line", 1000 * lam, 100 * s["A"], C4, "A")] if s["A"].max() > 1e-4 else [])
        pl[0].show(t("p_spectrum"), ser, "λ (nm)", "%", ylim=(0, 102), marks=[(1000 * lam0, "#94a3b8", "λ₀")])
        ang = np.linspace(0, 89.5, 180)
        l0 = np.array([lam0])
        rs, rp = [np.array([T.spectrum(front, layers, back, l0, np.radians(q), p)["R"][0] for q in ang]) for p in "sp"]
        pl[1].show(t("p_angles"), [("line", ang, 100 * rs, C1, "s"), ("line", ang, 100 * rp, C4, "p")], t("inc_ax"), "R (%)", ylim=(0, 102), marks=[(np.degrees(th), "#94a3b8", "")])
        z, e = T.field(front, layers, back, lam0)
        edges = np.concatenate([[0], np.cumsum([w for _m, w in layers])])
        pl[2].show(t("p_field"), [("line", 1000 * z, e, C2, "")], "z (nm)", "|E|²/|E₀|²", marks=[(1000 * q, "#94a3b8", "") for q in (edges if len(edges) < 30 else edges[[0, -1]])])
        now = T.spectrum(front, layers, back, l0, th, pol)
        now["A"] = np.where(abs(now["A"]) < 1e-9, 0.0, now["A"])
        bare = T.spectrum(front, [], back, l0, th, pol)["R"][0]
        self.R, self.T_ = float(now["R"][0]), float(now["T"][0])
        lines = [t("f_now", l=1000 * lam0, r=100 * self.R, t=100 * self.T_, a=100 * float(now["A"][0])), t("f_bare", r=100 * bare), t("f_layers", n=len(layers), d=1000 * edges[-1])]
        k = int(np.argmin(s["R"]))
        lines.append(t("f_least", r=100 * s["R"][k], l=1000 * lam[k]))
        high = s["R"] > 0.99
        if high.any():
            lines.append(t("f_band", a=1000 * lam[high][0], b=1000 * lam[high][-1]))
        if float(now["A"][0]) > 1e-4:
            part = now["layers"][:, 0]
            for i in np.argsort(-part)[:3]:
                if part[i] > 1e-4:
                    lines.append(t("f_part", i=i + 1, m=layers[i][0], a=100 * part[i]))
        lines += [f"{m}: n = {n.real:.4g}" + (f" + {n.imag:.3g}i" if n.imag else "") for m in dict.fromkeys(q for q, _w in layers) for n in [complex(M.complex_index(m, l0)[0])]][:5]
        self.info(lines)
        self.rows = ["wavelength_nm", "R", "T", "A"], np.column_stack([1000 * lam, s["R"], s["T"], s["A"]]).tolist(), f"{front} | {text} | {back}, angle {np.degrees(th):g} deg, {pol}"
        self.stage(layers, lam0, th)
        self.ready = True
        self.show()

    def stage(self, layers, lam0, th):
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], []
        v.look(-0.75, 0.22, (0, 0, 0), 1.35)
        d = np.array([w for _m, w in layers]) if layers else np.array([])
        thick = d / max(d.sum(), 1e-12) * min(0.9, 0.25 + 0.05 * len(layers)) if len(d) else d
        x = -thick.sum() / 2
        names = list(dict.fromkeys(m for m, _w in layers))
        if len(layers) <= 40:
            for (m, _w), h in zip(layers, thick):
                c = COLOURS[names.index(m) % len(COLOURS)]
                v.faces += [(q, c, 0.10) for q in box(x, x + h, 0.55, 0.55)]
                v.frames += [(q, tuple(int(0.6 * k) for k in c), 1, True) for q in box(x, x + h, 0.55, 0.55)[:2]]
                x += h
        self.x0, self.x1 = -thick.sum() / 2, thick.sum() / 2
        v.faces += [(q, (140, 150, 170), 0.07) for q in box(self.x1, self.x1 + 0.5, 0.55, 0.55)]
        v.legend = [(COLOURS[i % len(COLOURS)], m) for i, m in enumerate(names)] + [((140, 150, 170), self.get("back"))]
        self.colour = np.array(M.rgb(lam0))
        c, s = np.cos(th), np.sin(th)
        self.beams = [(np.array([self.x0 - 0.9 * c, -0.9 * s, 0.12]), np.array([self.x0, 0, 0.12]), 1.0), (np.array([self.x0, 0, 0.12]), np.array([self.x0 - 0.9 * c, 0.9 * s, 0.12]), self.R),
                      (np.array([self.x1, 0, 0.12]), np.array([self.x1 + 0.9, 0.25 * s, 0.12]), self.T_)]
        v.caption = [self.t("f_cap", r=100 * self.R, t=100 * self.T_)]

    def show(self):
        pts, col = [], []
        for a, b, p in self.beams:
            s = ((np.arange(16) + 3 * self.u * 16) / 16) % 1
            pts.append(a + (b - a) * s[:, None])
            col.append(np.tile(self.colour * max(p, 0) ** 0.5, (16, 1)))
        self.app.view.dots = (np.concatenate(pts), np.concatenate(col), 3.4, None)

    def table(self):
        return self.rows if self.ready else None
