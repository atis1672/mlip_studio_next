"""Method text drafts (Turkish / English) filled from project data, plus the number check."""
from __future__ import annotations

import re
from pathlib import Path

REFS = [
    "Clark, S. J. et al. First principles methods using CASTEP. Z. Kristallogr. 220, 567-570 (2005).",
    "Larsen, A. H. et al. The atomic simulation environment (ASE) - a Python library for working with atoms. J. Phys.: Condens. Matter 29, 273002 (2017).",
    "Batatia, I. et al. MACE: Higher order equivariant message passing neural networks for fast and accurate force fields. NeurIPS (2022).",
]


def _n(x, lang, nd=2):
    s = f"{x:.{nd}f}"
    return s.replace(".", ",") if lang == "tr" else s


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
        t += (f"DFT tek nokta hesapları CASTEP ile {p.get('xc_functional', '-')} fonksiyoneli, {str(p.get('cut_off_energy_ev', '-')).replace('.', ',')} eV kesme enerjisi ve "
              f"{str(p.get('kpoints_mp_spacing', '-')).replace('.', ',')} 1/Å k-nokta aralığıyla yapıldı; {facts['labeled_total']} etiketli yapının {facts['valid_total']} tanesi "
              f"eğitimde kullanılmayan doğrulama kümesi olarak ayrıldı. ")
        if ft:
            t += (f"Model, {ft.get('foundation', '-')} temel modelinden {ft.get('method', '-')} yöntemiyle, {len(ft.get('seeds', []))} farklı tohumla "
                  f"{ft.get('max_epochs', '-')} epoch ince ayarlandı. ")
        if met:
            t += (f"Doğrulama kümesinde kuvvet RMSE değeri {_n(met['force_rmse_before'], lang, 3)} eV/Å değerinden "
                  f"{_n(met['force_rmse_after'], lang, 3)} eV/Å değerine değişti.")
        t += "\n\nKaynaklar:\n" + "\n".join(f"- {r}" for r in REFS) + "\nModel ağırlıkları kendi sahiplerinin sayfalarından indirilmiştir; lisansları ilgili model sayfalarına tabidir."
        return t
    t = (f"Active learning was run as a pool-based loop for {facts['rounds']} round(s). In every round the forces of the candidate structures were "
         f"computed with {mem}; the structure uncertainty was defined as the largest per-atom standard deviation of the force vector across the models (eV/Å). "
         f"Structures below the lower threshold of {_n(facts['lo'], lang, 3)} eV/Å were discarded and those above the upper threshold of {_n(facts['hi'], lang, 3)} eV/Å "
         f"were examined separately because they may be unphysical. The remaining candidates were picked with a farthest-point rule that favours structures far from the "
         f"labelled set and from each other (at most {facts.get('n_select', '-')} per round); {facts['selected_total']} structures were sent to DFT in total. ")
    t += (f"Single-point DFT calculations were done with CASTEP using the {p.get('xc_functional', '-')} functional, a {p.get('cut_off_energy_ev', '-')} eV cut-off energy "
          f"and a k-point spacing of {p.get('kpoints_mp_spacing', '-')} 1/Å; {facts['valid_total']} of the {facts['labeled_total']} labelled structures were kept as a validation set "
          f"that was never used for training. ")
    if ft:
        t += (f"The model was fine-tuned from the {ft.get('foundation', '-')} foundation model with the {ft.get('method', '-')} protocol using {len(ft.get('seeds', []))} seeds "
              f"for {ft.get('max_epochs', '-')} epochs. ")
    if met:
        t += (f"On the validation set the force RMSE changed from {_n(met['force_rmse_before'], lang, 3)} eV/Å to {_n(met['force_rmse_after'], lang, 3)} eV/Å.")
    t += "\n\nReferences:\n" + "\n".join(f"- {r}" for r in REFS) + "\nModel weights were downloaded from their owners' pages and remain under their own licences."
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
