"""Powder X-ray diffraction: the pattern of a calculated structure, an experimental pattern on top of it, and the
peaks matched between the two (plan stage 31).

The calculated pattern comes from pymatgen's XRDCalculator (MIT licence; Bragg peaks with atomic scattering factors and
the Lorentz-polarisation factor), run by services/calculators/xrd_tool.py in a model environment that has pymatgen
(the interface does not need it). Everything else here needs only NumPy (and SciPy for peak finding).

Experimental files: two columns 2θ / intensity (.xy, .txt, .dat, .csv; comments and a header line are skipped, comma
or semicolon or spaces as separators, decimal commas allowed) or PANalytical .xrdml.
"""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from services.i18n import decimals
from services.i18n.decimals import shown

TOOL = Path(__file__).resolve().parents[2] / "services" / "calculators" / "xrd_tool.py"
# (label in the window, pymatgen key) - Kα is the weighted Kα1/Kα2 mean, as in pymatgen
WAVELENGTHS = (("Cu Kα (1.5418 Å)", "CuKa"), ("Cu Kα1 (1.5406 Å)", "CuKa1"), ("Mo Kα (0.7107 Å)", "MoKa"),
               ("Co Kα (1.7903 Å)", "CoKa"), ("Cr Kα (2.2909 Å)", "CrKa"), ("Fe Kα (1.9373 Å)", "FeKa"),
               ("Ag Kα (0.5609 Å)", "AgKa"))
ENV_ORDER = ("mace", "chgnet", "mattersim", "sevenn", "orb")


# ------------------------------------------------------------------------------------------------ calculated pattern
def _python_with_pymatgen() -> str | None:
    try:
        import pymatgen.analysis.diffraction.xrd  # noqa: F401
        if not getattr(sys, "frozen", False):
            return sys.executable
    except Exception:
        pass
    try:
        from core.env_registry import resolve_env_python
        for key in ENV_ORDER:
            p = resolve_env_python(key)
            if p.exists():
                return str(p)
    except Exception:
        pass
    return None


