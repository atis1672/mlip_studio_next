"""Method text drafts (Turkish / English) filled from project data, plus the number check."""
from __future__ import annotations

import re
from pathlib import Path

from services.i18n.decimals import shown

REFS = [
    "Clark, S. J. et al. First principles methods using CASTEP. Z. Kristallogr. 220, 567-570 (2005).",
    "Larsen, A. H. et al. The atomic simulation environment (ASE) - a Python library for working with atoms. J. Phys.: Condens. Matter 29, 273002 (2017).",
    "Batatia, I. et al. MACE: Higher order equivariant message passing neural networks for fast and accurate force fields. NeurIPS (2022).",
]
# The DFT program's own reference, by the project's DFT code (checked on 19 December 2026 against the publisher records
# quoted by two independent bibliographic pages each). The CASTEP line above stays the first entry for CASTEP projects.
DFT_REFS = {
    "castep": [REFS[0]],
    "vasp": ["Kresse, G. & Furthmüller, J. Efficient iterative schemes for ab initio total-energy calculations using a plane-wave basis set. "
             "Phys. Rev. B 54, 11169 (1996). doi:10.1103/PhysRevB.54.11169"],
    "dmol3": ["Delley, B. An all-electron numerical method for solving the local density functional for polyatomic molecules. "
              "J. Chem. Phys. 92, 508-517 (1990). doi:10.1063/1.458452",
              "Delley, B. From molecules to solids with the DMol3 approach. J. Chem. Phys. 113, 7756-7764 (2000). doi:10.1063/1.1316015"],
    # the two papers pw.x itself asks to cite, and the SSSP library the program recommends
    "qe": ["Giannozzi, P. et al. QUANTUM ESPRESSO: a modular and open-source software project for quantum simulations of materials. "
           "J. Phys.: Condens. Matter 21, 395502 (2009). doi:10.1088/0953-8984/21/39/395502",
           "Giannozzi, P. et al. Advanced capabilities for materials modelling with Quantum ESPRESSO. "
           "J. Phys.: Condens. Matter 29, 465901 (2017). doi:10.1088/1361-648X/aa8f79",
           "Prandini, G., Marrazzo, A., Castelli, I. E., Mounet, N. & Marzari, N. Precision and efficiency in solid-state pseudopotential "
           "calculations. npj Comput. Mater. 4, 72 (2018). doi:10.1038/s41524-018-0127-2"],
}
DFT_NAMES = {"castep": "CASTEP", "vasp": "VASP", "dmol3": "DMol3", "qe": "Quantum ESPRESSO"}


def _smear(p: dict) -> str:
    s = str(p.get("qe_smearing") or "mv").lower()
    return {"mv": "Marzari-Vanderbilt", "m-v": "Marzari-Vanderbilt", "cold": "Marzari-Vanderbilt", "mp": "Methfessel-Paxton",
            "m-p": "Methfessel-Paxton", "methfessel-paxton": "Methfessel-Paxton", "gaussian": "Gaussian", "gauss": "Gaussian",
            "fd": "Fermi-Dirac", "f-d": "Fermi-Dirac", "fermi-dirac": "Fermi-Dirac"}.get(s, s)


def _code(facts: dict) -> str:
    return str((facts.get("profile") or {}).get("code") or "castep")


def _n(x, lang, nd=2):
    s = f"{x:.{nd}f}"
    return s.replace(".", ",") if lang == "tr" else s


def _software_sentence(sw: dict | None, lang: str) -> str:
    """Software versions and where the checksums are kept, from the round manifests (empty when there is no manifest)."""
    if not sw or not sw.get("program"):
        return ""
    pr = sw["program"]
    pk = ", ".join(f"{k} {v}" for k, v in (pr.get("packages") or {}).items())
    envs = "; ".join(f"{k}: " + ", ".join(f"{a} {b}" for a, b in v.items()) for k, v in (sw.get("model_environments") or {}).items() if v)
    if lang == "tr":
        t = f"Yazılım: {pr.get('name', '')} {pr.get('version', '')}, Python {pr.get('python', '')}" + (f" ({pk})" if pk else "") + "."
        if envs:
            t += f" Model ortamları: {envs}."
        return t + " Her turun girdi ve çıktı dosyalarının SHA-256 değerleri ile kullanılan sürümler, proje klasöründeki rounds/round_NNN/manifest.json dosyalarında kayıtlıdır."
    t = f"Software: {pr.get('name', '')} {pr.get('version', '')}, Python {pr.get('python', '')}" + (f" ({pk})" if pk else "") + "."
    if envs:
        t += f" Model environments: {envs}."
    return t + " The SHA-256 checksums of every round's input and output files and the versions used are recorded in rounds/round_NNN/manifest.json in the project folder."


