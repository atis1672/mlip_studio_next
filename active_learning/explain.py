"""Rule-based "why was this structure selected" text.

The text is built only from computed numbers, so the same input always gives the same
sentence and the numbers can be quoted in a paper. No language model is involved.
"""
from __future__ import annotations

from active_learning.selection import SELECTED, WELL_KNOWN, FLAGGED, CANDIDATE, EXCLUDED


def _num(x: float, lang: str, nd: int = 2) -> str:
    s = f"{x:.{nd}f}"
    return s.replace(".", ",") if lang == "tr" else s


def explain(record, result, lang: str = "tr", worst_atom: str | None = None, structure_id: str | None = None) -> str:
    """One sentence per record. ``worst_atom`` is a label such as "O12" (symbol + 1-based index)."""
    u = record.uncertainty
    name = f"{structure_id} " if structure_id else ""
    if record.status == SELECTED and getattr(record, "note", "") == "random":
        return (f"{name}{record.rank}. sırada rastgele seçildi (kıyas yöntemi); committee kuvvet farkı {_num(u, lang)} eV/Å, seçimde kullanılmadı." if lang == "tr"
                else f"{name}picked as number {record.rank} at random (comparison method); committee force spread {_num(u, lang)} eV/Å, not used for the pick.")
    if record.status == SELECTED and getattr(record, "gain", None) is not None:
        g = _num(record.gain, lang, 2)
        if lang == "tr":
            t = f"{name}{record.rank}. sırada seçildi (D-optimallik): bilgi kazancı {g}; committee kuvvet farkı {_num(u, lang)} eV/Å"
            return t + (f"; en çok ayrışan atom {worst_atom}." if worst_atom else ".")
        t = f"{name}picked as number {record.rank} (D-optimality): information gain {g}; committee force spread {_num(u, lang)} eV/Å"
        return t + (f"; most disputed atom {worst_atom}." if worst_atom else ".")
    if record.status == SELECTED:
        if lang == "tr":
            t = f"{name}{record.rank}. sırada seçildi: committee kuvvet farkı {_num(u, lang)} eV/Å (alt eşik {_num(result.lo, lang)})"
            if worst_atom:
                t += f"; en çok ayrışan atom {worst_atom}"
            if record.diversity is None:
                t += "; etiketli küme henüz boş olduğundan çeşitlilik havuz içinde değerlendirildi"
            else:
                ref = "etiketli yapıya" if record.reference == "labeled" else "bu turda daha önce seçilen yapıya"
                t += f"; {ref} en yakın uzaklık {_num(record.diversity, lang, 3)}"
                med = result.median_reference_distance
                if med and med > 0:
                    t += f" (kümenin medyanının {_num(record.diversity / med, lang, 1)} katı)"
            return t + "."
        t = f"{name}picked as number {record.rank}: committee force spread {_num(u, lang)} eV/Å (lower threshold {_num(result.lo, lang)})"
        if worst_atom:
            t += f"; most disputed atom {worst_atom}"
        if record.diversity is None:
            t += "; the labelled set is empty, so diversity was measured inside the pool"
        else:
            ref = "labelled structure" if record.reference == "labeled" else "structure picked earlier this round"
            t += f"; distance to the closest {ref} {_num(record.diversity, lang, 3)}"
            med = result.median_reference_distance
            if med and med > 0:
                t += f" ({_num(record.diversity / med, lang, 1)} times the median of the set)"
        return t + "."
    if record.status == WELL_KNOWN:
        return (f"{name}seçilmedi: committee kuvvet farkı {_num(u, lang)} eV/Å, alt eşiğin ({_num(result.lo, lang)}) altında olduğu için bu turda seçilmedi (havuzun düşük belirsizlikli tarafı)." if lang == "tr"
                else f"{name}not picked: committee force spread {_num(u, lang)} eV/Å is below the lower threshold ({_num(result.lo, lang)}), so it was left out this round (low-uncertainty side of the pool).")
    if record.status == FLAGGED:
        return (f"{name}işaretlendi: kuvvet farkı {_num(u, lang)} eV/Å, üst eşiğin ({_num(result.hi, lang)}) üstünde; yapı fiziksel olmayabilir (atomlar çok yakın veya bozuk). DFT'ye göndermeden önce kontrol edin." if lang == "tr"
                else f"{name}flagged: force spread {_num(u, lang)} eV/Å is above the upper threshold ({_num(result.hi, lang)}); the structure may be unphysical. Check it before sending it to DFT.")
    if record.status == CANDIDATE:
        return (f"{name}aday ama bu turda seçilmedi: seçim sayısı doldu veya benzer bir yapı zaten seçildi." if lang == "tr"
                else f"{name}candidate not picked this round: the pick limit was reached or a similar structure was already picked.")
    return (f"{name}dışarıda bırakıldı." if lang == "tr" else f"{name}excluded.")
