"""Pore analysis of a periodic framework (plan stage 32): largest cavity, pore-limiting diameter, void fraction,
accessible and blocked volume, accessible surface area and the pore size distribution.

Own grid-based code on numpy/scipy, so nothing new has to be installed. Zeo++ gives the same quantities with a
Voronoi method, but its licence is not MIT, so it is not bundled; results here are close to it within the grid
spacing. Definitions follow the usual MOF conventions:

* d(x): distance from a point to the nearest atom surface (|x - R| - r_vdW). A probe centre fits where d >= rp.
* LCD (largest cavity diameter, Zeo++ "Di") = 2 max d.
* PLD (pore-limiting diameter, Zeo++ "Df") = largest probe diameter whose free region still runs through the
  periodic structure.
* Accessible: probe-centre regions that run through the structure. Blocked: closed pockets a probe of this size
  can reach only from inside.
* Probe-centre volume: the region where a probe centre fits. Probe-occupiable volume: every point a probe can
  touch (Ongari et al., 2017). Geometric void fraction: rp = 0.
* ASA: Shrake–Rupley points on spheres of radius r_vdW + rp that are outside every other expanded sphere and lie
  in an accessible region.
* PSD: Gelb–Gubbins; each pore point gets the diameter of the largest sphere that contains it and fits the pore.
"""
from __future__ import annotations

import datetime as _dt
import json
import math
from pathlib import Path

import numpy as np
from services.i18n import decimals
from services.i18n.decimals import shown

AMU_G = 1.66053906660e-24
# Probe presets: radius in Å. Any other radius can be typed.
PROBES = [("N₂ 1.86 Å", 1.86), ("He 1.30 Å", 1.30), ("H₂O 1.40 Å", 1.40), ("CO₂ 1.65 Å", 1.65),
          ("CH₄ 1.90 Å", 1.90), ("0 Å (geometric)", 0.0)]
FALLBACK_RADIUS = 2.0
MAX_POINTS = 6_000_000


def radii_for(numbers) -> np.ndarray:
    """van der Waals radii from ASE (Bondi/Alvarez table); elements without a value get 2.0 Å."""
    from ase.data import vdw_radii
    out = []
    for z in numbers:
        r = float(vdw_radii[int(z)]) if int(z) < len(vdw_radii) else float("nan")
        out.append(r if np.isfinite(r) and r > 0 else FALLBACK_RADIUS)
    return np.array(out)


def load(path):
    from ase.io import read
    atoms = read(str(path))
    if not all(atoms.pbc) or atoms.cell.volume < 1e-6:
        raise ValueError("pores: the structure needs a periodic cell in all three directions")
    return atoms


# ---------------------------------------------------------------------------------------------- geometry helpers
def _plane_spacing(cell: np.ndarray) -> np.ndarray:
    vol = abs(np.linalg.det(cell))
    return np.array([vol / np.linalg.norm(np.cross(cell[(i + 1) % 3], cell[(i + 2) % 3])) for i in range(3)])


def _images(frac: np.ndarray, cell: np.ndarray, margin: float, extra=None):
    """Periodic copies of fractional points that lie within `margin` Å of the unit cell. Returns cartesian
    points and the index of the original point for each copy."""
    h = _plane_spacing(cell)
    m = margin / h                                    # margin in fractional units per axis
    n = np.ceil(m).astype(int)
    frac = frac % 1.0
    pts, idx = [], []
    base = np.arange(len(frac))
    for i in range(-n[0], n[0] + 1):
        for j in range(-n[1], n[1] + 1):
            for k in range(-n[2], n[2] + 1):
                f = frac + np.array([i, j, k], float)
                keep = np.all((f > -m) & (f < 1 + m), axis=1)
                if keep.any():
                    pts.append(f[keep])
                    idx.append(base[keep])
    f = np.concatenate(pts) if pts else np.zeros((0, 3))
    return f @ cell, (np.concatenate(idx) if idx else np.zeros(0, int))


def grid_shape(cell: np.ndarray, spacing: float) -> tuple[int, int, int]:
    lengths = np.linalg.norm(cell, axis=1)
    shape = tuple(int(max(8, math.ceil(L / spacing))) for L in lengths)
    if np.prod(shape) > MAX_POINTS:
        raise ValueError(f"pores: grid of {shape} is too fine; use a larger spacing")
    return shape