def _refs(facts: dict) -> list:
    out = list(DFT_REFS.get(_code(facts), DFT_REFS["castep"])) + list(REFS[1:])
    for r in facts.get("model_refs") or []:
        if r not in out:
            out.append(r)
    return out


def methods_text(facts: dict, lang: str = "tr") -> str:
    """``facts`` keys: members (list of labels), rounds, selected_total, labeled_total, valid_total, lo, hi,
    n_select, profile (dict), finetune (dict|None), metrics (dict|None)."""
    p = facts.get("profile") or {}
    mem = ", ".join(facts.get("members") or []) or "-"
    ft = facts.get("finetune")
    met = facts.get("metrics") or {}
    if lang == "tr":
        t = (f"Aktif öğrenme, {facts['rounds']} turda havuz tabanlı olarak yürütüldü. Her turda aday yapıların kuvvetleri "
             f"{mem} modelleriyle hesaplandı; yapı belirsizliği, modeller arası kuvvet vektörü standart sapmasının atomlar üzerindeki "
             f"en büyük değeri (eV/Å) olarak tanımlandı. Belirsizliği {_n(facts['lo'], lang, 3)} eV/Å alt eşiğinin altındaki yapılar elendi, "
             f"{_n(facts['hi'], lang, 3)} eV/Å üst eşiğinin üstündekiler fiziksel olmayabileceği için ayrıca incelendi. "
             f"Kalan adaylar, etiketli kümeye ve birbirlerine en uzak noktaları seçen bir yöntemle (en çok {facts.get('n_select', '-')} yapı/tur) "
             f"çeşitlilik gözetilerek seçildi; toplam {facts['selected_total']} yapı DFT'ye gönderildi. ")
        if _code(facts) == "qe":
            pp = (p.get("qe_pseudo_record") or {}).get("set") or p.get("qe_pseudo_set") or "-"
            t += (f"DFT tek nokta hesapları Quantum ESPRESSO (pw.x) ile {p.get('xc_functional', '-')} fonksiyoneli, {pp} psödopotansiyelleri, "
                  f"{_n(float(p.get('qe_ecutwfc_ry') or 0), lang, 0)} Ry dalga fonksiyonu ve {_n(float(p.get('qe_ecutrho_ry') or 0), lang, 0)} Ry yük yoğunluğu kesmesi, "
                  f"{_smear(p)} yayması ({_n(float(p.get('qe_degauss_ry') or 0), lang, 3)} Ry) ve "
                  f"{str(p.get('kpoints_mp_spacing', '-')).replace('.', ',')} 1/Å k-nokta aralığıyla yapıldı;")
        elif _code(facts) == "dmol3":
            t += (f"DFT tek nokta hesapları DMol3 ile {p.get('xc_functional', '-')} fonksiyoneli, {p.get('dmol_basis') or 'dnp'} sayısal temel kümesi ve "
                  f"{str(p.get('kpoints_mp_spacing', '-')).replace('.', ',')} 1/Å k-nokta aralığıyla yapıldı (gerilme etiketi yok);")
        else:
            t += (f"DFT tek nokta hesapları {DFT_NAMES.get(_code(facts), 'CASTEP')} ile {p.get('xc_functional', '-')} fonksiyoneli, {str(p.get('cut_off_energy_ev', '-')).replace('.', ',')} eV kesme enerjisi ve "
                  f"{str(p.get('kpoints_mp_spacing', '-')).replace('.', ',')} 1/Å k-nokta aralığıyla yapıldı;")
        t += (f" {facts['labeled_total']} etiketli yapının {facts['valid_total']} tanesi "
              f"eğitimde kullanılmayan doğrulama kümesi olarak ayrıldı. ")
        if ft:
            t += (f"Model, {ft.get('foundation', '-')} temel modelinden {ft.get('method', '-')} yöntemiyle, {len(ft.get('seeds', []))} farklı tohumla "
                  f"{ft.get('max_epochs', '-')} epoch ince ayarlandı. ")
        if met and met.get("base_force_before") is not None and met.get("tuned_force_mean") is not None:
            t += (f"Doğrulama kümesinde {met.get('base_label') or 'temel model'} modelinin kuvvet RMSE değeri {_n(met['base_force_before'], lang, 3)} eV/Å "
                  f"değerinden, ince ayarlı modellerin ortalaması olarak {_n(met['tuned_force_mean'], lang, 3)} eV/Å değerine değişti")
            if met.get("base_stress_before") is not None and met.get("tuned_stress_mean") is not None:
                t += (f"; stres RMSE değeri {_n(met['base_stress_before'], lang, 4)} eV/Å³ değerinden {_n(met['tuned_stress_mean'], lang, 4)} eV/Å³ değerine değişti")
            t += ". "
        elif met and met.get('force_rmse_before') is not None:
            t += (f"Doğrulama kümesinde kuvvet RMSE değeri {_n(met['force_rmse_before'], lang, 3)} eV/Å değerinden "
                  f"{_n(met['force_rmse_after'], lang, 3)} eV/Å değerine değişti.")
        pc = met.get("paired")
        if pc:
            t += (f"Aynı doğrulama yapılarında komite ortalamasının kuvvet RMSE değeri {_n(pc['before'], lang, 3)} eV/Å değerinden {_n(pc['after'], lang, 3)} eV/Å değerine değişti; "
                  f"yapılar yeniden örneklenerek (bootstrap) bulunan fark {_n(pc['diff'], lang, 3)} eV/Å, %{int(round(100 * pc['level']))} aralığı [{_n(pc['lo'], lang, 3)}; {_n(pc['hi'], lang, 3)}] eV/Å ({pc['n']} yapı). ")
        sw = _software_sentence(facts.get("software"), "tr")
        if sw:
            t += "\n\n" + sw
        t += "\n\nKaynaklar:\n" + "\n".join(f"- {r}" for r in _refs(facts)) + "\nModel ağırlıkları kendi sahiplerinin sayfalarından indirilmiştir; lisansları ilgili model sayfalarına tabidir."
        return t
    t = (f"Active learning was run as a pool-based loop for {facts['rounds']} round(s). In every round the forces of the candidate structures were "
         f"computed with {mem}; the structure uncertainty was defined as the largest per-atom standard deviation of the force vector across the models (eV/Å). "
         f"Structures below the lower threshold of {_n(facts['lo'], lang, 3)} eV/Å were discarded and those above the upper threshold of {_n(facts['hi'], lang, 3)} eV/Å "
         f"were examined separately because they may be unphysical. The remaining candidates were picked with a farthest-point rule that favours structures far from the "
         f"labelled set and from each other (at most {facts.get('n_select', '-')} per round); {facts['selected_total']} structures were sent to DFT in total. ")
    if _code(facts) == "qe":
        pp = (p.get("qe_pseudo_record") or {}).get("set") or p.get("qe_pseudo_set") or "-"
        t += (f"Single-point DFT calculations were done with Quantum ESPRESSO (pw.x) using the {p.get('xc_functional', '-')} functional, {pp} "
              f"pseudopotentials, cut-offs of {_n(float(p.get('qe_ecutwfc_ry') or 0), lang, 0)} Ry (wave functions) and {_n(float(p.get('qe_ecutrho_ry') or 0), lang, 0)} Ry "
              f"(charge density), {_smear(p)} smearing of {_n(float(p.get('qe_degauss_ry') or 0), lang, 3)} Ry and a k-point spacing of "
              f"{p.get('kpoints_mp_spacing', '-')} 1/Å;")
    elif _code(facts) == "dmol3":
        t += (f"Single-point DFT calculations were done with DMol3 using the {p.get('xc_functional', '-')} functional, the {p.get('dmol_basis') or 'dnp'} numerical basis set "
              f"and a k-point spacing of {p.get('kpoints_mp_spacing', '-')} 1/Å (no stress labels);")
    else:
        t += (f"Single-point DFT calculations were done with {DFT_NAMES.get(_code(facts), 'CASTEP')} using the {p.get('xc_functional', '-')} functional, a {p.get('cut_off_energy_ev', '-')} eV cut-off energy "
              f"and a k-point spacing of {p.get('kpoints_mp_spacing', '-')} 1/Å;")
    t += (f" {facts['valid_total']} of the {facts['labeled_total']} labelled structures were kept as a validation set "
          f"that was never used for training. ")
    if ft:
        t += (f"The model was fine-tuned from the {ft.get('foundation', '-')} foundation model with the {ft.get('method', '-')} protocol using {len(ft.get('seeds', []))} seeds "
              f"for {ft.get('max_epochs', '-')} epochs. ")
    if met and met.get("base_force_before") is not None and met.get("tuned_force_mean") is not None:
        t += (f"On the validation set the force RMSE of the {met.get('base_label') or 'foundation'} model changed from {_n(met['base_force_before'], lang, 3)} eV/Å "
              f"to {_n(met['tuned_force_mean'], lang, 3)} eV/Å (mean of the fine-tuned models)")
        if met.get("base_stress_before") is not None and met.get("tuned_stress_mean") is not None:
            t += f"; the stress RMSE changed from {_n(met['base_stress_before'], lang, 4)} eV/Å³ to {_n(met['tuned_stress_mean'], lang, 4)} eV/Å³"
        t += ". "
    elif met and met.get('force_rmse_before') is not None:
        t += (f"On the validation set the force RMSE changed from {_n(met['force_rmse_before'], lang, 3)} eV/Å to {_n(met['force_rmse_after'], lang, 3)} eV/Å.")
    pc = met.get("paired")
    if pc:
        t += (f"On the same validation structures the force RMSE of the committee mean changed from {_n(pc['before'], lang, 3)} eV/Å to {_n(pc['after'], lang, 3)} eV/Å; "
              f"the difference found by resampling the structures (bootstrap) was {_n(pc['diff'], lang, 3)} eV/Å with a {int(round(100 * pc['level']))} % interval of [{_n(pc['lo'], lang, 3)}; {_n(pc['hi'], lang, 3)}] eV/Å ({pc['n']} structures). ")
    sw = _software_sentence(facts.get("software"), "en")
    if sw:
        t += "\n\n" + sw
    t += "\n\nReferences:\n" + "\n".join(f"- {r}" for r in _refs(facts)) + "\nModel weights were downloaded from their owners' pages and remain under their own licences."
    return t


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def numbers_in(text: str) -> list[str]:
    return [m.replace(",", ".") for m in _NUM.findall(text)]


