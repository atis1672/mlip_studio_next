"""Analyses of the local order: crystal type of each atom, short-range order of an alloy, point defects, polyhedra, glass network."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from core.analysis.base import METALS, AnalysisError, L, Param, Plot, Result, Table, analysis, bond_cutoffs, elements, neighbours, number
from core.analysis.dynamics import guess_centre
from core.analysis.trajectory import load

FRAMES = Param("frames", "En çok kare", "Frames at most", 40)
KINDS = ("fcc", "hcp", "bcc", "ico", "other")


def nearest(atoms, count: int, start: float = 4.0):
    """Vectors to the count nearest neighbours of each atom (N x count x 3) and their indices, nearest first."""
    rc = start
    n = len(atoms)
    for _ in range(12):
        i, j, d, v = neighbours(atoms, rc)
        c = np.bincount(i, minlength=n)
        if c.min() >= count or (not atoms.pbc.any() and rc > 12):
            break
        rc *= 1.25
    else:
        raise AnalysisError(L("Yeterli komşu yok.", "There are not enough neighbours."))
    o = np.lexsort((d, i))
    i, j, v = i[o], j[o], v[o]
    s = np.searchsorted(i, np.arange(n))
    ok = c >= count
    k = np.where(ok, s, 0)[:, None] + np.arange(count)
    k = np.minimum(k, len(i) - 1)
    return v[k], j[k], ok


def _signature(v, rc):
    """For each neighbour: common neighbours, bonds among them, largest number of bonds at one of them."""
    dist = np.linalg.norm(v[:, :, None] - v[:, None, :], axis=-1)
    adj = (dist < rc[:, None, None]) & (dist > 1e-6)
    ncn = adj.sum(2)
    sub = adj[:, :, :, None] & adj[:, :, None, :] & adj[:, None, :, :]
    return ncn, sub.sum((2, 3)) // 2, sub.sum(3).max(2)


def crystal_types(atoms) -> np.ndarray:
    """fcc, hcp, bcc, ico or other for each atom: adaptive common neighbour analysis (Stukowski 2012); 0..4 as in KINDS."""
    v, _j, ok = nearest(atoms, 14)
    d = np.linalg.norm(v, axis=2)
    k = (1 + np.sqrt(2)) / 2
    out = np.full(len(atoms), 4)
    for part in np.array_split(np.arange(len(atoms)), max(1, len(atoms) // 2000)):
        a, b, c = _signature(v[part, :12], k * d[part, :12].mean(1))
        f421, f422, f555 = ((a == 4) & (b == 2) & (c == 1)).sum(1), ((a == 4) & (b == 2) & (c == 2)).sum(1), ((a == 5) & (b == 5)).sum(1)
        t = np.where(f421 == 12, 0, np.where((f421 == 6) & (f422 == 6), 1, np.where(f555 == 12, 3, 4)))
        a, b, c = _signature(v[part], k * 0.5 * (2 / np.sqrt(3) * d[part, :8].mean(1) + d[part, 8:14].mean(1)))
        bcc = (((a == 6) & (b == 6)).sum(1) == 8) & (((a == 4) & (b == 4)).sum(1) == 6)
        out[part] = np.where((t == 4) & bcc, 2, t)
    out[~ok] = 4
    return out


def steinhardt(atoms, l: int, count: int = 12) -> np.ndarray:
    """Bond-orientational order q_l of each atom over its count nearest neighbours."""
    from scipy.special import eval_legendre
    v, _j, _ok = nearest(atoms, count)
    u = v / np.linalg.norm(v, axis=2, keepdims=True)
    c = np.clip(np.einsum("nik,njk->nij", u, u), -1, 1)              # addition theorem: no spherical harmonics needed
    return np.sqrt(np.maximum(eval_legendre(l, c).mean((1, 2)), 0))


@analysis("crystal", "Kristal türü (fcc, hcp, bcc)", "Crystal type (fcc, hcp, bcc)", "Her atomun çevresi hangi örgüye benziyor; erime, faz dönüşümü, kusur çevresi. Metaller ve alaşımlar için.",
          "Which lattice each atom's surroundings look like; melting, phase change, defects. For metals and alloys.", (FRAMES,))
def crystal(tr, p, tick) -> Result:
    if tr.natoms < 15 and not tr.periodic:
        raise AnalysisError(L("Bu analiz için en az 15 atom gerekir.", "This analysis needs at least 15 atoms."))
    ks, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    sh = np.zeros((len(fr), 5))
    for n, a in enumerate(fr):
        tick(n / len(fr))
        sh[n] = np.bincount(crystal_types(a), minlength=5) / tr.natoms * 100
    names = {"other": L("öteki", "other"), "ico": L("ikozahedral", "icosahedral")}
    r = Result("crystal", values={k: float(v) for k, v in zip(KINDS, sh.mean(0))})
    q4, q6 = steinhardt(fr[-1], 4), steinhardt(fr[-1], 6)
    r.values.update(q4=float(q4.mean()), q6=float(q6.mean()))
    r.lines.append(", ".join(f"{names.get(k, k)} {v:.1f} %" for k, v in zip(KINDS, sh.mean(0)) if v > 0.05))
    r.tables.append(Table(L("Atomların payı (%)", "Share of atoms (%)"), [L("tür", "type"), L("ilk kare", "first frame"), L("son kare", "last frame"), L("ortalama", "mean")],
                          [[names.get(k, k), f"{sh[0, i]:.1f}", f"{sh[-1, i]:.1f}", f"{sh[:, i].mean():.1f}"] for i, k in enumerate(KINDS)]))
    if len(fr) > 2:
        t = ks * tr.dt_fs / 1000 if tr.time_known else ks
        r.plots.append(Plot(L("Zamanla kristal türleri", "Crystal types over time"), "ps" if tr.time_known else L("kare", "frame"), "%", [(names.get(k, k), t, sh[:, i]) for i, k in enumerate(KINDS) if sh[:, i].any()]))
    h4, h6 = (np.histogram(q, 60, (0, 0.8)) for q in (q4, q6))
    x = 0.5 * (h4[1][1:] + h4[1][:-1])
    r.plots.append(Plot(L("Bağ yönelim düzeni (son kare)", "Bond-orientational order (last frame)"), "q", L("atom", "atoms"), [("q4", x, h4[0]), ("q6", x, h6[0])]))
    r.lines.append(f"q4 = {q4.mean():.3f}, q6 = {q6.mean():.3f}" + L("  (ideal fcc 0,191 / 0,575; hcp 0,097 / 0,485)", "  (perfect fcc 0.191 / 0.575; hcp 0.097 / 0.485)"))
    if any(e not in METALS for e in tr.elements):
        r.warnings.append(L("Bu ölçüt metal örgüler içindir; oksit ve moleküllerde \"öteki\" çıkması olağandır.", "This measure is meant for metal lattices; \"other\" is normal in oxides and molecules."))
    return r


@analysis("order", "Alaşımda kısa menzil düzeni", "Short-range order in an alloy", "Warren–Cowley α: atomlar farklı komşuyu mu (α < 0), benzerini mi (α > 0) seçiyor?",
          "Warren-Cowley α: do atoms prefer unlike (α < 0) or like neighbours (α > 0)?",
          (Param("elements", "Karışan elementler", "Mixing elements", "auto", "aynı örgüyü paylaşanlar", "those that share a lattice"), Param("cutoff", "İlk kabuk (Å)", "First shell (Å)", "auto"), FRAMES))
def order(tr, p, tick) -> Result:
    el = elements(p.get("elements"), tr.symbols) or [e for e in tr.elements if e in METALS]
    if len(el) < 2:
        raise AnalysisError(L("Bu analiz en az iki karışan element ister.", "This analysis needs at least two mixing elements."))
    k = np.nonzero(np.isin(tr.symbols, el))[0]
    sy = tr.symbols[k]
    _q, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    if str(p.get("cutoff", "auto")).strip().lower() in ("", "auto"):
        a = fr[0][k]
        v, _j, _ok = nearest(a, 14)
        d = np.sort(np.linalg.norm(v, axis=2).mean(0))
        g = np.diff(d)
        c = 7 + int(np.argmax(g[7:])) if len(g) > 7 else len(d) - 2  # the largest step behind the 8th neighbour
        rc = float(0.5 * (d[c] + d[c + 1])) if g[c] > 0.03 * d[c] else float(1.2 * d[:12].mean())
    else:
        rc = number(p, "cutoff", 1.0, 10)
    conc = {e: (sy == e).mean() for e in el}
    n = np.zeros((len(el), len(el)))
    for f, a in enumerate(fr):
        tick(f / len(fr))
        i, j, _d, _v = neighbours(a[k], rc)
        for x, e in enumerate(el):
            for y, g in enumerate(el):
                n[x, y] += ((sy[i] == e) & (sy[j] == g)).sum()
    share = n / np.maximum(n.sum(1, keepdims=True), 1)
    al = 1 - share / np.array([conc[e] for e in el])[None]
    r = Result("order", values={"cutoff_a": rc, "alpha": {f"{e}-{g}": float(al[x, y]) for x, e in enumerate(el) for y, g in enumerate(el)}, "neighbours": float(n.sum() / len(fr) / len(k))})
    r.tables.append(Table("Warren–Cowley α", [L("merkez \\ komşu", "centre \\ neighbour"), *el], [[e, *(f"{al[x, y]:+.3f}" for y in range(len(el)))] for x, e in enumerate(el)]))
    r.lines.append(L(f"İlk kabuk {rc:.2f} Å, ortalama {n.sum() / len(fr) / len(k):.1f} komşu", f"First shell {rc:.2f} Å, {n.sum() / len(fr) / len(k):.1f} neighbours on average"))
    for x, e in enumerate(el):
        for y in range(x + 1, len(el)):
            v = al[x, y]
            r.lines.append(f"{e}–{el[y]}: α = {v:+.3f} " + (L("(farklı komşu yeğleniyor: düzenlenme)", "(unlike neighbours preferred: ordering)") if v < -0.05 else L("(benzer komşu yeğleniyor: ayrışma)", "(like neighbours preferred: segregation)") if v > 0.05 else L("(rastgeleye yakın)", "(close to random)")))
    return r


def assign_sites(atoms, ref):
    """Site of ref nearest to each atom, distance, after taking out a common shift. Cells may differ in size."""
    inv = np.linalg.inv(ref.cell.array)
    f, s = atoms.get_scaled_positions(wrap=False), ref.positions @ inv
    shift = np.zeros(3)
    for _ in range(3):
        own, dist, vec = np.empty(len(f), int), np.empty(len(f)), np.empty((len(f), 3))
        for part in np.array_split(np.arange(len(f)), max(1, len(f) * len(s) // 2_000_000)):
            d = f[part][:, None] - shift - s[None]
            d -= np.round(d) * ref.pbc
            c = d @ ref.cell.array
            q = (c ** 2).sum(2)
            own[part] = q.argmin(1)
            dist[part] = np.sqrt(q.min(1))
            vec[part] = d[np.arange(len(part)), own[part]]
        shift = shift + np.median(vec, 0)
    return own, dist


@analysis("defects", "Nokta kusurları", "Point defects", "Referans yapıya göre boş yerler, ara yer atomları ve yer değiştirenler.", "Vacancies, interstitials and antisites against a reference structure.",
          (Param("reference", "Kusursuz yapı", "Perfect structure", "", "dosya yolu; boş: ilk kare", "file path; empty: the first frame"), Param("moved", "Yerinden oynamış say (Å)", "Count as displaced (Å)", 0.6), Param("frames", "En çok kare", "Frames at most", 100)))
def defects(tr, p, tick) -> Result:
    if not tr.periodic:
        raise AnalysisError(L("Kusur sayımı periyodik bir hücre ister.", "Counting defects needs a periodic cell."))
    path = str(p.get("reference", "") or "").strip()
    if path and not Path(path).exists():
        raise AnalysisError(L(f"Dosya yok: {path}", f"No such file: {path}"))
    ref = load(path).frames[0] if path else tr.frames[0]
    r = Result("defects")
    if not path and len(tr) == 1:
        raise AnalysisError(L("Tek karede kusur saymak için kusursuz yapının dosyasını verin.", "To count defects in a single frame give the file of the perfect structure."))
    rs = np.array(ref.get_chemical_symbols())
    q = np.linalg.norm(ref.cell.array, axis=1) - np.linalg.norm(tr.frames[0].cell.array, axis=1)
    if np.abs(q).max() > 0.12 * np.linalg.norm(ref.cell.array, axis=1).max():
        raise AnalysisError(L("Kusursuz yapının hücresi bu yapıdan çok farklı; aynı süper hücreyi verin.", "The cell of the perfect structure is too different; give the same supercell."))
    ks, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    lim = number(p, "moved", 0.05, 5)
    ser = np.zeros((len(fr), 4))
    for n, a in enumerate(fr):
        tick(n / len(fr))
        own, d = assign_sites(a, ref)
        c = np.bincount(own, minlength=len(ref))
        extra = c[own] > 1
        ser[n] = (c == 0).sum(), len(a) - (c > 0).sum(), ((rs[own] != tr.symbols) & ~extra).sum(), (d > lim).sum()
    vac = Counter(rs[c == 0].tolist())
    inter = []
    for s in np.nonzero(c > 1)[0]:
        here = np.nonzero(own == s)[0]
        good = [i for i in here[np.argsort(d[here])] if tr.symbols[i] == rs[s]] or list(here)
        inter += [tr.symbols[i] for i in here if i != good[0]]
    anti = Counter(f"{x}@{y}" for x, y in zip(tr.symbols[~extra], rs[own][~extra]) if x != y)
    txt = lambda c_: ", ".join(f"{v} {k}" for k, v in Counter(c_).items()) or "0"  # noqa: E731
    r.values.update(vacancies=dict(vac), interstitials=dict(Counter(inter)), antisites=dict(anti), displaced=int(ser[-1, 3]))
    r.lines += [L(f"Son karede boş yer: {txt(vac)}", f"Vacancies in the last frame: {txt(vac)}"), L(f"Ara yer atomu: {txt(inter)}", f"Interstitials: {txt(inter)}"),
                L(f"Yanlış yerde: {txt(anti)}", f"Antisites: {txt(anti)}"), L(f"Yerinden {lim:g} Å'dan çok oynamış: {int(ser[-1, 3])}", f"Displaced by more than {lim:g} Å: {int(ser[-1, 3])}")]
    rows = [[L("boş yer", "vacancy"), int(s), rs[s], *(f"{v:.3f}" for v in ref.positions[s])] for s in np.nonzero(c == 0)[0][:200]]
    rows += [[L("ara yer", "interstitial"), int(i), tr.symbols[i], *(f"{v:.3f}" for v in fr[-1].positions[i])] for i in np.nonzero(extra)[0][:200]]
    if rows:
        r.tables.append(Table(L("Kusurların yeri (son kare)", "Where the defects are (last frame)"), [L("tür", "type"), "no", L("element", "element"), "x", "y", "z"], rows))
    if len(fr) > 2:
        t = ks * tr.dt_fs / 1000 if tr.time_known else ks
        r.plots.append(Plot(L("Kusur sayısı", "Number of defects"), "ps" if tr.time_known else L("kare", "frame"), "", [(n_, t, ser[:, i]) for i, n_ in enumerate((L("boş yer", "vacancies"), L("ara yer", "interstitials"), L("yanlış yerde", "antisites")))]))
    return r


@analysis("polyhedra", "Çokyüzlüler ve eğilme", "Polyhedra and tilting", "Oktahedra/tetrahedra bozulması, merkez kayması, köşe açısı (B–X–B); perovskit, oksit ve MOF düğümleri.",
          "Distortion of octahedra/tetrahedra, off-centre shift, corner angle (B-X-B); perovskites, oxides, MOF nodes.",
          (Param("centre", "Merkez element", "Centre element", "auto"), Param("ligand", "Köşe elementleri", "Corner elements", "auto"), Param("factor", "Bağ sınırı (× kovalent yarıçaplar)", "Bond limit (× covalent radii)", 1.25), FRAMES))
def polyhedra(tr, p, tick) -> Result:
    from scipy.spatial import ConvexHull, QhullError
    cen = elements(p.get("centre"), tr.symbols)
    lig = elements(p.get("ligand"), tr.symbols) or [e for e in tr.elements if e in ("O", "F", "Cl", "Br", "I", "S", "Se", "N", "Te")]
    if not lig:
        raise AnalysisError(L("Köşe elementi bulunamadı (O, F, Cl, N ...).", "No corner element was found (O, F, Cl, N ...)."))
    fac = number(p, "factor", 0.8, 2.0)
    cut = {k: v for k, v in bond_cutoffs(tr.symbols, fac).items() if (k[0] in lig) != (k[1] in lig)}
    if not cen:                                                         # the metal with four to six corners, the smallest one first
        i, j, _d, _v = neighbours(tr.frames[0], cut)
        s = tr.symbols[i]
        cn = {e: (s == e).sum() / (tr.symbols == e).sum() for e in tr.elements if e not in lig and e != "H"}
        good = sorted((e for e in cn if 3.5 < cn[e] < 6.6), key=lambda e: (e not in METALS, abs(cn[e] - 6)))
        cen = good[:1] or [guess_centre(tr)]
    c0 = cen[0]
    ks, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    rec, bridge, tol = {4: [], 6: []}, [], []
    counts = Counter()
    for n, a in enumerate(fr):
        tick(n / len(fr))
        i, j, d, v = neighbours(a, cut)
        k = np.isin(tr.symbols[i], cen) & np.isin(tr.symbols[j], lig)
        ii, jj, dd, vv = i[k], j[k], d[k], v[k]
        o = np.argsort(ii, kind="stable")
        ii, jj, dd, vv = ii[o], jj[o], dd[o], vv[o]
        for c in np.unique(ii):
            q = vv[np.searchsorted(ii, c):np.searchsorted(ii, c, "right")]
            m = len(q)
            counts[m] += 1
            if m not in rec:
                continue
            le = np.linalg.norm(q, axis=1)
            u = q / le[:, None]
            ang = np.degrees(np.arccos(np.clip(u @ u.T, -1, 1)))[np.triu_indices(m, 1)]
            if m == 6:
                ang = np.sort(ang)[:12]
                ideal = 90.0
            else:
                ideal = 109.4712206
            try:
                vol = ConvexHull(q).volume
            except QhullError:
                continue
            l0 = (vol * 3 / 4) ** (1 / 3) if m == 6 else (vol * 9 * np.sqrt(3) / 8) ** (1 / 3)
            rec[m].append((le.mean(), le.max() - le.min(), ((le / l0) ** 2).mean(), ((ang - ideal) ** 2).sum() / (len(ang) - 1), np.linalg.norm(q.mean(0)), vol))
        # corners shared by two centres
        o = np.argsort(jj, kind="stable")
        jx, vx = jj[o], -vv[o]
        s = np.unique(jx, return_index=True)[1]
        e = np.r_[s[1:], len(jx)]
        for x, y in zip(s, e):
            if y - x >= 2:
                w = vx[x:y] / np.linalg.norm(vx[x:y], axis=1, keepdims=True)
                bridge += np.degrees(np.arccos(np.clip(w @ w.T, -1, 1)))[np.triu_indices(y - x, 1)].tolist()
        if n % 5 == 0:
            t = _tolerance(a, tr, c0, lig, dd[tr.symbols[ii] == c0])
            if t:
                tol.append(t)
    r = Result("polyhedra")
    name = "/".join(cen)
    tot = sum(counts.values())
    if not tot:
        raise AnalysisError(L(f"{name} çevresinde köşe atomu yok.", f"There are no corner atoms around {name}."))
    r.lines.append(L(f"{name} çevresinde köşe sayısı: ", f"Corners around {name}: ") + ", ".join(f"{k}: {100 * v / tot:.0f} %" for k, v in sorted(counts.items()) if v / tot > 0.005))
    r.values["corner_share_percent"] = {int(k): 100 * v / tot for k, v in counts.items()}
    rows = []
    for m, lab in ((6, L("oktahedron", "octahedron")), (4, L("tetrahedron", "tetrahedron"))):
        if rec[m]:
            x = np.array(rec[m])
            rows.append([lab, len(x) // len(fr), *(f"{x[:, k].mean():.4g}" for k in range(6))])
            r.values[lab if lab in ("octahedron", "tetrahedron") else {6: "octahedron", 4: "tetrahedron"}[m]] = dict(zip(("mean_bond_a", "bond_spread_a", "quadratic_elongation", "angle_variance_deg2", "off_centre_a", "volume_a3"), x.mean(0).tolist()))
    if rows:
        r.tables.append(Table(L("Çokyüzlüler", "Polyhedra"), [L("tür", "type"), L("kare başına", "per frame"), L("ortalama bağ Å", "mean bond Å"), L("en uzun − en kısa Å", "longest − shortest Å"), L("karesel uzama (ideal 1)", "quadratic elongation (ideal 1)"),
                                                                L("açı varyansı °²", "angle variance °²"), L("merkez kayması Å", "off-centre shift Å"), L("hacim Å³", "volume Å³")], rows))
    if bridge:
        b = np.array(bridge)
        h, e = np.histogram(b, 90, (60, 180), density=True)
        r.plots.append(Plot(f"{name}–X–{name} " + L("açısı", "angle"), "°", L("olasılık", "probability"), [("", 0.5 * (e[1:] + e[:-1]), h)]))
        r.values["bridge_angle_deg"] = float(b.mean())
        far = b.min() > 120                                            # corner-sharing network: the angle measures the tilt
        r.lines.append(L(f"{name}–X–{name} açısı ortalama {b.mean():.1f}°", f"Mean {name}–X–{name} angle {b.mean():.1f}°") + (L(" (180°: eğilme yok)", " (180°: no tilting)") if far else ""))
    if tol:
        r.values["observed_tolerance"] = float(np.mean(tol))
        r.lines.append(L(f"Ölçülen tolerans faktörü {np.mean(tol):.3f} (bağ uzunluklarından; 1: ideal kübik)", f"Observed tolerance factor {np.mean(tol):.3f} (from bond lengths; 1: ideal cubic)"))
    return r


def _tolerance(a, tr, b, lig, bx):
    """d(A-X) / (sqrt(2) d(B-X)) of an ABX3 perovskite, else None."""
    c = {e: int((tr.symbols == e).sum()) for e in tr.elements}
    x = [e for e in lig if c[e] == 3 * c[b]]
    others = [e for e in c if e not in lig and e != b]
    if len(x) != 1 or len(others) != 1 or c[others[0]] != c[b] or not len(bx):
        return None
    k = np.nonzero((tr.symbols == others[0]) | (tr.symbols == x[0]))[0]
    s = a[k]
    i, j, d, _v = neighbours(s, 4.6)
    sy = np.array(s.get_chemical_symbols())
    m = (sy[i] == others[0]) & (sy[j] == x[0])
    o = np.lexsort((d[m], i[m]))
    i, d = i[m][o], d[m][o]
    q = [d[np.searchsorted(i, n):][:12].mean() for n in np.unique(i) if (i == n).sum() >= 12]
    return float(np.mean(q) / (np.sqrt(2) * bx.mean())) if q else None


FORMERS = ("Si", "P", "Ge", "B", "As")


@analysis("network", "Cam ağı (Qⁿ)", "Glass network (Qⁿ)", "Ağ kurucu atomların köprü oksijen sayısı; silikat, fosfat, borat camları.", "Bridging oxygens of each network former; silicate, phosphate, borate glasses.",
          (Param("formers", "Ağ kurucular", "Network formers", "auto", "Si, P, Ge, B, As", "Si, P, Ge, B, As"), Param("factor", "Bağ sınırı (× kovalent yarıçaplar)", "Bond limit (× covalent radii)", 1.25), FRAMES))
def network(tr, p, tick) -> Result:
    fo = elements(p.get("formers"), tr.symbols) or [e for e in FORMERS if e in tr.elements]
    if not fo or "O" not in tr.elements:
        raise AnalysisError(L("Yapıda oksijenli bir ağ kurucu (Si, P, Ge, B, As) yok.", "There is no network former (Si, P, Ge, B, As) with oxygen in the structure."))
    cut = {k: v for k, v in bond_cutoffs(tr.symbols, number(p, "factor", 0.8, 2)).items() if "O" in k and (k[0] in fo or k[1] in fo)}
    _k, fr = tr.sample(int(number(p, "frames", 1, 100000)))
    q = {e: Counter() for e in fo}
    ox = Counter()
    for n, a in enumerate(fr):
        tick(n / len(fr))
        i, j, _d, _v = neighbours(a, cut)
        k = tr.symbols[i] == "O"
        nb = np.bincount(i[k], minlength=tr.natoms)
        ox.update(nb[tr.index("O")].tolist())
        s = np.isin(tr.symbols[i], fo)
        bridge = np.bincount(i[s], (nb[j[s]] >= 2).astype(float), tr.natoms).astype(int)
        for e in fo:
            q[e].update(bridge[tr.index(e)].tolist())
    r = Result("network")
    m = max(max(c) for c in q.values())
    rows, ser = [], []
    for e in fo:
        t = sum(q[e].values())
        v = [100 * q[e][k] / t for k in range(m + 1)]
        rows.append([e, *(f"{x:.1f}" for x in v), f"{sum(k * x for k, x in enumerate(v)) / 100:.3f}"])
        ser.append((e, np.arange(m + 1), np.array(v)))
        r.values[e] = {f"Q{k}": x for k, x in enumerate(v)}
        r.lines.append(f"{e}: " + ", ".join(f"Q{k} {x:.1f} %" for k, x in enumerate(v) if x > 0.5))
    t = sum(ox.values())
    names = {0: L("serbest", "free"), 1: L("köprü olmayan", "non-bridging"), 2: L("köprü", "bridging"), 3: L("üçlü", "three-fold")}
    r.lines.append(L("Oksijenler: ", "Oxygens: ") + ", ".join(f"{names.get(k, k)} {100 * v / t:.1f} %" for k, v in sorted(ox.items())))
    r.values["oxygen_percent"] = {str(k): 100 * v / t for k, v in ox.items()}
    r.tables.append(Table("Qⁿ (%)", [L("element", "element"), *(f"Q{k}" for k in range(m + 1)), L("ortalama n", "mean n")], rows))
    r.plots.append(Plot("Qⁿ", "n", "%", ser, "bars"))
    return r

