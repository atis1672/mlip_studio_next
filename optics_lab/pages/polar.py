"""Tab 2: polarised light through plates, rotators and electro-optic cells; the wave itself or the Poincare sphere."""
from __future__ import annotations

import numpy as np

from lab_common.page import C1, C2, C3, C4
from lab_common.view3d import circle
from optics_lab import materials as M
from optics_lab import polarization as P
from optics_lab.pages.base import OpticsPage, box, disc


class PolarPage(OpticsPage):
    key, kinds, seconds = "polar", ("plate", "pockels", "kerr", "faraday", "mzm", "surface"), 4.0

    def form(self, kind):
        self.field("lam", "lam", 632.8 if kind != "mzm" else 1550)
        if kind == "surface":
            self.pair("n12", ("n1", 1), ("n2", 1.5168))
            self.field("angle", "incidence", 45)
        elif kind == "mzm":
            self.field("ratio", "ratio", 1000)
            self.field("volts", "volts", 2)
            self.field("bias", "bias", 0)
            self.field("split", "split", 50)
            self.field("drive", "drive", "both", {"both": self.t("d_both"), "one": self.t("d_one")})
            self.field("depth", "depth", 1)
            return
        self.pair("light", ("psi", 45 if kind in ("plate", "surface") else 0), ("chi", 0))
        if kind == "plate":
            self.field("delta", "delta", 90)
            self.field("axis", "axis", 0)
        elif kind == "pockels":
            self.field("crystal", "crystal", "KD*P", {k: k for k in ("KDP", "KD*P", "LiNbO3")})
            self.field("ratio", "ratio", 10)
            self.field("volts", "volts", 1000)
        elif kind == "kerr":
            self.field("kerr", "kerr", 2.4)
            self.pair("cell", ("len_mm", 50), ("gap_mm", 5))
            self.field("volts", "volts", 10000)
        elif kind == "faraday":
            self.field("field", "field_t", 1)
            self.field("len_mm", "len_mm", 10)
        if kind != "surface":
            self.field("analyser", "analyser", 90)
            self.field("look", "look", "wave", {"wave": self.t("v_wave"), "sphere": self.t("v_sphere")})

    def compute(self):
        t, pl = self.t, self.app.plots
        lam = self.lam()
        self.colour = M.rgb(lam)
        self.lines_, self.rows = [], None
        if self.kind == "mzm":
            self.modulator(lam)
        elif self.kind == "surface":
            self.surface()
        else:
            e0 = P.elliptic(np.radians(self.num("psi", "light", -360, 360)), np.radians(self.num("chi", "light", -45, 45)))
            sweep, unit, value, label, make = self.device(lam)
            an = P.linear(np.radians(self.num("analyser", "analyser", -360, 360)))
            out = np.array([make(x) @ e0 for x in sweep])
            e1 = make(value) @ e0
            power = abs(out @ an.conj()) ** 2
            self.e0, self.e1, self.make_, self.value = e0, e1, make, value
            f = np.linspace(0, 2 * np.pi, 120)
            ring = lambda e: np.real(e[None, :] * np.exp(-1j * f)[:, None])  # noqa: E731
            a, b = ring(e0), ring(e1)
            pl[0].show(t("p_ellipse"), [("line", a[:, 0], a[:, 1], "#94a3b8", t("in")), ("line", b[:, 0], b[:, 1], C1, t("out"))], "Eₓ", "E_y", xlim=(-1.6, 1.6), ylim=(-1.05, 1.05))
            pl[1].show(t("p_analyser"), [("line", sweep, power, C2, "")], unit, "", ylim=(0, 1.05), marks=[(value, C4, f"{value:.4g}")])
            s = P.stokes(out)
            pl[2].show(t("p_stokes"), [("line", sweep, s[:, i], c, f"S{i}") for i, c in ((1, C1), (2, C3), (3, C4))], unit, "", ylim=(-1.05, 1.05), marks=[(value, "#94a3b8", "")])
            psi, chi = P.ellipse(e1)
            self.lines_ += [t("o_out", a=np.degrees(psi), b=np.degrees(chi)) if abs(np.degrees(chi)) < 44.5 else t("o_circ", b=np.degrees(chi)), t("o_kind", k=t(self.name(chi))), t("o_power", p=100 * abs(an.conj() @ e1) ** 2)]
            self.rows = [label, "transmission", "S1", "S2", "S3"], np.column_stack([sweep, power, s[:, 1:]]).tolist(), f"{self.kind}, {1000 * lam:g} nm"
            self.stage()
        self.info(self.lines_)
        self.ready = True
        self.show()

    @staticmethod
    def name(chi):
        c = np.degrees(chi)
        return "s_linear" if abs(c) < 0.5 else ("s_left" if c > 0 else "s_right") if abs(c) > 44.5 else "s_ell_left" if c > 0 else "s_ell_right"

    def device(self, lam):
        """(sweep, unit, value, column name, function giving the Jones matrix) of the chosen device."""
        t = self.t
        if self.kind == "plate":
            ax = np.radians(self.num("axis", "axis", -360, 360))
            return np.linspace(0, 360, 181), "δ (°)", self.num("delta", "delta", -3600, 3600) % 360, "retardance_deg", lambda d: P.waveplate(np.radians(d), ax)
        if self.kind == "faraday":
            length = self.num("len_mm", "len_mm", 0.01, 1000) * 1e-3
            b = self.num("field", "field_t", -20, 20)
            self.lines_ += [t("o_verdet", v=M.verdet_tgg(lam)), t("o_turn", a=np.degrees(P.faraday_angle(lam, b, length))), t("o_isolator", d=1e3 * np.pi / 4 / abs(M.verdet_tgg(lam)) / max(abs(b), 1e-9))]
            top = max(abs(b) * 1.5, 0.1)
            return np.linspace(-top, top, 181), "B (T)", b, "field_T", lambda x: P.rotator(P.faraday_angle(lam, x, length))
        v = self.num("volts", "volts", -1e6, 1e6)
        if self.kind == "kerr":
            k, length, gap = self.num("kerr", "kerr", 1e-4, 1e4) * 1e-12, self.num("len_mm", "cell", 0.1, 1e4) * 1e-3, self.num("gap_mm", "cell", 0.01, 1e3) * 1e-3
            half = P.kerr_half_wave(k, length, gap)
            self.lines_ += [t("o_vpi", v=half / 1000), t("o_ret", d=np.degrees(P.kerr_retardance(k, length, gap, v)))]
            top = max(1.5 * abs(v), 1.3 * half)
            return np.linspace(0, top, 181), "V", abs(v), "volts", lambda x: P.waveplate(P.kerr_retardance(k, length, gap, x), np.pi / 4)
        half = P.half_wave_voltage(self.get("crystal"), lam, self.num("ratio", "ratio", 0.01, 1e5) if self.get("crystal") == "LiNbO3" else 1.0)
        self.lines_ += [t("o_vpi", v=half / 1000), t("o_ret", d=180 * v / half), t("o_trans") if self.get("crystal") == "LiNbO3" else t("o_long")]
        top = max(1.5 * abs(v), 1.3 * half)
        return np.linspace(-top, top, 241), "V", v, "volts", lambda x: P.waveplate(np.pi * x / half, np.pi / 4)

    # ------------------------------------------------------------- modulator
    def modulator(self, lam):
        t, pl = self.t, self.app.plots
        r, v = self.num("ratio", "ratio", 0.01, 1e6), self.num("volts", "volts", -1e5, 1e5)
        both, s = self.get("drive") == "both", self.num("split", "split", 0, 100) / 100
        arm = P.phase_voltage(lam, r)                                       # one arm: pi in the phase
        half = arm / 2 if both else arm
        bias = np.radians(self.num("bias", "bias", -3600, 3600))
        x = np.linspace(-2 * half, 2 * half, 401)
        f = lambda q: P.mzm(q, half, bias, s, both)  # noqa: E731
        now = complex(f(v))
        pl[0].show(t("p_mzm"), [("line", x, abs(f(x)) ** 2, C1, "")], "V", "", ylim=(0, 1.05), marks=[(v, C4, f"{v:.4g} V")])
        pl[1].show(t("p_phase"), [("line", x, np.degrees(np.unwrap(np.angle(f(x) + 1e-12))), C2, "")], "V", "°")
        depth = self.num("depth", "depth", 0, 20)
        n = max(4, int(depth) + 4)
        side = P.sidebands(depth, n)
        o = np.arange(-n, n + 1)
        pl[2].show(t("p_side"), [("bars", np.arange(-n, n + 2) - 0.4, side[abs(o)], C3, "")], t("order_n"), "")
        low, high = (1 - 2 * s) ** 2, 1.0
        self.lines_ = [t("o_vpi_m", v=half), t("o_mzm", p=100 * abs(now) ** 2), t("o_er", d=10 * np.log10(high / low)) if low > 1e-12 else t("o_er_inf"), t("o_chirp0" if both else "o_chirp1"),
                       t("o_carrier", p=100 * side[0])]
        self.rows = ["volts", "transmission", "phase_deg"], np.column_stack([x, abs(f(x)) ** 2, np.degrees(np.angle(f(x)))]).tolist(), f"MZM, LiNbO3 r33, L/d = {r:g}, Vpi = {half:.5g} V"
        vw = self.blank(1.45)
        path = np.linspace(0, 1, 60)
        up = np.column_stack([-0.8 + 1.6 * path, np.zeros(60), 0.32 * np.sin(np.pi * path) ** 0.5])
        self.arms = up, up * [1, 1, -1]
        for q in self.arms:
            vw.frames.append((q, (90, 105, 130), 2, False))
        vw.frames += [(np.array([[-1.4, 0, 0], [-0.8, 0, 0]]), (90, 105, 130), 2, False), (np.array([[0.8, 0, 0], [1.4, 0, 0]]), (90, 105, 130), 2, False)]
        vw.faces += [(q + [0, 0, 0.32], (230, 190, 90), 0.25) for q in box(-0.4, 0.4, 0.12, 0.03)[4:]] + ([(q - [0, 0, 0.32], (230, 190, 90), 0.25) for q in box(-0.4, 0.4, 0.12, 0.03)[4:]] if both else [])
        vw.labels = [((-0.1, 0, 0.45), f"{v:g} V")]
        d = np.pi * v / half + bias
        self.arm_phase = (d / 2, -d / 2) if both else (d, 0.0)
        self.amp = now

    def surface(self):
        t, pl = self.t, self.app.plots
        n1, n2, th = self.num("n1", "n12", 1, 10), self.num("n2", "n12", 0.05, 10), np.radians(self.num("angle", "incidence", 0, 89.9))
        a = np.linspace(0, 89.9, 300)
        f = [P.fresnel(n1, n2, np.radians(x)) for x in a]
        rs, rp = np.array([q["Rs"] for q in f]), np.array([q["Rp"] for q in f])
        now = P.fresnel(n1, n2, th)
        b = np.degrees(P.brewster(n1, n2))
        pl[0].show(t("p_fresnel"), [("line", a, rs, C1, "s"), ("line", a, rp, C4, "p")], t("inc_ax"), "R", ylim=(0, 1.02), marks=[(b, C3, t("brewster")), (np.degrees(th), "#94a3b8", "")])
        ph = [np.degrees(np.unwrap(np.angle([q[k] for q in f]))) for k in ("rs", "rp")]
        pl[1].show(t("p_rphase"), [("line", a, ph[0], C1, "s"), ("line", a, ph[1], C4, "p")], t("inc_ax"), "°")
        e0 = P.elliptic(np.radians(self.num("psi", "light", -360, 360)), np.radians(self.num("chi", "light", -45, 45)))
        er = e0 * [now["rp"], now["rs"]]
        q = np.linspace(0, 2 * np.pi, 120)
        ring = np.real(er[None, :] * np.exp(-1j * q)[:, None])
        inn = np.real(e0[None, :] * np.exp(-1j * q)[:, None])
        pl[2].show(t("p_ellipse"), [("line", inn[:, 0], inn[:, 1], "#94a3b8", t("in")), ("line", ring[:, 0], ring[:, 1], C1, t("reflected"))], "E_p", "E_s", xlim=(-1.6, 1.6), ylim=(-1.05, 1.05))
        self.lines_ = [t("o_r", s=100 * now["Rs"], p=100 * now["Rp"]), t("o_brewster", b=b)]
        if n1 > n2:
            self.lines_.append(t("o_total", c=np.degrees(np.arcsin(n2 / n1))))
        self.lines_.append(t("o_power_r", p=100 * float(np.sum(abs(er) ** 2))))
        self.rows = ["angle_deg", "Rs", "Rp"], np.column_stack([a, rs, rp]).tolist(), f"n1 = {n1:g}, n2 = {n2:g}"
        v = self.blank(1.3)
        v.look(0.0, 0.12, (0, 0, 0), 1.3)
        v.faces.append((np.array([[-1.2, -0.6, 0], [1.2, -0.6, 0], [1.2, 0.6, 0], [-1.2, 0.6, 0]]), (110, 160, 220), 0.25))
        v.frames.append((np.array([[0, 0, -1], [0, 0, 1]]), (80, 90, 110), 1, False))
        tt = np.arcsin(np.clip(n1 * np.sin(th) / n2, -1, 1)) if n1 * np.sin(th) <= n2 else None
        self.rays = [(np.array([-np.sin(th), 0, np.cos(th)]) * 1.15, np.zeros(3), 1.0), (np.zeros(3), np.array([np.sin(th), 0, np.cos(th)]) * 1.15, float(np.sum(abs(er) ** 2)))]
        if tt is not None:
            self.rays.append((np.zeros(3), np.array([np.sin(tt), 0, -np.cos(tt)]) * 1.05, 1 - float(np.sum(abs(er) ** 2))))
        v.labels = [((-1.15, 0, 0.08), f"n = {n1:g}"), ((-1.15, 0, -0.12), f"n = {n2:g}")]

    # --------------------------------------------------------------- picture
    def blank(self, size):
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], []
        v.look(-0.55, 0.3, (0, 0, 0), size)
        return v

    def stage(self):
        v = self.blank(1.45 if self.get("look") == "wave" else 1.6)
        self.sphere = self.get("look") == "sphere"
        if self.sphere:
            for a in range(6):
                f = np.linspace(0, 2 * np.pi, 72)
                k = a * np.pi / 6
                v.frames.append((np.column_stack([np.cos(f) * np.cos(k), np.cos(f) * np.sin(k), np.sin(f)]), (44, 52, 72), 1, True))
            for z in (-0.5, 0, 0.5):
                v.frames.append((circle(np.sqrt(1 - z * z), z), (90, 105, 140) if z == 0 else (44, 52, 72), 1, True))
            for p, s in (((1.05, 0, 0), "H"), ((-1.05, 0, 0), "V"), ((0, 1.05, 0), "+45°"), ((0, -1.05, 0), "−45°"), ((0, 0, 1.05), self.t("left_")), ((0, 0, -1.12), self.t("right_"))):
                v.labels.append((p, s))
            k = 80
            steps = [self.make_(self.value * i / k) if self.kind != "plate" else self.make_(self.value * i / k) for i in range(k + 1)]
            s = P.stokes(np.array([m @ self.e0 for m in steps]))[:, 1:]
            self.path_ = s
            v.frames.append((s, self.colour, 2.5, False))
            return
        v.faces += [(q, (150, 200, 255), 0.09) for q in box(-0.25, 0.25, 0.5, 0.5)]
        v.frames += [(np.array([[-1.5, 0, 0], [1.5, 0, 0]]), (70, 78, 98), 1, False)] + [(q, (90, 120, 160), 1, True) for q in box(-0.25, 0.25, 0.5, 0.5)[:2]]
        an = np.radians(float(self.get("analyser").replace(",", ".")))
        v.frames.append((disc(1.1, 0.5), (160, 170, 190), 1.5, True))
        v.frames.append((np.array([[1.1, 0.5 * np.cos(an), 0.5 * np.sin(an)], [1.1, -0.5 * np.cos(an), -0.5 * np.sin(an)]]), (255, 190, 80), 2, False))
        v.labels = [((-0.25, -0.5, 0.56), self.t("k_" + self.kind)), ((1.1, 0, 0.56), self.t("analyser_s"))]

    def show(self):
        v = self.app.view
        w = 2 * np.pi * self.u * 2
        if self.kind == "mzm":
            s = (np.arange(150) / 150 + self.u) % 1
            x = -1.4 + 2.8 * s
            pts, col = [], []
            for q, p in zip(self.arms, self.arm_phase):
                inside = abs(x) < 0.8
                z = np.where(inside, np.interp(x, q[:, 0], q[:, 2]), 0)
                y = 0.11 * np.sin(2 * np.pi * (6 * s - 6 * self.u) + p * np.clip((x + 0.4) / 0.8, 0, 1)) * inside
                pts.append(np.column_stack([x, y, z]))
                a = np.where(x > 0.8, abs(self.amp) ** 2, 1.0)
                col.append(np.outer(a, self.colour))
            v.dots = (np.concatenate(pts), np.concatenate(col), 1.8, None)
            return
        if self.kind == "surface":
            pts, col = [], []
            for a, b, p in self.rays:
                s = ((np.arange(14) + self.u * 14 * 1.0) / 14) % 1
                pts.append(a + (b - a) * s[:, None])
                col.append(np.tile(np.array(self.colour) * max(p, 0.0) ** 0.5, (14, 1)))
            v.dots = (np.concatenate(pts), np.concatenate(col), 3.2, None)
            return
        if self.sphere:
            k = min(int(self.u * len(self.path_) * 1.25), len(self.path_) - 1)
            v.dots = (np.array([self.path_[0], self.path_[k]]), np.array([(170, 180, 200), self.colour]), 6, None)
            return
        x = np.linspace(-1.45, 1.45, 300)
        inside = np.clip((x + 0.25) / 0.5, 0, 1)
        ph = np.exp(1j * (2 * np.pi * 2.2 * x - w))
        e = np.empty((len(x), 2), complex)
        e[x < -0.25] = self.e0
        e[x > 0.25] = self.e1
        for i in np.nonzero((x >= -0.25) & (x <= 0.25))[0]:
            e[i] = self.make_(self.value * inside[i]) @ self.e0 if self.kind != "kerr" else self.make_(self.value * np.sqrt(inside[i])) @ self.e0
        an = P.linear(np.radians(float(self.get("analyser").replace(",", "."))))
        e[x > 1.1] = (self.e1 @ an.conj()) * an
        f = 0.42 * np.real(e * ph[:, None])
        tip = np.column_stack([x, f[:, 0], f[:, 1]])
        foot = np.column_stack([x, 0 * x, 0 * x])
        thin = slice(None, None, 4)
        v.set_lines(np.concatenate([foot[thin], tip[:-1]]), np.concatenate([tip[thin], tip[1:]]),
                    np.concatenate([np.tile(np.array(self.colour) * 0.35, (len(x[thin]), 1)), np.tile(self.colour, (len(x) - 1, 1))]),
                    np.concatenate([np.ones(len(x[thin])), np.full(len(x) - 1, 2)]))
        v.shown = 10 ** 6

    def table(self):
        return self.rows if self.ready else None