def check_numbers(original: str, polished: str) -> dict:
    """Numbers that appear in the original but not in the polished text (and the other way round)."""
    a, b = numbers_in(original), numbers_in(polished)
    from collections import Counter
    ca, cb = Counter(a), Counter(b)
    return {"missing": sorted((ca - cb).elements()), "added": sorted((cb - ca).elements()), "ok": ca == cb}


def write_report(folder, text_tr: str, text_en: str) -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for name, text in (("yontem_tr.md", text_tr), ("methods_en.md", text_en)):
        p = folder / name
        p.write_text(text + "\n", encoding="utf-8")
        out.append(p)
    return out


def _ci(d: dict, nd: int = 3) -> str:
    return f"{d['rmse']:.{nd}f} [{d['lo']:.{nd}f}; {d['hi']:.{nd}f}]"


def statistics_lines(m: dict, tr: bool) -> list:
    """Intervals, the paired before/after change and the conformal error bound (plan items M1, M2). Empty when
    the round has no such numbers. Every figure is copied from ``m``; nothing is estimated here."""
    out = []
    bi, ai, pc, cf = m.get("force_before_ci"), m.get("force_after_ci"), m.get("paired"), m.get("conformal")
    if bi and ai:
        lv = int(round(100 * ai.get("level", 0.95)))
        out.append((f"Kuvvet RMSE, %{lv} aralık (yapılar yeniden örneklenerek), eV/Å: önce {_ci(bi)} -> sonra {_ci(ai)}" if tr else
                    f"Force RMSE, {lv} % interval (structures resampled), eV/Å: before {_ci(bi)} -> after {_ci(ai)}"))
    if pc:
        lv = int(round(100 * pc.get("level", 0.95)))
        verdict = (("fark anlamlı (aralık sıfırı içermiyor)" if pc["diff"] > 0 else "ince ayar sonrası hata arttı (aralık sıfırı içermiyor)") if pc["significant"]
                   else "fark anlamlı değil (aralık sıfırı içeriyor)")
        verdict_en = (("the change is significant (interval excludes zero)" if pc["diff"] > 0 else "the error went up after the fine-tune (interval excludes zero)")
                      if pc["significant"] else "the change is not significant (interval includes zero)")
        out.append((f"Önce/sonra farkı: {pc['diff']:.3f} eV/Å, %{lv} aralık [{pc['lo']:.3f}; {pc['hi']:.3f}]; {pc['n']} yapının {pc['n_better']} tanesinde hata azaldı; {verdict}" if tr else
                    f"Before/after change: {pc['diff']:.3f} eV/Å, {lv} % interval [{pc['lo']:.3f}; {pc['hi']:.3f}]; the error fell in {pc['n_better']} of {pc['n']} structures; {verdict_en}"))
    if cf:
        lv = int(round(100 * (1 - cf["alpha"])))
        if cf["finite"]:
            out.append((f"Hata sınırı (conformal, %{lv}, ince ayar öncesi komite): yapı başına kuvvet RMSE <= {cf['q']:.2f} x komite belirsizliği; "
                        f"bu doğrulama kümesinde birini dışarıda bırakarak sınama kapsaması {cf['loo_coverage']:.2f} (bu bir garanti değil, tahmindir)" if tr else
                        f"Error bound (conformal, {lv} %, committee before the fine-tune): per-structure force RMSE <= {cf['q']:.2f} x committee uncertainty; "
                        f"leave-one-out coverage on this validation set {cf['loo_coverage']:.2f} (an estimate, not a guarantee)"))
        else:
            out.append((f"Hata sınırı verilmedi: %{lv} için en az {cf['n_min']} doğrulama yapısı gerekir, burada {cf['n']} var" if tr else
                        f"No error bound given: {lv} % needs at least {cf['n_min']} validation structures, there are {cf['n']}"))
    for w in m.get("stats_warnings") or []:
        out.append(("UYARI (istatistik): " if tr else "WARNING (statistics): ") + w)
    return [shown(x, "tr" if tr else "en") for x in out]


