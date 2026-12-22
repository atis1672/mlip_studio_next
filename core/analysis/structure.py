"""Analyses of the structure itself: overview, bonds, coordination, angles, g(r), hydrogen bonds, molecules, profiles, layers."""
from __future__ import annotations

from collections import Counter

import numpy as np

from core.analysis.base import (AnalysisError, L, Param, Plot, Result, Table, analysis, block_error, bond_cutoffs, elements, heights, mic,
                                neighbours, number, pairs, pm)
from core.analysis.trajectory import formula, molecules

FRAMES = Param("frames", "En çok kare", "Frames at most", 200, "Kareler eşit aralıkla seçilir.", "Frames are picked evenly.")
FACTOR = Param("factor", "Bağ sınırı (× kovalent yarıçaplar)", "Bond limit (× covalent radii)", 1.2)


def _hist(v, lo, hi, n):
    h, e = np.histogram(v, n, (lo, hi), density=True)
    return 0.5 * (e[1:] + e[:-1]), h


@analysis("summary", "Genel bilgi", "Overview", "Formül, yoğunluk, hücre, simetri, en yakın atomlar.", "Formula, density, cell, symmetry, closest atoms.")
def summary(tr, p, tick) -> Result:
    a, r = tr.frames[-1], Result("summary")
    r.lines.append(L(f"{formula(tr.symbols)}, {tr.natoms} atom, {len(tr)} kare", f"{formula(tr.symbols)}, {tr.natoms} atoms, {len(tr)} frames"))
    r.values.update(formula=formula(tr.symbols), natoms=tr.natoms, frames=len(tr))
    if len(tr) > 1:
        r.lines.append(L(f"Kareler arası {tr.dt_fs:g} fs, toplam {tr.dt_fs * (len(tr) - 1) / 1000:.4g} ps", f"{tr.dt_fs:g} fs between frames, {tr.dt_fs * (len(tr) - 1) / 1000:.4g} ps in all") if tr.time_known else
                       L("Kareler arası süre bilinmiyor.", "The time between frames is not known."))
    if tr.periodic:
        k, fr = tr.sample(300)
        c = np.array([f.cell.cellpar() for f in fr])
        vol = np.array([f.get_volume() for f in fr])
        rho = float(a.get_masses().sum()) * 1.66053907 / vol
        rows = [[n, f"{x.mean():.4f}", f"{x.std():.4f}" if len(fr) > 1 else "–", u] for n, x, u in zip(("a", "b", "c", "α", "β", "γ"), c.T, ("Å",) * 3 + ("°",) * 3)]
        rows += [[L("hacim", "volume"), f"{vol.mean():.3f}", f"{vol.std():.3f}" if len(fr) > 1 else "–", "Å³"], [L("yoğunluk", "density"), f"{rho.mean():.4f}", f"{rho.std():.4f}" if len(fr) > 1 else "–", "g/cm³"]]
        r.tables.append(Table(L("Hücre", "Cell"), [L("büyüklük", "quantity"), L("ortalama", "mean"), L("sapma", "deviation"), L("birim", "unit")], rows))
        r.values.update(density_g_cm3=float(rho.mean()), volume_a3=float(vol.mean()), a=float(c[:, 0].mean()), b=float(c[:, 1].mean()), c=float(c[:, 2].mean()))
        r.lines.append(L(f"Yoğunluk {rho.mean():.4g} g/cm³", f"Density {rho.mean():.4g} g/cm³"))
        if len(fr) > 3 and vol.std() > 1e-6 * vol.mean():
            t = k * tr.dt_fs / 1000
            r.plots.append(Plot(L("Hacim", "Volume"), "ps" if tr.time_known else L("kare", "frame"), "Å³", [("", t if tr.time_known else k, vol)]))
        try:
            import spglib
            b = tr.frames[0]
            d = spglib.get_symmetry_dataset((b.cell.array, b.get_scaled_positions(), b.get_atomic_numbers()), symprec=0.01)
            sg, no = (d.international, d.number) if hasattr(d, "international") else (d["international"], d["number"])
            r.lines.append(L(f"İlk karenin uzay grubu: {sg} ({no}), 0,01 Å içinde", f"Space group of the first frame: {sg} ({no}) within 0.01 Å"))
            r.values["spacegroup"] = f"{sg} ({no})"
        except ImportError:
            r.lines.append(L("Uzay grubu için arayüz ortamına spglib gerekir (kurulumu yeniden çalıştırın).", "The space group needs spglib in the interface environment (run the installer again)."))
        except Exception:
            pass
    from ase.data import atomic_numbers, covalent_radii
    i, j, d, _v = neighbours(a, 3.5, half=True)
    best = {}
    for x, y, q in zip(tr.symbols[i], tr.symbols[j], d):
        key = "-".join(sorted((x, y)))
        best[key] = min(best.get(key, 9), float(q))
    r.tables.append(Table(L("En yakın uzaklıklar (son kare)", "Closest distances (last frame)"), [L("çift", "pair"), "Å"], [[k, f"{v:.3f}"] for k, v in sorted(best.items(), key=lambda q: q[1])]))
    for key, v in best.items():
        x, y = key.split("-")
        if v < 0.6 * (covalent_radii[atomic_numbers[x]] + covalent_radii[atomic_numbers[y]]):
            r.warnings.append(L(f"{key} atomları çok yakın: {v:.2f} Å. Yapı bozulmuş olabilir.", f"{key} atoms are very close: {v:.2f} Å. The structure may be broken."))
    return r