def grid_frac(shape) -> np.ndarray:
    axes = [np.arange(n) / n for n in shape]
    g = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)
    return g.reshape(-1, 3)


def distance_field(atoms, shape, radii=None, reach: float = 15.0, k: int = 12) -> np.ndarray:
    """d(x) on the grid: distance to the nearest atom surface, capped at `reach` Å."""
    from scipy.spatial import cKDTree
    cell = np.array(atoms.cell)
    radii = radii_for(atoms.numbers) if radii is None else np.asarray(radii, float)
    pts, idx = _images(atoms.get_scaled_positions(wrap=True), cell, reach + float(radii.max()))
    tree = cKDTree(pts)
    xyz = grid_frac(shape) @ cell
    k = min(k, len(pts))
    dist, nn = tree.query(xyz, k=k, distance_upper_bound=reach + float(radii.max()), workers=-1)
    if k == 1:
        dist, nn = dist[:, None], nn[:, None]
    ok = np.isfinite(dist)
    rr = np.zeros_like(dist)
    rr[ok] = radii[idx[nn[ok]]]
    surf = np.where(ok, dist - rr, np.inf)
    d = np.minimum(surf.min(axis=1), reach)
    return d.reshape(shape)


def refine_max(atoms, d: np.ndarray, radii, n_start: int = 4) -> float:
    """Largest d off the grid: a few local searches started from the best grid points (LCD is then not limited
    by the grid spacing)."""
    from scipy.optimize import minimize
    from scipy.spatial import cKDTree
    cell = np.array(atoms.cell)
    pts, idx = _images(atoms.get_scaled_positions(wrap=True), cell, 15.0 + float(np.max(radii)))
    tree = cKDTree(pts)
    rad = np.asarray(radii, float)[idx]
    k = min(12, len(pts))

    def neg(x):
        dist, nn = tree.query(x, k=k)
        return -float(np.min(np.atleast_1d(dist) - rad[np.atleast_1d(nn)]))

    flat = d.ravel()
    best = float(flat.max())
    top = np.argsort(flat)[-n_start:]
    frac = grid_frac(d.shape)[top]
    h = float(np.min(np.linalg.norm(cell, axis=1) / np.array(d.shape)))
    for f in frac:
        x0 = (f % 1.0) @ cell
        res = minimize(neg, x0, method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-5, "initial_simplex":
                       x0 + np.vstack([np.zeros(3), np.eye(3) * h])})
        if res.success or res.fun < -best:
            best = max(best, -float(res.fun))
    return min(best, float(flat.max()) + 2 * h)       # stays local: never more than the grid allows


# ---------------------------------------------------------------------------------------------- percolation
def _components(mask: np.ndarray):
    """Label the mask (6-connected) and join labels across periodic faces. Returns (labels, comp_of_label,
    percolating set of components, channel dimension of each component)."""
    from scipy import ndimage
    lab, n = ndimage.label(mask)
    parent = np.arange(n + 1)
    pot = np.zeros((n + 1, 3), int)                   # offset of each label relative to its root
    cycles: dict[int, list] = {}

    def find(x):
        """Root of x and the offset of x relative to the root (path compression keeps offsets right)."""
        path = []
        while parent[x] != x:
            path.append(x)
            x = parent[x]
        root, acc = x, np.zeros(3, int)
        for node in reversed(path):
            acc = acc + pot[node]
            pot[node] = acc.copy()
            parent[node] = root
        return root

    def offset(x):
        root = find(x)
        return root, (pot[x].copy() if root != x else np.zeros(3, int))

    for axis in range(3):
        a = np.take(lab, -1, axis=axis).ravel()
        b = np.take(lab, 0, axis=axis).ravel()
        both = (a > 0) & (b > 0)
        if not both.any():
            continue
        pairs = np.unique(np.stack([a[both], b[both]], axis=1), axis=0)
        e = np.zeros(3, int)
        e[axis] = 1
        for la, lb in pairs:                          # position(lb) = position(la) + e
            ra, oa = offset(int(la))
            rb, ob = offset(int(lb))
            if ra == rb:
                cyc = oa + e - ob
                if np.any(cyc):
                    cycles.setdefault(ra, []).append(cyc)
            else:
                parent[rb] = ra
                pot[rb] = oa + e - ob
                if rb in cycles:
                    cycles.setdefault(ra, []).extend(cycles.pop(rb))
    roots = np.array([find(i) for i in range(n + 1)])
    perc = set()
    dims = {}
    for r, cyc in cycles.items():
        rank = int(np.linalg.matrix_rank(np.array(cyc)))
        if rank:
            perc.add(int(r))
            dims[int(r)] = rank
    return lab, roots, perc, dims