def compute_pattern(structure, wavelength="CuKa", two_theta=(5.0, 90.0), python: str | None = None,
                    timeout: float = 300) -> dict:
    """The calculated pattern (sticks) of a structure file; raises RuntimeError with the reason on failure."""
    py = python or os.environ.get("MLIP_XRD_PYTHON") or _python_with_pymatgen()
    if not py:
        raise RuntimeError("pymatgen was not found: install a model environment (Install.bat) to calculate patterns")
    tmp = Path(tempfile.mkdtemp(prefix="mlip_xrd_"))
    if str(structure).lower().endswith(".xsd"):       # the model environment's ASE would leave its symmetry out
        from ase.io import read, write
        from core.structure import ms_files
        ms_files.install()
        write(tmp / "structure.extxyz", read(str(structure)))
        structure = tmp / "structure.extxyz"
    (tmp / "spec.json").write_text(json.dumps({"structure": str(structure), "wavelength": wavelength,
                                               "two_theta": list(two_theta)}), encoding="utf-8")
    tool = tmp / "xrd_tool.py"
    tool.write_text(TOOL.read_text(encoding="utf-8"), encoding="utf-8")
    p = subprocess.run([py, "-u", str(tool), str(tmp / "spec.json"), str(tmp / "out.json")], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
    try:
        out = json.loads((tmp / "out.json").read_text(encoding="utf-8"))
    except Exception:
        raise RuntimeError((p.stderr or p.stdout or "the XRD tool stopped").strip()[-400:])
    if not out.get("ok"):
        raise RuntimeError(out.get("error") or "XRD failed")
    return out


def merge_close(calc: dict, tol: float = 0.05) -> list[dict]:
    """Calculated peaks as dicts, with peaks closer than ``tol`` degrees joined (intensities added, hkl listed)."""
    peaks = []
    for tt, I, h, d in zip(calc["two_theta"], calc["intensity"], calc["hkl"], calc["d"]):
        if peaks and tt - peaks[-1]["two_theta"] < tol:
            q = peaks[-1]
            w = q["intensity"] + I
            q["two_theta"] = (q["two_theta"] * q["intensity"] + tt * I) / w if w else tt
            q["intensity"] = w
            q["hkl"] += " + " + h
        else:
            peaks.append({"two_theta": float(tt), "intensity": float(I), "hkl": h, "d": float(d)})
    top = max((p["intensity"] for p in peaks), default=1.0) or 1.0
    for p in peaks:
        p["intensity"] = 100.0 * p["intensity"] / top
    return peaks


def profile(peaks, grid, fwhm: float = 0.15, eta: float = 0.5) -> np.ndarray:
    """Pseudo-Voigt curve of the sticks on ``grid`` (degrees), largest point = 100."""
    grid = np.asarray(grid, dtype=float)
    y = np.zeros_like(grid)
    s = fwhm / (2 * np.sqrt(2 * np.log(2)))
    g = fwhm / 2
    for p in peaks:
        x = grid - p["two_theta"]
        y += p["intensity"] * (eta * (g * g / (x * x + g * g)) + (1 - eta) * np.exp(-0.5 * (x / s) ** 2))
    m = y.max() if y.size else 0
    return 100 * y / m if m > 0 else y


# ------------------------------------------------------------------------------------------------ experimental pattern
def _num(tok: str) -> float:
    return float(tok.replace(",", ".")) if tok.count(",") == 1 and "." not in tok else float(tok)


def read_experimental(path) -> tuple[np.ndarray, np.ndarray]:
    """2θ and intensity of an experimental pattern (.xy/.txt/.dat/.csv two columns, or .xrdml)."""
    p = Path(path)
    if p.suffix.lower() == ".xrdml" or p.read_bytes()[:400].lstrip().startswith(b"<?xml"):
        return _read_xrdml(p)
    xs, ys = [], []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line[0] in "#!;'\"%" or line.lower().startswith(("2theta", "2-theta", "angle", "two")):
            continue
        if ";" in line:
            parts = [x.strip() for x in line.split(";")]
        elif "\t" in line or " " in line:
            parts = line.replace(",", " ").split() if line.count(",") >= 1 and "." in line else line.split()
        else:
            parts = line.split(",")
        try:
            a, b = _num(parts[0]), _num(parts[1])
        except (ValueError, IndexError):
            continue
        xs.append(a)
        ys.append(b)
    if len(xs) < 5:
        raise ValueError("no two-column 2θ / intensity data found in the file")
    x, y = np.array(xs), np.array(ys)
    order = np.argsort(x)
    return x[order], y[order]


def _read_xrdml(p: Path) -> tuple[np.ndarray, np.ndarray]:
    import xml.etree.ElementTree as ET
    root = ET.parse(str(p)).getroot()
    strip = lambda tag: tag.split("}", 1)[-1]  # noqa: E731
    for dp in root.iter():
        if strip(dp.tag) != "dataPoints":
            continue
        start = end = None
        listed = None
        counts = None
        for el in dp:
            tag = strip(el.tag)
            if tag == "positions" and el.get("axis") in ("2Theta", "2theta"):
                for c in el:
                    t = strip(c.tag)
                    if t == "startPosition":
                        start = float(c.text)
                    elif t == "endPosition":
                        end = float(c.text)
                    elif t == "listPositions":
                        listed = np.array([float(v) for v in c.text.split()])
            elif tag in ("intensities", "counts"):
                counts = np.array([float(v) for v in el.text.split()])
        if counts is not None:
            x = listed if listed is not None and len(listed) == len(counts) else np.linspace(start, end, len(counts))
            return x, counts
    raise ValueError("no 2θ scan found in the .xrdml file")


def subtract_background(x, y, window_deg: float = 4.0) -> np.ndarray:
    """A simple background: a running minimum over ``window_deg`` degrees, smoothed; returns y minus it (≥ 0)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    step = np.median(np.diff(x)) if len(x) > 1 else 1.0
    w = max(3, int(round(window_deg / max(step, 1e-6))))
    from numpy.lib.stride_tricks import sliding_window_view
    pad = np.pad(y, (w // 2, w - 1 - w // 2), mode="edge")
    bg = sliding_window_view(pad, w).min(axis=1)
    k = np.ones(w) / w
    bg = np.convolve(np.pad(bg, (w // 2, w - 1 - w // 2), mode="edge"), k, mode="valid")
    return np.clip(y - np.minimum(bg, y), 0, None)


def normalise(y) -> np.ndarray:
    y = np.asarray(y, float)
    m = y.max() if y.size else 0
    return 100 * y / m if m > 0 else y


def find_peaks(x, y, min_rel: float = 3.0, min_sep_deg: float = 0.1) -> list[dict]:
    """Experimental peaks above ``min_rel`` % of the largest (prominence), centres refined by a parabola."""
    from scipy.signal import find_peaks as sp_find
    x, yn = np.asarray(x, float), normalise(y)
    step = np.median(np.diff(x)) if len(x) > 1 else 0.01
    idx, _props = sp_find(yn, prominence=min_rel, distance=max(1, int(min_sep_deg / max(step, 1e-6))))
    out = []
    for i in idx:
        c = x[i]
        if 0 < i < len(x) - 1:
            y0, y1, y2 = yn[i - 1], yn[i], yn[i + 1]
            den = y0 - 2 * y1 + y2
            if den < 0:
                c = x[i] + 0.5 * (y0 - y2) / den * (x[i + 1] - x[i])
        out.append({"two_theta": float(c), "intensity": float(yn[i])})
    return out


# ------------------------------------------------------------------------------------------------ matching
def d_spacing(two_theta, wavelength_a) -> float:
    return wavelength_a / (2 * np.sin(np.radians(two_theta) / 2))


def shifted(calc_peaks, wavelength_a: float, scale: float = 1.0, zero: float = 0.0) -> list[dict]:
    """Calculated peaks moved as if every d spacing were ``scale`` times larger (a cell of another size) plus a constant
    2θ ``zero`` offset; peaks pushed past 180° are dropped."""
    out = []
    for p in calc_peaks:
        sarg = wavelength_a / (2 * p["d"] * scale)
        if sarg < 1:
            out.append(dict(p, two_theta=float(np.degrees(2 * np.arcsin(sarg)) + zero), two_theta_raw=p["two_theta"]))
    return out


def fit_scale_shift(calc_peaks, exp_peaks, wavelength_a: float, tol: float = 0.15, max_scale_pct: float = 5.0,
                    max_zero: float = 0.3, min_calc: float = 2.0) -> tuple[float, float]:
    """The cell scale (d_exp / d_calc) and 2θ zero offset that line the calculated peaks up best with the measured
    ones. MLIP cells are often 0.5–2 % too large, which moves the high-angle peaks by more than any fixed tolerance."""
    cp = [p for p in calc_peaks if p["intensity"] >= min_calc]
    ex = np.array([e["two_theta"] for e in exp_peaks])
    if not cp or not ex.size:
        return 1.0, 0.0
    d = np.array([p["d"] for p in cp])
    w = np.array([p["intensity"] for p in cp])
    best = (-1.0, 1.0, 0.0)
    for sc in 1 + np.linspace(-max_scale_pct, max_scale_pct, int(20 * max_scale_pct) + 1) / 100:
        arg = wavelength_a / (2 * d * sc)
        ok = arg < 1
        tt = np.degrees(2 * np.arcsin(np.clip(arg, 0, 1)))
        for z in np.linspace(-max_zero, max_zero, int(round(2 * max_zero / 0.02)) + 1):
            dist = np.abs(ex[None, :] - (tt + z)[:, None]).min(axis=1)
            score = float((w * ok * np.exp(-(dist / tol) ** 2)).sum()) - 1e-3 * abs(sc - 1) - 1e-4 * abs(z)
            if score > best[0]:
                best = (score, float(sc), float(z))
    return best[1], best[2]


def match(calc_peaks, exp_peaks, wavelength_a: float, tol: float = 0.25, min_calc: float = 2.0, min_exp: float = 5.0,
          correct: bool = True) -> dict:
    """Matches calculated and measured peaks; with ``correct`` first finds the cell scale and zero offset that line them
    up (see ``fit_scale_shift``) and matches after that correction, so a cell that is 1 % off does not lose the
    high-angle peaks. The result reports both: the 2θ offsets before correction, and the scale and offset found."""
    scale, zero = fit_scale_shift(calc_peaks, exp_peaks, wavelength_a) if correct else (1.0, 0.0)
    moved = shifted(calc_peaks, wavelength_a, scale, zero)
    res = _match(moved, exp_peaks, wavelength_a, tol, min_calc, min_exp)
    if correct and len(res["pairs"]) >= 3:              # refine scale and offset on the matched pairs (least squares)
        from scipy.optimize import least_squares
        dd = np.array([r["d_calc"] for r in res["pairs"]])
        te = np.array([r["two_theta_exp"] for r in res["pairs"]])

        def resid(v):
            return np.degrees(2 * np.arcsin(np.clip(wavelength_a / (2 * dd * v[0]), 0, 1))) + v[1] - te
        fit = least_squares(resid, [scale, zero])
        if fit.success and abs(fit.x[0] - 1) < 0.1 and abs(fit.x[1]) < 1.0:
            scale, zero = float(fit.x[0]), float(fit.x[1])
            moved = shifted(calc_peaks, wavelength_a, scale, zero)
            res = _match(moved, exp_peaks, wavelength_a, tol, min_calc, min_exp)
    for r in res["pairs"]:
        r["two_theta_calc"] = r.pop("two_theta_raw")
        r["delta"] = r["two_theta_exp"] - r["two_theta_calc"]
    res["summary"].update(cell_scale=scale, zero_shift_deg=zero,
                          cell_larger_than_exp_pct=float(100 * (1 / scale - 1)))
    res["moved_peaks"] = moved
    return res


def _match(calc_peaks, exp_peaks, wavelength_a: float, tol: float = 0.25, min_calc: float = 2.0, min_exp: float = 5.0) -> dict:
    """Pairs each calculated peak (strongest first, ≥ ``min_calc`` %) with the nearest free experimental peak within
    ``tol`` degrees. Returns the pairs, the strong peaks left over on either side and summary numbers: the share matched,
    the mean and median 2θ offset (a constant offset is a zero shift of the instrument), and the cell-size ratio from the
    d spacings (calculated cell larger than measured by this many per cent)."""
    used = set()
    pairs = []
    for c in sorted([p for p in calc_peaks if p["intensity"] >= min_calc], key=lambda p: -p["intensity"]):
        best, bd = None, tol
        for k, e in enumerate(exp_peaks):
            dd = abs(e["two_theta"] - c["two_theta"])
            if k not in used and dd <= bd:
                best, bd = k, dd
        if best is not None:
            used.add(best)
            e = exp_peaks[best]
            pairs.append({"hkl": c["hkl"], "two_theta_calc": c["two_theta"], "two_theta_raw": c.get("two_theta_raw", c["two_theta"]),
                          "two_theta_exp": e["two_theta"], "delta": e["two_theta"] - c["two_theta"], "i_calc": c["intensity"],
                          "i_exp": e["intensity"], "d_calc": c.get("d", d_spacing(c["two_theta"], wavelength_a)),
                          "d_exp": d_spacing(e["two_theta"], wavelength_a)})
    pairs.sort(key=lambda r: r["two_theta_calc"])
    strong_calc = [p for p in calc_peaks if p["intensity"] >= 10.0]
    missing = [p for p in strong_calc if not any(abs(r["two_theta_calc"] - p["two_theta"]) < 1e-6 for r in pairs)]
    extra = [e for k, e in enumerate(exp_peaks) if k not in used and e["intensity"] >= min_exp]
    deltas = np.array([r["two_theta_exp"] - r["two_theta_raw"] for r in pairs]) if pairs else np.array([])
    ratio = np.array([r["d_exp"] / r["d_calc"] for r in pairs]) if pairs else np.array([])
    summary = {
        "n_pairs": len(pairs), "n_strong_calc": len(strong_calc),
        "share_strong_matched": (1 - len(missing) / len(strong_calc)) if strong_calc else None,
        "mean_abs_delta_deg": float(np.mean(np.abs(deltas))) if deltas.size else None,
        "median_delta_deg": float(np.median(deltas)) if deltas.size else None,
        "cell_larger_than_exp_pct": float(100 * (1 / np.median(ratio) - 1)) if ratio.size else None,
        "n_unmatched_exp": len(extra), "n_missing_calc": len(missing),
    }
    return {"pairs": pairs, "missing_calc": missing, "unmatched_exp": extra, "summary": summary}


def r_profile(x_exp, y_exp, calc_peaks, fwhm: float) -> float:
    """Rp (%) between the normalised experimental pattern and the broadened calculated one on the same points."""
    ye = normalise(y_exp)
    yc = profile(calc_peaks, x_exp, fwhm)
    den = np.abs(ye).sum()
    return float(100 * np.abs(ye - yc).sum() / den) if den > 0 else float("nan")


# ------------------------------------------------------------------------------------------------ saving
def save(out_dir, structure_name, calc, calc_peaks, exp=None, result=None, fwhm=0.15, lang="en") -> dict:
    """Writes xrd_calculated.csv, (xrd_matched_peaks.csv), xrd.png and xrd_summary.md; returns their paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tr = lang == "tr"
    paths = {}
    with open(out / "xrd_calculated.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["two_theta_deg", "d_A", "intensity_rel", "hkl"])
        for p in calc_peaks:
            w.writerow([f"{p['two_theta']:.4f}", f"{p['d']:.5f}", f"{p['intensity']:.2f}", p["hkl"]])
    paths["csv"] = out / "xrd_calculated.csv"
    if result is not None:
        with open(out / "xrd_matched_peaks.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["hkl", "two_theta_calc", "two_theta_exp", "delta_deg", "d_calc_A", "d_exp_A", "I_calc", "I_exp"])
            for r in result["pairs"]:
                w.writerow([r["hkl"], f"{r['two_theta_calc']:.4f}", f"{r['two_theta_exp']:.4f}", f"{r['delta']:+.4f}",
                            f"{r['d_calc']:.5f}", f"{r['d_exp']:.5f}", f"{r['i_calc']:.1f}", f"{r['i_exp']:.1f}"])
        paths["matched"] = out / "xrd_matched_peaks.csv"
    try:
        from matplotlib.figure import Figure        # a bare Figure saves without touching the window backend
        fig = plot(Figure(figsize=(8, 4.2), dpi=150), calc, calc_peaks, exp, result, fwhm, tr)
        decimals.figure(fig, lang)
        fig.savefig(out / "xrd.png")
        paths["png"] = out / "xrd.png"
    except Exception:
        pass
    lines = [f"# {'Toz XRD' if tr else 'Powder XRD'}: {structure_name}", "",
             f"- {'Dalga boyu' if tr else 'Wavelength'}: {calc['wavelength_a']:.4f} Å · "
             f"{'uzay grubu' if tr else 'space group'} {calc.get('spacegroup', '')} · {calc.get('formula', '')}",
             f"- {'Hesap' if tr else 'Calculated with'}: pymatgen XRDCalculator · "
             f"{'çizgi genişliği (FWHM)' if tr else 'line width (FWHM)'} {fwhm:g}°",
             f"- hkl: {'kristalin standart geleneksel hücresine göre (ilkel hücre yüklenmiş olsa da)' if tr else 'indices of the standard conventional cell of the crystal (also when a primitive cell was loaded)'}"]
    if result is not None:
        s = result["summary"]

        def pct(x: str) -> str:
            return f"%{x}" if tr else f"{x}%"
        lines += ["", f"## {'Deneyle eşleştirme' if tr else 'Match with the experiment'}", ""]
        if s.get("share_strong_matched") is not None:
            lines.append(f"- {'Güçlü hesaplanan piklerin eşleşen oranı' if tr else 'Strong calculated peaks matched'}: "
                         f"{pct(format(100 * s['share_strong_matched'], '.0f'))} ({s['n_pairs']} {'çift' if tr else 'pairs'})")
        if s.get("mean_abs_delta_deg") is not None:
            lines.append(f"- {'Ortalama |Δ2θ|' if tr else 'Mean |Δ2θ|'}: {s['mean_abs_delta_deg']:.3f}° · "
                         f"{'ortanca Δ2θ' if tr else 'median Δ2θ'}: {s['median_delta_deg']:+.3f}°")
        if s.get("cell_larger_than_exp_pct") is not None:
            lines.append(f"- {'Hesaplanan hücre deneyden büyük (d oranından)' if tr else 'Calculated cell larger than measured (from d spacings)'}: "
                         f"{pct(format(s['cell_larger_than_exp_pct'], '+.2f'))}")
        if result.get("rp") is not None:
            lines.append(f"- Rp: {pct(format(result['rp'], '.1f'))}")
        lines.append(f"- {'Eşleşmeyen deney pikleri (≥ %5)' if tr else 'Unmatched experimental peaks (≥ 5%)'}: {s['n_unmatched_exp']}"
                     + (f" ({'başka faz ya da safsızlık olabilir' if tr else 'possibly another phase or an impurity'})" if s["n_unmatched_exp"] else ""))
        lines.append(f"- {'Denemede görülmeyen güçlü hesaplanan pikler' if tr else 'Strong calculated peaks not seen in the experiment'}: {s['n_missing_calc']}")
    lines = [lines[0]] + [shown(x, lang) for x in lines[1:]]
    (out / "xrd_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    paths["md"] = out / "xrd_summary.md"
    return paths


def plot(fig, calc, calc_peaks, exp=None, result=None, fwhm=0.15, tr=False):
    ax = fig.add_subplot(111)
    if calc_peaks:
        lo = min(p["two_theta"] for p in calc_peaks)
        hi = max(p["two_theta"] for p in calc_peaks)
    else:
        lo, hi = 5, 90
    if exp is not None:
        lo, hi = min(lo, float(exp[0][0])), max(hi, float(exp[0][-1]))
        ax.plot(exp[0], normalise(exp[1]), color="#444444", lw=0.9, label="Deney" if tr else "Experiment")
    grid = np.linspace(lo - 1, hi + 1, 4000)
    ax.plot(grid, profile(calc_peaks, grid, fwhm), color="#1f77b4", lw=1.1, alpha=0.9, label="MLIP yapısı" if tr else "MLIP structure")
    for p in calc_peaks:
        if p["intensity"] >= 1:
            ax.plot([p["two_theta"]] * 2, [-12, -4], color="#1f77b4", lw=0.8)
    if result is not None:
        for r in result.get("unmatched_exp", []):
            ax.plot([r["two_theta"]], [r["intensity"] + 4], "v", color="#d62728", ms=5)
    ax.set_xlim(lo - 1, hi + 1)
    ax.set_ylim(-14, 112)
    ax.set_xlabel("2θ (°)")
    ax.set_ylabel("I (%)")
    ax.legend(fontsize=8, loc="upper right")
    if fig.get_layout_engine() is None:
        fig.tight_layout()
    return fig


def report_dir(project_dir) -> Path:
    return Path(project_dir) / "Reports" / time.strftime("xrd_%Y%m%d_%H%M%S")