@analysis("bonds", "Bağ uzunlukları", "Bond lengths", "Her çift için dağılım, ortalama ve sayı.", "Distribution, mean and count for each pair.", (FACTOR, FRAMES))
def bonds(tr, p, tick) -> Result:
    cut = bond_cutoffs(tr.symbols, number(p, "factor", 0.8, 2.0))
    _k, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    got: dict[str, list] = {}
    for n, a in enumerate(fr):
        tick(n / len(fr))
        i, j, d, _v = neighbours(a, cut, half=True)
        key = np.array(["-".join(sorted(q)) for q in zip(tr.symbols[i], tr.symbols[j])])
        for k in set(key.tolist()):
            got.setdefault(k, []).append(d[key == k])
    if not got:
        raise AnalysisError(L("Bu sınırla hiç bağ yok.", "There are no bonds with this limit."))
    r = Result("bonds")
    rows, ser = [], []
    for k in sorted(got):
        v = np.concatenate(got[k])
        rows.append([k, f"{len(v) / len(fr):.1f}", f"{v.mean():.4f}", f"{v.std():.4f}", f"{v.min():.4f}", f"{v.max():.4f}"])
        r.values[k] = {"mean_a": float(v.mean()), "std_a": float(v.std()), "per_frame": len(v) / len(fr)}
        ser.append((k, *_hist(v, 0.95 * v.min() - 0.02, 1.05 * v.max() + 0.02, 80)))
        r.lines.append(f"{k}: {v.mean():.4f} Å ± {v.std():.4f}")
    r.tables.append(Table(L("Bağlar", "Bonds"), [L("çift", "pair"), L("kare başına", "per frame"), L("ortalama Å", "mean Å"), L("yayılım Å", "spread Å"), L("en kısa", "shortest"), L("en uzun", "longest")], rows))
    r.plots.append(Plot(L("Bağ uzunluğu dağılımı", "Bond length distribution"), "Å", L("olasılık", "probability"), ser))
    return r


@analysis("coordination", "Koordinasyon sayısı", "Coordination number", "Her atomun çevresinde kaç komşu var; zamanla değişiyor mu?", "How many neighbours each atom has, and whether that changes.",
          (Param("centre", "Merkez elementler", "Centre elements", "auto", "boş: hepsi", "empty: all"), Param("cutoff", "Uzaklık (Å)", "Distance (Å)", "auto", "auto: bağ sınırı", "auto: the bond limit"), FACTOR, FRAMES))
def coordination(tr, p, tick) -> Result:
    cen = elements(p.get("centre"), tr.symbols) or tr.elements
    auto = str(p.get("cutoff", "auto")).strip().lower() in ("", "auto")
    cut = bond_cutoffs(tr.symbols, number(p, "factor", 0.8, 2.0)) if auto else number(p, "cutoff", 0.5, 12.0)
    ks, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    total = np.zeros((len(fr), tr.natoms), int)
    by = {}
    for n, a in enumerate(fr):
        tick(n / len(fr))
        i, j, _d, _v = neighbours(a, cut)
        total[n] = np.bincount(i, minlength=tr.natoms)
        for x in cen:
            s = tr.symbols[i] == x
            for y in set(tr.symbols[j[s]].tolist()):
                by.setdefault((x, y), np.zeros(len(fr)))[n] = (s & (tr.symbols[j] == y)).sum() / (tr.symbols == x).sum()
    r = Result("coordination")
    rows, ser = [], []
    top = int(total.max()) if total.size else 0
    for x in cen:
        v = total[:, tr.index(x)]
        c = np.bincount(v.ravel(), minlength=top + 1) / v.size
        ser.append((x, np.arange(top + 1), 100 * c))
        part = ", ".join(f"{y} {by[(x, y)].mean():.2f}" for y in tr.elements if (x, y) in by)
        rows.append([x, f"{v.mean():.3f}", ", ".join(f"{k}: %{100 * q:.1f}" if L("t", "e") == "t" else f"{k}: {100 * q:.1f} %" for k, q in enumerate(c) if q > 0.005), part])
        r.values[x] = {"mean": float(v.mean()), "share_percent": {int(k): float(100 * q) for k, q in enumerate(c) if q > 0}}
        r.lines.append(L(f"{x}: ortalama {v.mean():.2f} komşu ({part})", f"{x}: {v.mean():.2f} neighbours on average ({part})"))
    r.tables.append(Table(L("Koordinasyon", "Coordination"), [L("merkez", "centre"), L("ortalama", "mean"), L("dağılım", "distribution"), L("komşu türü", "by neighbour")], rows))
    r.plots.append(Plot(L("Koordinasyon dağılımı", "Coordination distribution"), L("komşu sayısı", "neighbours"), "%", ser, "bars"))
    if len(fr) > 5:
        t = ks * tr.dt_fs / 1000 if tr.time_known else ks
        r.plots.append(Plot(L("Zamanla ortalama koordinasyon", "Mean coordination over time"), "ps" if tr.time_known else L("kare", "frame"), "", [(x, t, total[:, tr.index(x)].mean(1)) for x in cen]))
    return r