def accessible_mask(d: np.ndarray, rp: float):
    """Probe-centre region (d >= rp) split into the part that runs through the structure and closed pockets."""
    mask = d >= rp
    if not mask.any():
        return mask, mask.copy(), 0
    lab, roots, perc, dims = _components(mask)
    comp = roots[lab]
    acc = mask & np.isin(comp, list(perc)) if perc else np.zeros_like(mask)
    dim = max(dims.values()) if dims else 0
    return acc, mask & ~acc, dim


def percolates(d: np.ndarray, r: float) -> bool:
    return bool(accessible_mask(d, r)[0].any())


def pore_limiting_radius(d: np.ndarray, tol: float = 0.005) -> float:
    lo, hi = 0.0, float(d.max())
    if not percolates(d, lo + 1e-9):
        return 0.0
    if percolates(d, hi):
        return hi
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if percolates(d, mid):
            lo = mid
        else:
            hi = mid
    return lo


# ---------------------------------------------------------------------------------------------- volumes, PSD
def _dilate(centres: np.ndarray, targets: np.ndarray, cell: np.ndarray, r: float) -> np.ndarray:
    """Which target points (cartesian, inside the cell) lie within r of a centre point (fractional)."""
    from scipy.spatial import cKDTree
    if len(centres) == 0 or len(targets) == 0:
        return np.zeros(len(targets), bool)
    pts, _ = _images(centres, cell, r + 1e-6)
    tree = cKDTree(pts)
    dist, _ = tree.query(targets, k=1, distance_upper_bound=r + 1e-9, workers=-1)
    return np.isfinite(dist)


def occupiable(acc: np.ndarray, d: np.ndarray, cell: np.ndarray, rp: float) -> np.ndarray:
    """Probe-occupiable points: the accessible probe-centre region grown by rp (only points outside atoms)."""
    if rp <= 0:
        return acc.copy()
    shape = d.shape
    frac = grid_frac(shape)
    cand = (d.ravel() >= 0) & ~acc.ravel()
    near = _dilate(frac[acc.ravel()], frac[cand] @ cell, cell, rp)
    out = acc.ravel().copy()
    out[np.flatnonzero(cand)[near]] = True
    return out.reshape(shape)


def psd(d: np.ndarray, region: np.ndarray, cell: np.ndarray, rp: float, bin_width: float = 0.2):
    """Gelb–Gubbins pore size distribution over `region` (bool grid). Returns diameters (bin centres) and the
    fraction of region volume in each bin. Only spheres whose centre is in the probe-centre region count."""
    frac = grid_frac(d.shape)
    dv = d.ravel()
    targets = np.flatnonzero(region.ravel())
    if len(targets) == 0:
        return np.zeros(0), np.zeros(0)
    size = np.full(len(targets), np.nan)
    rmax = float(dv.max())
    edges_r = np.arange(max(rp, 0.0), rmax + bin_width / 2, bin_width / 2)[::-1]   # radii, descending
    left = np.ones(len(targets), bool)
    xyz = frac[targets] @ cell
    prev = np.inf
    for r in edges_r:
        if not left.any():
            break
        # Only the new centres (r <= d < previous radius) can reach a point that is still free: a centre with a
        # larger d would already have covered it at the previous, larger radius.
        centres = frac[(dv >= r) & (dv < prev)]
        prev = r
        if len(centres) == 0:
            continue
        hit = _dilate(centres, xyz[left], cell, r)
        ids = np.flatnonzero(left)[hit]
        size[ids] = 2 * r
        left[ids] = False
    size[np.isnan(size)] = 2 * max(rp, 0.0)
    edges = np.arange(0, size.max() + bin_width + 1e-9, bin_width)
    hist, edges = np.histogram(size, bins=edges)
    centres = 0.5 * (edges[1:] + edges[:-1])
    return centres, hist / hist.sum()


