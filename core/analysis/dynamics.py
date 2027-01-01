"""Analyses of motion: diffusion, vibrations, residence times, drift of the structure."""
from __future__ import annotations

import numpy as np

from core.analysis.base import AnalysisError, L, Param, Plot, Result, Table, analysis, bond_cutoffs, elements, neighbours, number

THZ_CM = 33.35640952


def msd_fft(x: np.ndarray) -> np.ndarray:
    """Mean square displacement over all time origins, x = frames x atoms x dims; returns lags x atoms x dims (Kneller's method)."""
    n = len(x)
    f = np.fft.rfft(x, 2 * n, axis=0)
    ac = np.fft.irfft(f * f.conj(), 2 * n, axis=0)[:n]
    norm = np.arange(n, 0, -1)[:, None, None]
    ac = ac / norm
    d = x ** 2
    d = np.concatenate([d, np.zeros((1, *d.shape[1:]))])
    q = 2 * d.sum(0)
    s1 = np.empty_like(ac)
    for m in range(n):
        q = q - d[m - 1] - d[n - m]
        s1[m] = q / (n - m)
    return np.maximum(s1 - 2 * ac, 0.0)


def survival(sets, limit: int | None = None):
    """Intermittent correlation C(t) = <n(0) n(t)> / <n>: chance that something present now is present again after t frames."""
    n = len(sets)
    lag = np.arange(limit or n // 2)
    c = np.empty(len(lag))
    size = np.array([len(s) for s in sets], float)
    for k in lag:
        a = size[:n - k].sum()
        c[k] = sum(len(sets[i] & sets[i + k]) for i in range(n - k)) / a if a else 0.0
    return lag, c


def fold_time(t, c):
    """Time at which C(t) has fallen to 1/e, or None."""
    k = np.nonzero(c < np.exp(-1))[0]
    if not len(k) or k[0] == 0:
        return None
    i = int(k[0])
    return float(t[i - 1] + (c[i - 1] - np.exp(-1)) / (c[i - 1] - c[i]) * (t[i] - t[i - 1]))


def integral_time(t, c):
    """(integral of C(t), whether C(t) has come down to 5 % so that the integral is complete)."""
    low = np.nonzero(c < 0.05)[0]
    k = int(low[0]) + 1 if len(low) else len(c)
    y, x = c[:k], t[:k]
    tail = y[-1] * x[-1] / -np.log(y[-1]) if len(low) and 0 < y[-1] < 1 else 0.0      # what lies behind the 5 %, taken as exponential
    return float((0.5 * (y[1:] + y[:-1]) * np.diff(x)).sum() + tail), bool(len(low))


def _need_time(tr, r):
    if not tr.time_known:
        r.warnings.append(L("Kareler arası süre bilinmiyor, 1 fs sayıldı: D ve frekanslar buna bağlıdır. Üstteki kutuya doğru süreyi yazın.",
                            "The time between frames is not known and was taken as 1 fs: D and the frequencies depend on it. Enter the right time in the box above."))


@analysis("diffusion", "Difüzyon (MSD)", "Diffusion (MSD)", "Hangi atomlar ve moleküller ne hızla yer değiştiriyor; yöne göre D, hata payıyla.", "Which atoms and molecules move and how fast; D by direction, with an error bar.",
          (Param("elements", "Elementler", "Elements", "auto"), Param("fit_from", "Uyarlama başı (% gecikme)", "Fit from (% of lag)", 10), Param("fit_to", "Uyarlama sonu (%)", "Fit to (%)", 50),
           Param("skip", "Baştan atılan (%)", "Left out at the start (%)", 20)), needs_frames=20)
def diffusion(tr, p, tick) -> Result:
    el = elements(p.get("elements"), tr.symbols)
    species, frame = tr.species()
    groups = [] if el else [(k, g) for k, g in sorted(species.items()) if len(g[0]) > 1 and (len(g) > 1 or len(frame))]      # molecules by their centre of mass
    groups += [(e, None) for e in el or tr.elements]
    a, b = number(p, "fit_from", 0, 95) / 100, number(p, "fit_to", 5, 100) / 100
    if b <= a:
        raise AnalysisError(L("Uyarlama sonu başından büyük olmalı.", "The end of the fit must lie after its start."))
    x = tr.unwrapped()[int(number(p, "skip", 0, 90) / 100 * len(tr)):]
    n = len(x)
    if n < 20:
        raise AnalysisError(L("Difüzyon için en az 20 kare gerekir.", "Diffusion needs at least 20 frames."))
    lagmax = n // 2
    t = np.arange(lagmax) * tr.dt_fs / 1000                            # ps
    i0, i1 = max(1, int(a * lagmax)), max(int(b * lagmax), int(a * lagmax) + 3)
    r, rows, ser = Result("diffusion"), [], []
    _need_time(tr, r)

    def slope(m):
        return np.polyfit(t[i0:i1], m[i0:i1], 1)[0]
    mass = tr.frames[0].get_masses()
    for q, (e, mols) in enumerate(groups):
        tick(q / len(groups))
        y_ = x[:, tr.index(e)] if mols is None else np.stack([(x[:, g] * mass[g][None, :, None]).sum(1) / mass[g].sum() for g in mols], 1)
        each = msd_fft(y_)[:lagmax]                                    # lags x atoms (or molecules) x 3
        m = each.mean(1)
        tot = m.sum(1)
        d = slope(tot) / 6 * 1e-4                                      # Å²/ps -> cm²/s
        dd = [slope(m[:, k]) / 2 * 1e-4 for k in range(3)]
        # Error. A random walk looks the same at every scale: a quarter of the run, fitted over the same share of its lags, scatters
        # as much as the whole run does, so the spread of the quarters is the error itself (not divided by 2). The spread between
        # groups of atoms is a second estimate; the larger one is given.
        k4 = n // 4
        part = []
        for s in range(4):
            y = msd_fft(y_[s * k4:(s + 1) * k4]).mean(1).sum(1)
            u0, u1 = max(1, int(a * k4 / 2)), max(int(b * k4 / 2), int(a * k4 / 2) + 3)
            if u1 <= len(y):
                part.append(np.polyfit(t[1] * np.arange(u0, u1), y[u0:u1], 1)[0] / 6 * 1e-4)
        errs = [float(np.std(part, ddof=1))] if len(part) == 4 else []
        if y_.shape[1] >= 8:
            g = [slope(q_.mean(1).sum(1)) / 6 * 1e-4 for q_ in np.array_split(each, 8, axis=1)]
            errs.append(float(np.std(g, ddof=1) / np.sqrt(8)))
        err = max(errs) if errs else float("nan")
        good = (tot[i0:i1] > 0).all()
        al = float(np.polyfit(np.log(t[i0:i1]), np.log(tot[i0:i1]), 1)[0]) if good else 0.0
        hop = float(np.sqrt(tot[i1 - 1]))
        if hop < 1.0:
            state = L("yayılmıyor (titreşim)", "does not diffuse (vibration)")
        elif not 0.75 <= al <= 1.25:
            state = L("henüz doğrusal değil", "not linear yet")
        elif np.isfinite(err) and err > 0.5 * abs(d):
            state = L("belirsizlik büyük", "large uncertainty")
        else:
            state = L("yayılıyor", "diffuses")
        rows.append([e, f"{d:.3g}", f"{err:.2g}", f"{dd[0]:.2g} / {dd[1]:.2g} / {dd[2]:.2g}", f"{al:.2f}", f"{hop:.2f}", state])
        r.values[e] = {"D_cm2_s": float(d), "error": err, "D_xyz": [float(v) for v in dd], "alpha": al, "rms_displacement_a": hop, "state": state}
        ser.append((e, t, tot))
        r.lines.append(f"{e}: " + (L(f"D = {d:.2g} ± {err:.1g} cm²/s ({state})", f"D = {d:.2g} ± {err:.1g} cm²/s ({state})") if hop >= 1.0 else state))
    r.plots.append(Plot("MSD", "ps", "Å²", ser, marks=[(float(t[i0]), ""), (float(t[min(i1, lagmax - 1)]), "")]))
    r.tables.append(Table(L("Difüzyon", "Diffusion"), [L("element / molekül", "element / molecule"), "D (cm²/s)", "±", "Dx / Dy / Dz", "α", L("yer değiştirme Å", "displacement Å"), L("durum", "state")], rows))
    r.lines.append(L("Dx, Dy, Dz: yapı dosyasının x, y, z eksenleri.", "Dx, Dy, Dz: along x, y, z of the structure file."))
    if species and len(frame):
        r.lines.append(L("Yer değiştirmeler çerçeveye göredir (çerçevenin kayması çıkarıldı).", "Displacements are relative to the framework (its drift was removed)."))
    elif tr.periodic:
        r.warnings.append(L("Küçük hücrede D gerçek değerden düşük çıkar (sıvıda Yeh–Hummer düzeltmesi); büyük hücreyle denetleyin.", "In a small cell D comes out too low (Yeh-Hummer correction in a liquid); check with a larger cell."))
    return r


@analysis("vdos", "Titreşim spektrumu", "Vibrational spectrum", "Hız özilintisinden titreşim durum yoğunluğu, elemente göre.", "Vibrational density of states from the velocity autocorrelation, by element.",
          (Param("elements", "Elementler", "Elements", "auto"), Param("smooth", "Yumuşatma (cm⁻¹)", "Smoothing (cm⁻¹)", 15), Param("skip", "Baştan atılan (%)", "Left out at the start (%)", 10)), needs_frames=50)
def vdos(tr, p, tick) -> Result:
    el = elements(p.get("elements"), tr.symbols) or tr.elements
    s0 = int(number(p, "skip", 0, 90) / 100 * len(tr))
    fr = tr.frames[s0:]
    mom = all(f.has("momenta") for f in fr[:5]) and np.abs(fr[-1].get_momenta()).sum() > 0
    r = Result("vdos")
    _need_time(tr, r)
    if mom:
        v = np.array([f.get_velocities() for f in fr])
    else:
        x = tr.unwrapped()[s0:]
        v = np.diff(x, axis=0)                                         # velocity half way between two frames: visible up to the highest frequency
    n = len(v)
    if n < 50:
        raise AnalysisError(L("Spektrum için en az 50 kare gerekir.", "A spectrum needs at least 50 frames."))
    m = tr.frames[0].get_masses()
    v = v - (v * m[None, :, None]).sum(1, keepdims=True) / m.sum()
    seg = max(50, n // 3)                                              # Welch: three or more half-overlapping pieces
    starts = range(0, n - seg + 1, max(1, seg // 2))
    win = np.hanning(seg)[:, None, None]
    pad = 4 * seg
    f = np.fft.rfftfreq(pad, tr.dt_fs / 1000)                          # THz
    cm = f * THZ_CM
    ser, tot = [], 0
    w = max(1, int(number(p, "smooth", 0, 500) / (cm[1] - cm[0])))
    ker = np.hanning(2 * w + 3)[1:-1]
    ker /= ker.sum()
    for k, e in enumerate(el):
        tick(k / len(el))
        i = tr.index(e)
        q = sum((np.abs(np.fft.rfft((v[s:s + seg, i] - v[s:s + seg, i].mean(0)) * win, pad, axis=0)) ** 2).sum((1, 2)) for s in starts) * m[i[0]]
        if not mom:                                                    # undo the damping of the difference (at most 1/0.405)
            q = q / np.sinc(f * tr.dt_fs / 1000) ** 2
        q = np.convolve(q, ker, "same")
        ser.append((e, cm, q))
        tot = tot + q
    norm = float(tot.sum() * (cm[1] - cm[0]))
    if not norm > 0:
        raise AnalysisError(L("Atomlar hareket etmiyor.", "The atoms do not move."))
    ser = [(e, x, y / norm) for e, x, y in ser]
    tot = tot / norm
    c = np.cumsum(tot)
    top = cm[min(int(np.searchsorted(c, 0.999 * c[-1])) + 1, len(cm) - 1)]
    keep = cm <= max(1.15 * top, 100)
    r.plots.append(Plot(L("Titreşim durum yoğunluğu", "Vibrational density of states"), "cm⁻¹", L("bağıl", "relative"), [(L("toplam", "total"), cm[keep], tot[keep])] + [(e, x[keep], y[keep]) for e, x, y in ser if len(el) > 1]))
    pk = [i for i in range(2, len(tot) - 2) if tot[i] > 0.08 * tot.max() and tot[i] == tot[max(0, i - 2 * w - 2):i + 2 * w + 3].max()][:12]
    nyq = 1000 / (2 * tr.dt_fs) * THZ_CM
    res = 1000 / (seg * tr.dt_fs) * THZ_CM
    r.values.update(peaks_cm1=[float(cm[i]) for i in pk], resolution_cm1=res, highest_cm1=nyq, from_velocities=bool(mom))
    r.lines += [L("Tepeler: ", "Peaks: ") + ", ".join(f"{cm[i]:.0f}" for i in pk) + " cm⁻¹", L(f"Çözünürlük yaklaşık {res:.0f} cm⁻¹", f"Resolution about {res:.0f} cm⁻¹")]
    if nyq < 4000 and "H" in tr.elements or nyq < 1500:
        r.warnings.append(L(f"Kareler seyrek: {nyq:.0f} cm⁻¹'in üstündeki titreşimler aşağıya katlanır. Daha sık kare kaydedin (H varsa en çok 4 fs).",
                            f"Frames are too far apart: vibrations above {nyq:.0f} cm⁻¹ are folded down. Save frames more often (every 4 fs or less with H)."))
    return r


@analysis("residence", "Komşuluk ve kalma süresi", "Neighbours and residence time", "Bir türün bir merkezin yanında ne kadar kaldığı: çözünme kabuğu, adsorpsiyon, iyon taşınımı.", "How long one kind of atom stays next to a centre: solvation shell, adsorption, ion transport.",
          (Param("centre", "Merkez element", "Centre element", "auto"), Param("neighbour", "Komşu element", "Neighbour element", "auto"), Param("cutoff", "Uzaklık (Å)", "Distance (Å)", "auto", "auto: g(r)'nin ilk minimumu", "auto: first minimum of g(r)"),
           Param("frames", "En çok kare", "Frames at most", 1000)), needs_frames=20)
def residence(tr, p, tick) -> Result:
    from core.analysis.structure import first_shell, pair_distribution
    cen, nei = elements(p.get("centre"), tr.symbols), elements(p.get("neighbour"), tr.symbols)
    if not cen:
        cen = [guess_centre(tr)]
    if not nei:
        rest = [e for e in tr.elements if e not in cen and e != "H"] or [e for e in tr.elements if e not in cen] or cen
        nei = [next((e for e in ("O", "N", "F", "Cl", "S") if e in rest), rest[0])]
    c, y = cen[0], nei[0]
    if str(p.get("cutoff", "auto")).strip().lower() in ("", "auto"):
        rc = None
        if tr.periodic:
            x, g = pair_distribution(tr, [(c, y)], 6.0, 240, 60, lambda q: None)
            _pk, rc = first_shell(x, g[(c, y)][0])
        if rc is None or rc > 5.0:
            rc = max(bond_cutoffs([c, y], 1.3).get(tuple(sorted((c, y))), 3.0), 1.0)
    else:
        rc = number(p, "cutoff", 0.5, 12)
    every = max(1, int(np.ceil(len(tr) / number(p, "frames", 20, 100000))))
    fr = tr.frames[::every]
    if len(fr) < 20:
        raise AnalysisError(L("Kalma süresi için en az 20 kare gerekir.", "A residence time needs at least 20 frames."))
    dt = every * tr.dt_fs / 1000
    sets, cn = [], []
    n = tr.natoms
    nc = len(tr.index(c))
    for k, a in enumerate(fr):
        tick(k / len(fr))
        i, j, _d, _v = neighbours(a, {tuple(sorted((c, y))): rc})
        s = (tr.symbols[i] == c) & (tr.symbols[j] == y)
        sets.append(set((i[s] * n + j[s]).tolist()))
        cn.append(s.sum() / nc)
    r = Result("residence")
    _need_time(tr, r)
    cn = np.array(cn)
    r.lines.append(L(f"{c} çevresinde {rc:.2f} Å içinde ortalama {cn.mean():.2f} {y}", f"{cn.mean():.2f} {y} on average within {rc:.2f} Å of {c}"))
    r.values.update(centre=c, neighbour=y, cutoff_a=rc, coordination=float(cn.mean()))
    lag, q = survival(sets)
    tau, full = integral_time(lag * dt, q)
    r.plots += [Plot(L("Yanında kalma olasılığı C(t)", "Chance to be there again, C(t)"), "ps", "", [(f"{c}–{y}", lag * dt, q)]), Plot(L("Komşu sayısı", "Number of neighbours"), "ps", "", [(f"{c}–{y}", np.arange(len(fr)) * dt, cn)])]
    lost = len(sets[0] - sets[-1])
    r.values.update(c_end=float(q[-1]), changed_pairs=lost)
    if full:
        r.lines.append(L(f"Kalma süresi {tau:.3g} ps", f"Residence time {tau:.3g} ps"))
        r.values["residence_ps"] = tau
    elif not any(sets):
        r.warnings.append(L("Bu uzaklıkta hiç komşu yok.", "There are no neighbours within this distance."))
    elif fold_time(lag * dt, q):
        e_t = fold_time(lag * dt, q)
        r.values["fold_ps"] = e_t
        r.lines.append(L(f"C(t) {e_t:.3g} ps sonra 1/e'ye iniyor; tam kalma süresi için koşu kısa.", f"C(t) falls to 1/e after {e_t:.3g} ps; the run is too short for the full residence time."))
    else:
        r.lines.append(L(f"Kalma süresi koşudan uzun: sonunda çiftlerin %{100 * q[-1]:.0f} kadarı duruyor.", f"The residence time is longer than the run: {100 * q[-1]:.0f} % of the pairs are still there at the end."))
    return r


def guess_centre(tr) -> str:
    """The rarest metal, or the rarest element."""
    from core.analysis.base import METALS
    m = [e for e in tr.elements if e in METALS] or [e for e in tr.elements if e != "H"] or tr.elements
    return min(m, key=lambda e: len(tr.index(e)))


@analysis("drift", "Yapı kararlılığı (RMSD, RMSF)", "Structural stability (RMSD, RMSF)", "Yapı başlangıçtan uzaklaşıyor mu; hangi atomlar oynak? Lindemann ölçütü.", "Whether the structure leaves its start and which atoms are mobile; Lindemann's criterion.", (), needs_frames=5)
def drift(tr, p, tick) -> Result:
    x = tr.unwrapped()
    r = Result("drift")
    t = np.arange(len(tr)) * tr.dt_fs / 1000 if tr.time_known else np.arange(len(tr))
    xl = "ps" if tr.time_known else L("kare", "frame")
    d = np.sqrt(((x - x[:1]) ** 2).sum(2))
    r.plots.append(Plot("RMSD", xl, "Å", [(e, t, np.sqrt((d[:, tr.index(e)] ** 2).mean(1))) for e in tr.elements]))
    y = x[len(x) // 2:]
    fl = np.sqrt(((y - y.mean(0)) ** 2).sum(2).mean(0))
    from ase.neighborlist import neighbor_list
    rows = []
    i, dd = neighbor_list("id", tr.frames[0], 6.0) if tr.natoms > 1 else (np.zeros(0, int), np.zeros(0))
    near = np.full(tr.natoms, np.inf)
    np.minimum.at(near, i, dd)
    for e in tr.elements:
        k = tr.index(e)
        rows.append([e, f"{np.sqrt((d[-1, k] ** 2).mean()):.3f}", f"{fl[k].mean():.3f}", f"{fl[k].max():.3f}"])
        r.values[e] = {"rmsd_end_a": float(np.sqrt((d[-1, k] ** 2).mean())), "rmsf_a": float(fl[k].mean())}
    r.tables.append(Table(L("Oynaklık (koşunun ikinci yarısı)", "Mobility (second half of the run)"), [L("element", "element"), L("son RMSD Å", "final RMSD Å"), "RMSF Å", L("en oynak atom Å", "most mobile atom Å")], rows))
    heavy = np.array([e != "H" for e in tr.symbols])
    ok = heavy & np.isfinite(near)
    if ok.any():
        lind = float((fl[ok] / near[ok]).mean())
        r.values["lindemann"] = lind
        r.lines.append(L(f"Lindemann sayısı {lind:.3f} (yaklaşık 0,1–0,15'in üstü erimeye işaret eder)", f"Lindemann number {lind:.3f} (above about 0.1–0.15 points to melting)"))
        if lind > 0.15:
            r.warnings.append(L("Atomlar yerlerinden ayrılıyor: yapı eriyor, çözülüyor ya da zaten sıvı.", "Atoms leave their places: the structure melts, dissolves, or is a liquid already."))
    top = np.argsort(-fl)[:10]
    r.tables.append(Table(L("En oynak atomlar", "Most mobile atoms"), [L("atom no (0'dan)", "atom (from 0)"), L("element", "element"), "RMSF Å"], [[int(q), tr.symbols[q], f"{fl[q]:.3f}"] for q in top]))
    r.plots.append(Plot(L("Atom başına RMSF", "RMSF of each atom"), L("atom", "atom"), "Å", [("", np.arange(tr.natoms), fl)]))
    return r