def symmetry_lines(sym: dict | None, tr: bool) -> list:
    """Result of the translation/rotation/permutation checks, copied from ``sym`` (see physics.py)."""
    if not sym:
        return []
    if sym.get("error"):
        return [("Simetri sınaması çalışmadı: " if tr else "Symmetry check did not run: ") + str(sym["error"])]
    names = {"translation": ("öteleme", "translation"), "rotation": ("dönme", "rotation"), "permutation": ("atom sırası", "atom order")}
    out = []
    for mem in sym.get("members", []):
        if mem.get("error"):
            out.append((f"Simetri sınaması, {mem['label']}: yapılamadı - {mem['error']}" if tr else f"Symmetry check, {mem['label']}: not done - {mem['error']}"))
            continue
        bad = [r for r in mem["rows"] if not r["ok"]]
        if not bad:
            worst_e = max((r["max_dE_per_atom"] for r in mem["rows"]), default=0.0)
            worst_f = max((r["max_dF"] for r in mem["rows"]), default=0.0)
            out.append((f"Simetri sınaması, {mem['label']}: OK ({sym['n_structures']} yapı; en büyük sapma {worst_e:.1e} eV/atom, {worst_f:.1e} eV/Å)" if tr else
                        f"Symmetry check, {mem['label']}: OK ({sym['n_structures']} structures; largest deviation {worst_e:.1e} eV/atom, {worst_f:.1e} eV/Å)"))
        else:
            for r in bad:
                i = 0 if tr else 1
                out.append((f"Simetri sınaması, {mem['label']}: {names[r['kind']][i]} değişmezliği BOZUK (enerji {r['max_dE_per_atom']:.1e} eV/atom, kuvvet {r['max_dF']:.1e} eV/Å); bu modele güvenmeyin" if tr else
                            f"Symmetry check, {mem['label']}: {names[r['kind']][i]} invariance BROKEN (energy {r['max_dE_per_atom']:.1e} eV/atom, force {r['max_dF']:.1e} eV/Å); do not trust this model"))
    return [shown(x, "tr" if tr else "en") for x in out]


