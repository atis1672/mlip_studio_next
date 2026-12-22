"""Monte Carlo of particles through layers of matter, in a magnetic field, with every track kept in laboratory time.

Condensed-history steps: ionisation (Bethe / Berger-Seltzer) with Gaussian straggling below a cut and separate knock-on
electrons above it, multiple scattering (Highland), bremsstrahlung (complete-screening spectrum, screened at low energy),
photoelectric effect, Compton scattering (Klein-Nishina), pair production, positron annihilation at rest, muon and pion decay,
and nuclear interactions of hadrons.

Simplified on purpose, and said in the window: a nuclear interaction below 1 GeV leaves 60 % of the energy on the spot and the
rest goes out with neutrons, which are not followed (fragments of ions are not followed either, so there is no dose tail behind a carbon peak); above 1 GeV per
nucleon pions are made with a simple rule. No radiation loss of muons (it matters above some 100 GeV). No neutron transport, no
capture of negative muons, no Landau-Pomeranchuk effect, no polarisation. Use Geant4 or FLUKA for dose or shielding decisions."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from particle_lab import matter as M
from particle_lab.particles import C, CHARGE, ID, KEYS, MASS, ME, P, TAU, beta_gamma, boost, isotropic, nucleons, turn, two_body, unit

G, EM, EP = ID["gamma"], ID["e-"], ID["e+"]
MUM, MUP, PIM, PIP, NU = ID["mu-"], ID["mu+"], ID["pi-"], ID["pi+"], ID["nu"]
HADRONS = {ID[k] for k in ("p", "alpha", "C12", "pi+", "pi-")}
LAMBDA = {ID["p"]: 1.0, ID["pi+"]: 1.5, ID["pi-"]: 1.5, ID["alpha"]: 0.6, ID["C12"]: 0.3}     # nuclear length relative to protons
NBINS = 120


@dataclass
class Setup:
    layers: list                       # (material key, thickness in cm), the beam enters the first one along +x
    beam: str = "p"
    energy: float = 150.0              # kinetic energy, MeV
    spread: float = 0.0                # relative energy spread of the beam (sigma)
    width: float = 0.0                 # beam radius (sigma), cm
    field_t: float = 0.0               # tesla, along z
    half: float = 0.0                  # half size across the beam, cm; 0 = chosen from the length
    cut: float = 0.05                  # electrons below this stop on the spot (MeV)
    knock: float = 0.2                 # knock-on electrons and photons above this are followed one by one (MeV)
    decays: bool = True
    nuclear: bool = True

    def edges(self):
        return np.concatenate([[0.0], np.cumsum([float(t) for _m, t in self.layers])])

    @property
    def length(self):
        return float(self.edges()[-1])

    @property
    def halfsize(self):
        return self.half or 0.35 * self.length

    def problems(self) -> list[str]:
        out = []
        if self.beam not in P or not self.layers:
            out.append("beam")
        if not (0 < self.energy <= 1e6):
            out.append("energy")
        if any(m not in M.MATERIALS or not 0 < float(t) <= 1e7 for m, t in self.layers):
            out.append("layers")
        if abs(self.field_t) > 50:
            out.append("field")
        return out


@dataclass
class Tally:
    n: int = 0
    e_in: float = 0.0
    deposited: float = 0.0
    escaped: float = 0.0
    lost: float = 0.0                  # neutrinos and neutrons
    q: float = 0.0                     # rest energy turned into kinetic energy (+) or back (-)
    depth: np.ndarray = field(default_factory=lambda: np.zeros(NBINS))
    layer: np.ndarray = field(default_factory=lambda: np.zeros(0))
    out: dict = field(default_factory=dict)          # particles that left behind the last layer, by key
    through: int = 0                   # primaries that left behind the last layer
    stops: list = field(default_factory=list)        # depth (cm) where primaries stopped
    made: dict = field(default_factory=dict)         # secondaries made, by key
    truncated: bool = False

    def balance(self) -> float:
        """Energy that is missing (MeV); zero up to rounding."""
        return self.e_in + self.q - self.deposited - self.escaped - self.lost

    def add(self, o: "Tally"):
        for k in ("n", "e_in", "deposited", "escaped", "lost", "q", "through"):
            setattr(self, k, getattr(self, k) + getattr(o, k))
        self.depth = self.depth + o.depth
        self.layer = o.layer.copy() if not len(self.layer) else self.layer + o.layer
        for a, b in ((self.out, o.out), (self.made, o.made)):
            for k, v in b.items():
                a[k] = a.get(k, 0) + v
        self.stops += o.stops
        self.truncated |= o.truncated


@dataclass
class Tracks:
    """Straight pieces of all tracks: start and end point (cm), start and end time (ns), particle id, event, energy left (MeV)."""
    a: np.ndarray
    b: np.ndarray
    t0: np.ndarray
    t1: np.ndarray
    pid: np.ndarray
    ev: np.ndarray
    dep: np.ndarray

    def __len__(self):
        return len(self.pid)


def _klein_nishina_sample(k, rng):
    """Scattered photon energy and cos(theta), by rejection from the Klein-Nishina formula."""
    n = len(k)
    a = k / ME
    eps0 = 1 / (1 + 2 * a)
    out = np.empty(n)
    todo = np.arange(n)
    while len(todo):
        e0, aa = eps0[todo], a[todo]
        a1, a2 = np.log(1 / e0), 0.5 * (1 - e0 ** 2)
        r = rng.random((3, len(todo)))
        eps = np.where(r[0] < a1 / (a1 + a2), np.exp(-a1 * r[1]), np.sqrt(e0 ** 2 + (1 - e0 ** 2) * r[1]))
        t = (1 - eps) / (aa * eps)
        ok = r[2] < 1 - eps * (t * (2 - t)) / (1 + eps ** 2)
        out[todo[ok]] = eps[ok]
        todo = todo[~ok]
    return out * k, 1 - (1 - out) / (a * out)


def _spectrum(lo, hi, rng, weight, top):
    """Values between lo and hi with density weight(v)/v^2, weight <= top."""
    out = np.empty(len(lo))
    todo = np.arange(len(lo))
    while len(todo):
        r = rng.random((2, len(todo)))
        v = 1 / (1 / lo[todo] - r[0] * (1 / lo[todo] - 1 / hi[todo]))
        ok = r[1] * top < weight(v, todo)
        out[todo[ok]] = v[ok]
        todo = todo[~ok]
    return out


def simulate(setup: Setup, n: int, rng=None, keep_tracks: bool = True, max_steps: int = 20000, max_particles: int = 200000,
             cancelled=None):
    """Shoot n particles; returns (Tally, Tracks or None)."""
    rng = rng or np.random.default_rng()
    edges, half = setup.edges(), setup.halfsize
    mats = [m for m, _t in setup.layers]
    rho = np.array([M.MATERIALS[m].rho for m in mats])
    x0cm = np.array([M.MATERIALS[m].x0 for m in mats]) / rho
    lamcm = np.array([M.MATERIALS[m].lam for m in mats]) / rho
    thick = np.diff(edges)
    ms_log = np.clip(1 + 0.038 * np.log(np.maximum(thick / x0cm, 1e-12)), 0.6, 1.4)       # Highland, for the whole layer
    zscreen = np.array([M.MATERIALS[m].z for m in mats])
    length = setup.length
    gas = rho.max() < 0.05
    cut, knock = (min(setup.cut, 0.01), min(setup.knock, 0.02)) if gas else (setup.cut, max(setup.knock, 1.5 * setup.cut))
    T = Tally(n=n, layer=np.zeros(len(mats)))

    pid = np.full(n, ID[setup.beam])
    e = np.maximum(setup.energy * (1 + setup.spread * rng.standard_normal(n)), 1e-3 * setup.energy)
    pos = np.zeros((n, 3))
    pos[:, 1:] = setup.width * rng.standard_normal((n, 2))
    dirs = np.tile([1.0, 0, 0], (n, 1))
    tm, ev, prim = np.zeros(n), np.arange(n), np.ones(n, bool)
    lay = np.zeros(n, int)
    T.e_in = float(e.sum())
    segs = []

    def deposit(x, de, li):
        T.deposited += float(de.sum())
        T.depth += np.bincount(np.clip((x / length * NBINS).astype(int), 0, NBINS - 1), de, NBINS)
        T.layer += np.bincount(li, de, len(mats))

    new = []

    def make(p, en, xyz, d, t, evt, li):
        """Queue secondaries; those below the cut leave their energy here."""
        en = np.maximum(en, 0.0)
        low = en < np.where(p == G, 0.01, cut)
        p = np.broadcast_to(p, en.shape)
        if low.any():
            deposit(xyz[low, 0], en[low], li[low])
            ps = low & (p == EP)
            if ps.any():
                annihilate(xyz[ps], t[ps], evt[ps], li[ps])
        k = ~low
        if k.any():
            new.append((p[k].copy(), en[k], xyz[k], d[k], t[k], evt[k], li[k]))
            for q in np.unique(p[k]):
                T.made[KEYS[q]] = T.made.get(KEYS[q], 0) + int((p[k] == q).sum())

    def annihilate(xyz, t, evt, li):
        d = isotropic(len(t), rng)
        T.q += 2 * ME * len(t)
        for s in (1, -1):
            new.append((np.full(len(t), G), np.full(len(t), ME), xyz, s * d, t, evt, li))
        T.made["gamma"] = T.made.get("gamma", 0) + 2 * len(t)

    def decay(p, en, xyz, d, t, evt, li):
        """Muon to electron (Michel spectrum), pion to muon; the neutrinos leave."""
        m = MASS[p]
        etot = en + m
        beta = d * np.sqrt(np.maximum(1 - (m / etot) ** 2, 0))[:, None]
        T.q += float(m.sum())
        for q in np.unique(p):
            s = p == q
            k = int(s.sum())
            if q in (MUM, MUP):
                top = MASS[q] / 2
                x = np.empty(0)
                while len(x) < k:                                    # x^2 (3 - 2x)
                    u = rng.random((2, 4 * k + 8))
                    x = np.concatenate([x, u[0][u[1] < u[0] ** 2 * (3 - 2 * u[0])]])
                ee = np.maximum(x[:k] * top, ME)
                child, mc = (EM if q == MUM else EP), ME
                pe = np.sqrt(ee ** 2 - ME ** 2)
                lab = boost(np.column_stack([ee, isotropic(k, rng) * pe[:, None]]), beta[s])
            else:
                child, mc = (MUM if q == PIM else MUP), MASS[MUM]
                par = np.column_stack([etot[s], d[s] * np.sqrt(np.maximum(etot[s] ** 2 - MASS[q] ** 2, 0))[:, None]])
                lab, _nu = two_body(par, mc, 0.0, rng)
            T.q -= mc * k
            T.lost += float((etot[s] - lab[:, 0]).sum())
            make(np.full(k, child), lab[:, 0] - mc, xyz[s], unit(lab[:, 1:]), t[s], evt[s], li[s])

    def star(p, en, xyz, d, t, evt, li, at_rest=False):
        """Nuclear interaction of one hadron (simplified, see the head of this file)."""
        if at_rest or en < 1000.0 * nucleons(KEYS[p]):
            deposit(xyz[None, 0], np.array([(0.3 if at_rest else 0.6) * en]), np.array([li]))
            T.lost += (0.7 if at_rest else 0.4) * en
            return
        mpi = MASS[PIP]
        k = 2 + int(rng.poisson(1.0 + 1.5 * np.log(en / 1000.0)))
        k = min(k, int(0.8 * en / (mpi + 50)))
        frac = rng.dirichlet(np.ones(k + 1))
        frac[0] = min(frac[0], 0.4)
        avail = 0.85 * en
        ee = avail * frac[1:] / frac[1:].sum() - mpi
        spare = float(en - avail)
        bad = ee <= 1.0
        ok = ee[~bad]
        spare += float((ee[bad] + mpi).sum())
        deposit(xyz[None, 0], np.array([0.5 * spare]), np.array([li]))
        T.lost += 0.5 * spare
        if not len(ok):
            return
        T.q -= mpi * len(ok)
        ptot = np.sqrt(ok * (ok + 2 * mpi))
        pt = np.minimum(rng.gamma(2, 175.0, len(ok)), 0.9 * ptot)
        dd = turn(np.repeat(d[None], len(ok), 0), np.sqrt(1 - (pt / ptot) ** 2), rng.uniform(0, 2 * np.pi, len(ok)))
        sort = rng.integers(0, 3, len(ok))
        for q, code in ((0, PIP), (1, PIM)):
            s = sort == q
            if s.any():
                j = int(s.sum())
                make(np.full(j, code), ok[s], np.repeat(xyz[None], j, 0), dd[s], np.full(j, t), np.full(j, evt), np.full(j, li))
        s = sort == 2                                                      # neutral pions decay at once into two photons
        if s.any():
            j = int(s.sum())
            T.q += mpi * j
            g1, g2 = two_body(np.column_stack([ok[s] + mpi, dd[s] * ptot[s][:, None]]), 0.0, 0.0, rng)
            for g in (g1, g2):
                make(np.full(j, G), g[:, 0], np.repeat(xyz[None], j, 0), unit(g[:, 1:]), np.full(j, t), np.full(j, evt), np.full(j, li))

    for it in range(max_steps):
        if not len(pid):
            break
        if cancelled is not None and it % 20 == 0 and cancelled():
            break
        n_now = len(pid)
        new.clear()
        m, q = MASS[pid], CHARGE[pid]
        isg = pid == G
        ise = (pid == EM) | (pid == EP)
        r = rho[lay]
        # --- what can happen per cm
        sig = np.zeros((5, n_now))                    # photon: pe, compton, pair | charged: knock-on, brems, nuclear, decay
        loss = np.zeros(n_now)
        beta, gam, mom = np.ones(n_now), np.ones(n_now), e.copy()
        ch = ~isg
        beta[ch], gam[ch], mom[ch] = beta_gamma(e[ch], m[ch])
        tmax = np.zeros(n_now)
        for li in np.unique(lay):
            here = lay == li
            s = here & isg
            if s.any():
                sig[0, s], sig[1, s], sig[2, s] = (v * rho[li] for v in M.photon_mu(e[s], mats[li]))
            s = here & ise
            if s.any():
                loss[s] = M.electron_loss(e[s], mats[li], knock) * rho[li]
                kc = np.maximum(knock, 0.01 * e[s])
                y = np.minimum(kc / e[s], 1.0)
                br = M.brems_factor(e[s], zscreen[li]) / x0cm[li]
                loss[s] += br * e[s] * (4 / 3 * y - 2 / 3 * y ** 2 + y ** 3 / 3)
                sig[1, s] = br * (4 / 3 * (-np.log(y) - 1 + y) + 0.5 * (1 - y * y))
                hi = e[s] / 2
                et = e[s] + ME
                g2 = gam[s] ** 2
                integ = 1 / knock - 1 / np.maximum(e[s] - knock, 1e-9) + (e[s] ** 2 / et ** 2) / e[s] ** 2 * (hi - knock) \
                    - (2 * gam[s] - 1) / g2 / e[s] * np.log(np.maximum(e[s] - knock, 1e-9) / knock)
                sig[0, s] = np.where(hi > knock, M.K2 * M.MATERIALS[mats[li]].za * rho[li] / beta[s] ** 2 * np.maximum(integ, 0), 0.0)
            for code in np.unique(pid[here & ch & ~ise]):
                s = here & (pid == code)
                key = KEYS[code]
                loss[s] = M.heavy_loss(e[s], key, mats[li], knock) * rho[li]
                tmax[s] = M.heavy_tmax(e[s], MASS[code])
                f = M.K2 * M.MATERIALS[mats[li]].za * rho[li] * CHARGE[code] ** 2 / beta[s] ** 2
                tt = tmax[s]
                sig[0, s] = np.where(tt > knock, f * np.maximum(1 / knock - 1 / tt - beta[s] ** 2 / tt * np.log(np.maximum(tt, 1e-12) / knock), 0), 0)
                if setup.nuclear and code in HADRONS:
                    sig[2, s] = np.where(e[s] > 10.0 * nucleons(key), 1 / (LAMBDA[code] * lamcm[li]), 0.0)
        if setup.decays:
            s = TAU[pid] > 0
            sig[3, s] = m[s] / (np.maximum(mom[s], 1e-9) * C * TAU[pid[s]])
        tot = sig.sum(0)
        with np.errstate(divide="ignore", over="ignore"):
            s_int = -np.log(rng.random(n_now)) / np.maximum(tot, 1e-300)
            # --- how far: interaction, 5 % energy loss, next layer, curvature, a fiftieth of the target
            s_loss = np.where(ch, np.maximum(0.05 * e, 0.2 * cut) / np.maximum(loss, 1e-300), np.inf)
            dx = dirs[:, 0]
            wall = np.where(dx > 0, (edges[lay + 1] - pos[:, 0]) / np.maximum(dx, 1e-12),
                            np.where(dx < 0, (edges[lay] - pos[:, 0]) / np.minimum(dx, -1e-12), np.inf))
            side = np.min(np.where(dirs[:, 1:] > 0, half - pos[:, 1:], half + pos[:, 1:]) / np.maximum(np.abs(dirs[:, 1:]), 1e-12), axis=1)
        wall, side = np.maximum(wall, 0) + 1e-9 * length, np.maximum(side, 0) + 1e-9 * length
        bend = np.zeros(n_now)
        if setup.field_t:
            bend[ch] = -0.299792458 * q[ch] * setup.field_t / np.maximum(mom[ch], 1e-9) * 10.0      # rad per cm: 0.3 B[T]/p[GeV] per m
            bend[ch] = np.clip(bend[ch], -1e6, 1e6)
        s_max = np.where(ch, np.minimum(length / 50, 0.1 / np.maximum(np.abs(bend), 1e-12)), np.inf)
        step = np.minimum.reduce([s_int, s_loss, wall, side, s_max])
        hit = step >= s_int
        # --- move
        d_old = dirs
        if setup.field_t:
            half_turn = 0.5 * bend * step
            mid = dirs.copy()
            c_, s_ = np.cos(half_turn), np.sin(half_turn)
            mid[:, 0], mid[:, 1] = c_ * dirs[:, 0] - s_ * dirs[:, 1], s_ * dirs[:, 0] + c_ * dirs[:, 1]
            end = dirs.copy()
            c_, s_ = np.cos(2 * half_turn), np.sin(2 * half_turn)
            end[:, 0], end[:, 1] = c_ * dirs[:, 0] - s_ * dirs[:, 1], s_ * dirs[:, 0] + c_ * dirs[:, 1]
            d_old, dirs = mid, end
        a = pos
        pos = pos + d_old * step[:, None]
        # --- energy loss with straggling (Bohr, knocks below the cut), corrected to the middle of the step
        de = np.zeros(n_now)
        if ch.any():
            first = loss * step
            frac = np.clip(first / np.maximum(e, 1e-12), 0, 0.5)
            e_mid = e * (1 - 0.5 * frac)
            for li in np.unique(lay[ch]):
                for code in np.unique(pid[ch & (lay == li)]):
                    s = (lay == li) & (pid == code) & (frac > 0.002)
                    if s.any() and code not in (EM, EP):
                        first[s] = M.heavy_loss(e_mid[s], KEYS[code], mats[li], knock) * rho[li] * step[s]
            top = np.where(ise, np.minimum(knock, e / 2), np.minimum(knock, tmax))
            za = np.array([M.MATERIALS[k].za for k in mats])[lay]
            var = M.K2 * za * r * q ** 2 / beta ** 2 * step * top * (1 - 0.5 * beta ** 2)
            sg = np.sqrt(np.maximum(var, 0))
            noise = sg * rng.standard_normal(n_now)
            wide = sg > 0.5 * first                                  # few collisions: a gamma distribution stays positive
            if wide.any():
                k_ = (first[wide] / np.maximum(sg[wide], 1e-300)) ** 2
                noise[wide] = rng.gamma(np.maximum(k_, 1e-6)) * sg[wide] ** 2 / np.maximum(first[wide], 1e-300) - first[wide]
            de = np.where(ch, np.clip(first + noise, 0, e), 0.0)
            where = a[:, 0] + rng.random(n_now) * (pos[:, 0] - a[:, 0])         # anywhere along the step
            deposit(where[ch], de[ch], lay[ch])
        t_end = tm + step / (np.maximum(beta, 1e-6) * C)
        if keep_tracks:
            segs.append((a.astype(np.float32), pos.astype(np.float32), tm.astype(np.float64), t_end.astype(np.float64), pid.copy(), ev.copy(), de.astype(np.float32)))
        tm = t_end
        e = e - de
        # --- multiple scattering
        s = ch & (e > 0)
        if s.any():
            th0 = 13.6 / np.maximum(beta[s] * mom[s], 1e-9) * np.abs(q[s]) * np.sqrt(step[s] / x0cm[lay[s]]) * ms_log[lay[s]]
            th = np.minimum(np.minimum(th0, 1.0) * np.sqrt(-2 * np.log(rng.random(int(s.sum())))), np.pi)
            dirs = dirs.copy()
            dirs[s] = turn(dirs[s], np.cos(th), rng.uniform(0, 2 * np.pi, int(s.sum())))
        alive = np.ones(n_now, bool)
        # --- interactions
        idx = np.nonzero(hit & (e > 0))[0]
        if len(idx):
            cum = np.cumsum(sig[:, idx], 0) / tot[idx]
            what = (rng.random(len(idx)) > cum).sum(0)
            g = idx[isg[idx]]
            wg = what[isg[idx]]
            s = g[wg == 0]
            if len(s):                                                # photoelectric effect
                make(np.full(len(s), EM), e[s], pos[s], dirs[s], tm[s], ev[s], lay[s])
                alive[s] = False
            s = g[wg == 1]
            if len(s):                                                # Compton
                k1, ct = _klein_nishina_sample(e[s], rng)
                d1 = turn(dirs[s], np.clip(ct, -1, 1), rng.uniform(0, 2 * np.pi, len(s)))
                make(np.full(len(s), EM), e[s] - k1, pos[s], unit(dirs[s] * e[s][:, None] - d1 * k1[:, None]), tm[s], ev[s], lay[s])
                e[s] = k1
                dirs = dirs.copy()
                dirs[s] = d1
            s = g[wg >= 2]
            if len(s):                                                # pair production
                avail = e[s] - 2 * ME
                x = rng.random(len(s))
                bad = rng.random(len(s)) > 1 - 4 / 3 * x * (1 - x)
                while bad.any():
                    x[bad] = rng.random(int(bad.sum()))
                    b2 = np.zeros_like(bad)
                    b2[bad] = rng.random(int(bad.sum())) > 1 - 4 / 3 * x[bad] * (1 - x[bad])
                    bad = b2
                T.q -= 2 * ME * len(s)
                f = rng.uniform(0, 2 * np.pi, len(s))
                th = np.minimum(ME / e[s] * np.sqrt(-2 * np.log(rng.random(len(s)))), 1.5)
                for code, share, ph in ((EM, x, f), (EP, 1 - x, f + np.pi)):
                    make(np.full(len(s), code), avail * share, pos[s], turn(dirs[s], np.cos(th), ph), tm[s], ev[s], lay[s])
                alive[s] = False
            c = idx[~isg[idx]]
            wc = what[~isg[idx]]
            s = c[wc == 0]
            s = s[e[s] > 2.0 * knock]
            if len(s):                                                # knock-on electron
                el = ise[s]
                hi = np.where(el, e[s] / 2, np.minimum(tmax[s], e[s]))
                good = hi > knock
                s, el, hi = s[good], el[good], hi[good]
                if len(s):
                    es, gs, bs, tmx = e[s], gam[s], beta[s], np.maximum(tmax[s], 1e-9)

                    def w(v, i):
                        mol = 1 + (v / (es[i] - v)) ** 2 + (v / (es[i] + ME)) ** 2 - (2 * gs[i] - 1) / gs[i] ** 2 * v / (es[i] - v)
                        return np.where(el[i], mol, 1 - bs[i] ** 2 * np.minimum(v / tmx[i], 1))
                    tk = _spectrum(np.full(len(s), knock), hi, rng, w, 2.3)
                    pk = np.sqrt(tk * (tk + 2 * ME))
                    ct = np.clip(tk * (es + m[s] + ME) / (pk * np.sqrt(es * (es + 2 * m[s]))), -1, 1)
                    dk = turn(dirs[s], ct, rng.uniform(0, 2 * np.pi, len(s)))
                    make(np.full(len(s), EM), tk, pos[s], dk, tm[s], ev[s], lay[s])
                    ps = np.sqrt(es * (es + 2 * m[s]))
                    dirs = dirs.copy()
                    dirs[s] = unit(dirs[s] * ps[:, None] - dk * pk[:, None])
                    e[s] = es - tk
            s = c[(wc == 1)]
            s = s[ise[s]]
            if len(s):                                                # bremsstrahlung photon
                kc = np.maximum(knock, 0.01 * e[s])
                good = e[s] > kc
                s, kc = s[good], kc[good]
                if len(s):
                    kk = np.empty(len(s))
                    todo = np.arange(len(s))
                    while len(todo):
                        r2 = rng.random((2, len(todo)))
                        kk[todo] = kc[todo] * (e[s[todo]] / kc[todo]) ** r2[0]
                        y = kk[todo] / e[s[todo]]
                        todo = todo[r2[1] * 4 / 3 > 4 / 3 - 4 / 3 * y + y * y]
                    th = np.minimum(ME / (e[s] + ME) * np.sqrt(-2 * np.log(rng.random(len(s)))), 1.5)
                    make(np.full(len(s), G), kk, pos[s], turn(dirs[s], np.cos(th), rng.uniform(0, 2 * np.pi, len(s))), tm[s], ev[s], lay[s])
                    e[s] -= kk
            for i in c[(wc == 2)]:
                star(pid[i], float(e[i]), pos[i], dirs[i], float(tm[i]), int(ev[i]), int(lay[i]))
                alive[i] = False
            s = c[wc >= 3]
            if len(s):
                decay(pid[s], e[s], pos[s], dirs[s], tm[s], ev[s], lay[s])
                alive[s] = False
        # --- who stops here
        floor = np.where(isg, 0.01, np.where(ise, cut, np.where((pid == ID["alpha"]) | (pid == ID["C12"]), 0.05 * m / 938.272, 0.1)))
        s = np.nonzero(alive & (e <= floor))[0]
        if len(s):
            deposit(pos[s, 0], e[s], lay[s])
            e[s] = 0
            alive[s] = False
            T.stops += pos[s[prim[s]], 0].tolist()
            k = s[pid[s] == EP]
            if len(k):
                annihilate(pos[k], tm[k], ev[k], lay[k])
            if setup.decays:
                k = s[(pid[s] == MUM) | (pid[s] == MUP) | (pid[s] == PIP)]
                if len(k):
                    decay(pid[k], np.zeros(len(k)), pos[k], dirs[k], tm[k] + rng.exponential(TAU[pid[k]]), ev[k], lay[k])
                for i in s[pid[s] == PIM]:                              # a stopped negative pion is captured by a nucleus
                    T.q += MASS[PIM]
                    star(PIM, MASS[PIM], pos[i], dirs[i], float(tm[i]), int(ev[i]), int(lay[i]), at_rest=True)
        # --- who leaves
        lay = np.where(alive & (step >= wall), lay + np.where(dirs[:, 0] > 0, 1, -1), lay) if not setup.field_t else \
            np.where(alive, np.searchsorted(edges, pos[:, 0], side="right") - 1, lay)
        if not setup.field_t:                                          # scattering at the wall: the position decides
            lay = np.where(alive & (step >= wall), np.searchsorted(edges, pos[:, 0], side="right") - 1, lay)
        gone = alive & ((lay < 0) | (lay >= len(mats)) | (np.abs(pos[:, 1:]) >= half).any(1))
        if gone.any():
            T.escaped += float(e[gone].sum())
            back = gone & (pos[:, 0] >= length)
            for code in np.unique(pid[back]):
                T.out[KEYS[code]] = T.out.get(KEYS[code], 0) + int((pid[back] == code).sum())
            T.through += int((back & prim).sum())
            alive &= ~gone                                             # (a positron's rest energy leaves with it, not counted)
        # --- next generation
        parts = [(pid[alive], e[alive], pos[alive], dirs[alive], tm[alive], ev[alive], lay[alive])] + new
        prim = np.concatenate([prim[alive]] + [np.zeros(len(x[0]), bool) for x in new])
        pid, e, pos, dirs, tm, ev, lay = (np.concatenate([x[i] for x in parts]) for i in range(7))
        lay = np.clip(lay, 0, len(mats) - 1)
        if len(pid) > max_particles:                                   # too many to follow: the rest stops here, and it is said
            T.truncated = True
            deposit(pos[max_particles:, 0], e[max_particles:], lay[max_particles:])
            pid, e, pos, dirs, tm, ev, lay, prim = (v[:max_particles] for v in (pid, e, pos, dirs, tm, ev, lay, prim))
    if len(pid):
        T.truncated = True
        T.escaped += float(e.sum())
    if not keep_tracks or not segs:
        return T, None
    return T, Tracks(*(np.concatenate([s[i] for s in segs]) for i in range(7)))


PRESETS = {
    "bragg": Setup([("water", 20.0)], "p", 150.0),
    "carbon": Setup([("water", 20.0)], "C12", 3400.0),
    "shower": Setup([("pb", 12.0)], "e-", 5000.0, cut=0.5, knock=2.0),
    "calorimeter": Setup([("pb", 0.5), ("plastic", 1.0)] * 16, "gamma", 3000.0, cut=0.5, knock=2.0),
    "cloud": Setup([("air", 6.0)], "alpha", 5.486),
    "muon": Setup([("plastic", 30.0)], "mu+", 60.0, field_t=0.5),
    "curl": Setup([("air", 40.0)], "e-", 20.0, field_t=0.4, half=20.0),
    "gammas": Setup([("pb", 2.0)], "gamma", 0.662),
    "pions": Setup([("fe", 80.0)], "pi+", 20000.0, cut=0.5, knock=5.0),
}
