# -*- coding: utf-8 -*-
"""Texts added by the development plan (geometry comparison window, ...). Turkish / English."""
from __future__ import annotations


def _s(tr: str, en: str) -> dict[str, str]:
    return {"tr": tr, "en": en}


PLAN_STRINGS: dict[str, dict[str, str]] = {
    # ---- geometry comparison window (plan item 1) ----------------------------------------------------
    "gc_title": _s("Geometri kıyas raporu", "Geometry comparison report"),
    "gc_intro": _s("Referans yapıyı (ör. VASP sonucu: CONTCAR, OUTCAR, vasprun.xml) MLIP sonucuyla karşılaştırır: hücre, "
                   "atom yer değiştirmesi (RMSD) ve aynı bağların uzunlukları. Çok kareli dosyalarda son kare alınır.",
                   "Compares a reference structure (for example a VASP result: CONTCAR, OUTCAR, vasprun.xml) with the MLIP "
                   "result: cell, atom displacement (RMSD) and the lengths of the same bonds. Multi-frame files give their last frame."),
    "gc_ref": _s("Referans yapı", "Reference structure"),
    "gc_test": _s("Test yapısı (MLIP)", "Test structure (MLIP)"),
    "gc_browse": _s("Seç…", "Browse…"),
    "gc_match": _s("Atom sırası farklıysa sırayı konumdan eşle", "If the atom order differs, pair atoms by position"),
    "gc_cutoff": _s("Bağ eşiği (× kovalent yarıçap)", "Bond cutoff (× covalent radii)"),
    "gc_run": _s("Karşılaştır", "Compare"),
    "gc_save": _s("Raporu kaydet (MD + CSV)…", "Save report (MD + CSV)…"),
    "gc_close": _s("Kapat", "Close"),
    "gc_need": _s("Önce iki yapı dosyasını seçin.", "Choose both structure files first."),
    "gc_err": _s("Karşılaştırma yapılamadı:\n{e}", "The comparison could not be made:\n{e}"),
    "gc_saved": _s("Kaydedildi:\n{md}\n{csv}", "Saved:\n{md}\n{csv}"),
    "gc_nothing": _s("Önce karşılaştırmayı çalıştırın.", "Run the comparison first."),
    "gc_done": _s("Bitti ({s:.1f} s). RMSD {r:.4f} Å.", "Done ({s:.1f} s). RMSD {r:.4f} Å."),
    # ---- Workbench result -> paper package (plan item 4) ----------------------------------------------
    "r_add_paper": _s("Makale paketine ekle", "Add to paper package"),
    "r_add_paper_none": _s("Bu sayfada kaydedilecek grafik ya da tablo yok.", "This page has no plot or table to save."),
    "r_add_paper_same": _s("Sonuç şu Aktif Öğrenme projesinin makale paketine eklensin mi?\n\n{p}\n\n(Hayır: başka proje seç)",
                           "Add the result to the paper package of this Active Learning project?\n\n{p}\n\n(No: choose another project)"),
    "r_add_paper_done": _s("Makale paketine eklendi: {f}\nAktif Öğrenme'de \"Makale paketi hazırla\" bunu zip'e katar.",
                           "Added to the paper package: {f}\n\"Prepare paper package\" in Active Learning puts it into the zip."),
    # ---- Workbench Monte Carlo (plan item 4b) -----------------------------------------------------------
    "calc_mc": _s("Monte Carlo (MLIP)", "Monte Carlo (MLIP)"),
    "cap_mc_ok": _s("Metropolis örneklemesi: atom, toplu titreşim, su molekülü ve atom değiş tokuşu hamleleri; atom sınırı yok.",
                    "Metropolis sampling: atom, shake, water-molecule and atom-swap moves; no atom limit."),
    "p_n_equil": _s("Dengeleme adımı (atılır)", "Equilibration steps (discarded)"),
    "p_n_prod": _s("Üretim adımı", "Production steps"),
    "p_thin": _s("Her kaç adımda bir kare", "Keep a frame every n steps"),
    "p_step": _s("Başlangıç adım genişliği", "Initial step width"),
    "p_p_all": _s("Tüm atomları sarsma olasılığı", "Probability of shaking all atoms"),
    "p_adapt": _s("Adımı dengelemede ayarla", "Tune the step during equilibration"),
    "p_seed": _s("Rastgele tohum", "Random seed"),
    "p_water_moves": _s("Su molekülü hamlesi", "Water-molecule moves"),
    "c_water_moves_auto": _s("otomatik (su varsa açık)", "automatic (on if water is found)"),
    "c_water_moves_on": _s("açık", "on"),
    "c_water_moves_off": _s("kapalı", "off"),
    "p_water_move_prob": _s("Su hamlesi olasılığı", "Water-move probability"),
    "p_rotation_deg": _s("En büyük dönme açısı", "Largest rotation angle"),
    "p_swap_pairs": _s("Değiş tokuş çiftleri (ör. Ti-Zr, O-N)", "Swap pairs (e.g. Ti-Zr, O-N)"),
    "p_swap_prob": _s("Değiş tokuş olasılığı", "Swap probability"),
    "p_uncertainty_model": _s("Belirsizlik izleme modeli", "Uncertainty check model"),
    "c_uncertainty_model_auto": _s("otomatik (başka bir MACE-MP boyu)", "automatic (another MACE-MP size)"),
    "c_uncertainty_model_none": _s("izleme yok", "no monitoring"),
    "c_uncertainty_model_custom": _s("elle (aile/sürüm)", "custom (family/variant)"),
    "p_uncertainty_custom": _s("İzleme modeli (ör. MACE_MP/small)", "Check model (e.g. MACE_MP/small)"),
    "p_uncertainty_every": _s("Her kaç karede bir izle", "Check every n frames"),
    "p_uncertainty_threshold": _s("Kuvvet farkı eşiği", "Force-difference threshold"),
    "hint_mc": _s("Toplam {n} enerji hesabı (+ izleme için {m} kuvvet hesabı). Her adım tüm hücrenin MLIP enerjisidir: 500 atomda CPU'da "
                  "binlerce adım dakikalar ile saatler sürebilir; GPU varsa kullanılır. Önce küçük sayılarla deneyin.",
                  "{n} energy evaluations in total (+ {m} force evaluations for monitoring). Every step is a full-cell MLIP energy: "
                  "at 500 atoms on a CPU, thousands of steps can take minutes to hours; a GPU is used if available. Try small numbers first."),
    "r_mc_acc": _s("Kabul oranı", "Acceptance"),
    "r_mc_ess": _s("Etkin örnek", "Effective samples"),
    "r_mc_tau": _s("Özilişki süresi", "Autocorrelation time"),
    "r_mc_flag": _s("Eşik üstü kare", "Frames above threshold"),
    "r_mc_trace": _s("Enerji izi", "Energy trace"),
    "r_mc_unc": _s("Komite belirsizliği", "Committee uncertainty"),
    "r_mc_moves": _s("Hamleler", "Moves"),
    "r_mc_move": _s("Hamle", "Move"),
    "r_mc_prop": _s("Önerilen", "Proposed"),
    "r_mc_accn": _s("Kabul edilen", "Accepted"),
    "r_mc_step": _s("Adım", "Step"),
    "r_mc_steps": _s("Adım (denge + üretim)", "Steps (equil. + production)"),
    "r_mc_e": _s("Enerji (eV/atom)", "Energy (eV/atom)"),
    "r_mc_df": _s("En büyük kuvvet farkı (eV/Å)", "Largest force difference (eV/Å)"),
    "r_mc_water": _s("Su molekülü: {n}", "Water molecules: {n}"),
}

PLAN_UI_PAIRS: list[tuple[str, str]] = [
    ("Geometry Comparison Report...", "Geometri kıyas raporu..."),
]