@analysis("angles", "Bağ açıları", "Bond angles", "A–B–C açılarının dağılımı (B ortada).", "Distribution of the A–B–C angles (B in the middle).",
          (Param("centre", "Ortadaki elementler", "Middle elements", "auto"), FACTOR, Param("frames", "En çok kare", "Frames at most", 60)))
def angles(tr, p, tick) -> Result:
    cen = elements(p.get("centre"), tr.symbols) or tr.elements
    cut = bond_cutoffs(tr.symbols, number(p, "factor", 0.8, 2.0))
    _k, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    got = {}
    for n, a in enumerate(fr):
        tick(n / len(fr))
        i, j, d, v = neighbours(a, cut)
        o = np.argsort(i, kind="stable")
        i, j, u = i[o], j[o], (v / d[:, None])[o]
        start = np.searchsorted(i, np.arange(tr.natoms + 1))
        for x in cen:
            for c in tr.index(x):
                s, e = start[c], start[c + 1]
                if e - s < 2:
                    continue
                w = u[s:e]
                q = np.degrees(np.arccos(np.clip(w @ w.T, -1, 1)))
                f, g = np.triu_indices(e - s, 1)
                sy = tr.symbols[j[s:e]]
                for y, z, ang in zip(sy[f], sy[g], q[f, g]):
                    y, z = sorted((y, z))
                    got.setdefault(f"{y}-{x}-{z}", []).append(ang)
    if not got:
        raise AnalysisError(L("İki komşusu olan atom yok.", "No atom has two neighbours."))
    r, rows, ser = Result("angles"), [], []
    for k in sorted(got, key=lambda q: -len(got[q])):
        v = np.array(got[k])
        h, e = np.histogram(v, 90, (0, 180))
        m = 0.5 * (e[1:] + e[:-1])
        # peaks: local maxima above a tenth of the largest
        pk = [i for i in range(90) if h[i] > 0.1 * h.max() and h[i] >= h[max(0, i - 3):i + 4].max()]
        pos = [float(v[np.abs(v - m[i]) < 3].mean()) for i in pk]
        rows.append([k, f"{len(v) / len(fr):.1f}", f"{v.mean():.2f}", f"{v.std():.2f}", ", ".join(f"{q:.0f}" for q in pos[:6])])
        r.values[k] = {"mean_deg": float(v.mean()), "std_deg": float(v.std()), "peaks_deg": pos}
        ser.append((k, m, h / h.sum() / 2))
    r.tables.append(Table(L("Açılar", "Angles"), [L("açı", "angle"), L("kare başına", "per frame"), L("ortalama °", "mean °"), L("yayılım °", "spread °"), L("tepeler °", "peaks °")], rows))
    r.plots.append(Plot(L("Açı dağılımı", "Angle distribution"), "°", L("olasılık", "probability"), ser[:8]))
    r.lines += [L(f"{q[0]}: ortalama {q[2]}°, tepeler {q[4]}°", f"{q[0]}: mean {q[2]}°, peaks {q[4]}°") for q in rows[:4]]
    return r