def surface_area(atoms, radii, rp: float, acc: np.ndarray | None, n_points: int = 400, seed: int = 7):
    """Shrake–Rupley: returns (accessible Å², non-accessible Å²) per cell."""
    from scipy.spatial import cKDTree
    cell = np.array(atoms.cell)
    inv = np.linalg.inv(cell)
    rng = np.random.default_rng(seed)
    # Fibonacci sphere, slightly jittered so grid artefacts do not line up
    i = np.arange(n_points) + 0.5
    phi = np.arccos(1 - 2 * i / n_points)
    theta = math.pi * (1 + 5 ** 0.5) * i + rng.uniform(0, 2 * math.pi)
    unit = np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], axis=1)
    pos = atoms.get_positions()
    ext = radii + rp
    pts, idx = _images(atoms.get_scaled_positions(wrap=True), cell, float(ext.max()) * 2 + 0.1)
    tree = cKDTree(pts)
    acc_a = non_a = 0.0
    shape = acc.shape if acc is not None else None
    for a in range(len(atoms)):
        sample = pos[a] + ext[a] * unit
        nbrs = tree.query_ball_point(pos[a], ext[a] + float(ext.max()) + 1e-6)
        nbrs = np.array([j for j in nbrs if np.linalg.norm(pts[j] - pos[a]) > 1e-6 or idx[j] != a], int)
        free = np.ones(n_points, bool)
        if len(nbrs):
            dd = np.linalg.norm(sample[:, None, :] - pts[nbrs][None, :, :], axis=2)
            free = np.all(dd >= ext[idx[nbrs]][None, :] - 1e-9, axis=1)
        if not free.any():
            continue
        area = 4 * math.pi * ext[a] ** 2 / n_points
        if acc is None:
            acc_a += area * free.sum()
            continue
        f = (sample[free] @ inv) % 1.0
        g0 = np.floor(f * np.array(shape)).astype(int)
        ok = np.zeros(len(f), bool)
        for c in np.ndindex(2, 2, 2):                 # a sample point lies on the d = rp surface: look at the 8
            g = (g0 + np.array(c)) % np.array(shape)  # grid corners around it, not the nearest one only
            ok |= acc[g[:, 0], g[:, 1], g[:, 2]]
        acc_a += area * ok.sum()
        non_a += area * (~ok).sum()
    return acc_a, non_a


# ---------------------------------------------------------------------------------------------- whole analysis
def analyse(atoms, probe: float = 1.86, spacing: float = 0.25, radii=None, psd_bin: float = 0.2,
            sa_points: int = 400, progress=None) -> dict:
    def step(msg):
        if progress:
            progress(msg)

    cell = np.array(atoms.cell)
    vol = abs(float(np.linalg.det(cell)))
    radii = radii_for(atoms.numbers) if radii is None else np.asarray(radii, float)
    mass_g = float(atoms.get_masses().sum()) * AMU_G
    density = mass_g / (vol * 1e-24)
    shape = grid_shape(cell, spacing)
    step("distance")
    d = distance_field(atoms, shape, radii)
    n = d.size
    step("pld")
    lcd = 2 * refine_max(atoms, d, radii)
    pld = 2 * pore_limiting_radius(d)
    geo_frac = float((d >= 0).sum()) / n
    step("access")
    acc, blocked, dim = accessible_mask(d, probe)
    centre_frac = float(acc.sum()) / n
    blocked_frac = float(blocked.sum()) / n
    step("occupiable")
    occ = occupiable(acc, d, cell, probe)
    occ_blk = occupiable(blocked, d, cell, probe) & ~occ if blocked.any() else np.zeros_like(occ)
    occ_frac = float(occ.sum()) / n
    step("psd")
    diam, share = psd(d, occ, cell, probe, psd_bin)
    step("asa")
    asa, nasa = surface_area(atoms, radii, probe, acc, sa_points)
    per_g = 1.0 / mass_g
    out = {
        "formula": atoms.get_chemical_formula(),
        "n_atoms": len(atoms),
        "cell_volume_a3": vol,
        "density_g_cm3": density,
        "probe_radius_a": probe,
        "grid": list(shape),
        "grid_spacing_a": float(np.mean(np.linalg.norm(cell, axis=1) / np.array(shape))),
        "lcd_a": lcd,
        "pld_a": pld,
        "channel_dim": dim,
        "probe_fits": probe <= pld / 2 + 1e-9,
        "void_fraction_geometric": geo_frac,
        "void_fraction_probe_centre": centre_frac,
        "void_fraction_occupiable": occ_frac,
        "blocked_fraction_probe_centre": blocked_frac,
        "blocked_fraction_occupiable": float(occ_blk.sum()) / n,
        "pore_volume_cm3_g_geometric": geo_frac * vol * 1e-24 * per_g,
        "pore_volume_cm3_g_occupiable": occ_frac * vol * 1e-24 * per_g,
        "pore_volume_cm3_g_probe_centre": centre_frac * vol * 1e-24 * per_g,
        "asa_a2": asa,
        "nasa_a2": nasa,
        "asa_m2_g": asa * 1e-20 * per_g,
        "asa_m2_cm3": asa / vol * 1e4,
        "nasa_m2_g": nasa * 1e-20 * per_g,
        "psd": {"diameter_a": diam.tolist(), "fraction": share.tolist()},
        "radii": {s: float(r) for s, r in zip(atoms.get_chemical_symbols(), radii)},
    }
    return out


