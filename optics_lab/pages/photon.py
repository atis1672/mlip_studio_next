"""Tab 7: photonics: fibre, waveguide, coupler, ring resonator, diodes, photodiode, photonic crystals."""
from __future__ import annotations

import numpy as np

from lab_common.page import C1, C2, C3, C4
from lab_common.view3d import circle
from optics_lab import photonics as P
from optics_lab import thinfilm as T
from optics_lab.constants import C, E, H
from optics_lab.materials import rgb
from optics_lab.pages.base import OpticsPage, box
from optics_lab.pages.laser import eng

LATTICES = {"rods3": ("triangular", 0.2), "rods4": ("square", 0.2), "holes3": ("triangular", 0.45), "stack": ("stack", 0.0)}


def signed(f: np.ndarray, colour) -> np.ndarray:
    """Picture (array) of a field with both signs: the colour for +, blue-white for -."""
    v = np.clip(f, -1, 1)[..., None]
    return np.where(v >= 0, v * np.array(colour, float), -v * np.array((70, 150, 255.0)))


def picture(a: np.ndarray):
    from PIL import Image
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


class PhotonPage(OpticsPage):
    key, kinds, seconds = "photon", ("fiber", "guide", "coupler", "ring", "source", "detector", "crystal"), 6.0

    def form(self, kind):
        f = self.field
        if kind == "fiber":
            f("lam", "lam", 1550)
            self.pair("core2", ("core", 8.2), ("delta", 0.36))
            f("mode", "fmode", 1)
            self.pair("joint", ("offset", 1), ("gap", 0))
        elif kind == "guide":
            f("lam", "lam", 1550)
            self.pair("n3", ("ncore", 2.0), ("nsub", 1.444))
            f("ntop", "ntop", 1.0)
            f("thick", "thick", 800)
            f("pol", "pol", "TE", {"TE": "TE", "TM": "TM"})
            f("mode", "gmode", 0)
        elif kind == "coupler":
            f("lam", "lam", 1550)
            self.pair("n2c", ("ncore", 2.0), ("nclad", 1.444))
            self.pair("size2", ("thick", 500), ("gap", 300))
            f("length", "len_um", 40)
            f("detune", "detune", 0)
        elif kind == "ring":
            f("lam", "lam", 1550)
            self.pair("ring2", ("radius", 10), ("group", 4.2))
            self.pair("kk", ("k1", 5), ("k2", 0))
            f("loss", "loss_cm", 3)
        elif kind == "source":
            f("semi", "semi", "InGaAsP13", {k: f"{k.replace('13', ' 1310').replace('15', ' 1550')} ({v:g} eV)" for k, v in P.GAPS.items()})
            f("temp", "temp", 300)
            f("current", "current", 30)
            self.pair("ld2", ("ith", 10), ("t0k", 60))
            f("slope", "slope", 35)
        elif kind == "detector":
            f("lam", "lam", 1550)
            f("eta", "eta", 80)
            f("dbm", "dbm", -24)
            self.pair("rb", ("res", 1000), ("dark", 5))
            f("rate", "rate", 10)
            self.pair("apd", ("gain", 1), ("excess", 0))
        else:
            f("lattice", "lattice", "rods3", {k: self.t("c_" + k) for k in LATTICES})
            self.vars["lattice"].trace_add("write", lambda *_: self.put("ratio", LATTICES[self.get("lattice")][1] or 0.5))
            self.pair("nn", ("nhigh", 3.4641), ("nlow", 1))
            f("ratio", "ratio_r", 0.2)
            f("period", "period", 500)
            f("band", "band", 1)

    def compute(self):
        self.lines_, self.rows = [], None
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], []
        self.ready = False
        getattr(self, "do_" + self.kind)()
        if self.kind != "crystal":
            self.finish()

    def finish(self):
        self.info(self.lines_)
        self.ready = True
        self.show()

    # ----------------------------------------------------------------- fibre
    def do_fiber(self):
        t, pl = self.t, self.app.plots
        lam = self.lam(lo=400, hi=2400) * 1e-6
        fb = P.Fiber(self.num("core", "core2", 0.5, 200) * 1e-6, self.num("delta", "core2", 0.01, 5) / 100)
        self.colour = rgb(lam * 1e6)
        v = fb.v(lam)
        if v > 60:
            raise ValueError(t("ph_many", v=v))
        modes = fb.modes(lam)
        k = self.num("mode", "fmode", 1, 1000, True)
        if k > len(modes):
            raise ValueError(t("ph_nomode", n=len(modes)))
        order, m, u = modes[k - 1]
        r = np.linspace(0, 1.6 * fb.core, 300)
        y = fb.field(lam, order, u, r) ** 2
        pl[0].show(t("p_modei"), [("line", 1e6 * np.concatenate([-r[::-1], r]), np.concatenate([y[::-1], y]), C1, "")], "r (µm)", "", ylim=(0, 1.05), marks=[(5e5 * fb.core, "#94a3b8", t("core_s")), (-5e5 * fb.core, "#94a3b8", "")])
        lo, hi = max(0.5e-6, 0.6 * lam), min(2.3e-6, 1.5 * lam)
        x = np.linspace(lo, hi, 60)
        if fb.v(hi) > 0.9:
            pl[1].show(t("p_disp"), [("line", 1e9 * x, [fb.dispersion(q) for q in x], C2, ""), ("line", 1e9 * x, 0 * x, "#94a3b8", "")], "λ (nm)", "ps/(nm·km)", marks=[(1e9 * lam, C4, "")])
        else:
            pl[1].blank()
        w = fb.mode_field_diameter(lam) / 2
        off, gap = self.num("offset", "joint", 0, 1e3) * 1e-6, self.num("gap", "joint", 0, 1e5) * 1e-6
        d = np.linspace(0, 2.5 * w, 80)
        loss = lambda q: -10 * np.log10(max(P.gaussian_coupling(w, w, q, 0, gap, lam), 1e-12))  # noqa: E731
        pl[2].show(t("p_splice"), [("line", 1e6 * d, [loss(q) for q in d], C3, "")], t("off_ax"), "dB", marks=[(1e6 * off, C4, "")])
        self.lines_ = [t("ph_v", v=v, na=fb.na(lam)), t("ph_single") if len(modes) == 1 else t("ph_multi", g=len(modes), n=sum(2 if q[0] == 0 else 4 for q in modes)), *([t("ph_cut", c=1e9 * fb.cutoff())] if np.isfinite(fb.cutoff()) else []),
                       t("ph_mfd", a=2e6 * w, b=1e6 * fb.marcuse(lam) if v > 0.8 else float("nan")), t("ph_core", p=100 * fb.core_power(lam, order, u), k=f"LP{order}{m}"), t("ph_disp", d=fb.dispersion(lam), g=fb.group_index(lam)),
                       t("ph_splice", o=1e6 * off, g=1e6 * gap, d=loss(off)), t("ph_step")]
        self.rows = ["r_um", "intensity"], np.column_stack([1e6 * r, y]).tolist(), f"LP{order}{m}, core {1e6 * fb.core:g} um, delta {100 * fb.delta:g} %, {1e9 * lam:g} nm"
        n, half = 300, 1.15 * fb.core
        q = np.linspace(-half, half, n)
        rr, ph = np.hypot(q[None, :], q[:, None]), np.arctan2(-q[:, None], q[None, :])
        self.map = fb.field(lam, order, u, rr) * np.cos(order * ph)
        self.edge = np.abs(rr - fb.core / 2) < 1.2 * half / n
        self.cap = [f"LP{order}{m}", t("w_side", s=2e3 * half)]

    # ------------------------------------------------------------- waveguide
    def do_guide(self):
        t, pl = self.t, self.app.plots
        lam = self.lam() * 1e-6
        self.colour = rgb(lam * 1e6)
        nc, ns, na = self.num("ncore", "n3", 1, 6), self.num("nsub", "n3", 1, 6), self.num("ntop", "ntop", 1, 6)
        d, pol = self.num("thick", "thick", 1, 1e6) * 1e-9, self.get("pol")
        if nc <= max(ns, na):
            raise ValueError(t("ph_index"))
        modes = P.slab_modes(nc, ns, na, d, lam, pol)
        k = self.num("mode", "gmode", 0, 500, True)
        if k >= len(modes):
            raise ValueError(t("ph_noguide", n=len(modes), p=pol))
        n = modes[k]
        x = np.linspace(-1.2 * d - 0.5 * lam, 2.2 * d + 0.5 * lam, 600)
        y = P.slab_field(nc, ns, na, d, lam, n, x, pol)
        pl[0].show(t("p_across"), [("line", 1e9 * x, y ** 2, C1, "")], "x (nm)", "", ylim=(0, 1.05), marks=[(0, "#94a3b8", ""), (1e9 * d, "#94a3b8", "")])
        th = np.linspace(0.02, 2.2, 90) * max(d, lam / 2 / np.sqrt(nc ** 2 - max(ns, na) ** 2))
        curves = {}
        for q in th:
            for i, v in enumerate(P.slab_modes(nc, ns, na, q, lam, pol)[:6]):
                curves.setdefault(i, []).append((1e9 * q, v))
        pl[1].show(t("p_neff"), [("line", *np.array(c).T, (C1, C2, C3, C4, "#7c3aed", "#0891b2")[i], f"{pol}{i}") for i, c in curves.items() if len(c) > 1], t("thick_ax"), "n_eff", ylim=(max(ns, na), nc), marks=[(1e9 * d, C4, "")])
        cut = (np.arctan(np.sqrt(max(ns, na) ** 2 - min(ns, na) ** 2) / np.sqrt(nc ** 2 - max(ns, na) ** 2) * ((nc / min(ns, na)) ** 2 if pol == "TM" else 1)) + np.pi) * lam / (2 * np.pi * np.sqrt(nc ** 2 - max(ns, na) ** 2))
        ls = np.linspace(0.6, 1.6, 90) * lam
        by = [(1e9 * q, v[k]) for q in ls for v in [P.slab_modes(nc, ns, na, d, q, pol)] if len(v) > k]
        pl[2].show(t("p_neffl"), [("line", *np.array(by).T, C2, f"{pol}{k}")], "λ (nm)", "n_eff", ylim=(max(ns, na), nc), marks=[(1e9 * lam, C4, "")])
        self.lines_ = [t("ph_modes", n=len(modes), p=pol), t("ph_neff", k=k, p=pol, n=n), t("ph_decay", a=1e9 * lam / (2 * np.pi * np.sqrt(n ** 2 - ns ** 2)), b=1e9 * lam / (2 * np.pi * np.sqrt(n ** 2 - na ** 2))), t("ph_one", d=1e9 * cut), t("ph_slab")]
        self.rows = ["x_nm", "field"], np.column_stack([1e9 * x, y]).tolist(), f"{pol}{k}, n = {ns:g}|{nc:g}|{na:g}, d = {1e9 * d:g} nm, {1e9 * lam:g} nm, n_eff = {n:.8g}"
        rows = np.linspace(x[-1], x[0], 220)
        self.along = np.linspace(0, 6 * lam / n, 420)
        self.prof, self.beta = np.interp(rows, x, y), 2 * np.pi * n / lam
        self.walls = [int(np.argmin(abs(rows - q))) for q in (0, d)]
        self.cap = [f"{pol}{k}", t("ph_long", l=1e6 * self.along[-1])]

    # --------------------------------------------------------------- coupler
    def do_coupler(self):
        t, pl = self.t, self.app.plots
        lam = self.lam() * 1e-6
        self.colour = rgb(lam * 1e6)
        nc, ncl = self.num("ncore", "n2c", 1, 6), self.num("nclad", "n2c", 1, 6)
        d, gap = self.num("thick", "size2", 10, 1e6) * 1e-9, self.num("gap", "size2", 1, 1e6) * 1e-9
        length, dn = self.num("length", "len_um", 0.1, 1e7) * 1e-6, self.num("detune", "detune", -1, 1)
        if nc <= ncl:
            raise ValueError(t("ph_index"))
        try:
            ne, no = P.pair_modes(nc, ncl, d, gap, lam)
        except ValueError:
            raise ValueError(t("ph_pair")) from None
        kap, det = np.pi * (ne - no) / lam, np.pi * dn / lam
        lc = np.pi / (2 * kap)
        z = np.linspace(0, max(length, 2 * lc), 400)
        p2 = P.coupled_power(kap, z, det)
        pl[0].show(t("p_share"), [("line", 1e6 * z, 1 - p2, C1, t("guide_a")), ("line", 1e6 * z, p2, C2, t("guide_b"))], "z (µm)", "", ylim=(0, 1.05), marks=[(1e6 * length, C4, "")])
        g = np.linspace(0.3, 2.2, 40) * gap
        lcs = []
        for q in g:
            try:
                a, b = P.pair_modes(nc, ncl, d, q, lam)
                lcs.append(lam / (2 * (a - b)) * 1e6)
            except ValueError:
                lcs.append(np.nan)
        pl[1].show(t("p_lc"), [("line", 1e9 * g, lcs, C3, "")], t("gap_ax"), "µm", logy=True, marks=[(1e9 * gap, C4, "")])
        ls = np.linspace(0.9, 1.1, 60) * lam
        spec = []
        for q in ls:
            try:
                a, b = P.pair_modes(nc, ncl, d, gap, q)
                spec.append(P.coupled_power(np.pi * (a - b) / q, length, np.pi * dn / q))
            except ValueError:
                spec.append(np.nan)
        pl[2].show(t("p_split"), [("line", 1e9 * ls, spec, C2, "")], "λ (nm)", "", ylim=(0, 1.05), marks=[(1e9 * lam, C4, "")])
        now = float(P.coupled_power(kap, length, det))
        self.lines_ = [t("ph_even", a=ne, b=no), t("ph_lc", l=1e6 * lc), t("ph_half", l=5e5 * lc), t("ph_now", l=1e6 * length, a=100 * (1 - now), b=100 * now)] + ([t("ph_max", m=100 * (kap / np.hypot(kap, det)) ** 2)] if dn else []) + [t("ph_slab")]
        self.rows = ["z_um", "guide_b"], np.column_stack([1e6 * z, p2]).tolist(), f"coupler n = {nc:g}/{ncl:g}, d = {1e9 * d:g} nm, gap {1e9 * gap:g} nm, {1e9 * lam:g} nm"
        half = gap / 2 + d + 0.35 * lam
        x = np.linspace(half, -half, 200)
        fe, fo = P.pair_field(nc, ncl, d, gap, lam, ne, False, x), P.pair_field(nc, ncl, d, gap, lam, no, True, x)
        left, right = (fe + fo) / 2, (fe - fo) / 2
        zz = np.linspace(0, length, 420)
        s = np.hypot(kap, det)
        a, b = np.cos(s * zz) + 1j * det / s * np.sin(s * zz), 1j * kap / s * np.sin(s * zz)
        self.power_map = abs(left[:, None] * a[None, :] + right[:, None] * b[None, :]) ** 2
        self.walls = [int(np.argmin(abs(x - q))) for q in (gap / 2, gap / 2 + d, -gap / 2, -gap / 2 - d)]
        self.cap = [t("ph_long", l=1e6 * length), t("ph_now", l=1e6 * length, a=100 * (1 - now), b=100 * now)]

    # ------------------------------------------------------------------ ring
    def do_ring(self):
        t, pl = self.t, self.app.plots
        lam = self.lam() * 1e-6
        self.colour = np.array(rgb(lam * 1e6))
        r = self.ring = P.Ring(self.num("radius", "ring2", 0.5, 1e5) * 1e-6, self.num("group", "ring2", 1, 10), lam, self.num("k1", "kk", 0.001, 99.9) / 100, self.num("k2", "kk", 0, 99.9) / 100, self.num("loss", "loss_cm", 0, 1e4))
        fsr = r.fsr()
        x = np.unique(np.concatenate([np.linspace(-1.2, 1.2, 1201)] + [q + np.linspace(-4, 4, 401) / r.finesse() for q in (-1, 0, 1)]))
        x = x[abs(x) <= 1.2]
        l1 = lam + x * fsr
        ser = [("line", 1e9 * l1, r.through(l1), C1, t("through"))] + ([("line", 1e9 * l1, r.drop(l1), C2, t("dropped"))] if r.k2 else [])
        pl[0].show(t("p_ring"), ser, "λ (nm)", "", ylim=(0, 1.03))
        z = np.linspace(-3, 3, 600) / r.finesse() * fsr + lam
        pl[1].show(t("p_build"), [("line", 1e12 * (z - lam), r.inside(z), C3, "")], "Δλ (pm)", "")
        k = np.geomspace(1e-3, 0.9, 200)
        import dataclasses
        pl[2].show(t("p_crit"), [("line", 100 * k, [float(dataclasses.replace(r, k1=q).through(lam)) for q in k], C4, "")], t("k_ax"), "", logx=True, ylim=(0, 1.03), marks=[(100 * r.k1, C1, "")])
        self.lines_ = [t("ph_fsr", a=1e9 * fsr, b=C / lam ** 2 * fsr / 1e9), t("ph_q", q=r.q(), f=r.finesse()), t("ph_width", w=1e12 * lam / r.q(), t=eng(r.q() * lam / (2 * np.pi * C), "s")), t("ph_inside", i=float(r.inside(lam))), t("ph_res", a=100 * float(r.through(lam)), b=100 * float(r.drop(lam)) if r.k2 else 0.0), t("ph_crit", k=100 * r.critical())]
        self.rows = ["wavelength_nm", "through", "drop"], np.column_stack([1e9 * l1, r.through(l1), r.drop(l1) if r.k2 else 0 * l1]).tolist(), str(r)
        v = self.app.view
        v.look(-0.35, 0.75, (0, 0, 0), 1.45)
        for w in (0.62, 0.7):
            v.frames.append((circle(w, 0, 120), (90, 120, 160), 1.2, True))
        for y in (-0.80, -0.74) + ((0.74, 0.80) if r.k2 else ()):
            v.frames.append((np.array([[-1.4, y, 0], [1.4, y, 0]]), (90, 120, 160), 1.2, False))

    # --------------------------------------------------------------- sources
    def do_source(self):
        t, pl = self.t, self.app.plots
        gap, temp = P.GAPS[self.get("semi")], self.num("temp", "temp", 77, 450)
        lam = P.gap_wavelength(gap)
        self.colour = np.array(rgb(lam * 1e6))
        i = self.num("current", "current", 0, 1e4) * 1e-3
        d = P.LaserDiode(lam, self.num("ith", "ld2", 0.01, 1e4) * 1e-3, self.num("t0k", "ld2", 5, 1000), self.num("slope", "slope", 0.1, 100) / 100)
        w = P.led_width(temp)
        e = np.linspace(gap - 0.5 * w, gap + 5 * w, 500)
        pl[0].show(t("p_led"), [("line", 1e9 * H * C / (e * E), P.led_spectrum(e, gap, temp), C1, "")], "λ (nm)", "", ylim=(0, 1.05), marks=[(1e9 * lam, C4, "E_g")])
        ith = d.threshold(temp)
        x = np.linspace(0, max(2.5 * ith, 1.3 * i), 200)
        pl[1].show(t("p_li"), [("line", 1e3 * x, 1e3 * d.power(x, q), c, f"{q:g} K") for q, c in ((temp, C1), (temp + 30, C2), (temp + 60, C4))], "I (mA)", "mW", marks=[(1e3 * i, "#94a3b8", "")])
        on = i > 1.02 * ith
        if on:
            f = np.geomspace(1e8, 2e11, 300)
            pl[2].show(t("p_mod"), [("line", f / 1e9, 10 * np.log10(d.response(f, i, temp)), C3, "")], "GHz", "dB", logx=True, ylim=(-20, 10), marks=[(d.bandwidth(i, temp) / 1e9, C4, "−3 dB")])
        else:
            pl[2].blank()
        self.power = float(d.power(i, temp))
        self.lines_ = [t("ph_gap", e=gap, l=1e9 * lam), t("ph_led", e=1e3 * w, l=1e9 * lam ** 2 * w * E / (H * C)), t("ph_ith", i=1e3 * ith, t=temp), t("ph_ldp", p=1e3 * self.power) if on else t("ph_ldoff")]
        if on:
            self.lines_ += [t("ph_bw", r=d.resonance(i, temp) / 1e9, b=d.bandwidth(i, temp) / 1e9), t("ph_wall", s=1e3 * d.slope_eff * H * C / (lam * E))]
        self.lines_.append(t("ph_typ"))
        self.rows = ["current_mA", "power_mW"], np.column_stack([1e3 * x, 1e3 * d.power(x, temp)]).tolist(), f"{d}, {temp:g} K"
        v = self.app.view
        v.look(-0.5, 0.3, (0, 0, 0), 1.35)
        v.faces += [(q, (90, 130, 255), 0.10) for q in box(-1.0, -0.06, 0.45, 0.35)] + [(q, (255, 130, 90), 0.10) for q in box(0.06, 1.0, 0.45, 0.35)] + [(q, tuple(self.colour), 0.25) for q in box(-0.06, 0.06, 0.45, 0.35)]
        v.frames += [(q, (90, 110, 150), 1, True) for q in box(-1.0, 1.0, 0.45, 0.35)]
        v.labels = [((-0.9, 0, 0.42), "n"), ((0.85, 0, 0.42), "p")]
        self.seed = np.random.default_rng(5).uniform(size=(90, 4))
        self.on, self.share = on, float(np.clip(i / (3 * ith), 0.05, 1))

    # ------------------------------------------------------------- detectors
    def do_detector(self):
        t, pl = self.t, self.app.plots
        lam = self.lam() * 1e-6
        self.colour = np.array(rgb(lam * 1e6))
        rate = self.num("rate", "rate", 1e-6, 1000) * 1e9
        d = P.Detector(lam, self.num("eta", "eta", 0.1, 100) / 100, self.num("dark", "rb", 0, 1e9) * 1e-9, self.num("res", "rb", 0.1, 1e12), 0.7 * rate, 300.0, self.num("gain", "apd", 1, 1e4), self.num("excess", "apd", 0, 1))
        p = 1e-3 * 10 ** (self.num("dbm", "dbm", -90, 20) / 10)
        q = float(d.q(p))
        ber = float(P.bit_errors(q))
        tt, i, _b = P.eye(d, p, 160)
        n = 32
        seg = [i[k * n:(k + 2) * n] for k in range(2, 120)]
        x = np.arange(2 * n) / n
        f, unit = next((z for z in ((1e3, "mA"), (1e6, "µA"), (1e9, "nA")) if i.max() * z[0] >= 1), (1e12, "pA"))
        pl[0].show(t("p_eye"), [("line", x, s * f, C1, "") for s in seg], t("bit_ax"), unit)
        db = np.linspace(-45, 0, 200)
        b = np.array([float(P.bit_errors(d.q(1e-3 * 10 ** (v / 10)))) for v in db])
        pl[1].show(t("p_ber"), [("line", db, np.maximum(b, 1e-15), C4, "")], "dBm", "", logy=True, ylim=(1e-15, 1), marks=[(10 * np.log10(p * 1e3), C1, "")])
        s, th = d.noise(p)
        ps = np.geomspace(1e-9, 1e-2, 120)
        ns, nt = d.noise(ps)
        pl[2].show(t("p_noise"), [("line", 1e6 * ps, ns, C1, t("shot")), ("line", 1e6 * ps, nt, C2, t("thermal"))], "µW", "A", logx=True, logy=True, marks=[(1e6 * p, C4, "")])
        self.lines_ = [t("ph_resp", r=d.responsivity(), i=eng(float(d.current(p)), "A")), t("ph_noise", a=eng(float(s), "A"), b=eng(float(th), "A")), t("ph_snr", s=10 * np.log10(float(d.snr(p)))), t("ph_ber", q=q, b=ber),
                       t("ph_sens", p=10 * np.log10(d.sensitivity() * 1e3)), t("ph_quant", n=2 * p / (H * C / lam) / rate / 2, m=P.quantum_limit(1e-9)), t("ph_nep", n=eng(d.nep(), "W/√Hz"))]
        self.rows = ["mean_power_dBm", "bit_error_rate"], np.column_stack([db, b]).tolist(), str(d)
        v = self.app.view
        v.look(-0.6, 0.25, (0, 0, 0), 1.35)
        v.faces += [(z, (150, 170, 200), 0.18) for z in box(0.3, 0.5, 0.5, 0.5)]
        v.frames += [(z, (120, 140, 170), 1, True) for z in box(0.3, 0.5, 0.5, 0.5)]
        self.bits = np.random.default_rng(2).integers(0, 2, 24)
        self.seed = np.random.default_rng(6).uniform(-0.3, 0.3, (24 * 9, 2))
        self.eta = d.eta
        v.caption = [t("ph_cap", b=ber)]

    # -------------------------------------------------------------- crystals
    def do_crystal(self):
        t, pl = self.t, self.app.plots
        name = self.get("lattice")
        lattice = LATTICES[name][0]
        nh, nl, a = self.num("nhigh", "nn", 1.0001, 10), self.num("nlow", "nn", 1, 10), self.num("period", "period", 1, 1e9) * 1e-9
        if nh <= nl:
            raise ValueError(t("ph_index"))
        self.colour = (255, 120, 60)
        if lattice == "stack":
            share = self.num("ratio", "ratio_r", 0.02, 0.98)
            d1, d2 = share * a, (1 - share) * a
            w = np.linspace(1e-4, 1.2, 6000)
            y = P.stack_bloch(nh, nl, d1, d2, w * 2 * np.pi * C / a)
            k = np.arccos(np.clip(y, -1, 1)) / np.pi
            ok = abs(y) <= 1
            pl[0].show(t("p_bands"), [("scatter", k[ok][::3], w[ok][::3], C1, "")], "K·a/π", "a/λ", xlim=(0, 1), ylim=(0, 1.2))
            bad = np.nonzero(~ok)[0]
            groups = np.split(bad, np.nonzero(np.diff(bad) > 1)[0] + 1) if len(bad) else []
            lines = [t("ph_gapl", n=i + 1, a=w[g[0]], b=w[g[-1]], l=1e9 * a / w[g[-1]], m=1e9 * a / w[g[0]]) for i, g in enumerate(groups[:3]) if len(g) > 2]
            lam = np.linspace(1e6 * a / 0.9, 1e6 * a / 0.1, 700)
            s = T.solve([1.0] + [nh, nl] * 12 + [1.0], [1e6 * d1, 1e6 * d2] * 12, lam)
            pl[1].show(t("p_dbr"), [("line", 1000 * lam, 100 * s["R"], C3, "")], "λ (nm)", "%", ylim=(0, 102), marks=[(1e9 * a / w[g[0]], C4, "") for g in groups[:1]] + [(1e9 * a / w[g[-1]], C4, "") for g in groups[:1]])
            u, z = np.meshgrid(np.linspace(0.03, 0.97, 64), np.linspace(0.01, 1.2, 150))
            no = abs(np.cos(2 * np.pi * z * nh * u) * np.cos(2 * np.pi * z * nl * (1 - u)) - 0.5 * (nh / nl + nl / nh) * np.sin(2 * np.pi * z * nh * u) * np.sin(2 * np.pi * z * nl * (1 - u))) > 1
            pl[2].show(t("p_gapmap"), [("scatter", u[no], z[no], C4, "")], t("share_ax"), "a/λ", xlim=(0, 1), ylim=(0, 1.2), marks=[(share, "#94a3b8", "")])
            self.lines_ = (lines or [t("ph_nogap")]) + [t("ph_scale")]
            self.rows = ["a_over_lambda", "cos_K_a"], np.column_stack([w[::5], y[::5]]).tolist(), f"stack n = {nh:g}/{nl:g}, share {share:g}, period {1e9 * a:g} nm"
            x = np.linspace(-1.5, 6, 440)
            e = np.where((x >= 0) & ((x % 1) < share), 1.0, 0.0)
            mid = 0.5 * (w[groups[0][0]] + w[groups[0][-1]]) if lines else 0.3 / (share * nh + (1 - share) * nl)
            f = P.stack_field(nh, nl, d1, d2, 12, a / mid, x * a)
            self.shape = np.tile(e, (220, 1))
            self.wave = np.tile(f / np.abs(f).max(), (220, 1))
            self.cap = [t("ph_cap1" if lines else "ph_cap0", l=1e9 * a / mid)]
            self.finish()
            return
        r = self.num("ratio", "ratio_r", 0.02, 0.5)
        cr = P.Crystal(lattice, r, *((nl ** 2, nh ** 2) if name == "holes3" else (nh ** 2, nl ** 2)))
        band = self.num("band", "band", 1, 8, True) - 1

        def run(put, _stopped):
            te, tm = cr.bands("TE"), cr.bands("TM")
            q = np.linspace(-1.75, 1.75, 260)
            x, y = np.meshgrid(q, q[::-1])
            f = cr.field(cr.corners()[1][1], band, x, y)
            put("bands", (cr, tm, te, f / np.abs(f).max(), cr.inside(x, y), a, name, band))
        self.app.work(self, run)
        self.app.say(t("computing"))

    def message(self, kind, d):
        if kind != "bands":
            return
        t, pl = self.t, self.app.plots
        cr, tm, te, f, inside, a, name, band = d
        _k, s, marks = cr.path()
        top = float(max(tm.max(), te.max()))
        ticks = [(q, c) for q, c in marks]
        for g, w, c, title in ((pl[0], tm, C1, "p_tm"), (pl[1], te, C4, "p_te")):
            g.show(t(title), [("line", s, w[:, i], c, "") for i in range(w.shape[1])], "", "a/λ", ylim=(0, 1.02 * top), xticks=ticks)
        gm, ge = P.gaps(tm, 0.02), P.gaps(te, 0.02)
        full = [(max(p[1], q[1]), min(p[2], q[2])) for p in gm for q in ge if min(p[2], q[2]) > max(p[1], q[1])]
        x = np.linspace(-1.5, 1.5, 300)
        fx = np.abs(cr.field(cr.corners()[1][1], band, x, 0 * x)) ** 2
        pl[2].show(t("p_along"), [("line", x, fx / fx.max(), C3, "|E|²"), ("line", x, 0.9 * cr.inside(x, 0 * x), "#94a3b8", "")], "x/a", "", ylim=(0, 1.05))
        say = lambda p, g: t("ph_gap2", p=p, n=g[0], a=g[1], b=g[2], w=200 * (g[2] - g[1]) / (g[2] + g[1]), l=1e9 * a / g[2], m=1e9 * a / g[1])  # noqa: E731
        self.lines_ = [say("TM", g) for g in gm[:2]] + [say("TE", g) for g in ge[:2]]
        self.lines_ += [t("ph_full", l=1e9 * a / full[0][1], m=1e9 * a / full[0][0])] if full else [] if gm or ge else [t("ph_nogap")]
        self.lines_ += [t("ph_scale"), t("ph_pwe")]
        self.rows = ["path"] + [f"TM{i + 1}" for i in range(8)] + [f"TE{i + 1}" for i in range(8)], np.column_stack([s, tm, te]).tolist(), str(cr)
        self.shape, self.wave = inside.astype(float), f
        self.cap = [t("ph_cap2", b=band + 1, k=cr.corners()[1][0]), t("c_" + name)]
        self.finish()
        self.app.view.draw()

    # --------------------------------------------------------------- picture
    def show(self):
        v, w = self.app.view, 2 * np.pi * self.u
        k = self.kind
        if k == "fiber":
            a = signed(self.map * np.cos(3 * w), self.colour) + (self.map ** 2)[..., None] * 60
            a[self.edge] = np.maximum(a[self.edge], (110, 125, 150))
            v.show_image(picture(a))
        elif k == "guide":
            a = signed(self.prof[:, None] * np.cos(self.beta * self.along - 6 * w)[None, :], self.colour)
            for q in self.walls:
                a[q] = (120, 135, 160)
            v.show_image(picture(a))
        elif k == "coupler":
            z = np.linspace(0, 1, self.power_map.shape[1])
            wave = 0.55 + 0.45 * np.cos(2 * np.pi * (12 * z - 6 * self.u))
            a = (self.power_map / self.power_map.max() * wave[None, :])[..., None] ** 0.8 * np.array(self.colour, float)
            for q in self.walls:
                a[q] = np.maximum(a[q], (80, 95, 120))
            v.show_image(picture(a))
        elif k == "crystal":
            a = signed(np.real(self.wave * np.exp(-1j * 2 * w)), self.colour) + self.shape[..., None] * np.array((38, 46, 66.0))
            v.show_image(picture(a))
        elif k == "ring":
            self.show_ring(v)
            return
        elif k == "source":
            self.show_source(v)
            return
        else:
            self.show_detector(v)
            return
        v.caption = self.cap

    def show_ring(self, v):
        """The wavelength moves over a resonance while the light goes round."""
        r = self.ring
        lam = r.lam + (self.u - 0.5) * 6 / r.finesse() * r.fsr()
        top = float(r.inside(r.lam))
        s = (np.arange(70) / 70 + 9 * self.u) % 1
        x = -1.4 + 2.8 * s
        a = 2 * np.pi * ((np.arange(110) / 110 + 4 * self.u) % 1) - np.pi / 2
        through = float(r.through(lam))
        pts = [np.column_stack([x, 0 * x - 0.77, 0 * x]), np.column_stack([0.66 * np.cos(a), 0.66 * np.sin(a), 0 * a])]
        amp = [np.where(x < 0, 1.0, through), np.full(110, float(r.inside(lam)) / top)]
        if r.k2:
            y = -1.4 * s
            pts.append(np.column_stack([y, 0 * y + 0.77, 0 * y]))
            amp.append(np.full(70, float(r.drop(lam))))
        amp = np.concatenate(amp)
        v.dots = (np.concatenate(pts), np.outer(0.06 + 0.94 * np.clip(amp, 0, 1) ** 0.7, self.colour), 1.2 + 2.6 * np.clip(amp, 0, 1) ** 0.5, None)
        v.caption = [self.t("ph_capr", l=1e12 * (lam - r.lam), t=100 * through, i=float(r.inside(lam)))]

    def show_source(self, v):
        s = self.seed[: int(20 + 70 * self.share)]
        go = (s[:, 0] + 2 * self.u) % 1
        y, z = 0.8 * (s[:, 1] - 0.5), 0.6 * (s[:, 2] - 0.5)
        e = np.column_stack([-1 + go, y, z])
        h = np.column_stack([1 - go, y, z])
        pts, col = [e, h], [np.tile((120, 160, 255), (len(s), 1)), np.tile((255, 150, 110), (len(s), 1))]
        out = (s[:, 0] + 2 * self.u + 0.5) % 1
        if self.on:                                                          # one direction, in step
            n = len(s)
            ph = ((np.arange(n) // 4) / (n // 4 + 1) + 2 * self.u) % 1
            pts.append(np.column_stack([0 * ph, 0.45 + 1.1 * ph, 0.03 * ((np.arange(n) % 4) - 1.5)]))
        else:
            f, g = 2 * np.pi * s[:, 3], np.arccos(1 - 2 * s[:, 1])
            pts.append(np.column_stack([0.9 * out * np.sin(g) * np.cos(f), y * 0.5 + 0.9 * out * np.sin(g) * np.sin(f), z * 0.5 + 0.9 * out * np.cos(g)]))
        col.append(np.tile(self.colour, (len(s), 1)))
        v.dots = (np.concatenate(pts), np.concatenate(col), 2.6, None)
        v.caption = [self.t("ph_caplas" if self.on else "ph_capled"), f"{1e3 * self.power:.3g} mW"]

    def show_detector(self, v):
        n, per = len(self.bits), 9
        s = (np.arange(n * per) / (n * per) + self.u) % 1
        lit = np.repeat(self.bits, per) == 1
        x = -1.4 + 1.8 * s
        p = np.column_stack([x, self.seed])[lit]
        e = (np.arange(40) / 40 + 3 * self.u) % 1
        q = np.column_stack([0.5 + 0.9 * e, 0 * e, 0 * e])
        col = np.concatenate([np.tile(self.colour, (len(p), 1)), np.tile((120, 170, 255), (len(q), 1))])
        v.dots = (np.concatenate([p, q]), col, 2.6, None)

    def table(self):
        return self.rows if self.ready else None
