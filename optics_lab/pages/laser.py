"""Tab 5: the life of a laser: switching on, giant pulses, locked modes."""
from __future__ import annotations

import numpy as np

from lab_common.page import C1, C2, C3, C4
from optics_lab import laser as L
from optics_lab.constants import C
from optics_lab.materials import LASERS, rgb
from optics_lab.pages.base import OpticsPage, disc, tube


def eng(v: float, unit: str) -> str:
    for f, p in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")):
        if abs(v) >= f:
            return f"{v / f:.4g} {p}{unit}"
    return f"0 {unit}" if v == 0 else f"{v:.3g} {unit}"


class LaserPage(OpticsPage):
    key, kinds, seconds, repeats = "laser", ("on", "active", "passive", "locked"), 7.0, False

    def form(self, kind):
        self.field("medium", "medium", "Nd:YAG" if kind != "locked" else "Ti:Al2O3", {k: self.t("l_" + k) for k in LASERS})
        self.vars["medium"].trace_add("write", lambda *_: self.suit())
        if kind == "locked":
            self.field("cav", "cavity_mm", 1500)
            self.field("modes", "modes", 41)
            self.field("shape", "spectrum", "flat", {"flat": self.t("sh_flat"), "gauss": self.t("sh_gauss")})
            self.field("lock", "lock", 100)
            return
        self.pair("crystal2", ("crystal", 10), ("cav", 150))
        self.field("spot", "spot", 200)
        self.pair("loss2", ("out", 5), ("loss", 2))
        self.field("pump", "pump", {"on": 0.3, "active": 1, "passive": 1}[kind])
        if kind == "active":
            self.field("hold", "hold", 200)
        elif kind == "passive":
            self.field("t0", "t0", 85)
            self.pair("absorber", ("cross", 15), ("esa", 20))

    def suit(self):
        """Ruby needs flash-lamp powers, Ti:sapphire a small spot."""
        if self.kind == "locked":
            return
        m = self.get("medium")
        for k, v in {"Ruby": dict(crystal=50, spot=1000, out=30, loss=5, pump=600 if self.kind == "on" else 1500, hold=3000), "Ti:Al2O3": dict(crystal=5, spot=30, out=3, loss=2, pump=3, hold=3),
                     }.get(m, dict(crystal=10, spot=200, out=5, loss=2, pump=0.3 if self.kind == "on" else 1, hold=200)).items():
            if k in self.vars:
                self.put(k, v)

    def apply(self, act, val):
        return super().apply("pump" if act == "power" else act, val)

    def read(self) -> L.Laser:
        n = self.num
        return L.Laser(self.get("medium"), n("crystal", "crystal2", 0.01, 1e4) * 1e-3, n("spot", "spot", 1, 1e5) * 1e-6, n("cav", "crystal2", 0.01, 1e7) * 1e-3, n("out", "loss2", 0.01, 99.9) / 100,
                       n("loss", "loss2", 0, 99) / 100, n("pump", "pump", 0, 1e7))

    def compute(self):
        """Quick numbers at once; the time course comes from a thread."""
        t, pl = self.t, self.app.plots
        self.ready, self.data, self.rows = False, None, None
        for g in pl:
            g.blank()
        if self.kind == "locked":
            self.lock()
            return
        z = self.z = self.read()
        self.colour = rgb(z.data["lam"])
        self.lines_ = [t("l_th", p=eng(z.threshold(), "W"), r=z.ratio()), t("l_life", a=eng(z.photon_life(), "s"), b=eng(z.round_trip, "s"))]
        if self.kind == "on":
            p = np.linspace(0, max(2.2 * z.threshold(), 1.4 * z.pump), 200)
            pl[2].show(t("p_out"), [("line", p, [z.output(q) for q in p], C3, "")], t("pump_ax"), "W", marks=[(z.pump, C4, "")])
            self.lines_ += [t("l_out", p=eng(z.output(), "W"), s=100 * z.slope())]
            if z.relaxation():
                self.lines_.append(t("l_relax", f=eng(z.relaxation(), "Hz")))
            b = L.best_coupling(z)
            if b:
                self.lines_.append(t("l_best", t=100 * b, p=eng(L.replace(z, out=b).output(), "W")))
        self.info(self.lines_)
        self.stage()
        if self.kind == "active":
            hold = self.num("hold", "hold", 1e-3, 1e8) * 1e-6
            if z.stored(hold) <= 1.001:
                raise ValueError(t("l_low", r=z.stored(hold)))
            self.app.work(self, lambda put, _s: put("data", z.q_switch(hold)))
        elif self.kind == "passive":
            t0, cross, esa = self.num("t0", "t0", 1, 99.9) / 100, self.num("cross", "absorber", 1.01, 1e4), self.num("esa", "absorber", 0, 99) / 100
            need = 1 - 2 * np.log(t0) / z.gamma()
            if z.ratio() <= need:
                raise ValueError(t("l_need", r=need, p=eng(need * z.threshold(), "W")))
            self.app.work(self, lambda put, _s: put("data", z.passive(t0, cross, esa)))
        else:
            self.app.work(self, lambda put, _s: put("data", z.switch_on()))
        self.app.say(t("computing"))

    def message(self, kind, d):
        if kind != "data":
            return
        t, pl, z = self.t, self.app.plots, self.z
        self.data = d
        f, unit = next((q for q in ((1e9, "ns"), (1e6, "µs"), (1e3, "ms")) if (d["t"][-1] - d["t"][0]) * q[0] < 5000), (1, "s"))
        x = d["t"] * f
        self.x, self.unit = x, unit
        w, pre = next((q for q in ((1e-6, "MW"), (1e-3, "kW"), (1, "W"), (1e3, "mW")) if d["power"].max() * q[0] >= 1), (1e6, "µW"))
        self.pw, self.pre = d["power"] * w, pre
        lines = list(self.lines_)
        if self.kind == "on":
            lines.append(t("l_spike", p=eng(float(d["power"].max()), "W")))
        else:
            lines += [t("l_pulse", e=eng(d["energy"], "J"), w=eng(d["width"], "s"), p=eng(d["peak"], "W")), t("l_used", a=d["x0"], b=round(d["xf"], 4), c=100 * (d["x0"] - d["xf"]) / d["x0"])]
            if self.kind == "passive" and d["period"]:
                lines.append(t("l_rate", f=eng(1 / d["period"], "Hz"), p=eng(d["energy"] / d["period"], "W")))
            y = np.maximum(d["photons"], 1)
            pl[2].show(t("p_photons"), [("line", x, y, C3, "")], unit, "", logy=True)
        self.lines_ = lines
        self.info(lines)
        self.rows = ["time_s", "power_W", "inversion_over_threshold", "photons"], np.column_stack([d["t"], d["power"], d["n"], d["photons"]]).tolist(), f"{self.kind}, {z}"
        self.ready, self.u = True, 0.0
        if not self.playing:
            self.u = 1.0
        self.show()
        self.app.view.draw()

    # --------------------------------------------------------------- picture
    def stage(self, long=False):
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], []
        v.look(-0.45, 0.25, (0, 0, 0), 1.45)
        v.faces += [(disc(-1.1, 0.42), (215, 215, 225), 0.35), (disc(0.75, 0.42), (150, 180, 215), 0.22)]
        v.frames += [(disc(-1.1, 0.42), (215, 215, 225), 1.5, True), (disc(0.75, 0.42), (150, 180, 215), 1.5, True)]
        rod = tube(np.linspace(-0.65, -0.05, 7), np.full(7, 0.16), 28)
        v.frames += [(q, (190, 110, 200), 1, True) for q in rod]
        v.labels = [((-1.1, 0, 0.47), "R = 100 %"), ((0.75, 0, 0.47), self.t("out_mirror")), ((-0.45, 0, 0.21), self.t("l_" + self.get("medium")))]
        if self.kind in ("active", "passive"):
            v.frames += [(q, (240, 200, 90), 1, True) for q in tube([0.25, 0.4], [0.17, 0.17], 4, np.pi / 4)]
            v.labels.append(((0.3, 0, 0.22), self.t("switch_s" if self.kind == "active" else "absorber_s")))
        g = np.random.default_rng(3)
        self.seed = g.uniform(size=(260, 3))

    def show(self):
        t, pl, v = self.t, self.app.plots, self.app.view
        if self.kind == "locked":
            self.show_lock()
            return
        d = self.data
        k = min(int(self.u * (len(self.x) - 1)), len(self.x) - 1)
        unit, m = self.unit, [(self.x[k], C4, "")]
        pl[0].show(t("p_power"), [("line", self.x, self.pw, C1, "")], unit, self.pre, marks=m)
        pl[1].show(t("p_inversion"), [("line", self.x, d["n"], C2, "")], unit, t("over_th"), marks=m + ([] if self.kind != "on" else []))
        # photons as dots between the mirrors: their number follows the logarithm of the light
        ph = d["photons"]
        f = np.clip(np.log(max(ph[k], 1)) / np.log(max(ph.max(), 10)), 0, 1)
        n = int(4 + 200 * f)
        s = self.seed[:n]
        go = (s[:, 0] + self.u * 14) % 2
        x = np.where(go < 1, -1.1 + 1.85 * go, 0.75 - 1.85 * (go - 1))
        pts = [np.column_stack([x, 0.09 * np.cos(2 * np.pi * s[:, 1]) * s[:, 2], 0.09 * np.sin(2 * np.pi * s[:, 1]) * s[:, 2]])]
        col = [np.tile(self.colour, (n, 1))]
        share = d["power"][k] / max(d["power"].max(), 1e-300)
        m2 = int(60 * share ** 0.5)
        if m2:
            q = self.seed[200:200 + m2]
            pts.append(np.column_stack([0.75 + 0.75 * ((q[:, 0] + self.u * 7) % 1), 0.07 * (q[:, 1:] - 0.5)]))
            col.append(np.tile(self.colour, (m2, 1)))
        e = np.clip(d["n"][k] / max(d["n"].max(), 1e-9), 0, 1)
        r = self.seed[:140]
        pts.append(np.column_stack([-0.65 + 0.6 * r[:, 2], 0.14 * np.sqrt(r[:, 0]) * np.cos(6.283 * r[:, 1]), 0.14 * np.sqrt(r[:, 0]) * np.sin(6.283 * r[:, 1])]))
        col.append(np.where((r[:, 1] < e)[:, None], (255, 130, 230), (70, 45, 80)))
        v.dots = (np.concatenate(pts), np.concatenate(col), 2.2, None)
        v.caption = [t("l_cap", t=f"{self.x[k]:.4g} {unit}", p=f"{self.pw[k]:.4g} {self.pre}", n=d["n"][k])]

    # ---------------------------------------------------------- locked modes
    def lock(self):
        t, pl = self.t, self.app.plots
        n, cav = self.num("modes", "modes", 1, 2001, True), self.num("cav", "cavity_mm", 0.1, 1e7) * 1e-3
        shape, lock = self.get("shape"), self.num("lock", "lock", 0, 100) / 100
        self.colour = rgb(LASERS[self.get("medium")]["lam"])
        fsr = C / (2 * cav)
        x, y = L.train(n, shape, lock, 2.9, max(6000, 60 * n))
        a, b = L.modes(n, shape)
        self.tr = (x, y / max(y.max(), 1e-300))
        pl[0].show(t("p_train"), [("line", x, y / n, C1, "")], t("trips"), t("per_mode"))
        w = L.fwhm(x, y) / fsr
        k = int(np.argmax(np.where(abs(x) < 0.5, y, 0)))
        near = abs(x - x[k]) < 6 / max(n, 6)
        pl[1].show(t("p_one"), [("line", (x[near] - x[k]) / fsr * 1e12, y[near] / n, C2, "")], "ps", "")
        pl[2].show(t("p_modes"), [("bars", np.append(a, a[-1] + 1) - 0.5, b ** 2, C3, "")], t("mode_n"), "")
        width = LASERS[self.get("medium")]["width"]
        self.info([t("k_period", t=eng(1 / fsr, "s"), f=eng(fsr, "Hz")), t("k_width", w=eng(w, "s")) if lock > 0.95 and n > 1 else t("k_none"), t("k_peak", p=float(y.max())),
                   t("k_limit", m=int(width / fsr), t=eng(L.PRODUCT["gauss"] / width, "s"), s=eng(L.PRODUCT["sech"] / width, "s"))])
        self.rows = ["round_trips", "intensity_over_one_mode"], np.column_stack([x, y]).tolist(), f"{n} modes, {shape}, locked {100 * lock:g} %"
        self.stage()
        self.ready = True
        self.show()

    def show_lock(self):
        v = self.app.view
        x, y = self.tr
        g = np.linspace(-1.1, 0.75, 150)                                    # light going right and left between the mirrors
        s = (g + 1.1) / 1.85 / 2
        at = lambda q: np.interp((q + 0.5) % 1 - 0.5, x, y)  # noqa: E731
        tm = self.u * 3
        i = at(tm - s) + at(tm + s)
        out = np.linspace(0.75, 1.45, 60)
        o = at(tm - 0.5 - (out - 0.75) / 3.7)
        q = np.concatenate([g, out])
        amp = np.concatenate([i, 0.6 * o])
        v.dots = (np.column_stack([q, 0 * q, 0 * q]), np.outer(np.clip(0.12 + amp, 0, 1), self.colour), np.clip(1.5 + 9 * amp, 1.5, 11), None)
        v.caption = [self.t("k_cap")]

    def table(self):
        return self.rows if self.ready else None