# ---------------------------------------------------------------------------------------------- report
def report_dir(project_dir) -> Path:
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    p = Path(project_dir) / "Reports" / f"pores_{stamp}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def summary_lines(r: dict, tr: bool) -> list[str]:
    if tr:
        rows = [
            ("Yapı", f"{r['formula']} · {r['n_atoms']} atom · {r['cell_volume_a3']:.1f} Å³ · {r['density_g_cm3']:.4f} g/cm³"),
            ("Sonda yarıçapı", f"{r['probe_radius_a']:.2f} Å"),
            ("En büyük boşluk çapı (LCD)", f"{r['lcd_a']:.2f} Å"),
            ("Gözenek sınırlayan çap (PLD)", f"{r['pld_a']:.2f} Å" + ("" if r["probe_fits"] else " — sonda kanallardan geçemiyor")),
            ("Kanal boyutu", f"{r['channel_dim']}B" if r["channel_dim"] else "kanal yok"),
            ("Boşluk oranı (geometrik, r=0)", f"{r['void_fraction_geometric']:.4f}"),
            ("Boşluk oranı (sondanın dolduracağı)", f"{r['void_fraction_occupiable']:.4f}"),
            ("Boşluk oranı (sonda merkezi)", f"{r['void_fraction_probe_centre']:.4f}"),
            ("Kapalı cep (sonda merkezi)", f"{r['blocked_fraction_probe_centre']:.4f}"),
            ("Gözenek hacmi (dolduracağı)", f"{r['pore_volume_cm3_g_occupiable']:.4f} cm³/g"),
            ("Gözenek hacmi (geometrik)", f"{r['pore_volume_cm3_g_geometric']:.4f} cm³/g"),
            ("Erişilebilir yüzey alanı", f"{r['asa_m2_g']:.0f} m²/g · {r['asa_m2_cm3']:.0f} m²/cm³"),
            ("Erişilemeyen yüzey", f"{r['nasa_m2_g']:.0f} m²/g"),
        ]
    else:
        rows = [
            ("Structure", f"{r['formula']} · {r['n_atoms']} atoms · {r['cell_volume_a3']:.1f} Å³ · {r['density_g_cm3']:.4f} g/cm³"),
            ("Probe radius", f"{r['probe_radius_a']:.2f} Å"),
            ("Largest cavity diameter (LCD)", f"{r['lcd_a']:.2f} Å"),
            ("Pore-limiting diameter (PLD)", f"{r['pld_a']:.2f} Å" + ("" if r["probe_fits"] else " — the probe cannot pass the channels")),
            ("Channel dimension", f"{r['channel_dim']}D" if r["channel_dim"] else "no channel"),
            ("Void fraction (geometric, r=0)", f"{r['void_fraction_geometric']:.4f}"),
            ("Void fraction (probe-occupiable)", f"{r['void_fraction_occupiable']:.4f}"),
            ("Void fraction (probe centre)", f"{r['void_fraction_probe_centre']:.4f}"),
            ("Blocked pockets (probe centre)", f"{r['blocked_fraction_probe_centre']:.4f}"),
            ("Pore volume (probe-occupiable)", f"{r['pore_volume_cm3_g_occupiable']:.4f} cm³/g"),
            ("Pore volume (geometric)", f"{r['pore_volume_cm3_g_geometric']:.4f} cm³/g"),
            ("Accessible surface area", f"{r['asa_m2_g']:.0f} m²/g · {r['asa_m2_cm3']:.0f} m²/cm³"),
            ("Non-accessible surface", f"{r['nasa_m2_g']:.0f} m²/g"),
        ]
    return [f"{k}: {shown(v, 'tr' if tr else 'en')}" for k, v in rows]


