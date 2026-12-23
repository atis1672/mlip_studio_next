"""Particle Lab window: four pages (matter, events, ring, crystal), one 3D view, three graphs, a command line and voice.

Calculations run in a thread and report through a queue; only the Tk thread draws."""
from __future__ import annotations

import csv
import os
import queue
import sys
import tempfile
import threading
import time
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np

from active_learning.lang import save_language, shared_language
from particle_lab import accelerator as A
from particle_lab import commands
from particle_lab import crystal as X
from particle_lab import events as V
from particle_lab import matter as M
from particle_lab import transport as TR
from particle_lab.particles import BEAMS, COLOR, ID, KEYS, MASS, P, beta_gamma
from particle_lab.gui_nuclear import NuclearPage
from particle_lab.page import C1, C2, C3, C4, Page, fmt_energy
from particle_lab.texts import HELP, text
from particle_lab.view3d import Plot, View3D, box_edges, circle
from ui import theme

PAGES = ("nuclear", "matter", "events", "ring", "crystal")
MAX_PIECES = 60000


class MatterPage(Page):
    key = "matter"

    def build(self):
        t = self.t
        mats = {k: t("m_" + k) for k in M.MKEYS}
        w = self.field("preset", "preset", "bragg", {k: t("ps_" + k) for k in TR.PRESETS})
        w.bind("<<ComboboxSelected>>", lambda _e: self.load(self.get("preset")))
        self.field("beam", "beam", "p", {k: t("b_" + k) for k in BEAMS})
        self.field("energy", "energy", "150 MeV")
        self.field("material", "material", "water", mats)
        self.field("thickness", "thickness", 20)
        self.field("second", "second", "", {"": t("none"), **mats})
        self.field("thickness2", "thickness", 1)
        self.field("repeat", "repeat", 1)
        self.field("field", "field", 0)
        self.field("n_show", "n_show", 25)
        self.field("n_total", "n_total", 2000)
        self.extra = {}
        self.tally, self.tracks, self.setup = None, None, None
        self.u, self.playing = 0.0, False
        self.load("bragg")

    def load(self, key):
        s = TR.PRESETS[key]
        self.put("preset", key)
        self.put("beam", s.beam)
        self.put("energy", fmt_energy(s.energy * 1e6))
        self.put("material", s.layers[0][0])
        self.put("thickness", s.layers[0][1])
        self.put("second", s.layers[1][0] if len(s.layers) > 1 else "")
        self.put("thickness2", s.layers[1][1] if len(s.layers) > 1 else 1)
        self.put("repeat", len(s.layers) // 2 if len(s.layers) > 1 else 1)
        self.put("field", s.field_t)
        many = {"shower": (1, 100), "calorimeter": (2, 100), "pions": (2, 60), "gammas": (80, 5000), "carbon": (10, 300), "muon": (12, 500)}
        a, b = many.get(key, (25, 2000))
        self.put("n_show", a)
        self.put("n_total", b)
        self.extra = {"cut": s.cut, "knock": s.knock, "half": s.half}

    def energy_mev(self):
        parsed = dict(commands.parse(self.get("energy")))
        e = parsed.get("energy")
        if e is None:
            try:
                e = float(self.get("energy").replace(",", "."))
            except ValueError:
                e = 0.0
        if not 0.01 <= e <= 1e6:
            raise ValueError(self.t("bad", f=f"{self.t('energy')} (10 keV … 1 TeV)"))
        return e

    def read(self):
        e = self.energy_mev()
        layers = [(self.get("material"), self.num("thickness", "thickness", 1e-5, 1e6))]
        if self.get("second"):
            layers.append((self.get("second"), self.num("thickness2", "thickness", 1e-5, 1e6)))
        layers *= self.num("repeat", "repeat", 1, 100, True)
        cut = 0.05 if e < 300 else 0.5
        s = TR.Setup(layers, self.get("beam"), e, field_t=self.num("field", "field", -20, 20), cut=cut, knock=max(4 * cut, 1e-3 * e if e > 2000 else 0))
        base = TR.PRESETS[self.get("preset")]
        if base.layers == layers and base.beam == s.beam and abs(base.energy - e) < 1e-3 * e:       # an unchanged experiment keeps its own cuts
            s.cut, s.knock, s.half = base.cut, base.knock, base.half
        return s

    def scene(self):
        v = self.app.view
        v.clear()
        try:
            s = self.setup or self.read()
        except ValueError:
            return
        half, ed = s.halfsize, s.edges()
        v.look(-0.45, 0.28, (s.length / 2, 0, 0), max(s.length / 2, half) * 1.12)
        v.frames, v.faces, v.legend = [], [], []
        for i, (m, _t) in enumerate(s.layers):
            col = M.MATERIALS[m].color
            for pts, closed in box_edges((ed[i], -half, -half), (ed[i + 1], half, half)):
                v.frames.append((pts, tuple(int(c * 0.8) for c in col), 1, closed))
            if len(s.layers) <= 8:
                v.faces.append((np.array([[ed[i], -half, -half], [ed[i + 1], -half, -half], [ed[i + 1], half, -half], [ed[i], half, -half]], float), col, 0.18))
        v.frames.append((np.array([[-0.25 * s.length, 0, 0], [0, 0, 0]], float), (150, 155, 170), 1, False))
        v.labels = [((0, half, half), f"{self.t('m_' + s.layers[0][0])}" + (f" + {self.t('m_' + s.layers[1][0])}" if len(s.layers) > 1 else "")), ((s.length, -half, -half), f"{s.length:g} cm")]

    def start(self):
        self.setup = self.read()
        n_show, n_tot = self.num("n_show", "n_show", 1, 2000, True), self.num("n_total", "n_total", 1, 10 ** 6, True)
        self.n_tot, self.tally, self.tracks, self.u, self.playing = n_tot, None, None, 0.0, False
        self.scene()
        self.app.view.draw()
        self.app.say(self.t("computing"))
        s = self.setup

        def work(put, stop):
            rng = np.random.default_rng()
            tl, tr = TR.simulate(s, min(n_show, 2000), rng, cancelled=stop)
            put("tracks", tr)
            put("tally", tl)
            done, batch = tl.n, max(1, min(n_show, 50))
            while done < n_tot and not stop():
                t0 = time.time()
                k = min(batch, n_tot - done)
                tl, _ = TR.simulate(s, k, rng, keep_tracks=False, cancelled=stop)
                if stop():
                    break
                done += k
                put("tally", tl)
                dt = time.time() - t0
                batch = max(1, min(5000, int(batch * (2 if dt < 0.25 else 0.5 if dt > 1.0 else 1))))
        self.app.work(self, work)

    def message(self, kind, data):
        if kind == "tracks" and data is not None:
            self.prepare(data)
        elif kind == "tally":
            if self.tally is None:
                self.tally = data
            else:
                self.tally.add(data)
            self.results()

    def prepare(self, tr):
        """Pieces in the order in which they are finished on the laboratory clock, coloured by particle."""
        ln = np.linalg.norm(tr.b - tr.a, axis=1)
        idx = np.arange(len(tr))
        if len(idx) > MAX_PIECES:                          # the picture shows the longest pieces; the numbers use all
            idx = np.sort(np.argpartition(-ln, MAX_PIECES)[:MAX_PIECES])
        idx = idx[np.argsort(tr.t1[idx], kind="stable")]
        self.tracks = TR.Tracks(*(getattr(tr, k)[idx] for k in ("a", "b", "t0", "t1", "pid", "ev", "dep")))
        pid = self.tracks.pid
        col = COLOR[pid] * np.where(pid == ID["gamma"], 0.45, 0.85)[:, None]
        v = self.app.view
        v.set_lines(self.tracks.a, self.tracks.b, col, np.where(np.isin(pid, (ID["gamma"], ID["e-"], ID["e+"])), 1, 2))
        seen = [k for k in KEYS if (pid == ID[k]).any()]
        v.legend = [(P[k].color, P[k].symbol) for k in seen]
        self.u, self.playing = 0.0, True

    def tick(self, dt):
        if self.tracks is None or not self.playing:
            return
        before = self.u
        self.u = min(1.0, self.u + dt / 7.0 * self.app.speed)
        self.draw_at(self.u)
        n = len(self.tracks)
        if self.tracks.dep[int(before * n):int(self.u * n)].any():
            self.app.click()
        if self.u >= 1.0:
            self.playing = False

    def draw_at(self, u):
        tr, v = self.tracks, self.app.view
        n = len(tr)
        k = int(round(u * n))
        now = float(tr.t1[min(max(k - 1, 0), n - 1)]) if u < 1 else float(tr.t1[-1])
        act = np.nonzero((tr.t0[k:] <= now) & (tr.t1[k:] > now))[0][:1500] + k
        v.shown = k
        if len(act):
            f = ((now - tr.t0[act]) / np.maximum(tr.t1[act] - tr.t0[act], 1e-12))[:, None]
            at = tr.a[act] + f * (tr.b[act] - tr.a[act])
            v.dots = (at, np.minimum(COLOR[tr.pid[act]] + 60, 255), 2.2, None)
        else:
            v.dots = None
        s = self.setup
        v.caption = [f"{fmt_energy(s.energy * 1e6)} {self.t('b_' + s.beam)}", self.t("clock", t=f"{now:.4g}")]
        v.draw()

    def replay(self):
        if self.tracks is not None:
            self.u, self.playing = 0.0, True

    def seek(self, u):
        if self.tracks is not None:
            self.u, self.playing = u, False
            self.draw_at(u)

    def progress(self):
        return self.u if self.tracks is not None else None

    def results(self):
        s, T, t = self.setup, self.tally, self.t
        x = np.linspace(0, s.length, TR.NBINS + 1)
        dose = T.depth / T.n / (s.length / TR.NBINS)
        pl = self.app.plots
        pl[0].show(t("p_depth"), [("bars", x, dose, C1, "")], t("depth"), t("per"))
        lines = [t("n_of", a=T.n, b=self.n_tot)]
        m0 = s.layers[0][0]
        rho = M.MATERIALS[m0].rho
        if s.beam == "gamma":
            e = np.geomspace(0.01, 1e3, 200)
            pe, co, pa = M.photon_mu(e, m0)
            pl[1].show(t("p_atten") + f": {t('m_' + m0)}", [("line", e, pe + co + pa, self.app.pal["ink"], t("total")), ("line", e, pe, C2, t("pe")), ("line", e, co, C3, t("compton")),
                       ("line", e, pa, C4, t("pair"))], "MeV", "cm²/g", True, True, ylim=(1e-3, 1e3), marks=[(s.energy, C1, "")])
            tau = sum(float(sum(M.photon_mu(s.energy, m))[0]) * M.MATERIALS[m].rho * d for m, d in s.layers)
            lines += [t("i_narrow", a=100 * np.exp(-tau))]
        else:
            lo = s.energy / 1e3 if s.beam in ("e-", "e+") else 0.02 * MASS[ID[s.beam]] / 938
            e = np.geomspace(max(lo, 0.01), max(s.energy * 20, 100), 200)
            ser = [("line", e, M.mean_loss(e, s.beam, m0), self.app.pal["ink"], t("total"))]
            if s.beam in ("e-", "e+"):
                ser += [("line", e, M.electron_loss(e, m0), C1, t("ion")), ("line", e, M.radiation_loss(e, m0), C2, t("rad"))]
            pl[1].show(t("p_loss") + f": {t('m_' + m0)}", ser, "MeV", "MeV cm²/g", True, True, marks=[(s.energy, C1, "")])
            if len(s.layers) == 1 and m0 != "vacuum":
                if s.beam not in ("e-", "e+"):
                    lines.append(t("i_range", a=M.csda_range(s.energy, s.beam, m0) / rho))
                    if T.stops:
                        lines.append(t("i_stop", m=float(np.mean(T.stops)), s=float(np.std(T.stops))))
                c = M.cherenkov(s.energy, s.beam, m0)
                if c:
                    lines.append(t("i_cher", t=c[0]) + (t("i_cher_on", a=c[1], n=c[2]) if c[1] else ""))
            if s.field_t:
                pmom = float(beta_gamma(s.energy, MASS[ID[s.beam]])[2])
                lines.append(t("i_radius", a=pmom / (2.99792458 * abs(s.field_t * P[s.beam].charge))))
        if s.beam in ("e-", "e+", "gamma") and s.energy > 100 and len(s.layers) == 1:
            x0 = M.MATERIALS[m0].x0 / rho
            peak = (int(np.argmax(T.depth)) + 0.5) * s.length / TR.NBINS
            lines += [t("i_x0", a=x0), t("i_max", a=peak, b=peak / x0)]
        tot = max(T.e_in, 1e-12)
        lines += [t("i_through", a=100 * T.through / T.n),
                  t("i_energy", d=100 * T.deposited / (tot + T.q), e=100 * T.escaped / (tot + T.q), l=100 * T.lost / (tot + T.q)), t("i_balance", a=abs(T.balance()))]
        if T.truncated:
            lines.append(t("i_cut"))
        keys = [k for k in KEYS if T.made.get(k) or T.out.get(k)][:7]
        if keys:
            i = np.arange(len(keys))
            mx = max([T.made.get(k, 0) / T.n for k in keys] + [T.out.get(k, 0) / T.n for k in keys])
            ser = []
            for i0, d, col, name in ((0.12, T.made, C2, t("made")), (0.5, T.out, C1, t("left"))):
                edge = np.column_stack([i + i0, i + i0 + 0.38]).ravel()
                h = np.zeros(2 * len(keys) - 1)
                h[::2] = [d.get(k, 0) / T.n for k in keys]
                ser.append(("bars", edge, h, col, name))
            pl[2].show(t("p_layers"), ser, "", "", xlim=(0, len(keys)), ylim=(0, 1.35 * mx), xticks=[(q + 0.5, P[k].symbol) for q, k in enumerate(keys)])
        else:
            pl[2].show(t("p_layers"))
        self.info(lines)

    def apply(self, act, val):
        if act == "preset":
            self.load(val)
        elif act == "beam":
            self.put("beam", val)
        elif act == "material":
            self.put("material", val)
            self.put("second", "")
            self.put("repeat", 1)
        elif act == "energy":
            self.put("energy", fmt_energy(val * 1e6))
        elif act == "thickness":
            self.put("thickness", val)
        elif act == "field":
            self.put("field", val)
        elif act == "count":
            self.put("n_total", int(val))
        else:
            return False
        self.setup = None
        return True

    def table(self):
        if self.tally is None:
            return None
        s, T = self.setup, self.tally
        x = (np.arange(TR.NBINS) + 0.5) * s.length / TR.NBINS
        return ["depth_cm", "mev_per_cm_per_particle"], np.column_stack([x, T.depth / T.n / (s.length / TR.NBINS)]).tolist(), \
            f"{s.beam} {s.energy:g} MeV, " + ", ".join(f"{m} {d:g} cm" for m, d in s.layers[:4]) + f", B = {s.field_t:g} T, n = {T.n}"


class EventsPage(Page):
    key = "events"

    def build(self):
        self.field("process", "process", "z_mumu", {k: p.label for k, p in V.PROCESSES.items()})
        self.field("field", "field", 2)
        self.field("n_events", "n_events", 20000)
        tk.Label(self.frame, text=self.t("e_note"), bg=self.app.pal["bg"], fg=self.app.pal["muted"], wraplength=250, justify="left").grid(row=self._row, column=0, columnspan=2, sticky="w", pady=6)
        self.run, self.lines, self.age = None, None, 0.0

    def scene(self):
        v, d = self.app.view, V.Detector()
        v.clear()
        v.look(-0.75, 0.3, (0, 0, 0), 3.1)
        v.frames, v.faces = [], []
        for r, col in ((d.r_track, (60, 90, 130)), (d.r_cal, (70, 120, 95)), (d.r_cal * 1.75, (120, 75, 85))):
            for z in np.linspace(-d.half_z, d.half_z, 3):
                v.frames.append((circle(r, z, axis="x"), col, 1, True))
            for f in np.linspace(0, 2 * np.pi, 8, endpoint=False):
                v.frames.append((np.array([[-d.half_z, r * np.cos(f), r * np.sin(f)], [d.half_z, r * np.cos(f), r * np.sin(f)]]), tuple(int(c * 0.6) for c in col), 1, False))
        v.frames.append((np.array([[-3.4, 0, 0], [3.4, 0, 0]], float), (110, 115, 130), 1, False))
        v.legend = []

    def start(self):
        d = V.Detector(b=self.num("field", "field", -10, 10))
        self.total = self.num("n_events", "n_events", 100, 5 * 10 ** 6, True)
        self.run = V.Run(V.PROCESSES[self.get("process")], d)
        self.history, self.pts, self.age, self.running = [], [], 99.0, True
        self.scene()
        self.app.say(self.t("running"))

    def tick(self, dt):
        if self.run is None:
            return
        self.age += dt * self.app.speed
        if self.running and self.age > 1.6:
            self.next()
        if self.lines is not None and self.age <= 1.7:
            self.draw()

    def next(self):
        r = self.run
        n = min(max(20, self.total // 60), self.total - r.n)
        if n <= 0:
            self.running = False
            self.app.say(self.t("done"))
            return
        p4, vert, m, sig = r.more(n)
        self.results()
        if not len(m):
            self.age = 1.0
            return
        i = int(np.argmax(sig)) if sig.any() else 0
        self.pts += np.hypot(p4[..., 1], p4[..., 2]).max(1).tolist()[:4000]
        lines = V.display(r.proc, p4[i], vert[i], r.det, r.rng)
        a, b, t, col, wid, ends = [], [], [], [], [], []
        for ln in lines:
            q = ln["pts"][:, [2, 0, 1]]                                  # the beam runs along the x axis of the picture
            c = np.array(P[KEYS[ln["pid"]]].color if ln["main"] else (95, 105, 130), float)
            a.append(q[:-1])
            b.append(q[1:])
            t.append(ln["t"][1:])
            col.append(np.repeat(c[None], len(q) - 1, 0))
            wid.append(np.full(len(q) - 1, 3 if ln["main"] else 1))
            if ln["hit"] and KEYS[ln["pid"]] not in ("mu+", "mu-"):       # a tower as long as the logarithm of the energy
                e, k = q[-1], np.array([0.0, 1.0, 1.0])
                out = e * k / max(np.linalg.norm(e * k), 1e-9) * 0.16 * np.log1p(3 * ln["e"])
                a.append(e[None])
                b.append((e + out)[None])
                t.append(ln["t"][-1:] + 0.1)
                col.append(np.array([[90, 230, 140]] if ln["main"] else [[60, 110, 90]], float))
                wid.append(np.array([6 if ln["main"] else 3]))
        t = np.concatenate(t)
        o = np.argsort(t, kind="stable")
        self.times = t[o]
        self.app.view.set_lines(np.concatenate(a)[o], np.concatenate(b)[o], np.concatenate(col)[o], np.concatenate(wid)[o])
        self.lines, self.age = lines, 0.0
        what = r.proc.label if sig[i] else self.t("bkg")
        self.app.view.caption = [self.t("e_cap", n=r.n, k=what, m=float(m[i]))]
        self.app.view.legend = [(P[d].color, P[d].symbol) for d in dict.fromkeys(r.proc.daughters)]
        self.app.click()

    def draw(self):
        now = self.age / 0.9 * float(self.times[-1])
        v = self.app.view
        v.shown = int(np.searchsorted(self.times, now, side="right"))
        cap = v.caption[:1]
        v.caption = cap + [self.t("clock", t=f"{min(now, float(self.times[-1])):.3g}")]
        v.draw()

    def results(self):
        r, t, pl = self.run, self.t, self.app.plots
        f = r.fit() if r.n >= 400 else None
        ser = [("bars", r.edges, r.counts, "#7aa2f7", "")]
        lines = [t("e_n", a=r.n, b=r.accepted)]
        if f:
            ser.append(("line", *f["curve"], C4, t("fit_l")))
            self.history.append((r.n, f["mass"], f["mass_err"]))
            lines += [t("e_fit", m=f["mass"], e=f["mass_err"], p=r.proc.mass), t("e_sig", s=f["signal"], e=f["signal_err"])]
        else:
            lines.append(t("e_wait"))
        pl[0].show(t("p_mass") + f": {r.proc.label}", ser, "GeV", t("events_ax"))
        h = np.array(self.history[-60:]).reshape(-1, 3)
        if len(h):
            pl[1].show(t("p_conv"), [("points", h[:, 0], h[:, 1], C1, "", h[:, 2]), ("line", [0, max(h[-1, 0], 1)], [r.proc.mass] * 2, C3, t("true"))], t("n_events"), "GeV",
                       xlim=(0, max(h[-1, 0] * 1.05, 1)), ylim=(min((h[:, 1] - h[:, 2]).min(), r.proc.mass), max((h[:, 1] + h[:, 2]).max(), r.proc.mass) + 1e-9))
        else:
            pl[1].show(t("p_conv"))
        if len(self.pts) > 10:
            c, e = np.histogram(self.pts, 40, (0, float(np.quantile(self.pts, 0.995))))
            pl[2].show(t("p_pt"), [("bars", e, c, "#8bd5a0", "")], "GeV", t("events_ax"))
        self.info(lines)

    def apply(self, act, val):
        name = {"process": "process", "field": "field", "count": "n_events"}.get(act)
        if name is None:
            return False
        self.put(name, int(val) if act == "count" else val)
        return True

    def table(self):
        if self.run is None:
            return None
        r = self.run
        return ["mass_low_gev", "mass_high_gev", "events"], np.column_stack([r.edges[:-1], r.edges[1:], r.counts]).tolist(), f"{r.proc.label}, collisions = {r.n}, accepted = {r.accepted}, toy production"


class RingPage(Page):
    key = "ring"
    BEAMS = ("p", "e-", "e+", "alpha", "C12")

    def build(self):
        self.field("beam", "beam", "p", {k: self.t("b_" + k) for k in self.BEAMS})
        self.field("p_gev", "momentum", 7)
        self.pair("cells2", ("cells", 24), ("cell_m", 10))
        self.field("focal", "focal", 4)
        self.pair("beam2", ("emit", 1), ("dp", 0.1))
        self.pair("volt2", ("volt", 1), ("accel", 0))
        self.pair("sext2", ("sext", 0), ("sext_d", 0))
        ttk.Button(self.frame, text=self.t("r_correct"), command=lambda: self.app.guard(self.correct)).grid(row=self._row, column=0, columnspan=2, sticky="ew", pady=2)
        self._row += 1
        self.field("radiate", "radiate", "yes", {"yes": self.t("on"), "no": self.t("off")})
        self.field("offset", "offset", 4)
        self.field("n_total", "n_show", 800)
        self.beam, self.t_plot, self._kind = None, 0.0, "p"
        self.vars["beam"].trace_add("write", lambda *_: self.suit())

    def suit(self):
        """Another particle: replace the momentum and voltage of the example by values that suit it, unless they were changed."""
        kind, start = self.get("beam"), {True: ("5", "6"), False: ("7", "1")}      # electrons and positrons lose energy by radiation
        light, was = kind in ("e-", "e+"), self._kind in ("e-", "e+")
        if light != was and (self.vars["p_gev"].get(), self.vars["volt"].get()) == start[was]:
            for name, v in zip(("p_gev", "volt"), start[light]):
                self.vars[name].set(v)
        self._kind = kind

    def correct(self):
        """Set both sextupole families so that the chromaticity is zero in x and y."""
        g = self.read()
        if not g.stable():
            raise ValueError(self.t("r_unstable"))
        g = g.corrected()
        self.put("sext", float(f"{g.sext:.4g}"))
        self.put("sext_d", float(f"{g.sext_d:.4g}"))
        self.app.say(self.t("r_corrected"))

    def read(self):
        n = self.num
        return A.Ring(cells=n("cells", "cells", 4, 400, True), cell_m=n("cell_m", "cell_m", 0.5, 500), focal_m=n("focal", "focal", 0.05, 1000), p_gev=n("p_gev", "momentum", 0.01, 1e5),
                      particle=self.get("beam"), emit_um=n("emit", "emit", 0, 1000), dp=n("dp", "dp", 0, 5) / 100, sext=n("sext", "sext", -100, 100), volt_mv=n("volt", "volt", 0, 1e5),
                      sext_d=n("sext_d", "sext_d", -100, 100), accel_mev=n("accel", "accel", 0, 1e4), radiate=self.get("radiate") == "yes")

    def scene(self):
        v = self.app.view
        v.clear()
        try:
            g = self.beam.ring if self.beam else self.read()
        except ValueError:
            return
        v.look(-0.4, 0.75, (0, 0, 0), 1.28)
        v.faces = []
        v.frames = [(circle(1 + s, 0, 180), (45, 52, 72), 1, True) for s in (-0.1, 0.1)]
        for i in range(min(g.cells, 120)):
            for k, col in ((0, (90, 150, 255)), (0.5, (255, 120, 90))):
                f = 2 * np.pi * (i + k) / g.cells
                e = np.array([np.cos(f), np.sin(f), 0.0])
                z = np.array([0, 0, 0.09])
                v.frames.append((np.array([0.87 * e - z, 1.13 * e - z, 1.13 * e + z, 0.87 * e + z]), col, 1, True))
        v.legend = [((90, 150, 255), "QF"), ((255, 120, 90), "QD")]

    def start(self):
        g = self.read()
        if not g.stable():
            raise ValueError(self.t("r_unstable"))
        if g.sin_phase() > A.SIN_MAX:
            raise ValueError(self.t("r_weak", a=g.needed_mev(), v=g.volt_mv))
        self.beam = A.Beam(g, self.num("n_total", "n_show", 2, 5000, True), None, self.num("offset", "offset", -100, 100))
        self.scene()
        amp = 5 * np.sqrt(max(g.emit_um, 1e-9) * g.twiss()[0]) + abs(self.num("offset", "offset", -100, 100)) + 3e3 * abs(g.optics()["d_f"]) * g.dp
        self.scale = 0.1 / max(amp, 1e-9)                                   # picture units per mm
        self.enlarge = self.scale / (1e-3 / (g.circumference / (2 * np.pi)))
        self.running, self.t_plot = True, 0.0
        self.app.say(self.t("running"))
        self.results()

    def tick(self, dt):
        if not self.running or self.beam is None:
            return
        b = self.beam
        fast = self.app.speed >= 4
        if fast:                                   # whole turns, as many as fit into 30 ms ...
            end = time.perf_counter() + 0.03
            for _ in range(int(self.app.speed)):
                b.turns(1)
                if time.perf_counter() > end:
                    break
        # ... and a part of a turn: after whole turns alone the beam would be drawn at the same place every time and look frozen
        for _ in range(max(1, round(b.ring.cells / 12)) if fast else max(1, int(round(self.app.speed)))):
            b.step_cell()
        self.draw()
        self.t_plot += dt
        if self.t_plot > 0.35 and (fast or b.cell == 0) or self.t_plot > 1.2:
            self.t_plot = 0.0
            self.results()
        if not b.alive.any():
            self.running = False
            self.app.say(self.t("done"))

    def draw(self):
        b, g, v = self.beam, self.beam.ring, self.app.view
        a = b.alive
        f = 2 * np.pi * b.cell / g.cells + np.clip(b.phi[a], -40, 40) / g.harmonic
        r = 1 + b.x[a] * self.scale
        pts = np.column_stack([r * np.cos(f), r * np.sin(f), b.y[a] * self.scale])
        q = np.clip(b.dp[a] / max(3 * g.dp, 1e-9), -1, 1)[:, None]
        col = np.where(q > 0, np.array([[255, 225, 120]]) * (1 - q) + np.array([[255, 90, 90]]) * q, np.array([[255, 225, 120]]) * (1 + q) - np.array([[90, 170, 255]]) * q)
        v.dots = (pts, np.clip(col, 0, 255), 1.6, None)
        v.caption = [self.t("r_alive", t=b.turn, a=100 * b.alive.mean(), e=b.emittance()), self.t("r_scale", k=self.enlarge)]
        v.draw()

    def results(self):
        b, g, t, pl = self.beam, self.beam.ring, self.t, self.app.plots
        a = b.alive
        pl[0].show(t("p_phase"), [("scatter", b.x[a], b.xp[a], C1, "x"), ("scatter", b.y[a], b.yp[a], C2, "y")], "mm", "mrad")
        h = g.bucket_height()
        ser = [("scatter", (b.phi[a] + np.pi) % (2 * np.pi) - np.pi, 100 * b.dp[a], C1, "")]
        if g.volt_mv > 0:
            f = np.linspace(-np.pi, np.pi, 1001)
            edge = 100 * g.separatrix(f)
            f, edge = f[edge > 0], edge[edge > 0]
            ser += [("line", f, edge, C4, ""), ("line", f, -edge, C4, "")]
        lim = 1.15 * max(100 * h if g.volt_mv > 0 and h < 20 * max(g.dp, 1e-6) else 0, 400 * g.dp, 1e-3)
        pl[1].show(t("p_long"), ser, "φ (rad)", "Δp/p (%)", xlim=(-np.pi, np.pi), ylim=(-lim, lim))
        (s, bx), (_s, by) = g.beta_along("x"), g.beta_along("y")
        disp = g.dispersion_along()[1]
        pl[2].show(t("p_beta"), [("line", s, bx, C1, "βx"), ("line", s, by, C2, "βy"), ("line", s, disp, C3, "D")], "s (m)", "", ylim=(0, 1.15 * float(max(bx.max(), by.max(), disp.max()))))
        q = g.tunes()[0]
        m = b.measured_tune() if b.turn >= 64 and abs(self.beam.centroid[0]) > 0 else None
        rho, bf = g.bend()
        cx, cy = (c + 0.0 if abs(c) > 5e-3 else 0.0 for c in g.chromaticity(True))
        o = g.optics()
        lines = [t("r_tune", a=q, b=f"{m:.3f}" if m is not None else "…"), t("r_chrom", a=g.chromaticity()[0], x=cx, y=cy),
                 t("r_disp", a=o["d_f"], b=o["d_d"]), t("r_trans", a=g.gamma_transition(), b=g.gamma()), t("r_bend", p=g.p_gev, r=rho, b=bf), t("r_loss", a=g.synchrotron_loss_mev())]
        if g.radiates:
            d = g.damping()
            lines.append(t("r_damp", a=d["turns_x"], e=d["emit_um"], d=100 * d["dp"]))
        if g.volt_mv > 0:
            lines.append(t("r_long", q=g.synchrotron_tune(), h=100 * h, f=np.degrees(np.arcsin(min(g.sin_phase(), 1.0)))))
        self.info(lines)

    def apply(self, act, val):
        if act == "beam" and val in self.BEAMS:
            self.put("beam", val)
        elif act == "energy":                                             # a kinetic energy: turned into momentum
            self.put("p_gev", round(float(beta_gamma(val, MASS[ID[self.get("beam")]])[2]) * 1e-3, 6))
        elif act == "count":
            self.put("n_total", min(int(val), 5000))
        else:
            return False
        return True

    def table(self):
        if self.beam is None:
            return None
        b = self.beam
        return ["x_mm", "xp_mrad", "y_mm", "yp_mrad", "phi_rad", "dp_over_p", "alive"], np.column_stack([b.x, b.xp, b.y, b.yp, b.phi, b.dp, b.alive]).tolist(), f"{b.ring}, turn = {b.turn}"


class CrystalPage(Page):
    key = "crystal"

    def build(self):
        t = self.t
        self.field("metal", "metal", "Cu", {m: m for m in X.METALS})
        self.field("direction", "direction", "100", {d: (t("random") if d == "random" else f"<{d}>") for d in X.DIRECTIONS})
        self.field("energy_ev", "energy_ev", 40)
        self.field("size", "size", 8)
        self.field("temperature", "temperature", 10)
        self.field("time_ps", "time_ps", 1.0)
        ttk.Button(self.frame, text=t("threshold"), command=lambda: self.app.guard(self.scan)).grid(row=self._row, column=0, columnspan=2, sticky="ew", pady=(8, 4))
        self._row += 1
        self.field("beam", "beam", "e-", {k: t("b_" + k) for k in BEAMS})
        self.field("beam_mev", "energy", "1 MeV")
        p = self.app.pal
        self.note = tk.Label(self.frame, bg=p["bg"], fg=p["muted"], wraplength=250, justify="left")
        self.note.grid(row=self._row, column=0, columnspan=2, sticky="w", pady=2)
        for k in ("metal", "beam", "beam_mev"):
            self.vars[k].trace_add("write", lambda *_a: self.knock())
        self.frames, self.result, self.at, self.playing, self.scan_pts = [], None, 0, False, []
        self.knock()

    def knock(self):
        e = dict(commands.parse(self.get("beam_mev"))).get("energy")
        if e:
            self.note.configure(text=self.t("knock", e=e, p=self.t("b_" + self.get("beam")), v=fmt_energy(X.knock_on(self.get("beam"), e, self.get("metal")))))

    def read(self):
        n = self.num
        return X.Hit(self.get("metal"), n("size", "size", X.MIN_CELLS, 14, True), n("energy_ev", "energy_ev", 0.1, 5000), self.get("direction"), n("temperature", "temperature", 0, 1000),
                     1000 * n("time_ps", "time_ps", 0.05, 20), int(np.random.default_rng().integers(1, 10 ** 6)))

    def lattice(self):
        from ase.data import atomic_numbers, reference_states
        return float(reference_states[atomic_numbers[self.get("metal")]]["a"])

    def scene(self):
        v = self.app.view
        v.clear()
        try:
            ln = self.lattice() * (self.frames and self.size or self.num("size", "size", 1, 100))
        except ValueError:
            return
        v.look(-0.5, 0.35, (ln / 2,) * 3, ln * 0.86)
        v.faces = []
        v.frames = [(p, (70, 80, 105), 1, c) for p, c in box_edges((0, 0, 0), (ln,) * 3)]
        v.legend = [((255, 200, 60), self.t("l_hot")), ((80, 170, 255), self.t("l_vac")), ((255, 80, 80), self.t("l_int"))]

    def begin(self):
        self.frames, self.result, self.at, self.playing = [], None, 0, False
        self.app.say(self.t("computing"))
        self.info([self.t("computing")])

    def start(self):
        hit = self.read()
        self.begin()
        self.size, self.hit, self.scan_pts = hit.size, hit, []
        self.scene()
        self.trail = []

        def work(put, stop):
            put("result", X.run_hit(hit, on_frame=lambda f: put("frame", f), cancelled=stop))
        self.app.work(self, work)

    def scan(self):
        hit = self.read()
        self.app.stop(quiet=True)
        self.begin()
        self.size, self.hit, self.scan_pts = hit.size, hit, []
        self.scene()
        self.trail = []

        def work(put, stop):
            e, found = 10.0, None
            while e <= 120 and not stop():
                put("try", e)
                r = X.run_hit(X.Hit(hit.metal, hit.size, e, hit.direction, hit.temperature, hit.time_fs, hit.seed), on_frame=lambda f: put("frame", f), cancelled=stop, frame_fs=12)
                if stop():
                    return
                put("tried", (e, r.pairs))
                if r.pairs:
                    found = e
                    break
                e += 5.0
            put("threshold", found)
        self.app.work(self, work)

    def message(self, kind, data):
        if kind == "frame":
            self.frames.append(data)
            if len(self.frames) > 1:
                self._trail(self.frames[-2], data)
            self.at = len(self.frames) - 1
            self.dirty = True
        elif kind == "result":
            self.result = data
            self.results()
        elif kind == "try":
            self.frames, self.trail, self.result = [], [], None
            self.hit.energy_ev = data
            self.app.view.clear()
            self.app.say(self.t("c_try", e=data))
        elif kind == "tried":
            self.scan_pts.append(data)
            self.results()
        elif kind == "threshold":
            self.info([self.t("c_thr", e=f"{data:.0f}", m=self.hit.metal, d=self.hit.direction) if data else self.t("c_thr_none")] + self.info_lines)

    def _trail(self, a, b):
        fast = np.nonzero(b.kin_ev > 1.0)[0]
        d = np.linalg.norm(b.pos[fast] - a.pos[fast], axis=1)
        self.trail += [(len(self.frames) - 1, a.pos[i].copy(), b.pos[i].copy(), float(b.kin_ev[i])) for i, q in zip(fast, d) if q < 5]

    dirty, trail, size = False, (), 6

    def tick(self, dt):
        if self.playing and self.frames:
            self.at = min(self.at + max(1, int(round(self.app.speed))), len(self.frames) - 1)
            self.dirty = True
            if self.at >= len(self.frames) - 1:
                self.playing = False
        if self.dirty and self.frames:
            self.dirty = False
            self.draw()

    def draw(self):
        f, v = self.frames[self.at], self.app.view
        ln = self.lattice() * self.size
        pos = np.mod(f.pos, ln)
        hot = np.clip(np.log10(np.maximum(f.kin_ev, 1e-3) / 0.05) / 2.3, 0, 1)[:, None]
        col = np.array([[58, 66, 92]]) * (1 - hot) + np.array([[255, 200, 60]]) * hot
        size = 1.6 + 3.6 * hot[:, 0]
        inter = f.interstitials
        col[inter], size[inter] = (255, 80, 80), 5.0
        ring = np.zeros(len(pos) + len(f.vacancies), bool)
        ring[len(pos):] = True
        px = min(v.winfo_width(), 1.7 * v.winfo_height()) / 620
        v.dots = (np.vstack([pos, f.vacancies.reshape(-1, 3)]), np.vstack([col, np.tile([80, 170, 255], (len(f.vacancies), 1))]), np.concatenate([size, np.full(len(f.vacancies), 7.0)]) * px, ring)
        tr = [q for q in self.trail if q[0] <= self.at]
        if tr:
            a, b = np.array([q[1] for q in tr]), np.array([q[2] for q in tr])
            shift = np.floor(a / ln) * ln
            c = np.clip(np.log10(np.array([q[3] for q in tr]) + 1) / 2, 0.15, 1)[:, None]
            v.set_lines(a - shift, b - shift, np.array([[255, 150, 60]]) * c, 2)
            v.shown = len(tr)
        else:
            v.lines = None
        v.caption = [f"{self.hit.metal} <{self.hit.direction}>  {self.hit.energy_ev:g} eV   " + self.t("c_atoms", n=len(pos)), self.t("c_live", t=f.t_fs, v=len(f.vacancies), k=float(f.kin_ev.max()))]
        v.draw()
        if self.at % 4 == 0 or self.at == len(self.frames) - 1:
            self.graphs()

    def graphs(self):
        t, pl = self.t, self.app.plots
        x = np.array([q.t_fs for q in self.frames])
        mark = [(float(x[self.at]), C4, "")]
        pl[0].show(t("p_def"), [("line", x, [len(q.vacancies) for q in self.frames], C1, "")], t("time_fs"), "", marks=mark)
        pl[1].show(t("p_kin"), [("line", x, [max(float(q.kin_ev.max()), 1e-3) for q in self.frames], C2, "")], t("time_fs"), "", logy=True, marks=mark)
        s = np.array(self.scan_pts).reshape(-1, 2)
        if len(s):
            pl[2].show(t("p_scan") + f": {self.hit.metal} <{self.hit.direction}>", [("points", s[:, 0], s[:, 1], C4, t("pairs"))], "eV", "", xlim=(5, 125), ylim=(0, max(3, s[:, 1].max() + 1)))
        else:
            pl[2].show(t("p_scan"))

    def results(self):
        t = self.t
        self.graphs()
        r, h = self.result, self.hit
        lines = [t("c_atoms", n=4 * h.size ** 3)]
        if r is not None:
            lines += [t("c_done", p=r.pairs, m=r.max_pairs), t("c_repl", r=r.replaced), t("c_drift", d=r.drift_ev)]
            if r.replaced >= 2 * h.size:
                lines.append(t("c_wrap"))
        if h.energy_ev / (4 * h.size ** 3) > 0.15:
            lines.append(t("c_hot"))
        from ase.data import atomic_masses, atomic_numbers
        z = atomic_numbers[h.metal]
        ed = X.ED_DPA[h.metal]
        lines.append(t("c_nrt", n=X.nrt_defects(h.energy_ev, ed, z, float(atomic_masses[z]))["pairs"], d=ed))
        self.info(lines)

    def replay(self):
        if self.frames:
            self.at, self.playing = 0, True

    def seek(self, u):
        if self.frames:
            self.playing, self.at, self.dirty = False, int(round(u * (len(self.frames) - 1))), True

    def progress(self):
        return self.at / max(len(self.frames) - 1, 1) if self.frames else None

    def apply(self, act, val):
        if act == "energy":
            self.put("energy_ev", round(val * 1e6, 6))
        elif act in ("metal", "direction", "beam"):
            self.put(act, val)
        else:
            return False
        return True

    def table(self):
        if not self.frames:
            return None
        return ["time_fs", "empty_sites", "fastest_atom_ev", "total_energy_ev"], [[f.t_fs, len(f.vacancies), float(f.kin_ev.max()), f.total_ev] for f in self.frames], str(self.hit)


class App:
    def __init__(self, root, page: str = "nuclear"):
        self.root = root
        self.q: queue.Queue = queue.Queue()
        self.job, self.stop_flag = 0, threading.Event()
        self.worker = None
        self.speed, self._clicked, self.recorder, self._rec = 1.0, 0.0, None, None
        self.failed = None                    # the last unexpected error, for the self-test
        self.lang = shared_language()
        self.page = None
        self._after = None
        try:
            from core.app_icon import apply_app_icon
            apply_app_icon(root)
        except Exception:
            pass
        root.minsize(900, 600)
        w, h = min(1320, root.winfo_screenwidth() - 40), min(840, root.winfo_screenheight() - 90)
        root.geometry(f"{w}x{h}+15+10")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-space>", lambda _e: (self.listen(), "break")[1])
        self.build(page)
        self._last = time.time()
        self.loop()

    def t(self, key, **kw):
        return text(self.lang, key, **kw)

    # ------------------------------------------------------------------ layout
    def build(self, page):
        root = self.root
        for w in root.winfo_children():
            w.destroy()
        self.pal = p = theme.palette()
        theme.apply_ttk(root, p)
        root.configure(bg=p["bg"])
        root.title(self.t("title") + " · MLIP Active Learning Studio")
        top = tk.Frame(root, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1, padx=10, pady=6)
        top.pack(fill="x", padx=8, pady=(8, 4))
        self.tabs = {}
        for k in PAGES:
            b = tk.Button(top, text=self.t(k), relief="flat", bd=0, padx=14, pady=6, cursor="hand2", font=(theme.FONT, 10, "bold"), command=lambda k=k: self.show_page(k))
            b.pack(side="left", padx=(0, 4))
            self.tabs[k] = b
        self.lang_box = ttk.Combobox(top, values=["TR", "EN"], width=4, state="readonly")
        self.lang_box.set(self.lang.upper())
        self.lang_box.bind("<<ComboboxSelected>>", lambda _e: self.set_language(self.lang_box.get().lower()))
        self.lang_box.pack(side="right")
        ttk.Button(top, text=self.t("help"), command=self.help).pack(side="right", padx=6)

        cmd = tk.Frame(root, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1, padx=10, pady=6)
        cmd.pack(side="bottom", fill="x", padx=8, pady=(4, 8))
        tk.Label(cmd, text=self.t("cmd"), bg=p["surface"], fg=p["ink"]).pack(side="left")
        self.cmd_var = tk.StringVar(master=root)
        self.cmd_entry = ttk.Entry(cmd, textvariable=self.cmd_var, width=44)
        self.cmd_entry.pack(side="left", padx=6)
        self.cmd_entry.bind("<Return>", lambda _e: self.command(self.cmd_var.get()))
        ttk.Button(cmd, text=self.t("cmd_go"), command=lambda: self.command(self.cmd_var.get())).pack(side="left")
        self.mic = ttk.Button(cmd, text=self.t("mic"), command=self.listen)
        self.mic.pack(side="left", padx=6)
        self.status = tk.Label(cmd, text=self.t("cmd_hint"), bg=p["surface"], fg=p["muted"], anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=6)

        body = tk.Frame(root, bg=p["bg"])
        body.pack(fill="both", expand=True, padx=8)
        self.side = tk.Frame(body, bg=p["bg"], width=290)
        self.side.pack(side="left", fill="y", padx=(0, 8))
        self.side.pack_propagate(False)
        buttons = tk.Frame(self.side, bg=p["bg"])
        buttons.pack(fill="x", pady=(2, 6))
        self.btn_run = tk.Button(buttons, text=self.t("run"), bg=p["run_bg"], fg="#ffffff", activebackground=p["run_dk"], activeforeground="#ffffff", relief="flat", bd=0, pady=7,
                                 font=(theme.FONT, 10, "bold"), cursor="hand2", command=self.start)
        self.btn_run.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.btn_stop = ttk.Button(buttons, text=self.t("stop"), command=self.stop)
        self.btn_stop.pack(side="left", fill="y")
        self.left = tk.Frame(self.side, bg=p["bg"])
        self.left.pack(fill="x")
        # a text box, so that long results can be scrolled with the wheel and copied
        self.info_box = tk.Text(self.side, bg=p["surface"], fg=p["ink"], wrap="word", width=1, height=1, padx=8, pady=6, bd=0, relief="flat", font="TkDefaultFont", cursor="arrow",
                                state="disabled", highlightbackground=p["line"], highlightcolor=p["line"], highlightthickness=1)
        self.info_box.pack(fill="both", expand=True, pady=(8, 0))

        right = tk.Frame(body, bg=p["bg"])
        right.pack(side="left", fill="both", expand=True)
        graphs = tk.Frame(right, bg=p["bg"])
        graphs.pack(side="bottom", fill="x", pady=(6, 0))
        self.plots = [Plot(graphs, p) for _ in range(3)]
        for i, g in enumerate(self.plots):
            g.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            graphs.columnconfigure(i, weight=1, uniform="g")
        bar = tk.Frame(right, bg=p["bg"])
        bar.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Button(bar, text=self.t("replay"), command=self.replay).pack(side="left")
        self.slider = tk.Scale(bar, from_=0, to=1000, orient="horizontal", showvalue=0, bg=p["accent"], troughcolor=p["line"], activebackground=p["accent"], highlightthickness=0, bd=0,
                               sliderrelief="flat", sliderlength=16, width=11)
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        for ev in ("<ButtonPress-1>", "<B1-Motion>"):
            self.slider.bind(ev, self._slide)
        tk.Label(bar, text=self.t("speed"), bg=p["bg"], fg=p["muted"]).pack(side="left")
        self.speed_box = ttk.Combobox(bar, values=["¼×", "½×", "1×", "2×", "4×", "10×", "50×"], width=4, state="readonly")
        self.speed_box.pack(side="left", padx=4)
        self.speed_box.bind("<<ComboboxSelected>>", lambda _e: self.set_speed([0.25, 0.5, 1, 2, 4, 10, 50][self.speed_box.current()]))
        self.glow_var, self.spin_var, self.sound_var = (tk.BooleanVar(master=root, value=v) for v in (True, False, False))
        ttk.Checkbutton(bar, text=self.t("glow"), variable=self.glow_var, command=self._glow).pack(side="left", padx=3)
        ttk.Checkbutton(bar, text=self.t("spin"), variable=self.spin_var).pack(side="left", padx=3)
        snd = ttk.Checkbutton(bar, text=self.t("sound"), variable=self.sound_var)
        if sys.platform.startswith("win"):
            snd.pack(side="left", padx=3)
        for k, f in (("fit", lambda: self.view.fit()), ("save_picture", self.save_picture), ("save_animation", self.save_animation), ("save_data", self.save_data)):
            ttk.Button(bar, text=self.t(k), command=f).pack(side="left", padx=(4, 0))
        self.view = View3D(right)
        self.view.on_pick = lambda x, y: self.page.pick(x, y)
        self.view.pack(fill="both", expand=True)
        self.set_speed(self.speed)
        self.pages = {k: c(self) for k, c in (("nuclear", NuclearPage), ("matter", MatterPage), ("events", EventsPage), ("ring", RingPage), ("crystal", CrystalPage))}
        self.page = None
        self.show_page(page)

    def show_page(self, key):
        self.stop(quiet=True)
        if self.page is not None:
            self.page.frame.pack_forget()
        self.page = self.pages[key]
        self.page.frame.pack(fill="x")
        p = self.pal
        for k, b in self.tabs.items():
            on = k == key
            b.configure(bg=p["accent"] if on else p["surface"], fg="#ffffff" if on else p["ink"], activebackground=p["accent_dk"] if on else p["hover"], activeforeground="#ffffff" if on else p["ink"])
        for g in self.plots:
            g.spec = None
            g.delete("all")
        self.set_info(self.t(key + "_d") + "\n\n" + self.t("ready"))
        if isinstance(self.page, MatterPage):
            self.page.setup = self.page.tracks = None
        elif isinstance(self.page, EventsPage):
            self.page.run = self.page.lines = None
        elif isinstance(self.page, RingPage):
            self.page.beam = None
        elif isinstance(self.page, CrystalPage):
            self.page.frames = []
        self.page.scene()
        if isinstance(self.page, NuclearPage):
            self.page.set_topic(self.page.topic)
        self.view.draw()

    def set_language(self, lang):
        save_language(lang)
        self.stop(quiet=True)
        self.lang = lang
        self.build(self.page.key if self.page else "nuclear")

    def set_info(self, s):
        box = self.info_box
        if box.get("1.0", "end-1c") == s:
            return
        top, sel = box.yview()[0], box.tag_ranges("sel")
        if sel:                                                            # somebody is copying from it
            return
        same = box.get("1.0", "1.4") == s[:4]
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", s)
        box.configure(state="disabled")
        box.yview_moveto(top if same else 0)

    def say(self, s, error=False):
        self.status.configure(text=s, fg=self.pal["err"] if error else self.pal["muted"])

    def _glow(self):
        self.view.glow = self.glow_var.get()
        self.view.draw()

    def set_speed(self, v):
        opts = [0.25, 0.5, 1, 2, 4, 10, 50]
        self.speed = min(opts, key=lambda q: abs(np.log(q / max(v, 1e-3))))
        self.speed_box.current(opts.index(self.speed))

    def _slide(self, e):
        w = max(self.slider.winfo_width() - 16, 1)
        u = min(max((e.x - 8) / w, 0.0), 1.0)
        self.page.seek(u)
        return "break"

    # -------------------------------------------------------------- run / stop
    def guard(self, fn, *a):
        try:
            return fn(*a)
        except ValueError as exc:
            self.say(str(exc), error=True)
        except Exception as exc:
            traceback.print_exc()
            self.failed = f"{type(exc).__name__}: {exc}"
            self.say(self.t("error", e=exc), error=True)

    def start(self):
        self.stop(quiet=True)
        self.guard(self.page.start)

    def stop(self, quiet=False):
        self.stop_flag.set()
        self.stop_flag = threading.Event()
        self.job += 1
        self.worker = None
        if self.page is not None:
            self.page.running = False
            if isinstance(self.page, (MatterPage, CrystalPage)):
                self.page.playing = False
        if not quiet:
            self.say(self.t("stopped"))

    def replay(self):
        self.page.replay()

    def work(self, page, fn):
        """Run fn(put, stopped) in a thread; what it puts arrives in page.message in the Tk thread."""
        job, flag = self.job, self.stop_flag

        def run():
            try:
                fn(lambda k, d: self.q.put((job, page, k, d)), flag.is_set)
                self.q.put((job, page, "finished", None))
            except Exception as exc:
                self.q.put((job, page, "error", f"{type(exc).__name__}: {exc}"))
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def loop(self):
        t0 = time.time()
        dt, self._last = min(t0 - self._last, 0.25), t0
        try:
            while True:
                job, page, kind, data = self.q.get_nowait()
                if job != self.job:
                    continue
                if kind == "error":
                    self.failed = data
                    self.say(self.t("error", e=data), error=True)
                elif kind == "finished":
                    self.worker = None
                    self.say(self.t("done"))
                else:
                    self.guard(page.message, kind, data)
                if time.time() - t0 > 0.05:
                    break
        except queue.Empty:
            pass
        if self.spin_var.get():
            self.view.yaw += 0.35 * dt
        self.guard(self.page.tick, dt)
        if self.spin_var.get():
            self.view.draw()
        self.slider.set(int(1000 * (self.page.progress() or 0)))
        self._poll_voice()
        self._after = self.root.after(max(12, int(1000 * (time.time() - t0) * 0.6)), self.loop)

    def close(self):
        self.stop(quiet=True)
        if self._after is not None:
            self.root.after_cancel(self._after)
        if self.recorder is not None:
            self.recorder.stop()
        self.root.destroy()

    # ---------------------------------------------------------------- commands
    def command(self, sentence: str) -> list:
        """Do what a typed or spoken sentence asks; returns the understood actions."""
        acts = commands.parse(sentence)
        if not acts:
            if sentence.strip():
                self.say(self.t("bad_cmd", t=sentence.strip()), error=True)
            return []
        d = dict(acts)
        want = d.get("page")
        if want is None:
            want = "nuclear" if "topic" in d or "nuclide" in d else "events" if "process" in d else "crystal" if "metal" in d or "direction" in d or "threshold" in d else "matter" if "preset" in d or "material" in d or "thickness" in d else None
            if want is None and "beam" in d and self.page.key not in ("matter", "ring", "crystal"):
                want = "matter"
        if want and want != self.page.key:
            self.show_page(want)
        self.say(self.t("did", t=", ".join(fmt_energy(v * 1e6) if k == "energy" else f"{k}={v:g}" if isinstance(v, float) else f"{k}={v}" if v is not None else k for k, v in acts)))
        changed = False
        for act, val in acts:
            changed |= bool(self.page.apply(act, val))
        if changed and "run" not in d:
            self.stop(quiet=True)
            self.page.scene()
            self.view.draw()
        do = {"run": self.start, "stop": self.stop, "replay": self.replay, "fit": self.view.fit, "help": self.help, "save_picture": self.save_picture, "save_data": self.save_data,
              "save_animation": self.save_animation, "spin": lambda: self.spin_var.set(not self.spin_var.get())}
        for act, val in acts:
            if act in do:
                do[act]()
            elif act == "zoom":
                self.view.zoom_by(val)
            elif act == "turn":
                self.view.turn_by(val)
            elif act == "speed":
                self.set_speed(self.speed * val)
            elif act == "sound":
                self.sound_var.set(val)
            elif act == "news":
                self.show_page("nuclear") if self.page.key != "nuclear" else None
                self.page.news()
            elif act == "threshold" and self.page.key == "crystal":
                self.guard(self.page.scan)
        self.cmd_var.set("")
        return acts

    # ------------------------------------------------------------------- voice
    def listen(self):
        from core.voice import models as VM
        if self.recorder is not None:
            self.recorder.finished.set()
            return
        s = VM.load_settings()
        if s["engine"] == "off" or not VM.model_ready(s["engine"], self.lang, s["whisper_size"]):
            self.say(self.t("voice_off"), error=True)
            return
        miss = VM.libs_missing(s["engine"])
        if miss:
            self.say(self.t("voice_missing", p=", ".join(miss)), error=True)
            return
        try:
            from core.voice.listen import Recorder
            self.recorder = Recorder(auto_stop=True)
            self.recorder.start()
        except Exception as exc:
            self.recorder = None
            self.say(self.t("error", e=exc), error=True)
            return
        self.mic.configure(text=self.t("mic_on"))

    def _poll_voice(self):
        if self.recorder is not None and self.recorder.finished.is_set():
            pcm, self.recorder = self.recorder.stop(), None
            self.mic.configure(text=self.t("mic"))
            threading.Thread(target=self._recognise, args=(pcm, self.lang), daemon=True).start()
        if self._rec is not None:
            (kind, s), self._rec = self._rec, None
            if kind == "error":
                self.say(self.t("error", e=s), error=True)
            else:
                self.heard(s)

    def heard(self, s: str):
        if not s.strip():
            self.say(self.t("voice_none"), error=True)
            return []
        self.cmd_var.set(s)
        return self.command(s)

    def _recognise(self, pcm, lang):
        try:
            from core.voice import models as VM
            from core.voice.listen import make_recognizer
            st = VM.load_settings()
            key = (st["engine"], lang, st["whisper_size"])
            if getattr(self, "_recogniser", (None,))[0] != key:
                self._recogniser = (key, make_recognizer(st["engine"], VM.model_dir(*key), lang, commands.vocabulary(lang)))
            self._rec = ("text", self._recogniser[1].transcribe(pcm) if pcm else "")
        except Exception as exc:
            self._rec = ("error", str(exc))

    # ------------------------------------------------------------------- sound
    def click(self):
        """A short tick, like a counter (Windows only, off until switched on)."""
        if not self.sound_var.get() or time.time() - self._clicked < 0.07:
            return
        self._clicked = time.time()
        try:
            import winsound
            winsound.PlaySound(_click_file(), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            self.sound_var.set(False)

    # -------------------------------------------------------------------- save
    def _ask(self, ext, name):
        return filedialog.asksaveasfilename(parent=self.root, defaultextension=ext, initialfile=name + ext, filetypes=[(ext[1:].upper(), "*" + ext)])

    def save_picture(self, path=None):
        path = path or self._ask(".png", "particle_lab_" + self.page.key)
        if path:
            w, h = self.view.winfo_width(), self.view.winfo_height()
            self.view.render(2 * w, 2 * h, 2.0).save(path)
            self.say(self.t("saved", f=path))

    def save_animation(self, path=None, frames=60):
        if self.page.progress() is None:
            self.say(self.t("nothing"), error=True)
            return
        path = path or self._ask(".gif", "particle_lab_" + self.page.key)
        if not path:
            return
        v, was = self.view, self.page.progress()
        w = min(v.winfo_width(), 800)
        h = int(v.winfo_height() * w / v.winfo_width())
        out = []
        for i in range(frames):
            self.page.seek(i / (frames - 1))
            self.page.tick(0)
            out.append(v.render(w, h).quantize(96))
            self.root.update_idletasks()
        out[0].save(path, save_all=True, append_images=out[1:] + [out[-1]] * 12, duration=70, loop=0)
        self.page.seek(was)
        self.say(self.t("saved", f=path))

    def save_data(self, path=None):
        tab = self.page.table()
        if tab is None:
            self.say(self.t("nothing"), error=True)
            return
        path = path or self._ask(".csv", "particle_lab_" + self.page.key)
        if path:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                fh.write(f"# Particle Lab: {tab[2]}\n")
                w = csv.writer(fh)
                w.writerow(tab[0])
                w.writerows([[f"{v:.8g}" if isinstance(v, float) else v for v in r] for r in tab[1]])
            self.say(self.t("saved", f=path))

    def help(self):
        p = self.pal
        win = tk.Toplevel(self.root, bg=p["bg"])
        win.title(self.t("help"))
        win.transient(self.root)
        box = tk.Text(win, width=112, height=33, bg=p["surface"], fg=p["ink"], relief="flat", padx=12, pady=10, font=("TkFixedFont", 9), wrap="word")
        box.insert("1.0", HELP[0 if self.lang == "tr" else 1])
        box.configure(state="disabled")
        box.pack(fill="both", expand=True, padx=8, pady=8)
        win.bind("<Escape>", lambda _e: win.destroy())
        return win


_CLICK = None


def _click_file() -> str:
    global _CLICK
    if _CLICK is None:
        import wave
        t = np.arange(260) / 22050
        s = (9000 * np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 500)).astype("<i2")
        fd, _CLICK = tempfile.mkstemp(suffix=".wav", prefix="particle_lab_")
        os.close(fd)
        with wave.open(_CLICK, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(s.tobytes())
        import atexit
        atexit.register(lambda: Path(_CLICK).unlink(missing_ok=True))
    return _CLICK


def main(page: str = "nuclear"):
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    try:
        App(root, page if page in PAGES else "nuclear")
    except Exception as exc:
        traceback.print_exc()
        messagebox.showerror("Particle Lab", str(exc))
        raise
    root.mainloop()
