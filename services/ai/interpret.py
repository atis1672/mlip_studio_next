"""Offline "Interpret Result": rule-based checks of the project's finished calculations. No network, no AI.

Reads the ``results.json`` files of the Workbench project (Runs/<job>/results.json) and returns short lines, each
starting with a mark: ✓ fine, ⚠ worth a look, ✗ failed. The checks are the ones a careful user would do by hand:

* failed steps (with the error) and relaxations that did not converge;
* a loose force criterion (fmax) for geometry that is meant for a paper;
* a large volume change in a cell relaxation (starting structure or model may be off);
* the spread of the relaxed volume across models for the same structure (models disagree -> check with DFT);
* EOS fits with a non-positive bulk modulus or an unusual B';
* energy drift in NVE molecular dynamics (time step too large).
"""
from __future__ import annotations

import json
from pathlib import Path

from services.i18n.decimals import shown

FMAX_PAPER = 0.01           # eV/Å: geometry meant for a paper
SPREAD_WARN_PCT = 2.0       # % relaxed-volume spread across models
DVOL_WARN_PCT = 5.0         # % volume change in one cell relaxation
DRIFT_WARN = 1e-3           # eV/atom/ps in NVE

_T = {
    "en": {"none": "No finished calculation in this project yet: run a relaxation first (Compute Setup).",
           "failed": "✗ {s} · {step} ({m}): failed: {e}", "notconv": "⚠ {s} · {step} ({m}): did not converge in {n} steps; raise the step limit or check the structure.",
           "fmax": "⚠ {s} · {step} ({m}): fmax = {f} eV/Å is loose for paper geometry; use ≤ 0.01 (0.005 for soft frameworks such as MOFs).",
           "dvol": "⚠ {s} · {step} ({m}): the volume changed by {d:+.1f} %; check the starting structure or the model.",
           "ok_relax": "✓ {s} · {step} ({m}): converged, fmax {f} eV/Å, ΔV {d:+.2f} %.",
           "spread_hi": "⚠ {s}: relaxed volume differs by {p:.1f} % across {n} models ({lst}); the models disagree: check with a few DFT calculations or Active Learning.",
           "spread_ok": "✓ {s}: relaxed volume agrees within {p:.1f} % across {n} models ({lst}).",
           "eos_bad": "✗ {s} · EOS ({m}): bulk modulus {b} GPa is not positive: the fit failed; widen the strain range or relax first.",
           "eos_bp": "⚠ {s} · EOS ({m}): B' = {bp} is unusual (most solids 3–6); check the strain range and points.",
           "eos_ok": "✓ {s} · EOS ({m}): B0 = {b} GPa, V0 = {v} Å³.",
           "drift": "⚠ {s} · NVE ({m}): energy drift {d:.2e} eV/atom/ps; use a smaller time step.",
           "drift_ok": "✓ {s} · NVE ({m}): energy drift {d:.2e} eV/atom/ps.",
           "head": "Offline checks of {n} finished calculation(s) (nothing was sent anywhere):"},
    "tr": {"none": "Bu projede henüz biten hesap yok: önce bir gevşetme çalıştırın (Hesap kurulumu).",
           "failed": "✗ {s} · {step} ({m}): başarısız: {e}", "notconv": "⚠ {s} · {step} ({m}): {n} adımda yakınsamadı; adım sınırını artırın ya da yapıyı kontrol edin.",
           "fmax": "⚠ {s} · {step} ({m}): fmax = {f} eV/Å makale geometrisi için gevşek; ≤ 0,01 kullanın (MOF gibi yumuşak çatılarda 0,005).",
           "dvol": "⚠ {s} · {step} ({m}): hacim %{d:+.1f} değişti; başlangıç yapısını ya da modeli kontrol edin.",
           "ok_relax": "✓ {s} · {step} ({m}): yakınsadı, fmax {f} eV/Å, ΔV %{d:+.2f}.",
           "spread_hi": "⚠ {s}: gevşemiş hacim {n} model arasında %{p:.1f} farklı ({lst}); modeller anlaşmıyor: birkaç DFT hesabıyla ya da Aktif Öğrenme ile kontrol edin.",
           "spread_ok": "✓ {s}: gevşemiş hacim {n} model arasında %{p:.1f} içinde aynı ({lst}).",
           "eos_bad": "✗ {s} · EOS ({m}): hacim modülü {b} GPa pozitif değil: uyarlama başarısız; gerinim aralığını genişletin ya da önce gevşetin.",
           "eos_bp": "⚠ {s} · EOS ({m}): B' = {bp} alışılmadık (çoğu katıda 3–6); gerinim aralığını ve nokta sayısını kontrol edin.",
           "eos_ok": "✓ {s} · EOS ({m}): B0 = {b} GPa, V0 = {v} Å³.",
           "drift": "⚠ {s} · NVE ({m}): enerji kayması {d:.2e} eV/atom/ps; daha küçük zaman adımı kullanın.",
           "drift_ok": "✓ {s} · NVE ({m}): enerji kayması {d:.2e} eV/atom/ps.",
           "head": "Biten {n} hesabın çevrimdışı denetimi (hiçbir yere bir şey gönderilmedi):"},
}