def plot(fig, r: dict, tr: bool) -> None:
    ax = fig.add_subplot(111)
    x = np.array(r["psd"]["diameter_a"])
    y = np.array(r["psd"]["fraction"])
    if len(x):
        w = (x[1] - x[0]) if len(x) > 1 else 0.2
        ax.bar(x, y, width=w * 0.9, color="#3b7dd8")
    ax.axvline(r["lcd_a"], color="#d9534f", ls="--", lw=1, label=f"LCD {r['lcd_a']:.2f} Å")
    ax.axvline(r["pld_a"], color="#2a9d5c", ls=":", lw=1.2, label=f"PLD {r['pld_a']:.2f} Å")
    ax.set_xlabel("Gözenek çapı (Å)" if tr else "Pore diameter (Å)")
    ax.set_ylabel("Hacim payı" if tr else "Volume fraction")
    ax.legend(loc="upper left", fontsize=8)


def save(out_dir, name: str, r: dict, lang: str = "en") -> dict:
    out_dir = Path(out_dir)
    tr = lang == "tr"
    (out_dir / "pores.json").write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
    with open(out_dir / "psd.csv", "w", encoding="utf-8") as fh:
        fh.write("diameter_A,volume_fraction\n")
        for x, y in zip(r["psd"]["diameter_a"], r["psd"]["fraction"]):
            fh.write(f"{x:.3f},{y:.6f}\n")
    png = out_dir / "psd.png"
    try:
        from matplotlib.figure import Figure
        fig = Figure(figsize=(6.4, 3.6), dpi=120, layout="constrained")
        plot(fig, r, tr)
        decimals.figure(fig, lang)
        fig.savefig(png)
    except Exception:
        png = None
    head = "# Gözenek analizi" if tr else "# Pore analysis"
    lines = [head, "", f"{'Dosya' if tr else 'File'}: {name}", ""] + [f"- {s}" for s in summary_lines(r, tr)]
    radii = shown(", ".join(f"{k} {v:.2f}" for k, v in sorted(r["radii"].items())), lang)
    grid = shown(f"{r['grid_spacing_a']:.3f}", lang)
    if tr:
        lines += ["", f"Izgara {r['grid']} (aralık ≈ {grid} Å). vdW yarıçapları (Å): {radii}.",
                  "Yöntem: ızgara üzerinde atom yüzeyine uzaklık; PLD periyodik süzülme ile; yüzey Shrake–Rupley; "
                  "gözenek dağılımı Gelb–Gubbins. Değerler ızgara aralığı kadar belirsizdir; Zeo++ ile birkaç yüzde "
                  "fark beklenir. Deneysel BET alanı numune kalitesine bağlıdır ve hesaptan sapabilir."]
    else:
        lines += ["", f"Grid {r['grid']} (spacing ≈ {grid} Å). vdW radii (Å): {radii}.",
                  "Method: distance to the atom surface on a grid; PLD by periodic percolation; surface by "
                  "Shrake–Rupley; pore size distribution by Gelb–Gubbins. Values carry an uncertainty of about one "
                  "grid spacing; a few per cent difference from Zeo++ is expected. A measured BET area depends on "
                  "the sample and can differ from the computed value."]
    md = out_dir / ("gozenek_raporu.md" if tr else "pore_report.md")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"md": md, "json": out_dir / "pores.json", "csv": out_dir / "psd.csv", "png": png}