def pair_distribution(tr, pr, rmax, bins, limit, tick):
    """r, {pair: (g(r), running number of neighbours)}; every periodic image within rmax counts."""
    _k, fr = tr.sample(limit)
    e = np.linspace(0, rmax, bins + 1)
    shell = 4 / 3 * np.pi * np.diff(e ** 3)
    hist = {q: np.zeros(bins) for q in pr}
    vol = 0.0
    big = tr.periodic and rmax < 0.5 * min(heights(f.cell.array).min() for f in fr) and tr.natoms < 3000
    for n, a in enumerate(fr):
        tick(n / len(fr))
        vol += a.get_volume() / len(fr)
        if not big:
            i, j, d, _v = neighbours(a, rmax)
        for x, y in pr:
            if big:
                ix, iy = tr.index(x), tr.index(y)
                v = mic((a.positions[iy][None] - a.positions[ix][:, None]).reshape(-1, 3), a.cell.array, a.pbc)
                q = np.sqrt((v ** 2).sum(1))
                q = q[q > 1e-6]
            else:
                q = d[(tr.symbols[i] == x) & (tr.symbols[j] == y)]
            hist[(x, y)] += np.histogram(q, e)[0]
    out = {}
    for x, y in pr:
        nx, ny = len(tr.index(x)), len(tr.index(y))
        per = hist[(x, y)] / len(fr) / nx
        dens = (ny - (x == y)) / vol if ny > 1 or x != y else 1 / vol
        out[(x, y)] = (per / (shell * max(dens, 1e-12)), np.cumsum(per))
    return 0.5 * (e[1:] + e[:-1]), out


def first_shell(r, g):
    """(position of the first peak, of the first minimum behind it) or (None, None)."""
    s = np.convolve(g, np.ones(3) / 3, "same")
    top = s.max()
    if top <= 0:
        return None, None
    i = next((k for k in range(1, len(s) - 1) if s[k] > max(0.25 * top, 0.5) and s[k] >= s[k - 1] and s[k] >= s[max(0, k - 4):k + 5].max()), None)
    if i is None:
        return None, None
    w = max(3, int(0.25 / (r[1] - r[0])))
    j = next((k for k in range(i + 1, len(s) - 1) if s[k] <= s[k + 1:k + 1 + w].min(initial=np.inf) and s[k] < 0.8 * s[i]), None)
    k = slice(max(0, i - 2), i + 3)
    return float((r[k] * g[k]).sum() / max(g[k].sum(), 1e-12)), (float(r[j]) if j else None)


@analysis("rdf", "Çift dağılımı g(r)", "Pair distribution g(r)", "Hangi uzaklıkta kaç komşu; ilk kabuk ve koordinasyon.", "How many neighbours at which distance; first shell and coordination.",
          (Param("pairs", "Çiftler", "Pairs", "auto", "örn. Ti-O, O-O", "e.g. Ti-O, O-O"), Param("rmax", "En büyük uzaklık (Å)", "Largest distance (Å)", 8.0), Param("bins", "Aralık sayısı", "Bins", 200), FRAMES))
def rdf(tr, p, tick) -> Result:
    if not tr.periodic or not all(tr.frames[0].pbc):
        raise AnalysisError(L("g(r) üç yönde periyodik bir hücre ister.", "g(r) needs a cell that is periodic in three directions."))
    el = tr.elements
    pr = pairs(p.get("pairs"), tr.symbols) or [(x, y) for n, x in enumerate(el) for y in el[n:]][:10]
    rmax = number(p, "rmax", 1.0, 30.0)
    x, g = pair_distribution(tr, pr, rmax, int(number(p, "bins", 20, 2000)), int(number(p, "frames", 1, 100000)), tick)
    r, rows, s1, s2 = Result("rdf"), [], [], []
    for (a, b), (y, n) in g.items():
        k = f"{a}-{b}"
        pk, mn = first_shell(x, y)
        cn = float(np.interp(mn, x, n)) if mn else None
        rows.append([k, f"{pk:.3f}" if pk else "–", f"{mn:.3f}" if mn else "–", f"{cn:.2f}" if cn is not None else "–"])
        r.values[k] = {"first_peak_a": pk, "first_minimum_a": mn, "coordination": cn}
        s1.append((k, x, y))
        s2.append((k, x, n))
        if pk:
            r.lines.append(L(f"{k}: ilk tepe {pk:.2f} Å", f"{k}: first peak {pk:.2f} Å") + (L(f", ilk kabukta {cn:.1f} komşu", f", {cn:.1f} neighbours in the first shell") if cn is not None else ""))
    r.plots += [Plot("g(r)", "r (Å)", "g(r)", s1), Plot(L("Komşu sayısı n(r)", "Number of neighbours n(r)"), "r (Å)", "n", s2)]
    r.tables.append(Table(L("İlk kabuk", "First shell"), [L("çift (merkez-komşu)", "pair (centre-neighbour)"), L("tepe Å", "peak Å"), L("minimum Å", "minimum Å"), L("komşu", "neighbours")], rows))
    half = 0.5 * min(heights(f.cell.array).min() for f in tr.sample(20)[1])
    if rmax > half and len(tr) > 1:
        r.warnings.append(L(f"{half:.1f} Å'dan (yarım hücre) öteye atomların kendi görüntüleri de sayılır; sıvı ve camda orası güvenilir değildir.",
                            f"Beyond {half:.1f} Å (half the cell) atoms see their own images; in a liquid or glass that part is not reliable."))
    return r