def conservation_lines(cons: dict | None, tr: bool) -> list:
    """Result of the short NVE run (energy conservation), copied from ``cons`` (see physics.judge_conservation)."""
    if not cons:
        return []
    if cons.get("error"):
        return [("Enerji korunumu sınaması çalışmadı: " if tr else "Energy conservation check did not run: ") + str(cons["error"])]
    rows = cons.get("rows", [])
    if not rows:
        return []
    lab = cons.get("label", "-")
    out = []
    bad = [r for r in rows if not r["ok"]]
    if not bad:
        worst = max(abs(r["drift_ev_atom_ps"]) for r in rows)
        out.append((f"Enerji korunumu (kısa NVE, {cons['steps']} adım, {cons['dt_fs']} fs), {lab}: OK ({cons['n_structures']} yapı; en büyük kayma {worst:.1e} eV/atom/ps)" if tr else
                    f"Energy conservation (short NVE, {cons['steps']} steps, {cons['dt_fs']} fs), {lab}: OK ({cons['n_structures']} structures; largest drift {worst:.1e} eV/atom/ps)"))
    else:
        for r in bad:
            k = r.get("index", -1) + 1
            if r.get("error"):
                out.append((f"Enerji korunumu, {lab}, yapı {k}: yapılamadı - {r['error']}" if tr else f"Energy conservation, {lab}, structure {k}: not done - {r['error']}"))
            else:
                out.append((f"Enerji korunumu, {lab}, yapı {k}: toplam enerji KAYIYOR ({r['drift_ev_atom_ps']:.1e} eV/atom/ps, sınır {cons.get('limit_ev_atom_ps', 0):.0e}); MD sonuçlarına güvenmeyin" if tr else
                            f"Energy conservation, {lab}, structure {k}: total energy DRIFTS ({r['drift_ev_atom_ps']:.1e} eV/atom/ps, limit {cons.get('limit_ev_atom_ps', 0):.0e}); do not trust MD results"))
    return [shown(x, "tr" if tr else "en") for x in out]


