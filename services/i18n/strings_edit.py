# -*- coding: utf-8 -*-
"""Texts of undo, redo, cut, copy and paste (stage 73). Turkish / English."""
from __future__ import annotations


def _s(tr: str, en: str) -> dict[str, str]:
    return {"tr": tr, "en": en}


EDIT_STRINGS: dict[str, dict[str, str]] = {
    "ea_undo": _s("Geri al", "Undo"),
    "ea_redo": _s("İleri al", "Redo"),
    "ea_cut": _s("Kes", "Cut"),
    "ea_copy": _s("Kopyala", "Copy"),
    "ea_paste": _s("Yapıştır", "Paste"),
    "ea_no_undo": _s("Geri alınacak bir şey yok.", "Nothing to undo."),
    "ea_no_redo": _s("İleri alınacak bir şey yok.", "Nothing to redo."),
    "ea_no_cut": _s("Önce kesilecek yazıyı ya da atomları seçin.", "First select the text or the atoms to cut."),
    "ea_no_copy": _s("Önce kopyalanacak yazıyı, satırı ya da atomları seçin.", "First select the text, row or atoms to copy."),
    "ea_no_paste": _s("Önce yapıştırılacak yere tıklayın.", "First click where it should go."),
    "ea_no_delete": _s("Önce silinecek yazıyı ya da atomları seçin.", "First select the text or the atoms to delete."),
    "ea_no_all": _s("Burada seçilecek bir şey yok.", "There is nothing to select here."),
    "ea_undone": _s("Geri alındı: {what}", "Undone: {what}"),
    "ea_redone": _s("İleri alındı: {what}", "Redone: {what}"),
    "ea_text": _s("yazı", "text"),
    "ea_rows": _s("seçili satırlar", "selected rows"),
    "ea_atoms": _s("{n} atom", "{n} atom(s)"),
    # what a step changed: calculation settings
    "ea_s_model": _s("model", "model"),
    "ea_s_model_opts": _s("model seçenekleri", "model options"),
    "ea_s_selected": _s("hesap seçimi", "choice of calculations"),
    "ea_s_step": _s("ayarlar: {calc}", "settings: {calc}"),
    "ea_s_device": _s("aygıt", "device"),
    "ea_s_precision": _s("hassasiyet", "precision"),
    "ea_s_d3": _s("D3 dispersiyonu", "D3 dispersion"),
    "ea_s_kind_choice": _s("yapı türü", "kind of structure"),
    "ea_s_workflow": _s("iş akışı seçenekleri", "workflow options"),
    "ea_s_several": _s("{n} ayar", "{n} settings"),
    "ea_s_sites": _s("adsorpsiyon yerleri", "adsorption sites"),
    "ea_s_analyses": _s("yörünge analizleri", "trajectory analyses"),
    "ea_s_fixed": _s("sabit atomlar", "fixed atoms"),
    "ea_s_drawing": _s("çizim", "drawing"),
    "ea_s_crystal": _s("kristal verisi", "crystal data"),
}
