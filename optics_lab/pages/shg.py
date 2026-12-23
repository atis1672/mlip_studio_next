"""Tab 6: the second harmonic: phase matching, conversion along the crystal, tolerances."""
from __future__ import annotations

import numpy as np

from lab_common.page import C1, C2, C3, C4
from optics_lab import materials as M
from optics_lab import nonlinear as N
from optics_lab.pages.base import OpticsPage, box


class ShgPage(OpticsPage):
    key, kinds, seconds = "shg", M.CRYSTALS, 5.0
    kind_label = "crystal"

    def form(self, kind):
        self.field("lam", "lam", 1064 if kind != "LiNbO3" else 1300)
        self.field("type", "type", "2" if kind == "KTP" else "1", {"1": self.t("type1"), "2": self.t("type2")})
        self.field("length", "len_mm", 5)
        self.field("intensity", "intensity", 100)
        self.field("deff", "deff", M.MATERIALS[kind].more["deff"])
        self.field("tilt", "tilt", 0)

    def compute(self):
        t, pl = self.t, self.app.plots
        lam, kind, c = self.lam(), int(self.get("type")), self.kind
        length, power = self.num("length", "len_mm", 0.001, 1000) * 1e-3, self.num("intensity", "intensity", 0, 1e8) * 1e10
        deff, tilt = self.num("deff", "deff", 0, 1000) * 1e-12, self.num("tilt", "tilt", -500, 500) * 1e-3
        M.principal(c, np.array([lam, lam / 2]))                           # both wavelengths inside the range?
        a = N.cut(c, lam, kind)
        x = np.linspace(max(M.MATERIALS[c].lo, 0.3), min(M.MATERIALS[c].hi, 2.0), 200)
        n = M.principal(c, x)
        which = ((0, "nₓ", C1), (1, "n_y", C3), (2, "n_z", C4)) if len(M.MATERIALS[c].n2) == 3 else ((0, "nₒ", C1), (2, "nₑ", C4))
        pl[2].show(t("p_index"), [("line", 1000 * x, n[i], q, s) for i, s, q in which], "λ (nm)", "n", ylim=(float(n.min()) - 0.02, float(n.max()) + 0.03), marks=[(1000 * lam, "#94a3b8", "λ"), (500 * lam, "#94a3b8", "λ/2")])
        if a is None:
            for g in pl[:2]:
                g.blank()
            self.ready, self.rows = False, None
            v = self.app.view
            v.clear()
            v.faces, v.frames = [], []
            v.caption = [t("s_none", c=c, l=1000 * lam)]
            self.info([t("s_none", c=c, l=1000 * lam), t("s_none2")])
            return
        th, ph = a
        plane = "phi" if len(M.MATERIALS[c].n2) == 3 and abs(th - np.pi / 2) < 1e-9 else "theta"
        move = lambda d: (th, ph + d) if plane == "phi" else (th + d, ph)  # noqa: E731
        dk = N.delta_k(c, lam, kind, *move(tilt))
        f1, s1 = N.indices(M.principal(c, lam), th, ph)
        f2, _s = N.indices(M.principal(c, lam / 2), th, ph)
        g = N.drive(deff, power, lam, s1 if kind == 1 else (s1 + f1) / 2, f2)
        z, e = N.convert(g, dk, length)
        z0, e0 = N.convert(g, 0.0, length)
        self.z, self.e = z, e
        pl[0].show(t("p_convert"), [("line", 1000 * z0, 100 * e0, "#94a3b8", t("matched")), ("line", 1000 * z, 100 * e, C1, t("now"))] if tilt else [("line", 1000 * z, 100 * e, C1, "")], "z (mm)", "%")
        acc = N.acceptance(c, lam, kind, th, ph, length, plane)
        d = np.linspace(-3 * acc, 3 * acc, 241)
        y = np.array([np.sinc(N.delta_k(c, lam, kind, *move(q)) * length / (2 * np.pi)) ** 2 for q in d])
        pl[1].show(t("p_tune"), [("line", 1000 * d, y, C2, "")], "mrad", "", ylim=(0, 1.05), marks=[(1000 * tilt, C4, "")] if abs(tilt) <= 3 * acc else ())
        w = N.walk_off(c, lam / 2, th, ph)
        lines = [t("s_angle", a=np.degrees(th), b=np.degrees(ph)), t("s_eff", e=100 * e[-1]), t("s_dk", d=dk / 100, l=1e6 * N.coherence_length(dk)) if abs(dk) > 1e-3 else t("s_dk0"),
                 t("s_acc", a=1000 * acc), t("s_walk", w=1000 * w, d=1e6 * np.tan(w) * length) if plane == "theta" else t("s_walk0"), t("s_n", a=f1, b=s1, c=f2), t("s_plane")]
        self.info(lines)
        self.rows = ["z_mm", "conversion"], np.column_stack([1000 * z, e]).tolist(), f"SHG in {c}, type {kind}, {1000 * lam:g} nm, theta = {np.degrees(th):.3f}, phi = {np.degrees(ph):.3f} deg, deff = {deff * 1e12:g} pm/V, {power / 1e10:g} MW/cm2"
        self.c1, self.c2 = np.array(M.rgb(lam)), np.array(M.rgb(lam / 2))
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], [(self.c1, f"{1000 * lam:g} nm"), (self.c2, f"{500 * lam:g} nm")]
        v.look(-0.5, 0.25, (0, 0, 0), 1.4)
        v.faces += [(q, (160, 200, 255), 0.09) for q in box(-0.65, 0.65, 0.3, 0.3)]
        v.frames += [(q, (90, 120, 160), 1, True) for q in box(-0.65, 0.65, 0.3, 0.3)]
        ax = N.direction(th, ph)                                          # crystal axis z seen from the beam
        up = np.array([ax[2], 0, np.hypot(ax[0], ax[1])]) * 0.55
        v.frames.append((np.array([-0.4 * up, up]), (255, 190, 80), 2, False))
        v.labels = [(up, "z"), ((-0.65, 0, 0.36), c)]
        v.caption = [t("s_cap", e=100 * e[-1])]
        self.ready = True
        self.show()

    def show(self):
        n = 90
        s = (np.arange(n) / n + self.u) % 1
        x = -1.4 + 2.8 * s
        f = np.interp((x + 0.65) / 1.3, np.linspace(0, 1, len(self.e)), self.e, left=0, right=self.e[-1])
        k = np.arange(n) * 0.6180339887 % 1                               # which dots turn green first
        green = k < f
        y = 0.05 * np.cos(np.arange(n) * 2.4)
        z = 0.05 * np.sin(np.arange(n) * 2.4)
        self.app.view.dots = (np.column_stack([x, y, z]), np.where(green[:, None], self.c2, self.c1), 3.4, None)

    def table(self):
        return self.rows if self.ready else None