def tune_summary_lines(m: dict, tr: bool) -> list:
    """Before/after lines for the fine-tune result. The first block compares the SAME model (the foundation model alone, then its
    fine-tuned versions); the committee mean is shown separately because the committee also holds other model families."""
    def f(x, nd=3):
        return "-" if x is None else f"{x:.{nd}f}"
    out = []
    n = m.get("n_valid", 0)
    if m.get("base_force_before") is not None:
        lab = m.get("base_label") or "-"
        out.append((f"Aynı modelin önce/sonrası ({lab} -> ince ayarlı, {m.get('n_tuned', 0)} tohum), doğrulama kümesi {n} yapı:"
                    if tr else f"Same model before/after ({lab} -> fine-tuned, {m.get('n_tuned', 0)} seeds), validation set {n} structures:"))
        rng = (f"  ({'aralık' if tr else 'range'} {f(m.get('tuned_force_min'))}-{f(m.get('tuned_force_max'))})"
               if m.get("tuned_force_min") is not None else "")
        out.append(("  Kuvvet RMSE: " if tr else "  Force RMSE: ") + f"{f(m['base_force_before'])} -> {f(m.get('tuned_force_mean'))} eV/Å" + rng)
        if m.get("base_stress_before") is not None and m.get("tuned_stress_mean") is not None:
            out.append(("  Stres RMSE: " if tr else "  Stress RMSE: ") + f"{f(m['base_stress_before'], 4)} -> {f(m['tuned_stress_mean'], 4)} eV/Å³")
        if m.get("base_energy_centered_before") is not None and m.get("tuned_energy_centered_mean") is not None:
            out.append(("  Enerji RMSE (ortalaması çıkarılmış): " if tr else "  Energy RMSE (mean offset removed): ")
                       + f"{f(m['base_energy_centered_before'], 4)} -> {f(m['tuned_energy_centered_mean'], 4)} eV/atom")
        out.append("  Not: DFT ve model enerjilerinin sıfır noktası farklıdır (E0); bu yüzden enerji hatası ortalama ofset çıkarılarak verilir. Tek bileşimli veride mutlak enerji hatası güvenilir bir ölçüt değildir; kuvvet ve stres hatasına bakın."
                   if tr else "  Note: DFT and model energies have different zero points (E0), so the energy error is given with the mean offset removed. With a single composition the absolute energy error is not a reliable measure; look at the force and stress errors.")
        out.append(("Komite ortalaması (ayrı sayılır; komitede başka model aileleri de var): " if tr else
                    "Committee mean (counted separately; the committee also holds other model families): ")
                   + f"{f(m['force_rmse_before'])} -> {f(m['force_rmse_after'])} eV/Å")
        sb, st = m.get("base_stress_before"), m.get("tuned_stress_mean")
        if sb is not None and st is not None and st > 1.5 * sb:
            out.append("DİKKAT: stres hatası arttı; ince ayar az sayıdaki etikete fazla uymuş olabilir (epoch/öğrenme oranını azaltın veya 'replay' deneyin)."
                       if tr else "NOTE: the stress error went up; the fine-tune may be over-fitting the few labels (fewer epochs / lower learning rate, or try 'replay').")
    else:
        out.append((f"Kuvvet RMSE (doğrulama kümesi, {n} yapı): " if tr else f"Force RMSE (validation set, {n} structures): ")
                   + f"{f(m['force_rmse_before'])} -> {f(m['force_rmse_after'])} eV/Å")
        if m.get("stress_before") is not None and m.get("stress_after") is not None:
            out.append(("Stres RMSE: " if tr else "Stress RMSE: ") + f"{f(m['stress_before'], 4)} -> {f(m['stress_after'], 4)} eV/Å³")
    return [shown(x, "tr" if tr else "en") for x in out]


