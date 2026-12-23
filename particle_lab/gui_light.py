"""The page of light sources: bending magnet, undulator, multi-bend achromat ring, free-electron laser, plasma accelerator."""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from lab_common.kinds import KindPage, box
from lab_common.page import C1, C2, C3, C4
from particle_lab import light as S

NORTH, SOUTH, GLOW, BEAM = (230, 80, 80), (80, 130, 240), (255, 235, 120), (130, 220, 255)


def big(v: float) -> str:
    """12345678 as 1.23·10⁷ in signs that every font has."""
    e = int(np.floor(np.log10(abs(v)))) if v else 0
    return f"{v / 10 ** e:.2f}·10" + str(e).translate(str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻"))


class LightPage(KindPage):
    key, kinds, seconds = "light", ("bend", "undulator", "mba", "fel", "plasma"), 8.0

    def form(self, kind):
        f, p = self.field, self.pair
        if kind == "bend":
            f("e_gev", "e_gev", 3)
            f("b_t", "b_t", 1)
            f("ma", "ma", 500)
            f("kev", "kev", 6)
        elif kind == "undulator":
            f("e_gev", "e_gev", 3)
            p("und2", ("period", 18), ("k", 1.8))
            p("per2", ("periods", 200), ("harmonic", 5))
            f("ma", "ma", 500)
            p("emit2", ("ex", 328), ("ey", 8))
            p("betas", ("bx", 9), ("by", 2))
            f("spread", "spread", 0.077)
        elif kind == "mba":
            f("e_gev", "e_gev", 3)
            p("mba2", ("achromats", 20), ("bends", 7))
            p("ucell", ("cell_m", 2.442), ("dipole_m", 1))
            p("tunes", ("tune_x", 0.265), ("tune_y", 0.0816))
            f("circ", "circ", 528)
            p("ph2", ("kev", 10), ("ey", 8))
        elif kind == "fel":
            f("e_gev", "e_gev", 13.64)
            p("und2", ("period", 30), ("k", 3.5))
            f("ka", "ka", 3)
            f("emit_n", "emit_n", 0.4)
            f("spread", "spread", 0.01)
            f("beta", "beta", 28)
        else:
            f("density", "density", 1)
            p("laser2", ("a0", 2), ("laser", 800))
            f("pulse", "pulse", 30)
            f("inject", "inject", 50)

    def compute(self):
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend, v.labels = [], [], [], []
        self.shown = -1.0
        getattr(self, "do_" + self.kind)()
        self.ready = True
        self.show()
        self.info(self.lines_)

    def table(self):
        return self.rows if self.ready else None

    def apply(self, act, val):
        if act == "energy" and "e_gev" in self.vars:
            self.put("e_gev", round(val / 1000, 6))
            return True
        return super().apply(act, val)

    # -------------------------------------------------------- bending magnet
    def do_bend(self):
        t, n, pl = self.t, self.num, self.app.plots
        e, b, i, w = n("e_gev", "e_gev", 0.05, 200), n("b_t", "b_t", 0.001, 20), n("ma", "ma", 1e-6, 1e5) / 1000, n("kev", "kev", 1e-6, 1e6)
        ec, g, rho = S.critical_kev(e, b), e / S.MC2, S.bend_radius(e, b)
        if w / ec > 60:
            raise ValueError(t("ls_dark", e=ec))
        x = np.geomspace(1e-3 * ec, 12 * ec, 300)
        fl = S.bend_flux(e, b, i, x)
        pl[0].show(t("p_flux"), [("line", x, fl, C1, "")], "keV", "", logx=True, logy=True, marks=[(ec, C4, "Ec"), (w, "#94a3b8", "")])
        half = 1e3 / g * (w / ec) ** (-1 / 3 if w < ec else -1 / 2)
        psi = np.linspace(-3.2, 3.2, 241) * half
        s, p = S.bend_angle(e, b, i, w, psi)
        pl[1].show(t("p_vert"), [("line", psi, s, C1, t("in_plane")), ("line", psi, p, C2, t("across"))], "mrad", "")
        tau = np.linspace(-3, 3, 400)
        tt = 1e18 * S.bend_time(e, b, tau)
        pl[2].show(t("p_pulse"), [("line", tt, S.bend_pulse(e, b, tau), C3, "")], "as", "", xlim=(float(tt[0]), float(tt[-1])))
        u0 = S.ring_loss_mev(e, rho)
        width = np.sqrt(np.sum(psi ** 2 * (s + p)) / np.sum(s + p))
        self.lines_ = [t("ls_ec", e=ec), t("ls_radius", r=rho, g=g), t("ls_flux", w=w, f=big(float(S.bend_flux(e, b, i, w)[0]))), t("ls_open", a=width, b=1e3 / g),
                       t("ls_loss", u=u0, p=1e3 * u0 * i), t("ls_bend_note")]
        self.rows = ["photon_keV", "photons_per_s_mrad_0.1bw"], np.column_stack([x, fl]).tolist(), f"bending magnet {e:g} GeV, {b:g} T, {1e3 * i:g} mA"
        v = self.app.view
        v.look(-0.5, 0.75, (0.2, -0.1, 0), 1.6)
        f = np.linspace(-0.9, 0.9, 40)
        for z, col in ((0.16, NORTH), (-0.16, SOUTH)):
            v.faces.append((np.concatenate([np.column_stack([1.42 * np.sin(f), 1.42 * np.cos(f) - 1.2, 0 * f + z]), np.column_stack([1.78 * np.sin(f), 1.78 * np.cos(f) - 1.2, 0 * f + z])[::-1]]), col, 0.12))
        a = np.linspace(-1.05, 1.05, 60)
        v.frames.append((np.column_stack([1.6 * np.sin(a), 1.6 * np.cos(a) - 1.2, 0 * a]), (90, 110, 150), 1, False))
        v.legend = [(BEAM, t("l_el")), (GLOW, t("l_light")), (NORTH, "N"), (SOUTH, "S")]

    def show_bend(self, v):
        away = np.random.default_rng(3).normal(0, 1, (18, 3)) * 0.012
        g = np.random.default_rng(5).normal(0, 1, (150, 2))
        born = -0.95 + 1.9 * np.arange(150) / 150                              # light that left a bunch at the angle `born`
        o = np.column_stack([1.6 * np.sin(born), 1.6 * np.cos(born) - 1.2, 0 * born])
        d = np.column_stack([np.cos(born), -np.sin(born), 0 * born])
        side = np.column_stack([np.sin(born), np.cos(born), 0 * born])
        parts, col, size = [], [], []
        for a in -1.05 + 0.35 * (3 * self.u % 1 + np.arange(-1, 10)):          # a train of bunches; light and electrons are equally fast
            if -1.05 <= a <= 1.05:
                parts.append(np.array([1.6 * np.sin(a), 1.6 * np.cos(a) - 1.2, 0]) + away)
                col.append(np.tile(BEAM, (18, 1)))
                size.append(np.full(18, 2.6))
            far = (a - born) * 1.6
            k = (far > 0.02) & (far < 1.9)
            pts = o + d * far[:, None] + 0.03 * far[:, None] * (side * g[:, :1] + np.array([0, 0, 1.0]) * g[:, 1:])
            parts.append(pts[k])
            col.append(np.outer(1 - far[k] / 2.1, GLOW))
            size.append(np.full(int(k.sum()), 1.5))
        v.dots = (np.concatenate(parts), np.concatenate(col), np.concatenate(size), None)
        v.caption = [self.t("ls_cap_bend")]

    # ------------------------------------------------------------- undulator
    def do_undulator(self):
        t, n, pl = self.t, self.num, self.app.plots
        h = n("harmonic", "per2", 1, 31, True)
        if h % 2 == 0:
            raise ValueError(t("ls_odd"))
        u = S.Undulator(n("e_gev", "e_gev", 0.05, 200), n("period", "und2", 1, 1000) / 1000, n("k", "und2", 0.05, 30), n("periods", "per2", 5, 5000, True), n("ma", "ma", 1e-6, 1e5) / 1000,
                        (n("ex", "emit2", 0, 1e6) * 1e-12, n("ey", "emit2", 0, 1e6) * 1e-12), (n("bx", "betas", 0.01, 1000), n("by", "betas", 0.01, 1000)), n("spread", "spread", 0, 5) / 100)
        e1 = u.energy()
        near = np.concatenate([q + np.linspace(-4, 4, 121) / u.periods for q in range(1, 12, 2)])
        x = np.unique(np.concatenate([near[(near > 0) & (near < 11.6)], np.linspace(0.3, 11.6, 200)]))
        y = u.spectrum(x * e1)
        pl[0].show(t("p_axis"), [("line", x * e1, y, C1, "")], "keV", "", marks=[(h * e1, C4, str(h))])
        ks = np.linspace(0.35, max(u.k, 0.4), 40)
        ser, best = [], 0.0
        for q, col in dict([(h, C4), (1, C1), (3, C2), (5, C3)]).items():
            b = [replace(u, k=float(k)) for k in ks]
            v = np.array([z.brilliance(q) for z in b])
            best = max(best, v.max())
            ser.append(("line", np.array([z.energy(q) for z in b]), v, col, str(q)))
        pl[1].show(t("p_brill"), ser, "keV", "", logx=True, logy=True, ylim=(best / 1e4, 1.5 * best), marks=[(h * e1, "#94a3b8", "")])
        sx, sxp, sy, syp = u.source(h)
        r, rp = u.cone(h)
        a = np.linspace(-3.5, 3.5, 200) * sxp
        pl[2].show(t("p_div"), [("line", 1e6 * a, np.exp(-a ** 2 / 2 / sxp ** 2), C1, "x"), ("line", 1e6 * a, np.exp(-a ** 2 / 2 / syp ** 2), C2, "y"), ("line", 1e6 * a, np.exp(-a ** 2 / 2 / rp ** 2), C3, t("one_e"))], "µrad", "")
        gap = u.gap()
        self.lines_ = [t("ls_e1", e=e1, h=h, k=h * e1, l=1e9 * u.wavelength(h)), t("ls_field", b=u.field) + (t("ls_gap", g=1e3 * gap) if np.isfinite(gap) else ""),
                       t("ls_cone", f=big(u.flux(h)), w=100 / (h * u.periods)), t("ls_bril", b=big(u.brilliance(h))), t("ls_size", a=1e6 * sx, b=1e6 * sy, c=1e6 * sxp, d=1e6 * syp),
                       t("ls_coh", c=100 * u.coherent(h)), t("ls_pow", p=u.power() / 1000, l=u.length)] + ([t("ls_wig")] if u.k > 5 else []) + [t("ls_und_note")]
        self.rows = ["photon_keV", "photons_per_s_mrad2_0.1bw_on_axis"], np.column_stack([x * e1, y]).tolist(), str(u)
        v = self.app.view
        v.look(-0.55, 0.32, (0, 0, 0), 1.5)
        n = 8
        for i in range(2 * n):
            x0 = -1.5 + 1.9 * i / (2 * n)
            for z in (0.2, -0.34):
                col = NORTH if (i % 2 == 0) == (z > 0) else SOUTH
                c = [(q[0], q[1], q[2] + z + 0.07) for face in box(x0, x0 + 1.9 / (2 * n) * 0.94, 0.22, 0.07) for q in face]
                v.faces += [(np.array(c[j:j + 4]), col, 0.16) for j in range(0, 24, 4)]
        s = np.linspace(-1.5, 0.4, 200)
        v.frames.append((np.column_stack([s, 0.09 * np.sin(2 * np.pi * (s + 1.5) / 1.9 * n), 0 * s]), (90, 120, 160), 1, False))
        v.legend = [(NORTH, "N"), (SOUTH, "S"), (BEAM, t("l_el")), (GLOW, t("l_light"))]

    def show_undulator(self, v):
        n = 8
        go = -1.5 + 3.4 * self.u
        rng = np.random.default_rng(4)
        q = rng.normal(0, 1, (30, 3)) * [0.02, 0.012, 0.012]
        x = go + q[:, 0]
        inside = np.clip(x, -1.5, 0.4)
        el = np.column_stack([x, q[:, 1] + 0.09 * np.sin(2 * np.pi * (inside + 1.5) / 1.9 * n), q[:, 2]])
        # light overtakes the electrons by one wavelength in each period: one more ring of light with every period passed
        done = np.clip((go + 1.5) / 1.9 * n, 0, n)
        rings, col = [], []
        f = np.linspace(0, 2 * np.pi, 40, endpoint=False)
        for i in range(int(done)):
            ahead = 0.045 * (done - i) + 0.06
            r = 0.03 + 0.05 * (done - i) / n + 0.05 * max(go - 0.4, 0)
            rings.append(np.column_stack([0 * f + go + ahead, r * np.cos(f), r * np.sin(f)]))
            col.append(np.tile(np.array(GLOW) * (0.35 + 0.65 * i / n), (40, 1)))
        v.dots = (np.concatenate([el] + rings), np.concatenate([np.tile(BEAM, (30, 1))] + col), 2.0, None)
        v.caption = [self.t("ls_cap_und"), self.t("ls_cap_und2", n=int(done))]

    # -------------------------------------------- ring of multi-bend achromats
    def do_mba(self):
        t, n, pl = self.t, self.num, self.app.plots
        a = S.Achromat(n("e_gev", "e_gev", 0.1, 100), n("achromats", "mba2", 3, 400, True), n("bends", "mba2", 3, 25, True), n("cell_m", "ucell", 0.5, 100), n("dipole_m", "ucell", 0.1, 50),
                       n("tune_x", "tunes", 0.05, 0.48), n("tune_y", "tunes", 0.02, 0.48), n("circ", "circ", 1, 1e5))
        if a.dipole_m > a.cell_m - 2 * a.quad_m - 0.2:
            raise ValueError(t("ls_room", d=a.cell_m - 2 * a.quad_m - 0.2))
        if a.circumference < a.achromats * (a.bends - 1) * a.cell_m:
            raise ValueError(t("ls_circ", c=a.achromats * (a.bends - 1) * a.cell_m))
        r = a.solve()
        if r is None:
            raise ValueError(t("ls_unstable"))
        w, ey = n("kev", "ph2", 1e-3, 1e4), n("ey", "ph2", 0, 1e6) * 1e-12
        pl[0].show(t("p_cell"), [("line", r["s"], r["beta_x"], C1, "βx (m)"), ("line", r["s"], r["beta_y"], C2, "βy (m)"), ("line", r["s"], 100 * r["disp"], C3, "D (cm)")], "s (m)", "",
                   ylim=(0, 1.1 * float(max(r["beta_x"].max(), r["beta_y"].max(), 100 * r["disp"].max()))))
        c2 = a.e_gev ** 2 * 1e-12
        m = np.geomspace(20, 600, 60)
        ser = [("line", m, S.smallest_emittance(1, 2 * np.pi / m) * 1e12, C3, t("tme")), ("line", m, S.smallest_emittance(1, 2 * np.pi / m, True) * 1e12, C2, t("dba")),
               ("points", [x[2] * x[3] for x in S.PUBLISHED], [x[4] / x[1] ** 2 for x in S.PUBLISHED], C1, t("rings")), ("points", [a.achromats * (a.bends - 1)], [r["emit"] / c2], C4, t("this"))]
        pl[1].show(t("p_scale"), ser, t("dip_ax"), "pm/GeV²", logx=True, logy=True, ylim=(0.03, 1e4))
        e = np.geomspace(0.05, 100, 120)
        pl[2].show(t("p_coh"), [("line", e, 100 * S.coherent_part(e, r["emit"], ey), C4, t("this")), ("line", e, 100 * S.coherent_part(e, 3985e-12, 4e-12), C1, "ESRF 1994"), ("line", e, 100 * S.coherent_part(e, 133e-12, 10e-12), C3, "ESRF-EBS")],
                   "keV", "%", logx=True, logy=True, ylim=(1e-3, 100), marks=[(w, "#94a3b8", "")])
        limit = S.KEV_NM * 1e-9 / w / (4 * np.pi)
        tme = S.smallest_emittance(a.e_gev, a.angle)
        known = next((x for x in S.PUBLISHED if not x[6] and (x[1], x[2], x[3]) == (a.e_gev, a.achromats, a.bends)), None)
        self.lines_ = [t("ls_emit", e=1e12 * r["emit"])] + ([t("ls_known", n=known[0], e=known[4])] if known else []) + [
            t("ls_tme", e=1e12 * tme, k=r["emit"] / tme), t("ls_limit", w=w, l=1e12 * limit), t("ls_part", c=100 * float(S.coherent_part(w, r["emit"], ey))),
            t("ls_grad", b=r["field"], g=r["gradient"], q=r["quad_gradient"]), t("ls_ring", j=r["jx"], u=1000 * r["loss_mev"], s=100 * r["spread"], a=big(r["alpha"])), t("ls_mba_note")]
        self.rows = ["s_m", "beta_x_m", "beta_y_m", "dispersion_m"], np.column_stack([r["s"], r["beta_x"], r["beta_y"], r["disp"]]).tolist(), str(a)
        self.ring = a
        v = self.app.view
        v.look(-0.4, 0.8, (0, 0, 0), 1.45)
        v.frames.append((np.column_stack([np.cos(q := np.linspace(0, 2 * np.pi, 240)), np.sin(q), 0 * q]), (70, 84, 110), 1, True))
        na, nb = a.achromats, a.bends
        many = na * nb > 420
        for i in range(na):
            for k in range(nb):
                if many and (i % 2 or k % 2):
                    continue
                f0 = 2 * np.pi / na * (i + 0.14 + 0.72 * (k + 0.5) / nb)
                w0 = 2 * np.pi / na * 0.72 / nb * (0.36 if 0 < k < nb - 1 else 0.18)
                q = np.array([f0 - w0, f0, f0 + w0])
                v.faces.append((np.concatenate([np.column_stack([0.95 * np.cos(q), 0.95 * np.sin(q), 0 * q]), np.column_stack([1.05 * np.cos(q), 1.05 * np.sin(q), 0 * q])[::-1]]), (90, 150, 255), 0.55))
        v.legend = [((90, 150, 255), t("l_dip")), (BEAM, t("l_el")), (GLOW, t("l_light"))]

    def show_mba(self, v):
        na = self.ring.achromats
        bunch = 2 * np.pi * (self.u + np.arange(8) / 8)
        el = np.column_stack([np.cos(bunch), np.sin(bunch), 0 * bunch])
        parts, col, size = [el], [np.tile(BEAM, (8, 1))], [np.full(8, 3.4)]
        show = np.arange(na) if na <= 40 else np.arange(0, na, na // 40 + 1)
        f = 2 * np.pi * show / na
        since = np.min((bunch[None, :] - f[:, None]) % (2 * np.pi), axis=1)     # how long ago a bunch passed this straight section
        k = np.arange(26) / 26
        for q, s in zip(f, since):
            far = 0.05 + 0.75 * k
            on = np.exp(-((far - 1.1 * s) / 0.1) ** 2)
            keep = on > 0.05
            o, d = np.array([np.cos(q), np.sin(q), 0]), np.array([-np.sin(q), np.cos(q), 0])
            parts.append(o + np.outer(far[keep], d))
            col.append(np.outer(on[keep], GLOW))
            size.append(np.full(int(keep.sum()), 1.8))
        v.dots = (np.concatenate(parts), np.concatenate(col), np.concatenate(size), None)
        v.caption = [self.t("ls_cap_mba", n=na * self.ring.bends)]

    # --------------------------------------------------- free-electron laser
    def do_fel(self):
        t, n, pl = self.t, self.num, self.app.plots
        f = S.Fel(n("e_gev", "e_gev", 0.02, 100), n("ka", "ka", 1e-4, 100) * 1000, n("emit_n", "emit_n", 1e-3, 100) * 1e-6, n("spread", "spread", 0, 5) / 100, n("beta", "beta", 0.05, 500),
                  n("period", "und2", 1, 1000) / 1000, n("k", "und2", 0.05, 30))
        if f.gain > 30 * f.gain_1d:
            raise ValueError(t("ls_nogain"))
        unit = f.rho * (f.gain_1d / f.gain) ** 2 * f.beam_power                 # power 1 of the equations
        start = max(f.noise / unit, 1e-12)
        zend = (np.log(9 / start) + 8) / np.sqrt(3)
        self.run = r = S.fel_run(start, 1024, float(zend), 0.04 if zend < 24 else 0.06)
        self.z = r["z"] * np.sqrt(3) * f.gain                                  # way in the undulator, m
        self.watt = r["power"] * unit
        self.fel, lam = f, f.wavelength
        i = int(np.argmax(r["power"]))
        self.lines_ = [t("ls_lam", l=1e10 * lam, e=S.KEV_NM / (1e9 * lam)), t("ls_rho", r=f.rho, a=f.gain_1d), t("ls_gain", g=f.gain, k=f.gain / f.gain_1d), t("ls_sat", p=f.saturation / 1e9, z=f.saturation_length),
                       t("ls_sim", z=self.z[i]), t("ls_start", p=f.noise / 1000, b=f.beam_power / 1e12), t("ls_bw", w=100 * f.rho, s=1e6 * f.size)]
        if f.spread > 0.5 * f.rho:
            self.lines_.append(t("ls_hot", s=100 * f.spread, r=100 * f.rho))
        if f.emit_n / f.gamma > lam / (4 * np.pi):
            self.lines_.append(t("ls_wide", e=1e12 * f.emit_n / f.gamma, l=1e12 * lam / (4 * np.pi)))
        self.lines_.append(t("ls_fel_note"))
        self.rows = ["z_m", "power_W", "bunching"], np.column_stack([self.z, self.watt, r["bunching"]]).tolist(), str(f)
        self.pl_static = lambda: (pl[0].show(t("p_grow"), [("line", self.z, self.watt, C1, "")], "z (m)", "W", logy=True, marks=[(float(self.z[self.at()]), C4, "")]),
                                  pl[2].show(t("p_bunch"), [("line", self.z, r["bunching"], C3, "")], "z (m)", "", ylim=(0, 1), marks=[(float(self.z[self.at()]), C4, "")]))
        self.pmax = 1.05 * max(float(np.abs(p).max()) for p in r["energy"])
        v = self.app.view
        v.look(-0.35, 0.3, (0, 0, 0), 1.5)
        g = np.random.default_rng(6).normal(0, 0.14, (1024, 2))
        self.cross = np.clip(g, -0.4, 0.4)
        self.spot = np.random.default_rng(7).integers(-2, 2, 1024)
        v.legend = [((255, 110, 90), t("l_gain")), ((90, 150, 255), t("l_lose")), (GLOW, t("l_field"))]

    def at(self) -> int:
        return min(int(self.u * len(self.z)), len(self.z) - 1)

    def show_fel(self, v):
        i, r, t = self.at(), self.run, self.t
        th = (np.asarray(r["theta"][i], float) + np.pi) % (2 * np.pi) - np.pi
        p = np.asarray(r["energy"][i], float)
        x = (th / (2 * np.pi) + 0.5 + self.spot) / 2 * 1.5
        q = np.clip(p / (0.7 * self.pmax), -1, 1)[:, None]
        white = np.array([[120, 126, 145.0]])
        col = np.where(q > 0, white * (1 - q) + np.array([[255, 110, 90]]) * q, white * (1 + q) - np.array([[90, 150, 255]]) * q)
        s = np.linspace(-1.5, 1.5, 260)
        a = np.sqrt(r["power"][i] / r["power"].max())
        wave = np.column_stack([s, 0 * s, 0.62 + 0.3 * a * np.cos(2 * np.pi * s * 2 / 1.5 + np.angle(r["field"][i]))])
        v.dots = (np.concatenate([np.column_stack([x, self.cross]), wave]), np.concatenate([col, np.tile(np.array(GLOW) * (0.25 + 0.75 * a), (260, 1))]), np.concatenate([np.full(1024, 1.7), np.full(260, 1.4)]), None)
        v.caption = [t("ls_cap_fel", z=self.z[i], p=big(max(self.watt[i], 1e-30))), t("ls_cap_fel2", l=1e10 * self.fel.wavelength)]
        if abs(self.u - self.shown) > 0.03 or self.shown < 0:
            self.shown = self.u
            self.pl_static()
            self.app.plots[1].show(t("p_phase2"), [("scatter", th[:512], p[:512], C2, "")], t("ph_ax"), "ΔE/ρE", xlim=(-np.pi, np.pi), ylim=(-self.pmax, self.pmax))

    # --------------------------------------------------------------- plasma
    def do_plasma(self):
        t, n, pl = self.t, self.num, self.app.plots
        p = S.Plasma(n("density", "density", 1e-4, 1000) * 1e24, n("a0", "laser2", 0.05, 10), n("laser", "laser2", 100, 20000) * 1e-9, n("pulse", "pulse", 1, 5000) * 1e-15)
        if p.density > 0.1 * p.critical:
            raise ValueError(t("ls_opaque", n=p.critical / 1e24))
        if p.pulse * S.C > 3 * p.wavelength:
            raise ValueError(t("ls_long", f=1e15 * p.wavelength / S.C))
        w = p.wake()
        inj = n("inject", "inject", 0.5, 1e5) / 1000
        r = p.ride(w, inj)
        self.pls, self.wk, self.trip = p, w, r
        um = 1e6 / p.kp
        x, f0 = w["x"] * um, p.field0 / 1e9
        self.app.plots[0].show(t("p_wake"), [("line", x, w["a2"], C4, "⟨a²⟩"), ("line", x, w["density"], C1, "n/n₀"), ("line", x, w["phi"], C3, "φ")], "z − ct (µm)", "", ylim=(float(min(w["phi"].min(), 0)) * 1.1, float(np.percentile(w["density"], 99.5)) * 1.05))
        self.pw = lambda: pl[1].show(t("p_force"), [("line", x, -w["field"] * f0, C2, ""), ("points", [self.place() * um], [-float(np.interp(self.place(), w["x"], w["field"])) * f0], C4, t("l_one"))], "z − ct (µm)", "GeV/m")
        self.pe = lambda: pl[2].show(t("p_energy"), [("line", 100 * r["way"], r["energy"], C3, "")], "cm", "GeV", marks=[(100 * float(self.way()), C4, "")])
        amp = float(np.abs(w["field"]).max())
        caught = r["energy"][-1] > 2 * inj and len(r["way"]) > 10
        self.lines_ = [t("ls_plasma", l=1e6 * p.wavelength, g=p.gamma), t("ls_wave", e=amp * f0, k=amp, f=f0), t("ls_int", i=big(p.intensity / 1e4)),
                       t("ls_ride", e=float(r["energy"].max()), l=100 * float(r["way"][int(np.argmax(r["energy"]))])) if caught else t("ls_lost"),
                       t("ls_lu", p=p.power / 1e12, w=1e6 * p.spot, e=p.gain_3d, l=100 * p.dephasing), t("ls_dep", l=100 * p.depletion), t("ls_plasma_note")]
        self.rows = ["z_minus_ct_um", "a2", "density", "potential", "field_GV_per_m"], np.column_stack([x, w["a2"], w["density"], w["phi"], w["field"] * f0])[::4].tolist(), str(p)
        v = self.app.view
        v.look(-0.3, 0.3, (0, 0, 0), 1.55)
        self.x0, self.x1 = float(w["x"][0]), float(w["x"][-1])
        d = np.diff(w["x"])
        self.count = np.concatenate([[0], np.cumsum(d * (w["density"][1:] + w["density"][:-1]) / 2)])       # electrons between the back end and x
        g = np.random.default_rng(8)
        self.seed = np.column_stack([np.sort(g.uniform(0, 1, 2600)), g.uniform(-0.45, 0.45, 2600), g.uniform(-0.32, 0.32, 2600)])
        v.frames += [(q, (70, 84, 110), 1, True) for q in box(-1.6, 1.6, 0.46, 0.33)]
        v.legend = [((90, 140, 230), t("l_plasma")), ((255, 80, 70), t("l_laser")), (GLOW, t("l_one"))]

    def way(self) -> float:
        return self.u * float(self.trip["way"][-1])

    def place(self) -> float:
        return float(np.interp(self.way(), self.trip["way"], self.trip["x"]))

    def show_plasma(self, v):
        t, w, p = self.t, self.wk, self.pls
        span = self.x1 - self.x0
        go = (self.seed[:, 0] - 6 * self.u) % 1.0                              # they stream backwards through the window, denser where they are slow
        x = np.interp(go * self.count[-1], self.count, w["x"])
        n = np.interp(x, w["x"], w["density"])
        px = lambda q: -1.6 + 3.2 * (q - self.x0) / span  # noqa: E731
        col = np.outer(np.clip(0.25 + 0.3 * n, 0, 1), (90, 140, 230.0)) + np.outer(np.clip(0.18 * (n - 1.5), 0, 0.6), (165, 115, 25.0))
        g = np.random.default_rng(9)
        lx = g.normal(0, 1, 260) * p.pulse * S.C * p.kp / 2.355
        las = np.column_stack([px(lx), g.normal(0, 0.12, 260), g.normal(0, 0.1, 260)])
        flick = 0.55 + 0.45 * np.cos(lx * 9 - 2 * np.pi * 14 * self.u)
        one = np.column_stack([px(self.place()) + g.normal(0, 0.008, 14), g.normal(0, 0.012, 14), g.normal(0, 0.012, 14)])
        v.dots = (np.concatenate([np.column_stack([px(x), self.seed[:, 1:]]), las, one]), np.concatenate([np.clip(col, 0, 255), np.outer(flick, (255, 80, 70)), np.tile(GLOW, (14, 1))]),
                  np.concatenate([np.full(len(x), 1.5), np.full(260, 1.8), np.full(14, 3.2)]), None)
        v.caption = [t("ls_cap_plasma", s=100 * self.way(), e=float(np.interp(self.way(), self.trip["way"], self.trip["energy"]))), t("ls_cap_plasma2")]
        if abs(self.u - self.shown) > 0.02 or self.shown < 0:
            self.shown = self.u
            self.pw()
            self.pe()

    def show(self):
        getattr(self, "show_" + self.kind)(self.app.view)
