"""Tab 1: a Gaussian beam through lenses, mirrors, plates and rods, and the mode of a two-mirror resonator."""
from __future__ import annotations

import numpy as np

from lab_common.page import C1, C2, C3, C4
from optics_lab import beams as B
from optics_lab.constants import C
from optics_lab.materials import rgb
from optics_lab.pages.base import OpticsPage, disc, tube

EXAMPLES = {"focus": "100; f50; 120", "expander": "60; f-50; 150; f200; 200", "relay": "100; f100; 200; f100; 150", "plate": "60; f60; 30; n1.52x15; 40", "rod": "40; g1.6x0.05x60; 40"}


class BeamPage(OpticsPage):
    key, kinds, seconds = "beam", ("path", "cavity"), 5.0

    def form(self, kind):
        if kind == "path":
            self.field("example", "example", "focus", {k: self.t("x_" + k) for k in EXAMPLES})
            self.wide("system", "system", EXAMPLES["focus"])
            self.vars["example"].trace_add("write", lambda *_: self.put("system", EXAMPLES[self.get("example")]))
            self.field("lam", "lam", 632.8)
            self.field("w0", "w0", 1)
            self.field("m2", "m2", 1)
            self.field("power", "power", 1)
            self.field("at", "at", 150)
        else:
            self.field("lam", "lam", 1064)
            self.field("length", "cav_len", 300)
            self.pair("radii", ("r1", 500), ("r2", 400))
            self.field("order", "order", "0", {str(i): f"TEM{i}0" for i in range(4)})

    def compute(self):
        lam = self.lam() * 1e-6
        self.colour = rgb(lam * 1e6)
        (self.path if self.kind == "path" else self.cavity)(lam)
        self.ready = True
        self.show()

    # ------------------------------------------------------------------ path
    def path(self, lam):
        t, pl = self.t, self.app.plots
        w0, m2 = self.num("w0", "w0", 1e-3, 100) * 1e-3, self.num("m2", "m2", 1, 1000)
        try:
            system = B.parse_system(self.get("system"))
        except ValueError as exc:
            raise ValueError(t("bad_system", s=exc)) from None
        tr = self.tr = B.trace(system, w0, lam, m2)
        end = tr.z[-1]
        at = min(self.num("at", "at", 0, 1e6) * 1e-3, end)
        w = float(np.interp(at, tr.z, tr.w))
        p = self.num("power", "power", 0, 1e9)
        self.stage(tr.z, tr.w, [(z, e.kind, e.value) for z, e in tr.marks])
        pl[0].show(t("p_width"), [("line", 1e3 * tr.z, 1e3 * tr.w, C1, ""), ("line", 1e3 * tr.z, -1e3 * tr.w, C1, "")], "z (mm)", "mm",
                   ylim=(-1100 * tr.w.max(), 1100 * tr.w.max()), marks=[(1e3 * at, C4, f"{1e3 * at:.4g} mm")])
        r = np.linspace(-3 * w, 3 * w, 200)
        peak = B.irradiance(p, w)
        f, unit = next((q for q in ((1e-13, "GW/cm²"), (1e-10, "MW/cm²"), (1e-7, "kW/cm²")) if peak * q[0] >= 1), (1e-4, "W/cm²"))
        pl[1].show(t("p_profile"), [("line", 1e3 * r, f * peak * np.exp(-2 * (r / w) ** 2), C2, "")], "r (mm)", unit)
        pl[2].show(t("p_gouy"), [("line", 1e3 * tr.z, np.degrees(tr.gouy), C3, "")], "z (mm)", "°")
        zr = B.rayleigh(w0, lam, m2)
        lines = [t("b_start", zr=B_mm(zr), d=1e3 * lam * m2 / (np.pi * w0))]
        lines += [t("b_waist", z=1e3 * z, w=1e6 * v, r=B_mm(q)) for z, v, q in tr.waists if z > 1e-9][:4]
        lines += [t("b_at", z=1e3 * at, d=2e3 * w, i=f * peak, u=unit), t("b_end", d=2e3 * tr.w[-1]), t("b_note")]
        self.info(lines)
        self.rows = ["z_mm", "w_mm", "gouy_deg"], np.column_stack([1e3 * tr.z, 1e3 * tr.w, np.degrees(tr.gouy)]).tolist(), f"{self.get('system')}, {1e9 * lam:g} nm, w0 = {1e3 * w0:g} mm, M2 = {m2:g}"

    # ---------------------------------------------------------------- cavity
    def cavity(self, lam):
        t, pl = self.t, self.app.plots
        length = self.num("length", "cav_len", 0.01, 1e6) * 1e-3
        r = [self.num(k, "radii", -1e7, 1e7) * 1e-3 or np.inf for k in ("r1", "r2")]
        res = B.Resonator(length, *r, lam)
        g1, g2 = res.g
        m = res.mode()
        a = np.linspace(-3, 3, 400)
        with np.errstate(divide="ignore"):
            edge = 1 / a
        dot = ("points", np.clip([g1], -2.9, 2.9), np.clip([g2], -2.9, 2.9), C3 if m else C4, t("b_stable") if m else t("b_unstable"))
        pl[0].show(t("p_stable"), [("line", a[a > 0], np.where(edge < 3.2, edge, np.nan)[a > 0], C1, ""), ("line", a[a < 0], np.where(edge > -3.2, edge, np.nan)[a < 0], C1, ""), dot],
                   "g₁", "g₂", xlim=(-3, 3), ylim=(-3, 3), marks=[(0, "#94a3b8", "")])
        if m is None:
            self.stage(np.array([0, length]), np.array([1e-3, 1e-3]), [(0, "mirror", r[0]), (length, "mirror", r[1])], empty=True)
            for g in pl[1:]:
                g.blank()
            self.rows = None
            self.info([t("b_g", a=g1, b=g2, c=g1 * g2), t("b_no_mode")])
            return
        z = np.linspace(0, length, 200)
        w = m["w0"] * np.sqrt(1 + ((z - m["z0"]) / m["zr"]) ** 2)
        self.stage(z, w, [(0, "mirror", r[0]), (length, "mirror", r[1])])
        pl[1].show(t("p_width"), [("line", 1e3 * z, 1e6 * w, C1, ""), ("line", 1e3 * z, -1e6 * w, C1, "")], "z (mm)", "µm", ylim=(-1.15e6 * w.max(), 1.15e6 * w.max()))
        n = int(self.get("order"))
        x = np.linspace(-1, 1, 300) * (2.2 + 0.5 * n)
        h = np.polynomial.hermite.hermval(np.sqrt(2) * x, [0] * n + [1])
        y = (h * np.exp(-x ** 2)) ** 2
        pl[2].show(t("p_mode"), [("line", x * 1e6 * m["w0"], y / y.max(), C2, f"TEM{n}0")], "x (µm)", "")
        self.info([t("b_g", a=g1, b=g2, c=g1 * g2), t("b_mode", w=1e6 * m["w0"], z=1e3 * m["z0"]), t("b_spots", a=1e6 * m["w1"], b=1e6 * m["w2"]),
                   t("b_fsr", a=res.fsr() / 1e6, b=res.transverse_spacing() / 1e6), t("b_round", a=2e9 * length / C)])
        self.rows = ["z_mm", "w_um"], np.column_stack([1e3 * z, 1e6 * w]).tolist(), f"L = {1e3 * length:g} mm, R1 = {1e3 * r[0]:g} mm, R2 = {1e3 * r[1]:g} mm, {1e9 * lam:g} nm"

    # --------------------------------------------------------------- picture
    def stage(self, z, w, marks, empty=False):
        """The beam along x from -1.35 to 1.35; its width is enlarged."""
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], []
        v.look(-0.35, 0.28, (0, 0, 0), 1.45)
        self.X = lambda q: -1.35 + 2.7 * np.asarray(q) / max(z[-1], 1e-12)  # noqa: E731
        k = 0.38 / w.max()
        self.zz, self.rr, self.empty = z, w * k, empty
        v.frames.append((np.array([[-1.45, 0, 0], [1.45, 0, 0]]), (70, 78, 98), 1, False))
        if not empty:
            dim = tuple(int(0.55 * c) for c in self.colour)
            for s in range(8):
                f = s * np.pi / 4
                v.frames.append((np.column_stack([self.X(z), self.rr * np.cos(f), self.rr * np.sin(f)]), dim, 1, False))
        for q, kind, value in marks:
            x = float(self.X(q))
            col = {"lens": (120, 190, 255), "mirror": (215, 215, 225)}.get(kind, (120, 220, 190))
            v.frames.append((disc(x, 0.5), col, 1.5, True))
            v.faces.append((disc(x, 0.5), col, 0.16 if kind != "mirror" else 0.28))
            if kind in ("lens", "mirror"):
                v.labels.append(((x, 0, 0.55), ("f = " if kind == "lens" else "R = ") + (f"{1e3 * value:g} mm" if np.isfinite(value) else "∞")))
        v.caption = [self.t("b_scale", k=k / (2.7 / max(z[-1], 1e-12)))]

    def show(self):
        if self.empty:
            return
        s = (np.arange(9) + self.u * 9 % 1) / 9
        if self.kind == "cavity":
            s = np.concatenate([s, s[::-1]])[:9] if self.u < 0.5 else 1 - s
        x = s * self.zz[-1]
        pts = np.concatenate(tube(self.X(x), np.interp(x, self.zz, self.rr), 40))
        self.app.view.dots = (pts, np.tile(self.colour, (len(pts), 1)), 1.3, None)

    def table(self):
        return self.rows if self.ready else None


def B_mm(z: float) -> str:
    return f"{1e3 * z:.4g} mm" if z < 1 else f"{z:.4g} m"