def hydrogen_bonds(a, sym, r_da: float, ang: float, donors: tuple, acceptors: tuple):
    """Hydrogen bonds of one frame: arrays (donor, hydrogen, acceptor, D-A distance, angle H-D-A in degrees)."""
    h = np.nonzero(sym == "H")[0]
    empty = tuple(np.zeros(0, int) for _ in range(3)) + (np.zeros(0), np.zeros(0))
    cut = {("H", d): 1.25 for d in donors if d in sym}
    if not len(h) or not cut:
        return empty
    i, j, d, v = neighbours(a, cut)
    k = sym[i] == "H"
    i, j, d, v = i[k], j[k], d[k], v[k]
    o = np.lexsort((d, i))                                          # the donor is the closest heavy atom
    i, j, v = i[o], j[o], v[o]
    first = np.r_[True, i[1:] != i[:-1]] if len(i) else np.zeros(0, bool)
    hyd, don, dh = i[first], j[first], -v[first]                     # vector donor -> hydrogen
    if not len(hyd):
        return empty
    ii, jj, dd, vv = neighbours(a, r_da)
    k = np.isin(sym[ii], donors) & np.isin(sym[jj], acceptors)
    ii, jj, dd, vv = ii[k], jj[k], dd[k], vv[k]
    o = np.argsort(ii, kind="stable")
    ii, jj, dd, vv = ii[o], jj[o], dd[o], vv[o]
    s, e = np.searchsorted(ii, don, "left"), np.searchsorted(ii, don, "right")
    rep = np.repeat(np.arange(len(don)), e - s)
    idx = np.concatenate([np.arange(x, y) for x, y in zip(s, e)]) if len(rep) else np.zeros(0, int)
    if not len(idx):
        return empty
    u = dh[rep] / np.linalg.norm(dh[rep], axis=1, keepdims=True)
    c = np.degrees(np.arccos(np.clip((u * vv[idx]).sum(1) / dd[idx], -1, 1)))
    ok = c <= ang
    return don[rep][ok], hyd[rep][ok], jj[idx][ok], dd[idx][ok], c[ok]


@analysis("hbonds", "Hidrojen bağları", "Hydrogen bonds", "Sayısı, uzunluğu, açısı ve ne kadar yaşadığı.", "How many, how long, at what angle, and how long they live.",
          (Param("r_da", "Verici–alıcı en çok (Å)", "Donor–acceptor at most (Å)", 3.5), Param("angle", "H–verici–alıcı açısı en çok (°)", "Angle H–donor–acceptor at most (°)", 30),
           Param("donors", "Vericiler", "Donors", "O, N, F"), Param("acceptors", "Alıcılar", "Acceptors", "O, N, F"), Param("frames", "En çok kare", "Frames at most", 500)))
