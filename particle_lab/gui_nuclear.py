"""The nucleus page: chart, decay chains, reactions, fission, Rutherford scattering, shell model, and the latest developments."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk

import numpy as np

from lab_common.page import C1, C2, C3, C4, Page
from particle_lab import nuclear as N
from particle_lab.news import CHECKED, NEWS

TOPICS = ("chart", "chain", "reaction", "fission", "rutherford", "shell")
MODE_COLOR = {"stable": (245, 245, 250), "B-": (80, 150, 255), "B+": (255, 95, 95), "A": (255, 215, 70), "SF": (90, 220, 130), "p": (255, 150, 60), "n": (190, 120, 255), "?": (110, 115, 130)}
RED, BLUE = (240, 90, 80), (90, 150, 250)
LINES = ("#2563eb", "#d97706", "#16a34a", "#dc2626", "#7c3aed", "#0891b2", "#be185d", "#65a30d")


def mode_color(nuc):
    k = nuc.main_mode
    if k in ("EC", "e+", "2B+", "2EC") or k.startswith("B+"):
        k = "B+"
    elif k.startswith("B-") or k == "2B-":
        k = "B-"
    elif k in ("2p",):
        k = "p"
    elif k in ("2n", "3n", "4n"):
        k = "n"
    elif k.endswith("SF"):
        k = "SF"
    return MODE_COLOR.get(k, MODE_COLOR["?"])


def fmt_time(s: float) -> str:
    if not np.isfinite(s):
        return "∞"
    for lim, name in ((1e9 * N.YEAR, "Gy"), (1e6 * N.YEAR, "My"), (1e3 * N.YEAR, "ky"), (N.YEAR, "y"), (86400, "d"), (3600, "h"), (60, "min"), (1, "s"), (1e-3, "ms"), (1e-6, "µs"), (1e-9, "ns"), (1e-12, "ps")):
        if s >= lim:
            v = s / lim
            return (f"{v:.3g}" if v < 1000 else f"{v:.3g}") + f" {name}"
    return f"{s:.2g} s"


def heat(u):
    u = np.clip(np.asarray(u, float), 0, 1)[:, None]
    lo, mid, hi = np.array([[70, 110, 255]]), np.array([[230, 230, 235]]), np.array([[255, 90, 70]])
    return np.where(u < 0.5, lo + (mid - lo) * 2 * u, mid + (hi - mid) * (2 * u - 1))


class NuclearPage(Page):
    key = "nuclear"

    def opened(self):
        self.set_topic(self.topic)

    def build(self):
        self.topic, self.nuc = "chart", N.find("U-238")
        self.u, self.playing = 0.0, False
        self.react, self.fis, self.fis_i, self.dens, self.ruth, self.hist, self.ch = None, [], 0, None, None, None, None
        self.form()

    def form(self):
        self.clear_form()
        t = self.t
        w = self.field("topic", "topic", self.topic, {k: t("t_" + k) for k in TOPICS})
        w.bind("<<ComboboxSelected>>", lambda _e: self.set_topic(self.get("topic")))
        if self.topic in ("chart", "chain", "shell"):
            self.field("nuclide", "nuclide", self.nuc.name if self.topic != "shell" or self.nuc.a <= 260 else "Pb-208")
        if self.topic == "chart":
            c = self.field("color", "color_by", "mode", {k: t("cb_" + k) for k in ("mode", "half", "shell")})
            c.bind("<<ComboboxSelected>>", lambda _e: self.start())
        elif self.topic == "chain":
            self.field("atoms", "n_atoms", 1000)
        elif self.topic == "reaction":
            self.field("react", "react", "t(d,n)4He")
            self.hint("react_hint")
            self.field("temp", "temp_kev", 14)
        elif self.topic == "fission":
            self.field("which", "fis_nuc", "U-235", {k: (k + " + n" if k != "Cf-252" else "Cf-252 (SF)") for k in N.FISSION})
            self.field("count", "n_fis", 5000)
            self.field("pcm", "pcm", 100)
        elif self.topic == "rutherford":
            self.field("proj", "proj", "He-4", {"He-4": "α", "p": "p", "C-12": "C-12"})
            self.field("target", "target", "Au-197")
            self.field("e_lab", "e_lab", 5)
            self.field("count", "n_show", 60)
        ttk.Button(self.frame, text=t("news"), command=self.news).grid(row=self._row, column=0, columnspan=2, sticky="ew", pady=(10, 2))
        self._row += 1

    def hint(self, key):
        p = self.app.pal
        tk.Label(self.frame, text=self.t(key), bg=p["bg"], fg=p["muted"], wraplength=270, justify="left").grid(row=self._row, column=0, columnspan=2, sticky="w")
        self._row += 1

    def set_topic(self, k):
        self.app.stop(quiet=True)
        self.topic = k
        self.form()
        for g in self.app.plots:
            g.show("")
        self.scene()
        if k in ("chart", "shell"):
            self.start()
        else:
            self.info([self.t("t_" + k), "", self.t("ready")])
            self.app.view.draw()

    def nuclide(self, name="nuclide"):
        x = N.find(self.get(name))
        if x is None or x.excess is None:
            raise ValueError(self.t("bad_nuc", t=self.get(name)))
        return x

    # ---------------------------------------------------------------------------------------------- scenes
    def scene(self):
        v = self.app.view
        v.clear()
        v.faces, v.frames, v.legend = [], [], []
        self.u, self.playing = 0.0, False
        if self.topic in ("chart", "chain"):
            v.soft = 0.25
            v.look(0.0, 0.95, (8.9, 5.7, 0.6), 7.6)
            for m in N.MAGIC:
                if m <= 82:
                    r = [x.n for (a, z, i), x in N.table().items() if z == m and not i]
                    v.frames.append((np.array([[min(r) / 10, m / 10, 0], [max(r) / 10, m / 10, 0]]), (62, 70, 95), 1, False))
                r = [x.z for (a, z, i), x in N.table().items() if x.n == m and not i]
                v.frames.append((np.array([[m / 10, min(r) / 10, 0], [m / 10, max(r) / 10, 0]]), (62, 70, 95), 1, False))
                v.labels.append(((m / 10, min(r) / 10 - 0.5, 0), str(m)))
            v.frames += [(np.array([[0, 0, 0], [18, 0, 0]], float), (120, 126, 145), 1, False), (np.array([[0, 0, 0], [0, 12, 0]], float), (120, 126, 145), 1, False)]
            v.labels += [((18, 0, 0), "N"), ((0, 12, 0), "Z")]
            v.legend = [(MODE_COLOR["stable"], self.t("k_stable")), (MODE_COLOR["B-"], "β⁻"), (MODE_COLOR["B+"], "β⁺ / EC"), (MODE_COLOR["A"], "α"), (MODE_COLOR["SF"], "SF"), (MODE_COLOR["p"], "p"), (MODE_COLOR["n"], "n")]
        elif self.topic == "shell":
            v.look(-0.5, 0.3, (0, 0, 0), 11)
            v.legend = [(RED, self.t("protons")), (BLUE, self.t("neutrons"))]
        elif self.topic == "rutherford":
            v.look(-0.35, 0.3, (0, 0, 0), 220)
        else:
            v.look(-0.25, 0.25, (0, 0, 0), 26)
            v.legend = [(RED, self.t("protons")), (BLUE, self.t("neutrons"))]

    # ------------------------------------------------------------------------------------------------ runs
    def start(self):
        getattr(self, "start_" + self.topic)()

    def start_chart(self):
        self.nuc = self.nuclide()
        nu = [x for (a, z, i), x in N.table().items() if not i and x.excess is not None and a > 1]
        a, z = np.array([x.a for x in nu]), np.array([x.z for x in nu])
        b = np.array([x.binding for x in nu]) / a
        self.shown = nu
        self.pts = np.column_stack([(a - z) / 10, z / 10, np.clip(8.8 - b, 0, 4) * 0.9])
        how = self.get("color")
        diff = b * a - N.drop_binding(a, z)
        if how == "half":
            h = np.array([x.half for x in nu])
            u = np.where(np.isinf(h), 1.0, np.clip((np.log10(np.maximum(np.nan_to_num(h, nan=1e-9), 1e-22)) + 3) / 20, 0, 0.98))
            col = heat(1 - u)
        elif how == "shell":
            col = heat(0.5 + diff / 24)
        else:
            col = np.array([mode_color(x) for x in nu], float)
        meas = np.array([x.measured for x in nu])
        col = np.where(meas[:, None], col, col * 0.6)
        v = self.app.view
        k = nu.index(self.nuc) if self.nuc in nu else 0
        fa, fz = (np.array(q, float) for q in zip(*N.FOUND_2026))              # new isotopes: at the table's estimate, else the liquid drop's
        found = np.column_stack([(fa - fz) / 10, fz / 10, np.clip(8.8 - N.drop_binding(fa, fz) / fa, 0, 4) * 0.9])
        at = {(x.a, x.z): i for i, x in enumerate(nu)}
        for i, q in enumerate(N.FOUND_2026):
            if q in at:
                found[i] = self.pts[at[q]]
        v.dots = (np.vstack([self.pts, found, self.pts[k][None]]), np.vstack([col, np.tile([90, 255, 230], (len(found), 1)), [[255, 255, 255]]]),
                  np.concatenate([np.where(np.isinf([x.half for x in nu]), 2.6, 1.9), np.full(len(found), 2.4), [8.0]]), np.concatenate([np.zeros(len(nu) + len(found), bool), [True]]))
        v.caption = [self.nuc.name, self.t("u_pick")]
        new = ((90, 255, 230), self.t("k_found", n=len(found)))
        v.legend = [q for q in (v.legend or []) if q[0] != new[0]] + [new] if how == "mode" else [new]
        v.draw()
        t, pl, x = self.t, self.app.plots, self.nuc
        aa = np.arange(10, 270)
        zz = np.round(aa / (1.98 + 0.015 * aa ** (2 / 3)))
        pl[0].show(t("g_be"), [("scatter", a[meas], b[meas], C1, ""), ("line", aa, N.drop_binding(aa, zz) / aa, C2, t("g_drop")), ("points", [x.a], [x.binding / x.a], C4, x.name)], "A", "", ylim=(5, 9), xlim=(0, 295))
        s = meas & (a >= 16)
        pl[1].show(t("g_shell"), [("scatter", (a - z)[s], diff[s], C1, ""), ("points", [x.n], [x.binding - float(N.drop_binding(x.a, x.z))], C4, x.name)], "N", "", xlim=(0, 180), ylim=(-12, 16),
                   marks=[(m, C3, str(m)) for m in N.MAGIC[2:]])
        iso = sorted((q for q in nu if q.a == x.a), key=lambda q: q.z)
        iz = np.array([q.z for q in iso], float)
        fz = np.linspace(iz.min(), iz.max(), 60)
        ex = np.array([q.excess for q in iso])
        base = float(ex.min())
        ld = fz * N.M_H + (x.a - fz) * N.M_N - _drop_smooth(x.a, fz)
        pl[2].show(t("g_isobar", a=x.a), [("line", fz, ld, C2, t("g_drop")), ("points", iz, ex, C1, ""), ("points", [x.z], [x.excess], C4, x.name)], "Z", "", ylim=(base - 3, max(float(ex.max()), base + 5) + 3), xlim=(iz.min() - 0.5, iz.max() + 0.5))
        self.info(self.describe(x))

    def describe(self, x):
        t = self.t
        sn, sp = N.separation(x, 1, 0, N.M_N), N.separation(x, 1, 1, N.M_H)
        f = lambda v: "–" if v is None else f"{v:.2f}"  # noqa: E731
        out = [f"{x.name}   Z = {x.z}, N = {x.n}"]
        if x.half == np.inf:
            out.append(t("u_stable", a=x.abundance) if x.abundance else t("u_half", h=t("k_stable")))
        else:
            out.append(t("u_half", h=t("u_unbound") if x.half == 0 else x.half_text if x.half_text else "?"))
        if x.modes:
            q = [(k, p, N.q_decay(x, k)) for k, p in x.modes[:4]]
            names = {"B-": "β⁻", "B+": "β⁺/EC", "A": "α"}
            out.append(t("u_modes", m=", ".join(f"{names.get(k, k)}" + (f" {p:g} %" if p else " ?") + (f" ({e:.2f} MeV)" if e else "") for k, p, e in q)))
        out += [t("u_mass", b=x.binding / x.a, t=x.binding) + ("" if x.measured else t("u_syst")), t("u_sep", n=f(sn), p=f(sp)), t("u_drop", d=x.binding - float(N.drop_binding(x.a, x.z))),
                t("u_spin", s=x.spin or "?", y=x.year or ("2026" if (x.a, x.z) in N.FOUND_2026 else t("u_unseen"))), t("u_rad", r=float(N.charge_radius(x.a)))]
        al = N.alpha_halflife(x)
        if al and x.main_mode == "A":
            out.append(t("u_alpha", h=fmt_time(al)))
        if (x.a, x.z) in N.NEWER and not x.iso:
            out.append(t("u_new", r=N.NEWER[(x.a, x.z)][1]))
        return out

    def pick(self, x, y):
        if self.topic != "chart" or getattr(self, "pts", None) is None:
            return
        v = self.app.view
        px, py, _d = v.project(self.pts, v.winfo_width(), v.winfo_height())
        d = np.hypot(px - x, py - y)
        i = int(np.argmin(d))
        if d[i] < 14:
            self.put("nuclide", self.shown[i].name)
            self.app.guard(self.start_chart)

    # ----------------------------------------------------------------------------------------- decay chain
    def start_chain(self):
        x = self.nuclide()
        if not np.isfinite(x.half) or x.half <= 0:
            raise ValueError(self.t("d_stable", n=x.name))
        self.nuc = x
        n = self.num("atoms", "n_atoms", 1, 20000, True)
        self.ch = ch = N.chain(x)
        fin = np.array([h for h in (q.half for q in ch.nuclides) if np.isfinite(h) and h > 0])
        self.t0, self.t1 = np.log10(max(fin.min() * 0.05, 1e-3 * x.half * min(1, fin.min() / x.half) + 1e-24)), np.log10(12 * fin.max())
        self.t0 = max(self.t0, self.t1 - 26)
        self.a0 = float(np.clip(np.log10(0.2 * x.half / n), self.t0, self.t1 - 1))       # the picture starts shortly before the first decay
        self.count = n
        rng = np.random.default_rng()
        self.scene()
        self.hist = ch.sample(n, rng)
        ends = [(t, s, k) for k, h in enumerate(self.hist) for t, s in h]
        ends.sort()
        self.h_t = np.array([e[0] for e in ends])
        self.h_s = np.array([e[1] for e in ends])
        self.h_k = np.array([e[2] for e in ends])
        v = self.app.view
        near = [q for (a, z, i), q in N.table().items() if not i and min(m.z for m in ch.nuclides) - 3 <= z <= max(m.z for m in ch.nuclides) + 3 and min(m.n for m in ch.nuclides) - 6 <= a - z <= max(m.n for m in ch.nuclides) + 6]
        self.near = np.array([[q.n / 10, q.z / 10, 0] for q in near])
        self.near_col = np.array([mode_color(q) for q in near], float) * 0.28
        self.pos = np.array([[q.n / 10, q.z / 10, 0] for q in ch.nuclides])
        c, r = (self.pos.min(0) + self.pos.max(0)) / 2, max(np.ptp(self.pos[:, 0]) * 0.62, np.ptp(self.pos[:, 1]), 0.35) + 0.25
        v.look(0.0, 1.2, c, r)
        v.frames, v.labels = [], [((float(p[0]), float(p[1]), 0), q.name) for p, q in zip(self.pos, ch.nuclides)]
        for (j, i), m in ch.modes.items():
            v.frames.append((self.pos[[j, i]], tuple(int(q * 0.75) for q in (MODE_COLOR["A"] if m == "A" else MODE_COLOR["B-"] if m.startswith("B-") else MODE_COLOR["B+"] if m.startswith("B+") or m == "EC" else (150, 150, 160))), 1, False))
        self.u, self.playing = 0.0, True
        self.app.say(self.t("running"))
        t, pl = self.t, self.app.plots
        ts = np.logspace(self.t0, self.t1, 160)
        self.year = 10 ** self.t1 > 30 * N.YEAR
        amt = ch.amounts(ts)
        self.ts, self.act, self.amt = ts, amt * ch.lam * n, amt * n
        path = [0]                                                             # the most frequent way down
        while ch.feed[:, path[-1]].any():
            path.append(int(np.argmax(ch.feed[:, path[-1]])))
        q = [(ch.nuclides[j].name, N.q_decay(ch.nuclides[j], ch.modes[(j, i)]) or 0.0) for j, i in zip(path, path[1:])]
        edge = np.column_stack([np.arange(len(q)) + 0.15, np.arange(len(q)) + 0.85]).ravel()
        h = np.zeros(2 * len(q) - 1)
        h[::2] = [e for _a, e in q]
        pl[2].show(t("g_q"), [("bars", edge, h, C2, "")], "", "", xlim=(0, len(q)), xticks=[(i + 0.5, s[0]) for i, s in enumerate(q) if i % (1 + len(q) // 5) == 0])
        flow = np.zeros(len(ch.nuclides))
        flow[0] = 1
        for i in range(1, len(flow)):
            flow[i] = (ch.feed[i, :i] * flow[:i]).sum()
        tot = sum(flow[j] * ch.feed[i, j] * (N.q_decay(ch.nuclides[j], m) or 0) for (j, i), m in ch.modes.items())
        self.info([t("d_path", p=" → ".join(ch.nuclides[k].name for k in path)), t("d_total", q=tot), t("d_first", a=f"{ch.lam[0] * n:.3g}", n=n), t("u_half", h=x.half_text), t("d_iso")])
        self.draw_chain()

    def draw_chain(self):
        now = 10 ** (self.a0 + self.u * (self.t1 - self.a0))
        k = int(np.searchsorted(self.h_t, now, side="right"))
        state = np.zeros(self.count, int)
        state[self.h_k[:k]] = self.h_s[:k]                                    # sorted by time: the last entry of each atom counts
        cnt = np.bincount(state[state >= 0], minlength=len(self.pos))
        v = self.app.view
        some = cnt > 0
        col = np.array([mode_color(q) for q in self.ch.nuclides], float)
        size = 2.5 + 15 * (cnt / self.count) ** (1 / 3)
        v.dots = (np.vstack([self.near, self.pos[some]]), np.vstack([self.near_col, col[some]]), np.concatenate([np.full(len(self.near), 2.0), size[some]]), None)
        big = np.argsort(-cnt)[:3]
        v.caption = [self.t("d_time", t=fmt_time(now)), "   ".join(f"{self.ch.nuclides[i].name}: {cnt[i]}" for i in big if cnt[i])]
        v.draw()
        t, pl, x = self.t, self.app.plots, self.ts / (N.YEAR if self.year else 1)
        top = np.argsort(-self.amt.max(0))[:6]
        lab = t("time_y") if self.year else t("time_s")
        mark = [(now / (N.YEAR if self.year else 1), C4, "")]
        hi = float(self.act.max())
        ser = [("line", x, self.act[:, i], LINES[j % 8], self.ch.nuclides[i].name) for j, i in enumerate(np.argsort(-self.act.max(0))[:5]) if self.act[:, i].max() > 0]
        pl[0].show(t("g_act"), ser, lab, "", True, True, ylim=(hi * 1e-6, hi * 3), marks=mark)
        pl[1].show(t("g_num"), [("line", x, self.amt[:, i], LINES[j % 8], self.ch.nuclides[i].name) for j, i in enumerate(top)], lab, "", True, False, ylim=(0, self.count * 1.1), marks=mark)

    # ------------------------------------------------------------------------------------------- reaction
    def balls(self, nuc, rng):
        """Nucleons of a nucleus around the origin (fm) and their colours."""
        if nuc.a == 1:
            return np.zeros((1, 3)), np.array([RED if nuc.z else BLUE], float)
        r = 1.15 * nuc.a ** (1 / 3)
        g = np.linspace(0.01, r, 60)
        p = N.sample_nucleons(g, np.ones(60), nuc.a, rng, core=1.3)
        col = np.array([BLUE] * nuc.n + [RED] * nuc.z, float)
        return p, col[rng.permutation(nuc.a)]

    def start_reaction(self):
        s = self.get("react")
        tk_ = self.num("temp", "temp_kev", 0.2, 100)
        try:
            r = self.react = N.reaction(s)
        except ValueError:
            raise ValueError(self.t("bad_react", t=s)) from None
        rng = np.random.default_rng()
        self.scene()
        self.parts = [self.balls(x, rng) for x in (*r.left, *r.right)]
        d = rng.standard_normal(3)
        d = d / np.linalg.norm(d)
        m = np.array([x.a for x in r.right], float)
        if len(m) == 2:
            mom = np.array([d, -d])
        elif len(m) == 1:
            mom = np.zeros((1, 3))
        else:
            q = rng.standard_normal((len(m), 3))
            mom = q - q.mean(0)
        vel = mom / m[:, None]
        self.vel = vel / max(np.linalg.norm(vel, axis=1).max(), 1e-9)
        ke = m * (vel ** 2).sum(1)
        share = ke / ke.sum() * max(r.q, 0) if ke.sum() else ke
        self.u, self.playing = 0.0, True
        self.app.say(self.t("running"))
        t = self.t
        lines = [r.text(), t("x_q", q=r.q, k=t("x_exo") if r.q >= 0 else t("x_endo"))]
        if r.q < 0:
            lines.append(t("x_thr", e=r.threshold))
        elif len(m) == 2:
            lines.append(t("x_share", s=", ".join(f"{x.name} {e:.2f} MeV" for x, e in zip(r.right, share))))
        if r.barrier:
            lines += [t("x_vc", v=r.barrier), t("x_gam", t=tk_, e=r.peak(tk_))]
        tt = np.geomspace(0.5, 100, 160)
        ig = N.ignition_triple(tt)
        lines += [t("x_ign", v=float(ig.min()), t=float(tt[ig.argmin()])), t("x_note")]
        self.info(lines)
        pl = self.app.plots
        pl[0].show(t("g_sv"), [("line", tt, N.reactivity(k, tt), LINES[i], k) for i, k in enumerate(("D-T", "D-³He", "D-D (n)"))], "keV", "", True, True, ylim=(1e-22, 3e-15), marks=[(tk_, C4, "")])
        if r.gamow:
            e0 = r.peak(tk_)
            e = np.linspace(0.02 * e0, 4 * e0, 200)
            mx, tn = np.exp(-e / tk_), np.exp(-np.sqrt(r.gamow * 1000 / e))
            pr = mx * tn
            pl[1].show(t("g_gam"), [("line", e, mx / mx.max(), C1, t("maxw")), ("line", e, tn / tn.max(), C2, t("tunnel")), ("line", e, pr / pr.max(), C4, t("prod_"))], "keV", "", ylim=(0, 1.1))
        else:
            pl[1].show(t("g_gam"))
        pl[2].show(t("g_law"), [("line", tt[tt > 3], ig[tt > 3], C1, "D-T")], "keV", "", True, True, marks=[(tk_, C4, "")])

    def draw_reaction(self):
        r, u = self.react, self.u
        v = self.app.view
        a, b = r.left
        gap = 1.2 * (a.a ** (1 / 3) + b.a ** (1 / 3))
        pts, col = [], []
        if u < 0.45:
            s = (0.45 - u) / 0.45
            for (p, c), sign, m in zip(self.parts[:2], (-1, 1), (b.a, a.a)):
                pts.append(p + [sign * (gap / 2 + 40 * s * m / (a.a + b.a)), 0, 0])
                col.append(c)
        elif u < 0.6:
            w = 1 - (u - 0.45) / 0.15
            jig = 0.25 * np.sin(60 * u)
            for (p, c), sign in zip(self.parts[:2], (-1, 1)):
                pts.append(p * (1 + 0.12 * jig) + [sign * gap / 2 * w * 0.6, 0, 0])
                col.append(c)
        else:
            s = (u - 0.6) / 0.4
            for (p, c), vel, x in zip(self.parts[2:], self.vel, r.right):
                pts.append(p + vel * (gap * 0.7 + 26 * s))
                col.append(c)
        px = 0.62 * min(v.winfo_width(), 1.35 * v.winfo_height()) * 0.46 / 26 * v.zoom
        n = [len(p) for p in pts]
        v.dots = (np.vstack(pts), np.vstack(col), np.full(sum(n), max(1.6 * px, 2.8)), None)
        v.caption = [r.text(), self.t("x_q", q=r.q, k=self.t("x_exo") if r.q >= 0 else self.t("x_endo"))]
        v.draw()

    # -------------------------------------------------------------------------------------------- fission
    def start_fission(self):
        self.which = self.get("which")
        self.total = self.num("count", "n_fis", 1, 10 ** 6, True)
        pcm = self.num("pcm", "pcm", -5000, 5000)
        t = self.t
        ts = np.linspace(0, 60, 240)
        try:
            pw, rate = N.point_kinetics(pcm, ts)
        except ValueError:
            raise ValueError(self.t("prompt")) from None
        self.period = t("f_per", p=f"{pcm:+g}", t=fmt_time(abs(1 / rate)) if abs(rate) > 1e-9 else "∞")
        self.scene()
        self.rng = np.random.default_rng()
        self.fis, self.fis_i = [], 0
        ac = N.FISSION[self.which][0]
        self.yield_, self.nspec, self.sums = np.zeros(ac), [], np.zeros(4)
        self.app.plots[2].show(t("g_pow"), [("line", ts, pw, C1, f"{pcm:+g} pcm")], t("time_s"), "", ylim=(0, max(1.1 * float(pw.max()), 1.2)))
        self.next_fission()
        self.playing = True
        self.app.say(t("running"))

    def next_fission(self):
        k = min(max(25, self.total // 50), self.total - int(self.sums[3]))
        if k <= 0:
            self.playing = False
            self.app.say(self.t("done"))
            return False
        ev = N.fission_events(self.which, k, self.rng)
        for e in ev:
            self.yield_[e.heavy.a] += 1
            self.yield_[e.light.a] += 1
            self.nspec += e.n_energy.tolist()
            self.sums += [e.tke, e.q, e.neutrons, 1]
        e = self.ev = ev[0]
        self.fis_i = int(self.sums[3])
        self.parts = [self.balls(x, self.rng) for x in (e.heavy, e.light)]
        d = self.rng.standard_normal(3) * [1, 0.7, 0.7]
        self.axis = d / np.linalg.norm(d)
        # two charges start at rest where their Coulomb energy equals the kinetic energy they end with
        self.d0 = e.heavy.z * e.light.z * N.E2 / e.tke
        mu = e.heavy.a * e.light.a / (e.heavy.a + e.light.a) * N.AMU
        ts, xs, x, vv = [0.0], [self.d0], self.d0, 0.0
        dt = 4.0                                                              # fm/c
        for _ in range(500):
            vv += dt * e.heavy.z * e.light.z * N.E2 / x ** 2 / mu
            x += dt * vv
            ts.append(ts[-1] + dt)
            xs.append(x)
            if x > 75:
                break
        self.f_t, self.f_x = np.array(ts), np.array(xs)
        nd = self.rng.standard_normal((e.neutrons, 3))
        self.nd = nd / np.maximum(np.linalg.norm(nd, axis=1, keepdims=True), 1e-9)
        self.nv = np.sqrt(2 * e.n_energy / 939.565)
        self.u = 0.0
        t, pl = self.t, self.app.plots
        m = np.nonzero(self.yield_)[0]
        lo, hi = 65, N.FISSION[self.which][0] - 60
        pl[0].show(t("g_yield"), [("bars", np.arange(lo, hi + 1) - 0.5, 100 * self.yield_[lo:hi] / self.sums[3], C1, "")], "A", "", False, True, ylim=(1e-3, 20)) if len(m) else None
        c, ed = np.histogram(self.nspec, 40, (0, 8))
        pl[1].show(t("g_nspec"), [("bars", ed, c, C3, "")], "MeV", "")
        s = self.sums
        self.info([t("f_mean", t=s[0] / s[3], q=s[1] / s[3], k=s[2] / s[3]), t("f_count", a=int(s[3]), b=self.total), self.period, t("f_note")])
        self.app.click()
        return True

    def draw_fission(self):
        e, v, u = self.ev, self.app.view, self.u
        ah, al = e.heavy.a, e.light.a
        if u < 0.35:                                                          # the nucleus stretches towards scission
            sep, t_now = self.d0 * (0.25 + 0.75 * (u / 0.35) ** 2), None
        else:
            t_now = (u - 0.35) / 0.65 * self.f_t[-1]
            sep = float(np.interp(t_now, self.f_t, self.f_x))
        pts = [self.parts[0][0] + self.axis * sep * al / (ah + al), self.parts[1][0] - self.axis * sep * ah / (ah + al)]
        col = [self.parts[0][1], self.parts[1][1]]
        if t_now is not None and e.neutrons:
            pts.append(self.nd * (6 + self.nv * t_now)[:, None])
            col.append(np.tile([170, 210, 255], (e.neutrons, 1)).astype(float))
        n = [len(p) for p in pts]
        px = min(v.winfo_width(), 1.35 * v.winfo_height()) * 0.46 / 26 * v.zoom
        v.dots = (np.vstack(pts), np.vstack(col), np.full(sum(n), max(0.75 * px, 2.8)), None)
        v.caption = [self.t("f_ev", n=self.fis_i, a=e.heavy.name, b=e.light.name, k=e.neutrons), (f"{t_now * 3.33564e-24:.2g} s" if t_now is not None else "")]
        v.draw()

    # ----------------------------------------------------------------------------------------- rutherford
    def start_rutherford(self):
        p, tg = N.find(self.get("proj")), self.nuclide("target")
        e = self.num("e_lab", "e_lab", 0.1, 200)
        if tg.z < 1:
            raise ValueError(self.t("bad_nuc", t=self.get("target")))
        n = self.num("count", "n_show", 1, 400, True)
        r = self.ruth = N.Rutherford(p.z, p.a, tg.z, tg.a, e)
        self.scene()
        rng = np.random.default_rng()
        self.bmax = 4 * r.d
        box = 6 * r.d
        v = self.app.view
        v.look(-0.35, 0.3, (0, 0, 0), box * 0.8)
        b = self.bmax * np.sqrt(rng.random(n))
        f = rng.uniform(0, 2 * np.pi, n)
        A, B, T0, T1, C = [], [], [], [], []
        for bi, fi in zip(b, f):
            x, y, t = r.orbit(float(bi), box)
            q = np.column_stack([x, y * np.cos(fi), y * np.sin(fi)])
            A.append(q[:-1])
            B.append(q[1:])
            t = t - t[0]
            T0.append(t[:-1])
            T1.append(t[1:])
            th = float(r.angle(bi))
            col = [255, 90, 80] if r.closest(bi) < r.contact else (np.array([90, 170, 255]) * (1 - th / np.pi) + np.array([255, 220, 80]) * th / np.pi)
            C.append(np.tile(col, (len(x) - 1, 1)))
        T1 = np.concatenate(T1)
        o = np.argsort(T1, kind="stable")
        self.r_t1, self.r_t0, self.r_a, self.r_b, self.r_c = T1[o], np.concatenate(T0)[o], np.concatenate(A)[o], np.concatenate(B)[o], np.concatenate(C)[o]
        v.set_lines(self.r_a, self.r_b, self.r_c, 1)
        self.u, self.playing = 0.0, True
        self.app.say(self.t("running"))
        t, pl = self.t, self.app.plots
        many = r.angle(self.bmax * np.sqrt(rng.random(200000)))
        lo = float(r.angle(self.bmax))
        cth = np.linspace(-1, np.cos(lo), 41)
        c, _ = np.histogram(np.cos(many), cth)
        mid = np.degrees(np.arccos(0.5 * (cth[1:] + cth[:-1])))
        got = c / 200000 * np.pi * self.bmax ** 2 / 100 / (2 * np.pi * np.diff(cth))
        th = np.linspace(lo, np.pi, 200)
        self.tab = np.column_stack([mid, got, r.cross_section(np.radians(mid))])
        pl[0].show(t("g_xs"), [("line", np.degrees(th), r.cross_section(th), C2, t("formula")), ("points", mid[c > 0], got[c > 0], C1, t("simul"))], t("angle"), "", False, True, xlim=(0, 180))
        close = r.d / 2 * (1 + 1 / np.sin(th / 2))
        pl[1].show(t("g_close"), [("line", np.degrees(th), close, C1, ""), ("line", [0, 180], [r.contact] * 2, C4, "")], t("angle"), "", xlim=(0, 180), ylim=(0, float(close.max())))
        rr = np.linspace(max(r.contact * 0.7, 1), 12 * r.contact, 200)
        ecm = e * r.a2 / (r.a1 + r.a2)
        pl[2].show("V(r) (MeV)", [("line", rr, r.z1 * r.z2 * N.E2 / rr, C1, "Coulomb"), ("line", [rr[0], rr[-1]], [ecm] * 2, C3, "E")], "fm", "", marks=[(r.contact, C4, "")])
        lines = [f"{p.name} + {tg.name}, {e:g} MeV", t("s_d", d=r.d), t("s_c", c=r.contact)]
        if r.d < r.contact:
            lines.append(t("s_touch", a=np.degrees(2 * np.arcsin(np.clip(1 / (2 * r.contact / r.d - 1), 0, 1)))))
        else:
            lines.append(t("s_pure"))
        lines.append(t("s_back", b=self.bmax, p=100 * float((many > np.pi / 2).mean())))
        self.info(lines)

    def draw_rutherford(self):
        n = len(self.r_t1)
        now = self.u * float(self.r_t1[-1])
        k = int(np.searchsorted(self.r_t1, now, side="right"))
        act = np.nonzero((self.r_t0 <= now) & (self.r_t1 > now))[0]
        f = ((now - self.r_t0[act]) / np.maximum(self.r_t1[act] - self.r_t0[act], 1e-12))[:, None]
        at = self.r_a[act] + f * (self.r_b[act] - self.r_a[act])
        v = self.app.view
        v.shown = min(k, n)
        px = min(v.winfo_width(), 1.35 * v.winfo_height()) * 0.46 / v.radius * v.zoom
        rad = max(1.2 * self.ruth.a2 ** (1 / 3) * px, 3)
        v.dots = (np.vstack([at, np.zeros((1, 3))]), np.vstack([np.minimum(self.r_c[act] + 50, 255), [[255, 200, 90]]]), np.concatenate([np.full(len(at), 2.4), [rad]]), None)
        v.caption = [self.info_lines[0], f"{now * 3.33564e-24:.2g} s"]
        v.draw()

    # --------------------------------------------------------------------------------------------- shells
    def start_shell(self):
        x = self.nuclide()
        if not 4 <= x.a <= 300 or x.z < 2 or x.n < 2:
            raise ValueError(self.t("bad_nuc", t=x.name))
        self.nuc = x
        d = self.dens = N.densities(x.a, x.z)
        rng = np.random.default_rng(1)
        p = N.sample_nucleons(d["p"]["r"], d["p"]["rho"], x.z, rng, core=1.4)
        n = N.sample_nucleons(d["n"]["r"], d["n"]["rho"], x.n, rng, p, core=1.4)
        v = self.app.view
        self.scene()
        rad = 1.35 * float(d["n"]["rms"]) + 2.5
        v.look(-0.5, 0.3, (0, 0, 0), rad * 1.35)
        self.cloud = (np.vstack([p, n]), np.vstack([np.tile(RED, (x.z, 1)), np.tile(BLUE, (x.n, 1))]))
        self.draw_shell()
        t, pl = self.t, self.app.plots
        ser, tick = [], [(0.5, t("protons")), (1.5, t("neutrons"))]
        for i, k in enumerate("pn"):
            for q, o in zip(d[k]["levels"], d[k]["occ"]):
                ser.append(("line", [i + 0.12, i + 0.88], [q["e"]] * 2, (C4 if k == "p" else C1) if o else "#9aa3b2", ""))
        pl[0].show(t("g_lev"), ser, "", "", xlim=(0, 2), ylim=(min(d["p"]["levels"][0]["e"], d["n"]["levels"][0]["e"]) - 2, 8), xticks=tick)
        r = d["p"]["r"]
        k = r < rad + 2
        pl[1].show(t("g_rho"), [("line", r[k], d["p"]["rho"][k], C4, t("protons")), ("line", r[k], d["n"]["rho"][k], C1, t("neutrons")), ("line", r[k], (d["p"]["rho"] + d["n"]["rho"])[k], C3, t("total"))], "fm", "")
        gaps = [(g, e) for g, e in d["n"]["gaps"] if g < 190]
        edge = np.column_stack([[g - 1.2 for g, _e in gaps], [g + 1.2 for g, _e in gaps]]).ravel()
        o = np.maximum.accumulate(edge)
        h = np.zeros(2 * len(gaps) - 1)
        h[::2] = [e for _g, e in gaps]
        pl[2].show(t("g_gap") + ": " + t("neutrons"), [("bars", o, h, C1, "")], "N", "", xlim=(0, max(40, min(190, 1.25 * x.n))), xticks=[(m, str(m)) for m in N.MAGIC if m <= max(40, 1.25 * x.n)])
        last = {k: next(q["label"] for q, o_ in reversed(list(zip(d[k]["levels"], d[k]["occ"]))) if o_) for k in "pn"}
        big = sorted(g for g, e in sorted(gaps, key=lambda q: -q[1])[:7])
        self.info([f"{x.name}   Z = {x.z}, N = {x.n}", t("l_rms", p=d["p"]["rms"], n=d["n"]["rms"]), t("l_skin", s=d["n"]["rms"] - d["p"]["rms"]), t("l_last", p=last["p"], n=last["n"]), t("l_magic", m=", ".join(map(str, big))), t("l_note")])
        self.app.say(self.t("done"))

    def draw_shell(self):
        v = self.app.view
        px = min(v.winfo_width(), 1.35 * v.winfo_height()) * 0.46 / v.radius * v.zoom
        v.dots = (*self.cloud, np.full(len(self.cloud[0]), max(0.8 * px, 2.8)), None)
        v.caption = [self.nuc.name]
        v.draw()

    # --------------------------------------------------------------------------------------------- cycle
    SECONDS = {"chain": 14.0, "reaction": 6.0, "fission": 3.2, "rutherford": 7.0}

    def tick(self, dt):
        if not self.playing or self.topic not in self.SECONDS:
            return
        self.u = min(1.0, self.u + dt * self.app.speed / self.SECONDS[self.topic])
        self.draw_now()
        if self.u >= 1.0:
            if self.topic == "fission":
                self.next_fission()
            else:
                self.playing = False
                self.app.say(self.t("done"))

    def has_run(self):
        return {"chain": self.ch, "reaction": self.react, "fission": self.fis_i, "rutherford": self.ruth}.get(self.topic)

    def draw_now(self):
        if self.has_run():
            getattr(self, "draw_" + self.topic)()

    def replay(self):
        if self.has_run():
            self.u, self.playing = 0.0, True

    def seek(self, u):
        if self.has_run():
            self.u, self.playing = u, False
            self.draw_now()

    def progress(self):
        return self.u if self.has_run() else None

    def apply(self, act, val):
        if act == "topic":
            self.set_topic(val)
        elif act == "nuclide":
            x = N.find(val)
            if x is None:
                return False
            self.nuc = x
            if self.topic in ("reaction", "fission"):
                if val in N.FISSION and self.topic == "fission":
                    self.put("which", val)
                    return True
                self.set_topic("chart")
            self.put("target" if self.topic == "rutherford" else "nuclide", x.name)
            if self.topic in ("chart", "shell"):
                self.app.guard(self.start)
            return False
        elif act == "count" and self.topic in ("chain", "fission", "rutherford"):
            self.put("atoms" if self.topic == "chain" else "count", int(val))
        elif act == "energy" and self.topic == "rutherford":
            self.put("e_lab", round(val, 6))
        else:
            return False
        return False

    def table(self):
        k = self.topic
        if k == "chart":
            rows = [[x.name, x.z, x.n, x.excess, x.binding / x.a, "stable" if x.half == np.inf else x.half, x.main_mode, int(x.measured)] for (a, _z, i), x in N.table().items() if x.excess is not None]
            return ["nuclide", "Z", "N", "mass_excess_mev", "binding_per_nucleon_mev", "half_life_s", "main_decay", "measured"], rows, "NUBASE2020 (Kondev et al., Chin. Phys. C 45, 030001), with newer half-lives"
        if k == "chain" and self.ch:
            return ["time_s"] + [x.name for x in self.ch.nuclides], np.column_stack([self.ts, self.amt]).tolist(), f"atoms, {self.count} at the start"
        if k == "reaction" and self.react:
            tt = np.geomspace(0.2, 100, 100)
            return ["temperature_kev"] + [f"sigma_v_cm3_s {q}" for q in N._BH], np.column_stack([tt] + [N.reactivity(q, tt) for q in N._BH]).tolist(), f"{self.react.text()}, Q = {self.react.q:.4f} MeV; Bosch & Hale 1992"
        if k == "fission" and self.fis_i:
            return ["A", "yield_percent"], [[a, 100 * float(y) / float(self.sums[3])] for a, y in enumerate(self.yield_) if y], f"{self.which}, {int(self.sums[3])} fissions, five-Gaussian model"
        if k == "rutherford" and self.ruth:
            return ["angle_cm_deg", "simulated_barn_sr", "formula_barn_sr"], self.tab.tolist(), self.info_lines[0]
        if k == "shell" and self.dens:
            return ["nucleon", "level", "energy_mev", "places", "filled"], [[q, x["label"], x["e"], x["places"], o] for q in "pn" for x, o in zip(self.dens[q]["levels"], self.dens[q]["occ"])], f"{self.nuc.name}, Woods-Saxon"
        return None

    # ---------------------------------------------------------------------------------------------- news
    def news(self):
        p, i = self.app.pal, 0 if self.app.lang == "tr" else 1
        win = tk.Toplevel(self.app.root, bg=p["bg"])
        win.title(self.t("news").rstrip("…") + f" · {CHECKED}")
        win.transient(self.app.root)
        frm = tk.Frame(win, bg=p["bg"])
        frm.pack(fill="both", expand=True, padx=8, pady=8)
        bar = ttk.Scrollbar(frm)
        box = tk.Text(frm, width=96, height=30, bg=p["surface"], fg=p["ink"], relief="flat", padx=14, pady=10, wrap="word", yscrollcommand=bar.set, font=("TkDefaultFont", 10), spacing1=1, spacing3=3)
        bar.configure(command=box.yview)
        bar.pack(side="right", fill="y")
        box.pack(side="left", fill="both", expand=True)
        box.tag_configure("h", font=("TkDefaultFont", 11, "bold"), spacing1=10)
        for title, body, links in NEWS:
            box.insert("end", title[i] + "\n", "h")
            box.insert("end", body[i] + "\n")
            for url in links:
                tag = "l" + str(abs(hash(url)))
                box.tag_configure(tag, foreground=p["accent"], underline=True)
                box.tag_bind(tag, "<Button-1>", lambda _e, u=url: webbrowser.open(u))
                box.insert("end", url, tag)
                box.insert("end", "\n")
        box.configure(state="disabled")
        win.bind("<Escape>", lambda _e: win.destroy())
        self.news_win = win
        return win


def _drop_smooth(a, z):
    """Liquid-drop binding without pairing, for a smooth curve through the isobars."""
    c = N.liquid_drop()[0]
    return c[0] * a - c[1] * a ** (2 / 3) - c[2] * z * (z - 1) / a ** (1 / 3) - c[3] * (a - 2 * z) ** 2 / a
