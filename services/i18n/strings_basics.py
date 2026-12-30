# -*- coding: utf-8 -*-
"""Texts of what every program has: unsaved changes, recent files, Save As, text size, explorer menu (stage 74). Turkish / English."""
from __future__ import annotations


def _s(tr: str, en: str) -> dict[str, str]:
    return {"tr": tr, "en": en}


BASIC_STRINGS: dict[str, dict[str, str]] = {
    # changes that are not saved yet
    "ba_keep_title": _s("Kaydedilmemiş değişiklikler", "Unsaved changes"),
    "ba_keep": _s("“{name}” yapısında 3B görünümde yaptığınız {n} değişiklik henüz kaydedilmedi.\n\nYeni bir yapı dosyası olarak kaydedilsin mi?\n(Hayır: değişiklikler silinir, asıl dosya olduğu gibi kalır.)",
                  "“{name}” has {n} change(s) made in the 3D view that are not saved yet.\n\nSave them as a new structure file?\n(No: the changes are dropped, the original file stays as it is.)"),
    "ba_al_close": _s("Aktif Öğrenme sekmesinde bir işlem sürüyor. Pencere kapanırsa durur.\n\nYine de kapatılsın mı?",
                      "A task is running in the Active Learning tab. Closing the window stops it.\n\nClose anyway?"),
    # recent
    "ba_none": _s("(henüz yok)", "(none yet)"),
    "ba_clear": _s("Listeyi temizle", "Clear the List"),
    "ba_gone": _s("Dosya artık yerinde değil: {p}", "The file is no longer there: {p}"),
    "ba_search_tip": _s("Yazdığınız geçen yapı, iş ve modelleri gösterir (Ctrl+F).", "Shows the structures, jobs and models that contain what you type (Ctrl+F)."),
    # save as
    "ba_saveas_title": _s("Yapıyı farklı kaydet", "Save structure as"),
    "ba_saveas_none": _s("Önce bir yapı yükleyin.", "Load a structure first."),
    "ba_saveas_cell": _s("“{ext}” biçimi bir hücre ister, bu yapının hücresi yok. XYZ ya da PDB seçin.",
                         "The “{ext}” format needs a cell and this structure has none. Choose XYZ or PDB."),
    "ba_saveas_done": _s("Yapı kaydedildi: {p}", "Structure saved: {p}"),
    "ba_saveas_fail": _s("Yapı bu biçimde yazılamadı: {e}", "The structure could not be written in this format: {e}"),
    # text size
    "ba_size": _s("Yazı boyutu: {s}", "Text size: {s}"),
    "ba_size_-1": _s("küçük", "small"),
    "ba_size_0": _s("normal", "normal"),
    "ba_size_1": _s("büyük", "large"),
    "ba_size_2": _s("çok büyük", "very large"),
    # right click in the Project Explorer
    "ba_x_show": _s("Göster", "Show"),
    "ba_x_results": _s("Sonuçları aç", "Open Results"),
    "ba_x_open": _s("Aç", "Open"),
    "ba_x_saveas": _s("Yapıyı farklı kaydet...", "Save Structure As..."),
    "ba_x_folder": _s("Klasörünü aç", "Open Its Folder"),
    "ba_x_path": _s("Yolunu kopyala", "Copy Path"),
    "ba_x_rename": _s("Yeniden adlandır...", "Rename..."),
    "ba_x_drop": _s("Listeden çıkar", "Remove from the List"),
    "ba_x_trash": _s("Çöp klasörüne taşı...", "Move to the Trash Folder..."),
    "ba_x_opentrash": _s("Çöp klasörünü aç", "Open the Trash Folder"),
    "ba_path_done": _s("Yol kopyalandı: {p}", "Path copied: {p}"),
    "ba_rn_title": _s("Yapıyı yeniden adlandır", "Rename structure"),
    "ba_rn_ask": _s("Yeni ad:", "New name:"),
    "ba_rn_bad": _s("Bu ad kullanılamaz. Harf, rakam, boşluk, - _ . ( ) kullanın.", "This name cannot be used. Use letters, digits, space, - _ . ( )."),
    "ba_rn_exists": _s("Bu adda bir yapı zaten var: {n}", "There is a structure with this name already: {n}"),
    "ba_rn_done": _s("Yeni ad: {n}", "New name: {n}"),
    "ba_in_use": _s("Bu dosyayı bekleyen ya da çalışan bir iş kullanıyor ({j}). Önce o iş bitsin ya da durdurun.",
                    "A queued or running job uses this file ({j}). Let that job finish or stop it first."),
    "ba_job_live": _s("Bu iş çalışıyor ya da sırada. Önce durdurun.", "This job is running or queued. Stop it first."),
    "ba_outside": _s("Dosya proje klasörünün dışında; program orada silme ya da ad değiştirme yapmaz.",
                     "The file is outside the project folder; the program does not delete or rename files there."),
    "ba_tr_title": _s("Çöp klasörüne taşı", "Move to the trash folder"),
    "ba_tr_structure": _s("“{n}” yapısının dosyası projedeki Trash klasörüne taşınsın mı?\n\nSilinmez; oradan geri alabilirsiniz.",
                          "Move the file of “{n}” to the project's Trash folder?\n\nIt is not deleted; you can take it back from there."),
    "ba_tr_job": _s("“{n}” işinin klasörü ({s}) bütün sonuçlarıyla projedeki Trash klasörüne taşınsın mı?\n\nSilinmez; oradan geri alabilirsiniz.",
                    "Move the folder of job “{n}” ({s}) with all its results to the project's Trash folder?\n\nIt is not deleted; you can take it back from there."),
    "ba_tr_done": _s("Trash klasörüne taşındı: {n}", "Moved to the Trash folder: {n}"),
    "ba_tr_fail": _s("Taşınamadı (dosya başka bir pencerede açık olabilir): {e}", "Could not be moved (the file may be open in another window): {e}"),
    # keys
    "sc_new": _s("Yeni proje", "New project"),
    "sc_saveas": _s("Yapıyı farklı kaydet (biçimi uzantı belirler: CIF, XYZ, POSCAR, PDB...)", "Save the structure as (the extension sets the format: CIF, XYZ, POSCAR, PDB...)"),
    "sc_report": _s("Proje raporunu yazdır", "Print the project report"),
    "sc_palette": _s("Komut paleti: her komutu, hesabı ve son dosyaları adını yazarak bulur (Ctrl+Shift+P de olur)",
                     "Command palette: finds every command, calculation and recent file by its name (Ctrl+Shift+P too)"),
    "pl_hint": _s("Komut, hesap ya da dosya ara: yüzey, eos, koyu…", "Find a command, a calculation or a file: surface, eos, dark…"),
    "pl_none": _s("Uyan bir şey yok. Başka bir sözcük deneyin: Türkçe, İngilizce ya da kısaltma.", "Nothing fits. Try another word: English, Turkish or an abbreviation."),
    "pl_keys": _s("↑ ↓ seçer, Enter çalıştırır, Esc kapatır", "↑ ↓ choose, Enter runs, Esc closes"),
    "pl_calc": _s("Hesap: kurulumda açılır", "Calculation: opens in Setup"),
    "pl_calc_long": _s("Hesap kurulumunu bu hesap seçili olarak açar. İş başlatmaz.", "Opens Compute Setup with this calculation chosen. Starts no job."),
    "pl_tab": _s("Sekme", "Tab"),
    "pl_not_now": _s("Şu an kullanılamaz", "Not available now"),
    "pl_no_structure": _s("Önce bir yapı yükleyin", "Load a structure first"),
    "pl_no_queue": _s("Kuyrukta iş yok", "The queue is empty"),
    "sc_find": _s("Ara: ana pencerede Proje gezgini, Yardım'da kılavuz", "Search: the Project Explorer in the main window, the manual in Help"),
    "sc_quit": _s("Programdan çık (kaydedilmemiş değişiklik varsa sorar)", "Exit the program (asks about unsaved changes)"),
    "sc_closewin": _s("Öndeki alt pencereyi kapat", "Close the child window in front"),
    "sc_size": _s("Yazıyı büyüt, küçült, normale döndür (bütün pencerelerde)", "Larger, smaller, normal text (in every window)"),
    "sc_tree": _s("Proje gezgininde: seçili yapıyı yeniden adlandır, seçileni çöp klasörüne taşı", "In the Project Explorer: rename the selected structure, move what is selected to the trash folder"),
}

BASIC_UI_PAIRS: tuple[tuple[str, str], ...] = (
    ("Recent Projects", "Son projeler"),
    ("Recent Structures", "Son yapılar"),
    ("Save Structure As...", "Yapıyı farklı kaydet..."),
    ("Text Size", "Yazı boyutu"),
    ("Command Palette...", "Komut paleti..."),
    ("Search in the Project Explorer", "Proje gezgininde ara"),
    ("Larger", "Büyüt"),
    ("Smaller", "Küçült"),
    ("Normal Size", "Normal boyut"),
)