def hbonds(tr, p, tick) -> Result:
    if "H" not in tr.elements:
        raise AnalysisError(L("Yapıda hidrojen yok.", "There is no hydrogen in the structure."))
    names = lambda s: tuple(w for w in elements(",".join(q for q in str(s).replace(" ", "").split(",") if q.capitalize() in tr.elements), tr.symbols))  # noqa: E731
    don, acc = names(p.get("donors", "O,N,F")), names(p.get("acceptors", "O,N,F"))
    if not don or not acc:
        raise AnalysisError(L("Yapıda O, N ya da F gibi bir verici/alıcı yok.", "There is no donor or acceptor such as O, N or F."))
    ks, fr = tr.sample(int(number(p, "frames", 1, 100000)), equal_steps=True)
    r_da, ang = number(p, "r_da", 2.0, 5.0), number(p, "angle", 5, 90)
    cnt, dist, angs, types, sets = [], [], [], Counter(), []
    for n, a in enumerate(fr):
        tick(n / len(fr))
        d, h, q, r_, c = hydrogen_bonds(a, tr.symbols, r_da, ang, don, acc)
        cnt.append(len(d))
        dist.append(r_)
        angs.append(c)
        types.update(f"{x}–H···{y}" for x, y in zip(tr.symbols[d], tr.symbols[q]))
        sets.append(set((h * tr.natoms + q).tolist()))
    cnt = np.array(cnt, float)
    r = Result("hbonds")
    nh = int((tr.symbols == "H").sum())
    r.lines.append(L(f"Kare başına {pm(cnt.mean(), block_error(cnt))} hidrojen bağı", f"{pm(cnt.mean(), block_error(cnt))} hydrogen bonds per frame"))
    r.values.update(per_frame=float(cnt.mean()), per_hydrogen=float(cnt.mean() / nh))
    if cnt.sum() == 0:
        return r
    dist, angs = np.concatenate(dist), np.concatenate(angs)
    r.lines.append(L(f"Verici–alıcı uzaklığı {dist.mean():.3f} Å, açı {angs.mean():.1f}°", f"Donor–acceptor distance {dist.mean():.3f} Å, angle {angs.mean():.1f}°"))
    r.values.update(distance_a=float(dist.mean()), angle_deg=float(angs.mean()))
    r.tables.append(Table(L("Türler", "Types"), [L("tür", "type"), L("kare başına", "per frame"), "%"], [[k, f"{v / len(fr):.2f}", f"{100 * v / len(dist):.1f}"] for k, v in types.most_common()]))
    t = ks * tr.dt_fs / 1000 if tr.time_known else ks
    if len(fr) > 3:
        r.plots.append(Plot(L("Hidrojen bağı sayısı", "Number of hydrogen bonds"), "ps" if tr.time_known else L("kare", "frame"), "", [("", t, cnt)]))
    r.plots += [Plot(L("Verici–alıcı uzaklığı", "Donor–acceptor distance"), "Å", L("olasılık", "probability"), [("", *_hist(dist, 2.2, r_da, 50))]),
                Plot(L("Açı H–verici–alıcı", "Angle H–donor–acceptor"), "°", L("olasılık", "probability"), [("", *_hist(angs, 0, ang, 30))])]
    if len(fr) >= 20:
        from core.analysis.dynamics import fold_time, integral_time, survival
        lag, c = survival(sets)
        step = float(ks[1] - ks[0]) * tr.dt_fs / 1000
        tau, full = integral_time(lag * step, c)
        r.plots.append(Plot(L("Bağın sonra da var olma olasılığı C(t)", "Chance that a bond exists again later, C(t)"), "ps" if tr.time_known else L("kare", "frame"), "", [("", lag * (step if tr.time_known else step * 1000 / tr.dt_fs), c)]))
        if tr.time_known and full:
            r.lines.append(L(f"Ömür (aralıklı, C(t) integrali): {tau:.3g} ps", f"Lifetime (intermittent, integral of C(t)): {tau:.3g} ps"))
            r.values["lifetime_ps"] = tau
        elif tr.time_known and fold_time(lag * step, c):
            r.values["fold_ps"] = fold_time(lag * step, c)
            r.lines.append(L(f"C(t) {r.values['fold_ps']:.3g} ps sonra 1/e'ye iniyor; tam ömür için koşu kısa.", f"C(t) falls to 1/e after {r.values['fold_ps']:.3g} ps; the run is too short for the full lifetime."))
        elif tr.time_known:
            r.warnings.append(L("Koşu hidrojen bağı ömrü için kısa: C(t) sıfıra inmiyor.", "The run is too short for a hydrogen-bond lifetime: C(t) does not reach zero."))
    return r


@analysis("species", "Moleküller ve parçalar", "Molecules and fragments", "Yapıda hangi moleküller var; koşu sırasında bağ koptu ya da kuruldu mu?", "Which molecules there are, and whether bonds broke or formed during the run.",
          (FACTOR, Param("frames", "En çok kare", "Frames at most", 200)))
def species(tr, p, tick) -> Result:
    cut = bond_cutoffs(tr.symbols, number(p, "factor", 0.8, 2.0))
    ks, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    per = []
    for n, a in enumerate(fr):
        tick(n / len(fr))
        _lab, groups = molecules(a, cut=cut)
        per.append(Counter(formula(tr.symbols[g]) for g in groups))
    names = [k for k, _v in sum(per, Counter()).most_common()]
    r = Result("species")
    tab = np.array([[c.get(k, 0) for k in names] for c in per], float)
    r.tables.append(Table(L("Parçalar", "Fragments"), [L("formül", "formula"), L("ilk kare", "first frame"), L("son kare", "last frame"), L("ortalama", "mean")],
                          [[k, int(tab[0, i]), int(tab[-1, i]), f"{tab[:, i].mean():.2f}"] for i, k in enumerate(names[:30])]))
    r.values.update(first=dict(per[0]), last=dict(per[-1]))
    r.lines.append(L("Son karede: ", "In the last frame: ") + ", ".join(f"{v} {k}" for k, v in per[-1].most_common(6)))
    if len(fr) > 1:
        moved = [k for i, k in enumerate(names) if tab[:, i].max() != tab[:, i].min()]
        if moved:
            r.warnings.append(L("Bağlar değişti (tepkime, proton atlaması ya da bağ sınırına yakın titreşim): ", "Bonds changed (reaction, proton transfer, or vibration near the bond limit): ") + ", ".join(moved[:6]))
            t = ks * tr.dt_fs / 1000 if tr.time_known else ks
            r.plots.append(Plot(L("Parça sayıları", "Number of fragments"), "ps" if tr.time_known else L("kare", "frame"), "", [(k, t, tab[:, names.index(k)]) for k in moved[:6]]))
        else:
            r.lines.append(L("Koşu boyunca hiçbir bağ kopmadı ya da kurulmadı.", "No bond broke or formed during the run."))
    return r