ROUND_SUMMARY_HEADER = ["round", "n_train", "n_valid", "committee_force_rmse_before_eV_per_A", "committee_force_rmse_after_eV_per_A",
                        "committee_energy_rmse_centered_before_eV_per_atom", "committee_energy_rmse_centered_after_eV_per_atom",
                        "foundation_label", "foundation_force_rmse_eV_per_A", "fine_tuned_force_rmse_mean_eV_per_A",
                        "foundation_stress_rmse_eV_per_A3", "fine_tuned_stress_rmse_mean_eV_per_A3", "method", "epochs"]


def round_summary_rows(rounds: list) -> list:
    """One row per fine-tuned round, with the numbers the fine-tune result screen shows (same values, not recomputed)."""
    def v(x, nd=6):
        return "" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))
    rows = []
    for rec in rounds:
        ft = rec.get("finetune") or {}
        m = ft.get("metrics") or {}
        if not ft:
            continue
        cfg = ft.get("config") or {}
        rows.append([rec["n"], v(ft.get("n_train")), v(ft.get("n_valid")), v(m.get("force_rmse_before")), v(m.get("force_rmse_after")),
                     v(m.get("energy_centered_before")), v(m.get("energy_centered_after")), v(m.get("base_label")),
                     v(m.get("base_force_before")), v(m.get("tuned_force_mean")), v(m.get("base_stress_before")),
                     v(m.get("tuned_stress_mean")), v(cfg.get("method")), v(cfg.get("max_epochs"))])
    return rows
