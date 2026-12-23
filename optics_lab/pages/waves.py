"""Tab 3: diffraction at an opening on a screen that moves away, and two- and many-beam interference."""
from __future__ import annotations

import numpy as np

from lab_common.page import C1, C2, C3, C4
from optics_lab import diffraction as D
from optics_lab.constants import C
from optics_lab.materials import rgb
from optics_lab.pages.base import OpticsPage, shade

STEPS = 36


class WavesPage(OpticsPage):
    key, kinds, seconds, repeats = "waves", D.SHAPES + ("michelson", "fabry"), 6.0, False

    def form(self, kind):
        self.field("lam", "lam", 632.8)
        if kind in D.SHAPES:
            size = {"circle": 1, "slit": 0.4, "double": 0.15, "grating": 0.08, "square": 1, "gauss": 0.4}[kind]
            self.field("size", "size_g" if kind == "gauss" else "size_mm", size)
            if kind in ("double", "grating"):
                self.field("gap", "gap_s", 0.6 if kind == "double" else 0.25)
            if kind == "grating":
                self.field("count", "count", 8)
            self.field("place", "place", "near", {"near": self.t("near"), "far": self.t("far")})
            self.field("z", "z_m", 1)
            self.field("window", "window", 5)
        elif kind == "michelson":
            self.field("path", "path", 50)
            self.field("width", "width_nm", 1)
            self.field("split", "split", 50)
        else:
            self.field("refl", "refl", 90)
            self.field("gap", "gap_fp", 1)
            self.field("index", "index", 1)

    def compute(self):
        lam = self.lam() * 1e-6
        self.colour, self.lam_ = rgb(lam * 1e6), lam
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], []
        self.frames_, self.rows = [], None
        self.ready = False
        if self.kind in D.SHAPES:
            self.diffract(lam)
            return
        (self.michelson if self.kind == "michelson" else self.fabry)(lam)
        self.done_()

    def done_(self):
        self.ready = True
        if not self.playing:
            self.u = 1.0
        self.show()

    def start(self):
        self.playing = True                                                # the pictures of a run start at the opening
        try:
            super().start()
        except ValueError:
            self.playing = self.running = False
            raise

    # ------------------------------------------------------------ diffraction
    def diffract(self, lam):
        t = self.t
        self.size = self.num("size", "size_mm", 1e-3, 100) * 1e-3
        self.gap = self.num("gap", "gap_s", 1e-3, 100) * 1e-3 if "gap" in self.vars else 0.0
        self.count = self.num("count", "count", 2, 200, True) if "count" in self.vars else 5
        side, z = self.num("window", "window", 0.01, 500) * 1e-3, self.num("z", "z_m", 1e-6, 1e5)
        span = self.size + (self.gap * ({"double": 1, "grating": self.count - 1}.get(self.kind, 0)))
        if span > 0.9 * side:
            raise ValueError(t("w_window", w=1e3 * span))
        if self.size < 3 * side / 512:
            raise ValueError(t("w_coarse", w=1e3 * self.size * 512 / 3))
        f = D.opening(self.kind, self.size, self.gap, self.count, side, 512)
        self.far, self.z = self.get("place") == "far", z
        zs = [z] if self.far else list(np.geomspace(z / 60, z, STEPS))
        far, colour = self.far, self.colour

        def run(put, stopped):
            out = []
            for q in zs:
                g = D.fraunhofer(f, lam, q) if far else D.propagate(f, lam, q)
                i = g.intensity
                n = i.shape[0]
                keep = slice(n // 4, 3 * n // 4) if g.method != "spectrum" else slice(0, n)
                out.append((q, g.x[keep], i[n // 2][keep], shade(i[keep, keep], colour, 0.45), g.method))
                if stopped():
                    return
            put("frames", out)
        self.app.work(self, run)
        self.span = span if self.kind != "gauss" else 2 * span
        nf = D.fresnel_number(self.span, lam, z)
        self.lines_ = [t("w_nf", n=nf, k=t("w_near" if nf > 0.5 else "w_far"))]
        if self.kind == "circle":
            self.lines_.append(t("w_airy", r=1e3 * D.airy_radius(self.size, lam, z)))
        elif self.kind in ("slit", "square"):
            self.lines_.append(t("w_slit", r=1e3 * lam * z / self.size))
        elif self.kind in ("double", "grating"):
            self.lines_.append(t("w_order", r=1e3 * lam * z / self.gap))
            if self.kind == "grating":
                self.lines_ += [t("w_talbot", z=D.talbot(self.gap, lam)), t("w_resolve", r=self.count)]
        if self.kind in ("circle",) and not self.far:
            self.lines_.append(t("w_axis", i=4 * np.sin(np.pi * nf / 2) ** 2))
        self.at = -1
        self.info(self.lines_)
        self.app.say(t("computing"))

    def message(self, kind, data):
        if kind == "frames":
            self.frames_ = data
            self.lines_.append(self.t("w_method", m=self.t("m_" + data[-1][4])))
            self.done_()
            self.app.view.draw()

    def show(self):
        if self.kind not in D.SHAPES:
            self.moving()
            return
        k = min(int(self.u * len(self.frames_)), len(self.frames_) - 1)
        if k == self.at:
            return
        self.at = k
        z, x, y, img, _m = self.frames_[k]
        t, pl, v = self.t, self.app.plots, self.app.view
        v.show_image(img)
        v.caption = [t("w_cap_far" if self.far else "w_cap", z=z), t("w_side", s=1e3 * (x[-1] - x[0]))]
        far = D.far_formula(self.kind, x, self.size, self.lam_, z, self.gap, self.count)
        ser = [("line", 1e3 * x, y / max(y.max(), 1e-300), C1, t("computed"))]
        if self.far or D.fresnel_number(self.span, self.lam_, z) < 0.3:
            ser.append(("line", 1e3 * x, far, C4, t("formula")))
        pl[0].show(t("p_screen"), ser, "x (mm)", "", ylim=(0, 1.05))
        pl[1].show(t("p_log"), [("line", 1e3 * x, np.maximum(y / max(y.max(), 1e-300), 1e-6), C2, "")], "x (mm)", "", logy=True, ylim=(1e-6, 1.5))
        if not self.far:
            zs = np.array([q[0] for q in self.frames_])
            ax = np.array([q[2][len(q[2]) // 2] for q in self.frames_])
            pl[2].show(t("p_axis"), [("line", zs, ax, C3, "")], "z (m)", "I/I₀", logx=True, marks=[(z, C4, "")])
        else:
            pl[2].blank()
        self.info(self.lines_)
        self.rows = ["x_mm", "relative_intensity", "far_field_formula"], np.column_stack([1e3 * x, y / max(y.max(), 1e-300), far]).tolist(), f"{self.kind}, {1e9 * self.lam_:g} nm, z = {z:.6g} m"

    # ---------------------------------------------------------- interference
    def michelson(self, lam):
        t, pl = self.t, self.app.plots
        self.path_ = self.num("path", "path", 0.01, 1e6) * 1e-6
        width, s = self.num("width", "width_nm", 0, 1000) * 1e-9, self.num("split", "split", 0, 100) / 100
        lc = D.coherence_length(lam, width) if width > 0 else np.inf
        d = np.linspace(-1, 1, 2001) * max(self.path_, 3 * lam)
        a, _b = D.two_beam(d, lam, lc, s)
        self.fringe = lambda q: D.two_beam(q, lam, lc, s)  # noqa: E731
        k = 2 * s * (1 - s)
        env = np.exp(-(d / lc) ** 2) if np.isfinite(lc) else np.ones_like(d)
        pl[0].show(t("p_fringes"), [("line", 1e6 * d, a, C1, ""), ("line", 1e6 * d, k * (1 + env), C4, ""), ("line", 1e6 * d, k * (1 - env), C4, "")], t("path_ax"), "", ylim=(0, 1.02))
        q = np.linspace(-3, 3, 400) * lam
        x, y = self.fringe(q)
        pl[1].show(t("p_zoom"), [("line", 1e6 * q, x, C1, t("out_a")), ("line", 1e6 * q, y, C2, t("out_b"))], t("path_ax"), "", ylim=(0, 1.02))
        g = np.linspace(0, max(self.path_, 2.5 * lc if np.isfinite(lc) else 0), 200)
        pl[2].show(t("p_contrast"), [("line", 1e6 * g, np.exp(-(g / lc) ** 2) if np.isfinite(lc) else np.ones_like(g), C3, "")], t("path_ax"), "", ylim=(0, 1.05), marks=[(1e6 * self.path_, C4, "")])
        self.lines_ = [t("w_count", n=self.path_ / lam), t("w_contrast", v=100 * float(np.exp(-(self.path_ / lc) ** 2)) if np.isfinite(lc) else 100), t("w_lc", l=1e6 * lc) if np.isfinite(lc) else t("w_lc_inf")]
        self.info(self.lines_)
        self.rows = ["path_um", "output_a"], np.column_stack([1e6 * d, a]).tolist(), f"Michelson, {1e9 * lam:g} nm, line width {1e9 * width:g} nm"
        self.lc = lc

    def fabry(self, lam):
        t, pl = self.t, self.app.plots
        r, gap, n = self.num("refl", "refl", 0.1, 99.999) / 100, self.num("gap", "gap_fp", 1e-3, 1e5) * 1e-3, self.num("index", "index", 1, 5)
        f = self.fp = D.FabryPerot(r, gap, n)
        fsr = f.fsr()
        m = np.round(C / lam / fsr)
        x = np.linspace(-1.2, 1.2, 3001)
        x = np.unique(np.concatenate([x] + [j + np.linspace(-3, 3, 301) / f.finesse() for j in (-1, 0, 1)]))
        x = x[abs(x) <= 1.2]
        y = f.transmission((m + x) * fsr)
        pl[0].show(t("p_airy"), [("line", x * fsr / 1e9, y, C1, "")], t("nu_ax"), "T", ylim=(0, 1.03))
        rr = np.linspace(0.02, 0.995, 200)
        pl[1].show(t("p_finesse"), [("line", 100 * rr, [D.FabryPerot(q, gap).finesse() for q in rr], C2, "")], "R (%)", "", logy=True, ylim=(0.3, 1000), marks=[(100 * r, C4, f"{100 * r:g}")])
        a = np.linspace(0, 0.03, 1500)
        pl[2].show(t("p_angle"), [("line", 1e3 * a, f.transmission(m * fsr, a), C3, "")], "mrad", "T", ylim=(0, 1.03))
        self.lines_ = [t("w_fsr", a=fsr / 1e9, b=1e9 * lam ** 2 * fsr / C), t("w_fin", f=f.finesse()), t("w_width", w=fsr / f.finesse() / 1e6), t("w_coef", c=f.coefficient()),
                       t("w_life", p=1e9 * f.photon_lifetime()), t("w_power", r=C / lam / (fsr / f.finesse()))]
        self.info(self.lines_)
        self.rows = ["detuning_GHz", "transmission"], np.column_stack([x * fsr / 1e9, y]).tolist(), f"Fabry-Perot, R = {100 * r:g} %, gap {1e3 * gap:g} mm, n = {n:g}"
        self.order = m

    def moving(self):
        v = self.app.view
        n = 300
        x = np.linspace(-0.03, 0.03, n)
        r = np.hypot(x[None, :], x[:, None])
        c = np.cos(np.arctan(r))
        if self.kind == "michelson":                                       # the mirror moves by half the path
            d = self.path_ * self.u
            total = d if d > 0 else 0.0
            vis = np.exp(-(total / self.lc) ** 2) if np.isfinite(self.lc) else 1.0
            img = 0.5 * (1 + vis * np.cos(2 * np.pi * (4e-3 + total) * c / self.lam_))
            v.caption = [self.t("w_cap_mi", p=1e6 * total), self.t("w_cap_vis", v=100 * vis)]
        else:
            nu = (self.order + self.u) * self.fp.fsr()
            img = self.fp.transmission(nu, np.arctan(r))
            v.caption = [self.t("w_cap_fp", p=self.u)]
        img = img * np.exp(-(r / 0.025) ** 4)
        v.show_image(shade(img, self.colour, 0.9, 1.0))

    def table(self):
        return self.rows if self.ready else None