@analysis("profile", "Yoğunluk profili ve haritası", "Density profile and map", "Elementler bir eksen boyunca nerede? Yüzey, arayüz, gözenek ve sıvı katmanları için.", "Where the elements are along an axis: surfaces, interfaces, pores, liquid layers.",
          (Param("axis", "Eksen (a, b, c)", "Axis (a, b, c)", "c"), Param("elements", "Elementler", "Elements", "auto"), Param("bin", "Dilim (Å)", "Slice (Å)", 0.2), Param("cube", "3B harita (.cube)", "3D map (.cube)", "hayır", "evet / hayır", "yes / no"), FRAMES))
def profile(tr, p, tick) -> Result:
    if abs(np.linalg.det(tr.frames[0].cell.array)) < 1e-6:
        raise AnalysisError(L("Profil için hücre gerekir.", "A profile needs a cell."))
    ax = str(p.get("axis", "c")).strip().lower()
    if ax not in ("a", "b", "c", "x", "y", "z"):
        raise AnalysisError(L("Eksen a, b ya da c olmalı.", "The axis must be a, b or c."))
    k = "abc".index(ax) if ax in "abc" else "xyz".index(ax)
    el = elements(p.get("elements"), tr.symbols) or tr.elements
    _n, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    h = np.mean([heights(f.cell.array)[k] for f in fr])
    bins = max(5, int(round(h / number(p, "bin", 0.02, 5.0))))
    m = tr.frames[0].get_masses()
    prof = {x: np.zeros(bins) for x in el}
    mass, n2 = np.zeros(bins), 60
    o = [i for i in range(3) if i != k]
    flat = {x: np.zeros((n2, n2)) for x in el}
    for n, f in enumerate(fr):
        tick(n / len(fr))
        s = np.mod(f.get_scaled_positions(wrap=False), 1.0)
        v = f.get_volume() / bins
        b = np.minimum((s[:, k] * bins).astype(int), bins - 1)
        mass += np.bincount(b, m, bins) * 1.66053907 / v / len(fr)
        for x in el:
            i = tr.index(x)
            prof[x] += np.bincount(b[i], minlength=bins) / v / len(fr)
            flat[x] += np.histogram2d(s[i, o[0]], s[i, o[1]], n2, ((0, 1), (0, 1)))[0] / len(fr)
    z = (np.arange(bins) + 0.5) / bins * h
    r = Result("profile")
    ea = "abc"[k]
    r.plots += [Plot(L(f"{ea} ekseni boyunca atom yoğunluğu", f"Atom density along {ea}"), "Å", "1/Å³", [(x, z, prof[x]) for x in el]), Plot(L("Kütle yoğunluğu", "Mass density"), "Å", "g/cm³", [("", z, mass)])]
    c = np.mean([f.cell.lengths() for f in fr], 0)
    for x in el[:4]:
        r.plots.append(Plot(L(f"{x}: {'abc'[o[0]]}–{'abc'[o[1]]} düzleminde", f"{x}: in the {'abc'[o[0]]}–{'abc'[o[1]]} plane"), f"{'abc'[o[0]]} (Å)", f"{'abc'[o[1]]} (Å)", [], "map", image=(flat[x].T, (0, c[o[0]], 0, c[o[1]]))))
    empty = mass < 0.02 * mass.max()
    run = _longest_run(np.r_[empty, empty])
    gap = min(run, bins) * h / bins
    r.values.update(empty_gap_a=float(gap), height_a=float(h))
    if gap > 3:
        r.lines.append(L(f"En geniş boşluk {gap:.1f} Å", f"Widest empty gap {gap:.1f} Å"))
    top = {x: float(z[prof[x].argmax()]) for x in el}
    r.lines.append(L("En yoğun olduğu yer: ", "Densest at: ") + ", ".join(f"{x} {v:.1f} Å" for x, v in top.items()))
    r.tables.append(Table(L("Profil", "Profile"), ["Å", *el, "g/cm³"], [[f"{z[i]:.3f}", *(f"{prof[x][i]:.5f}" for x in el), f"{mass[i]:.4f}"] for i in range(bins)]))
    if str(p.get("cube", "")).strip().lower() in ("evet", "yes", "1", "true"):
        for x in el:
            r.files[f"density_{x}.cube"] = _cube(tr, fr, x)
    return r


def _longest_run(b):
    best = cur = 0
    for q in b:
        cur = cur + 1 if q else 0
        best = max(best, cur)
    return best


