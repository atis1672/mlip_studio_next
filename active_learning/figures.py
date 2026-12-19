"""Paper figures of an Active Learning project (plan item 3), drawn without a window (matplotlib "Agg").

Every figure is written as PNG (300 dpi) and SVG, and the numbers it shows go to a CSV next to it, so an author can
redraw it in their own style. Nothing is estimated: the data come from the project's records
(``rounds/round_NNN/parity.json`` written after each fine-tune, and the fine-tune metrics in project.json).

Figures
  parity_energy    DFT vs MLIP energy per atom on the validation structures (mean offset removed), before and after
  parity_forces    DFT vs MLIP force components (eV/A), before and after
  errors_by_round  force and energy error (RMSE and MAE) of the committee mean, per round, before and after
  before_after     the same model before / after fine-tuning (force, energy, stress RMSE) in the last round
If matplotlib is missing, ``write_figures`` writes only the CSV files and says why.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np


def _csv(path: Path, header, rows) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def load_parity(project) -> dict:
    """{round number: [structure rows]} for every round that has parity data."""
    out = {}
    for rec in project.data.get("rounds", []):
        p = project.round_dir(rec["n"]) / "parity.json"
        if p.exists():
            try:
                out[rec["n"]] = json.loads(p.read_text(encoding="utf-8"))["structures"]
            except (OSError, ValueError, KeyError):
                continue
    return out


def _err(a, b) -> tuple[float, float]:
    d = np.asarray(a, float) - np.asarray(b, float)
    return float(np.sqrt(np.mean(d ** 2))), float(np.mean(np.abs(d)))


def parity_arrays(rows: list, which: str) -> dict:
    """Arrays of one round for ``which`` in ("before", "after"): per-atom energies and force components."""
    sel = [r for r in rows if r.get(f"e_{which}") is not None]
    if not sel:
        return {}
    n = np.array([r["n_atoms"] for r in sel], float)
    e_dft = np.array([r["e_dft"] for r in sel]) / n
    e_mlp = np.array([r[f"e_{which}"] for r in sel]) / n
    f_dft = np.concatenate([np.asarray(r["f_dft"], float).ravel() for r in sel])
    f_mlp = np.concatenate([np.asarray(r[f"f_{which}"], float).ravel() for r in sel])
    off = float(np.mean(e_mlp - e_dft))
    return {"e_dft": e_dft, "e_mlp": e_mlp, "e_offset": off, "f_dft": f_dft, "f_mlp": f_mlp}


def round_errors(parity: dict) -> list[list]:
    """Rows: round, which, n_structures, force RMSE, force MAE, energy RMSE / MAE (per atom, mean offset removed)."""
    rows = []
    for n in sorted(parity):
        for which in ("before", "after"):
            a = parity_arrays(parity[n], which)
            if not a:
                continue
            fr, fm = _err(a["f_mlp"], a["f_dft"])
            er, em = _err(a["e_mlp"] - a["e_offset"], a["e_dft"])
            rows.append([n, which, len(a["e_dft"]), f"{fr:.6f}", f"{fm:.6f}", f"{er:.6f}", f"{em:.6f}"])
    return rows


ERR_HEADER = ["round", "model", "n_structures", "force_rmse_eV_per_A", "force_mae_eV_per_A",
              "energy_rmse_eV_per_atom_centered", "energy_mae_eV_per_atom_centered"]


def write_figures(project, out_dir, lang: str = "en") -> dict:
    """Write the figures and their CSV files into ``out_dir``. Returns {"files": [...], "notes": [...]}."""
    out_dir = Path(out_dir)
    files: list[Path] = []
    notes: list[str] = []
    tr = lang == "tr"
    parity = load_parity(project)
    rounds = project.data.get("rounds", [])
    last_metrics = next((r["finetune"]["metrics"] for r in reversed(rounds) if r.get("finetune") and r["finetune"].get("metrics")), None)

    # ---- data first (always written, also without matplotlib) ---------------------------------------------
    e_rows, f_rows = [], []
    for n in sorted(parity):
        for r in parity[n]:
            na = r["n_atoms"]
            e_rows.append([n, r["id"], na, f"{r['e_dft'] / na:.8f}",
                           "" if r.get("e_before") is None else f"{r['e_before'] / na:.8f}", f"{r['e_after'] / na:.8f}"])
            fd = np.asarray(r["f_dft"], float)
            fb = None if r.get("f_before") is None else np.asarray(r["f_before"], float)
            fa = np.asarray(r["f_after"], float)
            for i in range(len(fd)):
                for c, ax in enumerate("xyz"):
                    f_rows.append([n, r["id"], i + 1, ax, f"{fd[i, c]:.6f}", "" if fb is None else f"{fb[i, c]:.6f}", f"{fa[i, c]:.6f}"])
    if e_rows:
        files.append(_csv(out_dir / "parity_energy.csv",
                          ["round", "id", "n_atoms", "e_dft_eV_per_atom", "e_before_eV_per_atom", "e_after_eV_per_atom"], e_rows))
        files.append(_csv(out_dir / "parity_forces.csv",
                          ["round", "id", "atom", "component", "f_dft_eV_per_A", "f_before_eV_per_A", "f_after_eV_per_A"], f_rows))
    err_rows = round_errors(parity)
    if err_rows:
        files.append(_csv(out_dir / "errors_by_round.csv", ERR_HEADER, err_rows))
    ba_rows = []
    if last_metrics and last_metrics.get("base_force_before") is not None:
        m = last_metrics
        for key, b, a, unit in (("force_rmse", "base_force_before", "tuned_force_mean", "eV/A"),
                                ("energy_rmse_centered", "base_energy_centered_before", "tuned_energy_centered_mean", "eV/atom"),
                                ("stress_rmse", "base_stress_before", "tuned_stress_mean", "eV/A^3")):
            if m.get(b) is not None and m.get(a) is not None:
                ba_rows.append([key, unit, f"{m[b]:.6f}", f"{m[a]:.6f}", m.get("base_label") or "", m.get("n_tuned", "")])
        if ba_rows:
            files.append(_csv(out_dir / "before_after.csv", ["quantity", "unit", "foundation_model", "fine_tuned_mean", "foundation_label", "n_fine_tuned_models"], ba_rows))
    if not parity:
        notes.append("Şekil verisi yok: henüz doğrulama kümesiyle bir ince ayar yapılmadı (ya da bu sürümden önce yapıldı)."
                     if tr else "No figure data: no fine-tune with a validation set yet (or it ran before this version).")

    # ---- figures ----------------------------------------------------------------------------------------
    try:
        import matplotlib
        matplotlib.use("Agg", force=False)
        import matplotlib.pyplot as plt
    except Exception as exc:  # no matplotlib: the CSV files are still there
        notes.append((f"Şekiller çizilmedi (matplotlib yok: {exc}); veriler CSV olarak yazıldı." if tr
                      else f"No figures drawn (matplotlib missing: {exc}); the data were written as CSV."))
        return {"files": [str(f) for f in files], "notes": notes}

    def save(fig, name):
        for ext in ("png", "svg"):
            p = out_dir / f"{name}.{ext}"
            fig.savefig(p, dpi=300 if ext == "png" else None, bbox_inches="tight")
            files.append(p)
        plt.close(fig)

    lab_b = "önce (ince ayar öncesi komite)" if tr else "before (committee before fine-tuning)"
    lab_a = "sonra (ince ayarlı)" if tr else "after (fine-tuned)"
    if parity:
        last = max(parity)
        b, a = parity_arrays(parity[last], "before"), parity_arrays(parity[last], "after")
        # energy parity (offset removed: DFT and model energies have different zero points)
        fig, ax = plt.subplots(figsize=(4.2, 4.0))
        allv = []
        for arr, lab, mk in ((b, lab_b, "o"), (a, lab_a, "s")):
            if arr:
                y = arr["e_mlp"] - arr["e_offset"]
                r_, _m = _err(y, arr["e_dft"])
                ax.scatter(arr["e_dft"], y, s=22, marker=mk, alpha=0.8, label=f"{lab}: RMSE {r_ * 1000:.1f} meV/atom")
                allv += list(arr["e_dft"]) + list(y)
        if allv:
            lo, hi = min(allv), max(allv)
            pad = 0.05 * (hi - lo or 1e-3)
            ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color="0.5", lw=0.8, ls="--")
        ax.set_xlabel("DFT (eV/atom)")
        ax.set_ylabel(("MLIP, ortalama fark çıkarılmış (eV/atom)" if tr else "MLIP, mean offset removed (eV/atom)"))
        ax.set_title((f"Enerji, tur {last}" if tr else f"Energy, round {last}"), fontsize=10)
        ax.legend(fontsize=7, frameon=False)
        save(fig, "parity_energy")
        # force parity
        fig, ax = plt.subplots(figsize=(4.2, 4.0))
        allv = []
        for arr, lab, mk in ((b, lab_b, "o"), (a, lab_a, "s")):
            if arr:
                r_, _m = _err(arr["f_mlp"], arr["f_dft"])
                ax.scatter(arr["f_dft"], arr["f_mlp"], s=6, marker=mk, alpha=0.5, label=f"{lab}: RMSE {r_:.3f} eV/Å")
                allv += [float(arr["f_dft"].min()), float(arr["f_dft"].max()), float(arr["f_mlp"].min()), float(arr["f_mlp"].max())]
        if allv:
            lo, hi = min(allv), max(allv)
            ax.plot([lo, hi], [lo, hi], color="0.5", lw=0.8, ls="--")
        ax.set_xlabel("DFT (eV/Å)")
        ax.set_ylabel("MLIP (eV/Å)")
        ax.set_title((f"Kuvvet bileşenleri, tur {last}" if tr else f"Force components, round {last}"), fontsize=10)
        ax.legend(fontsize=7, frameon=False)
        save(fig, "parity_forces")
    if err_rows:
        fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.2))
        for ax, col, title, unit in ((axes[0], 3, "Kuvvet" if tr else "Force", "eV/Å"),
                                     (axes[1], 5, "Enerji" if tr else "Energy", "eV/atom")):
            for which, lab, mk, colr in (("before", lab_b, "o", "0.55"), ("after", lab_a, "s", "C0")):
                rr = [r for r in err_rows if r[1] == which]
                if rr:
                    ax.plot([r[0] for r in rr], [float(r[col]) for r in rr], marker=mk, color=colr, label=f"{lab}, RMSE")
                    ax.plot([r[0] for r in rr], [float(r[col + 1]) for r in rr], marker=mk, color=colr, ls=":", mfc="white",
                            label=f"{lab}, MAE")
            ax.set_xlabel("Tur" if tr else "Round")
            ax.set_ylabel(f"{title} ({unit})")
            ax.set_xticks(sorted({r[0] for r in err_rows}))
            ax.set_ylim(bottom=0)
        h, l = axes[0].get_legend_handles_labels()
        fig.tight_layout(rect=(0, 0.16, 1, 1))
        fig.legend(h, l, loc="lower center", ncol=2, fontsize=7, frameon=False)
        save(fig, "errors_by_round")
    if ba_rows:
        fig, axes = plt.subplots(1, len(ba_rows), figsize=(2.4 * len(ba_rows), 3.0))
        axes = np.atleast_1d(axes)
        names = {"force_rmse": ("Kuvvet RMSE" if tr else "Force RMSE"), "energy_rmse_centered": ("Enerji RMSE" if tr else "Energy RMSE"),
                 "stress_rmse": ("Stres RMSE" if tr else "Stress RMSE")}
        for ax, row in zip(axes, ba_rows):
            ax.bar([0, 1], [float(row[2]), float(row[3])], color=["0.65", "C0"])
            ax.set_xticks([0, 1], ["temel" if tr else "foundation", "ince ayarlı" if tr else "fine-tuned"], fontsize=8)
            ax.set_title(f"{names[row[0]]} ({row[1].replace('A', 'Å')})", fontsize=9)
        fig.tight_layout()
        save(fig, "before_after")
    return {"files": [str(f) for f in files], "notes": notes}