def load_runs(runs_dir) -> list[dict]:
    """results.json contents under ``runs_dir`` (oldest first, so a newer run of the same thing wins)."""
    root = Path(runs_dir)
    out = []
    if root.is_dir():
        for f in sorted(root.glob("*/results.json"), key=lambda p: p.stat().st_mtime):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                out.append(data)
    return out


def _model(run: dict) -> str:
    return str(run.get("model_variant") or run.get("model_family") or "?")


def _num(v, nd=4):
    try:
        return f"{float(v):.{nd}g}"
    except (TypeError, ValueError):
        return "?"


def interpret(runs: list[dict], lang: str = "en") -> list[str]:
    from services.calculators.mlip_worker import said_in
    T = _T["tr" if lang == "tr" else "en"]
    latest: dict[tuple, tuple] = {}            # (structure, model, step) -> (step record, run)
    for run in runs:
        for st in run.get("structures") or []:
            for step in st.get("steps") or []:
                latest[(str(st.get("name", "?")), _model(run), str(step.get("id", "?")))] = (step, run)
    if not latest:
        return [T["none"]]
    lines, volumes = [], {}
    for (s, m, sid), (step, _run) in latest.items():
        res = step.get("results") or {}
        prm = step.get("params") or {}
        if step.get("status") not in (None, "ok"):
            lines.append(T["failed"].format(s=s, step=sid, m=m, e=str(said_in("tr" if lang == "tr" else "en", step, step.get("error") or "") or step.get("status"))[:160]))
            continue
        if sid in ("opt", "cell"):
            if res.get("converged") is False:
                lines.append(T["notconv"].format(s=s, step=sid, m=m, n=res.get("steps", "?")))
            f = prm.get("fmax", res.get("fmax_ev_a"))
            try:
                loose = float(prm.get("fmax")) > FMAX_PAPER if "fmax" in prm else False
            except (TypeError, ValueError):
                loose = False
            if loose:
                lines.append(T["fmax"].format(s=s, step=sid, m=m, f=_num(prm.get("fmax"))))
            d = float(res.get("delta_vol_pct") or 0.0)
            if sid == "cell" and abs(d) > DVOL_WARN_PCT:
                lines.append(T["dvol"].format(s=s, step=sid, m=m, d=d))
            if res.get("converged") is not False and not loose and abs(d) <= DVOL_WARN_PCT:
                lines.append(T["ok_relax"].format(s=s, step=sid, m=m, f=_num(res.get("fmax_ev_a", f), 3), d=d))
            if sid == "cell" and res.get("volume_a3"):
                volumes.setdefault(s, {})[m] = float(res["volume_a3"])
        elif sid == "eos":
            b = res.get("bulk_modulus_gpa")
            try:
                bad = float(b) <= 0
            except (TypeError, ValueError):
                bad = True
            if bad:
                lines.append(T["eos_bad"].format(s=s, m=m, b=_num(b)))
                continue
            bp = res.get("b_prime")
            if bp is not None and not (2.0 <= float(bp) <= 8.0):
                lines.append(T["eos_bp"].format(s=s, m=m, bp=_num(bp, 3)))
            else:
                lines.append(T["eos_ok"].format(s=s, m=m, b=_num(b), v=_num(res.get("v0_a3"))))
        elif sid == "nve" and res.get("energy_drift_ev_atom_ps") is not None:
            d = abs(float(res["energy_drift_ev_atom_ps"]))
            lines.append((T["drift"] if d > DRIFT_WARN else T["drift_ok"]).format(s=s, m=m, d=d))
    for s, per_model in volumes.items():
        if len(per_model) >= 2:
            vals = list(per_model.values())
            spread = (max(vals) - min(vals)) / (sum(vals) / len(vals)) * 100.0
            lst = ", ".join(f"{k} {v:.2f} Å³" for k, v in sorted(per_model.items(), key=lambda kv: kv[1]))
            lines.append((T["spread_hi"] if spread > SPREAD_WARN_PCT else T["spread_ok"]).format(s=s, p=spread, n=len(vals), lst=lst))
    order = {"✗": 0, "⚠": 1, "✓": 2}
    lines.sort(key=lambda ln: order.get(ln[:1], 3))
    return [shown(x, "tr" if lang == "tr" else "en") for x in [T["head"].format(n=len(latest))] + lines]