def _cube(tr, fr, x, step=0.4):
    """Occupation density of an element as a Gaussian cube file (atoms per bohr cubed)."""
    b = 0.529177210903
    cell = np.mean([f.cell.array for f in fr], 0)
    n = np.maximum(np.round(np.linalg.norm(cell, axis=1) / step).astype(int), 4)
    g = np.zeros(n)
    for f in fr:
        s = np.minimum((np.mod(f.get_scaled_positions(wrap=False)[tr.index(x)], 1.0) * n).astype(int), n - 1)
        np.add.at(g, tuple(s.T), 1.0)
    g *= g.size / (abs(np.linalg.det(cell)) / b ** 3) / len(fr)
    a = fr[-1]
    out = [f"{x} density", "atoms per bohr^3, averaged over frames", f"{len(a):5d} 0.0 0.0 0.0"]
    out += [f"{n[i]:5d} " + " ".join(f"{q:12.6f}" for q in cell[i] / n[i] / b) for i in range(3)]
    out += [f"{z:5d} {float(z):.1f} " + " ".join(f"{q:12.6f}" for q in pos / b) for z, pos in zip(a.get_atomic_numbers(), a.positions)]
    v = g.reshape(-1, n[2])
    for row in v:
        out += [" ".join(f"{q:.5E}" for q in row[i:i + 6]) for i in range(0, len(row), 6)]
    return "\n".join(out) + "\n"


@analysis("layers", "Atom katmanları", "Atomic layers", "Yüzey ya da katmanlı yapıda düzlem aralıkları ve buruşma.", "Plane spacings and rumpling of a surface or a layered structure.",
          (Param("axis", "Eksen (a, b, c)", "Axis (a, b, c)", "c"), Param("gap", "Katmanları ayıran boşluk (Å)", "Gap that separates layers (Å)", 0.6), Param("elements", "Elementler", "Elements", "auto")))
def layers(tr, p, tick) -> Result:
    a = tr.frames[-1]
    if abs(np.linalg.det(a.cell.array)) < 1e-6:
        raise AnalysisError(L("Katmanlar için hücre gerekir.", "Layers need a cell."))
    k = {"a": 0, "b": 1, "c": 2, "x": 0, "y": 1, "z": 2}.get(str(p.get("axis", "c")).strip().lower())
    if k is None:
        raise AnalysisError(L("Eksen a, b ya da c olmalı.", "The axis must be a, b or c."))
    el = elements(p.get("elements"), tr.symbols) or tr.elements
    idx = np.nonzero(np.isin(tr.symbols, el))[0]
    _q, fr = tr.sample(200)
    h = float(np.mean([heights(f.cell.array)[k] for f in fr]))
    u = tr.unwrapped()
    inv = np.linalg.inv(a.cell.array)
    z = np.mod((u.mean(0) @ inv)[idx, k], 1.0) * h
    o = np.argsort(z)
    z, idx = z[o], idx[o]
    gaps = np.r_[np.diff(z), z[0] + h - z[-1]]
    cut = int(np.argmax(gaps))                                       # start above the widest gap
    z = np.r_[z[cut + 1:], z[:cut + 1] + h] if cut + 1 < len(z) else z
    idx = np.r_[idx[cut + 1:], idx[:cut + 1]] if cut + 1 < len(idx) else idx
    br = np.nonzero(np.diff(z) > number(p, "gap", 0.02, 10))[0] + 1
    zz, ii = np.split(z, br), np.split(idx, br)
    r, rows, mid = Result("layers"), [], []
    for n, (q, i) in enumerate(zip(zz, ii)):
        mid.append(float(q.mean()))
        rows.append([n + 1, formula(tr.symbols[i]), len(i), f"{q.mean() - z[0]:.3f}", f"{q.max() - q.min():.3f}", f"{mid[-1] - mid[-2]:.3f}" if n else "–"])
    r.tables.append(Table(L("Katmanlar (zaman ortalaması)", "Layers (time average)"), ["#", L("içerik", "content"), L("atom", "atoms"), L("yükseklik Å", "height Å"), L("buruşma Å", "rumpling Å"), L("alttakine uzaklık Å", "to the one below Å")], rows))
    r.values.update(layers=len(mid), spacing_a=[round(q, 4) for q in np.diff(mid).tolist()], widest_gap_a=float(gaps.max()))
    r.lines.append(L(f"{len(mid)} katman; en geniş boşluk {gaps.max():.2f} Å", f"{len(mid)} layers; widest gap {gaps.max():.2f} Å"))
    if len(mid) > 2:
        r.plots.append(Plot(L("Katman aralıkları", "Layer spacings"), L("katman", "layer"), "Å", [("", np.arange(2, len(mid) + 1), np.diff(mid))]))
    return r

