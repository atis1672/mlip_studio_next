"""Simple kinetic Monte Carlo from NEB barriers (plan stage 10b).

One tracer hops between site types; each hop ("event") has a barrier Ea from a NEB calculation, an attempt frequency nu
and a displacement. The rate is harmonic transition-state theory, k = nu exp(-Ea / kB T). The simulation is
rejection-free (Bortz, Kalos & Lebowitz 1975; Gillespie 1977): from the current site the total rate R is summed, the
clock moves by -ln(u)/R and one event is chosen with probability k/R. Many independent walkers give the tracer
diffusion coefficient D = <dr^2> / (2 d <t>) with a jackknife error bar over the walkers (every walker makes the same
number of hops, so the averages of dr^2 and t are taken separately: the mean of dr^2 / t is far too large when a rare
deep trap makes the times very unequal), the time fraction spent
on each site type and, over several temperatures, an Arrhenius fit (effective barrier and D0).

A displacement is either a vector (x, y, z in A; the D tensor then follows the geometry, also when the path has
correlations between steps) or a length with "isotropic" direction (a random direction on the sphere each hop; for
several equivalent directions give the multiplicity m, the rate is then m k).

Honest limits, written into the report:
* one tracer in an empty network (dilute limit): no interactions, no site blocking, no correlation factor from
  vacancies or other walkers;
* nu is not computed: 10 THz is a usual guess; with the frequencies of the initial and transition states
  (Vineyard) it can be entered per event;
* rates are only as good as the barriers: a 0.05 eV error in Ea changes k by about a factor 2 at 300 K;
* the network is what you enter: a missing path (for example a faster one nobody computed) is not found.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, asdict, field
from pathlib import Path

import numpy as np
from services.i18n.decimals import shown

KB_EV = 8.617333262e-5          # eV / K


@dataclass
class Event:
    from_site: str
    to_site: str
    barrier_ev: float
    prefactor_thz: float = 10.0
    vector: tuple | None = None       # (dx, dy, dz) in A; None -> isotropic with ``length``
    length_a: float = 0.0
    multiplicity: int = 1
    label: str = ""

    def validate(self) -> None:
        if not self.from_site or not self.to_site:
            raise ValueError("every event needs a start and an end site")
        if not math.isfinite(self.barrier_ev) or self.barrier_ev < 0:
            raise ValueError(f"barrier must be zero or positive ({self.label or self.from_site + '->' + self.to_site})")
        if not self.prefactor_thz > 0:
            raise ValueError("the attempt frequency must be positive")
        if int(self.multiplicity) < 1:
            raise ValueError("multiplicity must be at least 1")
        if self.vector is not None:
            if len(self.vector) != 3:
                raise ValueError("a displacement vector has three numbers")
            if int(self.multiplicity) != 1:
                raise ValueError("an explicit vector stands for one hop: list each direction as its own event (multiplicity 1)")
        elif not self.length_a >= 0:
            raise ValueError("hop length must be zero or positive")

    def rate(self, temperature_k: float) -> float:
        """k = m nu exp(-Ea / kB T), in 1/s."""
        return int(self.multiplicity) * self.prefactor_thz * 1e12 * math.exp(-self.barrier_ev / (KB_EV * float(temperature_k)))

    def hop_length(self) -> float:
        return float(np.linalg.norm(self.vector)) if self.vector is not None else float(self.length_a)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["vector"] = list(self.vector) if self.vector is not None else None
        return d


def events_from_dicts(rows: list[dict]) -> list[Event]:
    out = []
    for r in rows:
        v = r.get("vector")
        out.append(Event(str(r["from_site"]), str(r["to_site"]), float(r["barrier_ev"]), float(r.get("prefactor_thz", 10.0)),
                         tuple(float(x) for x in v) if v is not None else None, float(r.get("length_a", 0.0)),
                         int(r.get("multiplicity", 1)), str(r.get("label", ""))))
    return out


def _network(events: list[Event]):
    sites = []
    for e in events:
        for s in (e.from_site, e.to_site):
            if s not in sites:
                sites.append(s)
    return sites


def stationary(events: list[Event], temperature_k: float) -> dict:
    """Time fractions of the site types from the rate matrix (pi Q = 0). Exact for the Markov chain of site types."""
    sites = _network(events)
    n = len(sites)
    Q = np.zeros((n, n))
    for e in events:
        i, j = sites.index(e.from_site), sites.index(e.to_site)
        if i != j:
            Q[i, j] += e.rate(temperature_k)
    Q -= np.diag(Q.sum(1))
    A = np.vstack([Q.T, np.ones(n)])
    b = np.zeros(n + 1)
    b[-1] = 1.0
    pi, *_ = np.linalg.lstsq(A, b, rcond=None)
    pi = np.clip(pi, 0.0, None)
    return dict(zip(sites, (pi / pi.sum()).tolist()))


def uncorrelated_d(events: list[Event], temperature_k: float, dim: int = 3) -> dict:
    """D from the rates alone, D = 1/(2d) sum_i pi_i sum_e k_e l_e^2 (m2/s). Exact when no site has a net mean
    displacement (isotropic hops, or a symmetric set of vectors); otherwise the hops are correlated and only the
    simulation is right. ``exact`` says which case it is."""
    pi = stationary(events, temperature_k)
    s = 0.0
    drift = {k: np.zeros(3) for k in pi}
    for e in events:
        k = e.rate(temperature_k)
        s += pi[e.from_site] * k * (e.hop_length() * 1e-10) ** 2
        if e.vector is not None:
            drift[e.from_site] += k * np.asarray(e.vector, float)
    tot = {k: sum(e.rate(temperature_k) for e in events if e.from_site == k) for k in pi}
    exact = all(np.linalg.norm(drift[k]) <= 1e-9 * max(tot[k], 1e-300) * max((e.hop_length() for e in events), default=1.0) for k in pi)
    return {"d_m2_s": s / (2 * dim), "exact": bool(exact)}


def drift_velocity(events: list[Event], temperature_k: float) -> float:
    """Net velocity (m/s) of the tracer from the rates. In equilibrium it is zero; anything else means the barriers entered
    do not belong to one energy landscape (a hop without its reverse hop, or barriers that break detailed balance)."""
    pi = stationary(events, temperature_k)
    v, scale = np.zeros(3), 0.0
    for e in events:
        if e.vector is not None:
            q = pi[e.from_site] * e.rate(temperature_k)
            v += q * np.asarray(e.vector, float)
            scale += q * e.hop_length()
    s = float(np.linalg.norm(v))
    return s * 1e-10 if s > 1e-6 * max(scale, 1e-300) else 0.0


def _random_unit(rng, n):
    v = rng.normal(size=(n, 3))
    return v / np.linalg.norm(v, axis=1)[:, None]


def simulate(events: list[Event], temperature_k: float, n_walkers: int = 200, n_hops: int = 2000, seed: int = 0,
             start_site: str | None = None, dim: int = 3) -> dict:
    """Run ``n_walkers`` independent tracers for ``n_hops`` hops each. Returns D (m2/s, isotropic average and the
    diagonal of the tensor) with the standard error over walkers, time fractions per site, mean waiting time and the
    simulated time."""
    for e in events:
        e.validate()
    if not events:
        raise ValueError("no events")
    if n_walkers < 2 or n_hops < 1:
        raise ValueError("at least 2 walkers and 1 hop")
    sites = _network(events)
    T = float(temperature_k)
    out_of = {s: [e for e in events if e.from_site == s] for s in sites}
    dead = [s for s in sites if not out_of[s]]
    rng = np.random.default_rng(seed)
    tables = {}
    for s in sites:
        ev = out_of[s]
        if not ev:
            continue
        k = np.array([e.rate(T) for e in ev])
        tables[s] = (ev, k, k.sum(), np.cumsum(k) / k.sum())
    start = start_site if start_site in sites else (events[0].from_site)
    t_walk = np.zeros(n_walkers)
    r_walk = np.zeros((n_walkers, 3))
    t_site = {s: 0.0 for s in sites}
    n_trapped = 0
    for w in range(n_walkers):
        s, t, r = start, 0.0, np.zeros(3)
        u_dt = rng.random(n_hops)
        u_ev = rng.random(n_hops)
        dirs = _random_unit(rng, n_hops)
        for h in range(n_hops):
            if s not in tables:
                n_trapped += 1
                break
            ev, k, R, cum = tables[s]
            dt = -math.log(1.0 - u_dt[h]) / R
            t += dt
            t_site[s] += dt
            j = int(np.searchsorted(cum, u_ev[h], side="right"))
            j = min(j, len(ev) - 1)
            e = ev[j]
            r = r + (np.asarray(e.vector, float) if e.vector is not None else e.length_a * dirs[h])
            s = e.to_site
        t_walk[w] = t
        r_walk[w] = r
    ok = t_walk > 0
    r2 = (r_walk[ok] * 1e-10) ** 2                       # m2, per component
    tt = t_walk[ok]
    n_ok = int(ok.sum())

    def ratio(x):
        """sum x / (2 sum t) and its jackknife error over walkers."""
        if n_ok < 2:
            return None, None
        full = float(x.sum() / (2.0 * tt.sum()))
        jk = (x.sum() - x) / (2.0 * (tt.sum() - tt))
        return full, float(np.sqrt((n_ok - 1) / n_ok * ((jk - jk.mean()) ** 2).sum()))
    d_iso, d_err = ratio(r2.sum(1) / dim)
    comp = [ratio(r2[:, i]) for i in range(3)]
    tot = sum(t_site.values())
    unc = uncorrelated_d(events, T, dim)
    return {
        "temperature_k": T, "n_walkers": n_walkers, "n_hops": n_hops, "seed": seed, "start_site": start,
        "d_m2_s": d_iso, "d_err_m2_s": d_err, "d_cm2_s": d_iso * 1e4 if d_iso is not None else None,
        "d_tensor_diag_m2_s": [x[0] for x in comp] if d_iso is not None else None,
        "d_tensor_err_m2_s": [x[1] for x in comp] if d_iso is not None else None,
        "drift_m_s": drift_velocity(events, T),
        "time_fraction": {s: float(t_site[s] / tot) if tot > 0 else 0.0 for s in sites},
        "time_fraction_exact": stationary(events, T),
        "mean_wait_s": float(tot / max(n_walkers * n_hops, 1)),
        "simulated_time_s": float(tt.mean()) if n_ok else 0.0,
        "rates_s": {(e.label or f"{e.from_site}->{e.to_site}#{i + 1}"): e.rate(T) for i, e in enumerate(events)},
        "d_uncorrelated_m2_s": unc["d_m2_s"], "uncorrelated_exact": unc["exact"],
        "dead_ends": dead, "n_trapped": n_trapped,
    }


def arrhenius(temps, d_values, d_errors=None) -> dict:
    """Fit ln D = ln D0 - Ea / (kB T) (weighted by the error bars when given). Returns Ea (eV) and D0 (m2/s) with
    standard errors."""
    T = np.asarray(temps, float)
    D = np.asarray(d_values, float)
    ok = (D > 0) & np.isfinite(D)
    if ok.sum() < 2:
        return {"ea_ev": None, "d0_m2_s": None}
    x = 1.0 / (KB_EV * T[ok])
    y = np.log(D[ok])
    if d_errors is not None:
        sy = np.asarray(d_errors, float)[ok] / D[ok]
        wgt = 1.0 / np.maximum(sy, 1e-12) ** 2
    else:
        wgt = np.ones_like(y)
    W = np.diag(wgt)
    X = np.vstack([np.ones_like(x), -x]).T
    cov = np.linalg.pinv(X.T @ W @ X)
    beta = cov @ X.T @ W @ y
    res = {"ea_ev": float(beta[1]), "d0_m2_s": float(math.exp(beta[0]))}
    if ok.sum() > 2 or d_errors is not None:
        if d_errors is None:
            dof = max(int(ok.sum()) - 2, 1)
            s2 = float(((y - X @ beta) ** 2).sum() / dof)
            cov = cov * s2
        res["ea_err_ev"] = float(math.sqrt(max(cov[1, 1], 0.0)))
        res["d0_rel_err"] = float(math.sqrt(max(cov[0, 0], 0.0)))
    return res


def run(events: list[Event], temperatures, n_walkers=200, n_hops=2000, seed=0, start_site=None) -> dict:
    """KMC at every temperature plus the Arrhenius fit."""
    pts = [simulate(events, T, n_walkers, n_hops, seed + i, start_site) for i, T in enumerate(temperatures)]
    fit = arrhenius([p["temperature_k"] for p in pts], [p["d_m2_s"] or 0.0 for p in pts], [p["d_err_m2_s"] or 0.0 for p in pts]) \
        if len(pts) >= 2 else {}
    return {"events": [e.to_dict() for e in events], "points": pts, "arrhenius": fit}


# ---- events from a Workbench run (NEB steps in results.json) -----------------------------------------------------------
def _hop_vector(images_path: Path):
    from ase.io import read

    ims = read(str(images_path), index=":")
    if len(ims) < 2:
        return None, None
    a0, a1 = ims[0], ims[-1]
    d = a1.positions - a0.positions
    if a0.pbc.any() and a0.cell.rank == 3:
        fr = d @ np.linalg.inv(a0.cell.array)
        fr -= np.round(fr)
        d = fr @ a0.cell.array
    i = int(np.argmax(np.linalg.norm(d, axis=1)))
    return d[i], f"{a0[i].symbol}{i + 1}"


def events_from_results(results_json: str | Path, site_a: str = "A", site_b: str = "B", prefactor_thz: float = 10.0,
                        isotropic: bool = True) -> list[dict]:
    """Forward and backward events for every NEB step of a Workbench run. The hop vector is the displacement of the atom
    that moves most between the first and the last image (minimum image). With ``isotropic`` the length is kept and the
    direction is random (the usual choice for one computed path in a crystal with several equivalent directions)."""
    p = Path(results_json)
    data = json.loads(p.read_text(encoding="utf-8"))
    rows = []
    for s in data.get("structures", []):
        name = Path(str(s.get("structure_path", s.get("name", "structure")))).stem
        for k, st in enumerate(s.get("steps", [])):
            if st.get("id") != "neb" or st.get("status") != "ok":
                continue
            r = st.get("results") or {}
            vec, atom = None, ""
            for f in st.get("files", []) or []:
                fp = Path(f)
                if not fp.exists():
                    fp = p.parent / Path(f).name
                if fp.name == "neb_images.extxyz" and fp.exists():
                    vec, atom = _hop_vector(fp)
                    break
            if vec is None:
                cand = list(p.parent.rglob(f"{k + 1:02d}_neb/neb_images.extxyz"))
                if cand:
                    vec, atom = _hop_vector(cand[0])
            if vec is None:
                continue
            same = site_a == site_b
            for fwd in (True, False):
                ea = r.get("barrier_forward_ev") if fwd else r.get("barrier_backward_ev")
                if ea is None:
                    continue
                v = vec if fwd else -vec
                rows.append({"from_site": site_a if fwd else site_b, "to_site": site_b if fwd else site_a, "barrier_ev": float(ea),
                             "prefactor_thz": float(prefactor_thz),
                             "vector": None if isotropic else [round(float(x), 4) for x in v],
                             "length_a": round(float(np.linalg.norm(vec)), 4), "multiplicity": 1,
                             "label": f"{name} {atom} {'→' if fwd else '←'}" + (" (same site)" if same else "")})
    return rows


def report_lines(res: dict, tr: bool) -> list[str]:
    out = []
    fit = res.get("arrhenius") or {}
    for p in res["points"]:
        d, de = p["d_m2_s"], p["d_err_m2_s"]
        out.append((f"T = {p['temperature_k']:g} K: D = {d * 1e4:.3e} ± {de * 1e4:.1e} cm²/s ({p['n_walkers']} yürüyücü × {p['n_hops']} sıçrama; "
                    f"benzetilen süre {p['simulated_time_s']:.3e} s); oranlardan (ilişkisiz) {p['d_uncorrelated_m2_s'] * 1e4:.3e} cm²/s"
                    if tr else
                    f"T = {p['temperature_k']:g} K: D = {d * 1e4:.3e} ± {de * 1e4:.1e} cm²/s ({p['n_walkers']} walkers × {p['n_hops']} hops; "
                    f"simulated time {p['simulated_time_s']:.3e} s); from the rates (uncorrelated) {p['d_uncorrelated_m2_s'] * 1e4:.3e} cm²/s"))
        fr = ", ".join(f"{k} {v:.3f} ({p['time_fraction_exact'][k]:.3f})" for k, v in p["time_fraction"].items())
        out.append(("   site time fractions, simulated (exact): " if not tr else "   yerlerde geçen süre oranı, benzetim (kesin): ") + fr)
        if p["dead_ends"]:
            out.append((f"   Çıkışı olmayan yer: {', '.join(p['dead_ends'])}; yürüyücü orada kalır, D anlamsız." if tr else
                        f"   Site with no way out: {', '.join(p['dead_ends'])}; walkers stay there, D is meaningless."))
        if p.get("drift_m_s"):
            out.append(("   UYARI: iz parçacık bir yöne sürükleniyor. Girilen bariyerler ayrıntılı dengeyi sağlamıyor (geri sıçraması eksik ya da "
                        "bariyeri tutarsız bir yol var); D anlamsız." if tr else
                        "   WARNING: the tracer drifts in one direction. The barriers entered break detailed balance (a hop without its reverse, or "
                        "an inconsistent barrier); D is meaningless."))
        off = max((abs(v - p["time_fraction_exact"][k]) for k, v in p["time_fraction"].items()), default=0.0)
        if off > 0.05 and not p["dead_ends"]:
            out.append(("   UYARI: yerlerde geçen süre kesin değerden uzak: seyrek bir yere yeterince uğranmadı. Sıçrama sayısını artırın." if tr else
                        "   WARNING: the time fractions are far from the exact ones: a rare site was not visited often enough. Use more hops."))
        if not p["uncorrelated_exact"]:
            out.append(("   Yollar arasında ilişki var (yerlerde net ortalama yer değiştirme sıfır değil): doğru D benzetimdekidir." if tr else
                        "   Hops are correlated (a site has a net mean displacement): the simulated D is the right one."))
    if fit.get("ea_ev") is not None:
        e = fit.get("ea_err_ev")
        out.append((f"Arrhenius: Ea(etkin) = {fit['ea_ev']:.3f}" + (f" ± {e:.3f}" if e is not None else "") + f" eV, D0 = {fit['d0_m2_s'] * 1e4:.3e} cm²/s"
                    if tr else
                    f"Arrhenius: Ea(effective) = {fit['ea_ev']:.3f}" + (f" ± {e:.3f}" if e is not None else "") + f" eV, D0 = {fit['d0_m2_s'] * 1e4:.3e} cm²/s"))
    out.append(("Sınırlar: boş ağda tek iz parçacık (seyreltik sınır; etkileşim, yer kapama, boşluk ilişki çarpanı yok); ν hesaplanmadı "
                "(girilen değer, varsayılan 10 THz); 0,05 eV bariyer hatası 300 K'de oranı yaklaşık 2 kat değiştirir; ağda olmayan yol bulunmaz."
                if tr else
                "Limits: one tracer in an empty network (dilute limit; no interactions, no site blocking, no vacancy correlation factor); nu "
                "not computed (value entered, 10 THz by default); a 0.05 eV barrier error changes the rate by about 2x at 300 K; paths not "
                "in the network are not found."))
    return [shown(x, "tr" if tr else "en") for x in out]


def write_csv(res: dict, path: str | Path) -> Path:
    path = Path(path)
    lines = ["T_K,D_m2_s,D_err_m2_s,D_cm2_s,Dxx_m2_s,Dyy_m2_s,Dzz_m2_s,D_uncorrelated_m2_s,simulated_time_s,axes"]
    for p in res["points"]:
        dx, dy, dz = p["d_tensor_diag_m2_s"] or [None] * 3
        lines.append(f"{p['temperature_k']},{p['d_m2_s']},{p['d_err_m2_s']},{p['d_cm2_s']},{dx},{dy},{dz},{p['d_uncorrelated_m2_s']},{p['simulated_time_s']},x y z of the structure file")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
