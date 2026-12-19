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
}

PLAN_UI_PAIRS: list[tuple[str, str]] = [
    ("Geometry Comparison Report...", "Geometri kıyas raporu..."),
]
