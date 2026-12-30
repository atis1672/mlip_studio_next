# -*- coding: utf-8 -*-
"""Texts of the interface redesign (stages 14-18): start screen cards, shared theme, Workbench top flow,
window manager, inspector and Compute Setup. Turkish / English."""
from __future__ import annotations


def _s(tr: str, en: str) -> dict[str, str]:
    return {"tr": tr, "en": en}


UI_STRINGS: dict[str, dict[str, str]] = {
    # ---- start screen (stage 14) -------------------------------------------------------------------
    "start_settings": _s("Ayarlar", "Settings"),
    "start_theme": _s("Tema", "Theme"),
    "start_settings_note": _s("Dil ve tema, MLIP Workbench ve Active Learning pencerelerinde de geçerlidir.",
                              "Language and theme also apply to the MLIP Workbench and Active Learning windows."),
    "start_cont_tip": _s("Klasör: {p}", "Folder: {p}"),
    "theme_light": _s("Açık", "Light"),
    "theme_dark": _s("Koyu", "Dark"),
    "theme_system": _s("Sistem", "System"),
    # ---- Workbench top flow and the Active Learning workspace (stage 15) -----------------------------------
    "alw_tab": _s("★ Aktif Öğrenme", "★ Active Learning"),
    "alw_title": _s("AKTİF ÖĞRENME ÇALIŞMA ALANI (AL)", "ACTIVE LEARNING WORKSPACE (AL)"),
    "alw_hint": _s("Havuz, modeller, seçim, DFT, ince ayar. Ayrı pencere için: Araçlar → Aktif Öğrenme (ayrı pencerede).",
                   "Pool, models, selection, DFT, fine-tuning. For a separate window: Tools → Active Learning in Its Own Window."),
    "alw_loading": _s("Aktif Öğrenme açılıyor…", "Opening Active Learning…"),
    "alw_error": _s("Aktif Öğrenme bu sekmede açılamadı:\n{msg}\n\nAraçlar → Aktif Öğrenme (ayrı pencerede) ile deneyin.",
                    "Active Learning could not be opened in this tab:\n{msg}\n\nTry Tools → Active Learning in Its Own Window."),
    "alw_opened": _s("Aktif Öğrenme çalışma alanı açık.", "Active Learning workspace is open."),
    "guide_more": _s("Ne yapmalıyım? ▸", "What should I do now? ▸"),
    "guide_less": _s("▾ Daralt", "▾ Collapse"),
    # ---- panels that open and close, first project ------------------------------------------------------------
    "lo_left": _s("Proje gezgini", "Project Explorer"),
    "lo_right": _s("İnceleyici", "Inspector"),
    "lo_open_tip": _s("Paneli açar", "Opens the panel"),
    "lo_close_tip": _s("Paneli kapatır. Yeniden açmak için kenardaki şeride tıklayın ya da Pencere menüsünü kullanın.",
                       "Closes the panel. Click the strip at the edge or use the Window menu to open it again."),
    "ui_first_title": _s("İlk projenizin adı", "Name your first project"),
    "ui_first_later": _s("Sonra", "Later"),
    "first_project_name": _s("Projem", "My Project"),
    "guide_step_tip": _s("Bu adıma git", "Go to this step"),
    # ---- child windows (stage 16) ---------------------------------------------------------------------------
    "cw_refresh": _s("Yenile", "Refresh"),
    "cw_to_tab": _s("Sekmeye git", "Go to tab"),
    # ---- inspector empty state (stage 17) -------------------------------------------------------------------
    "insp_nothing": _s("Seçili bir şey yok.", "Nothing selected."),
    "insp_hint": _s("Proje Gezgini'nden bir yapı, iş ya da sonuç seçin; ayrıntıları burada görünür.",
                    "Pick a structure, job or result in the Project Explorer; its details appear here."),
    "insp_step1": _s("Bir yapı yükleyin (CIF, xyz, POSCAR)", "Load a structure (CIF, xyz, POSCAR)"),
    "insp_step2": _s("Hesap kurulumunda model ve hesapları seçin", "Choose a model and calculations in Compute Setup"),
    "insp_step3": _s("Yeşil Çalıştır'a basın; sonuç burada ve sonuç penceresinde görünür",
                     "Press the green Run; the result appears here and in the results window"),
    # ---- AI assistant and Interpret Result (stage 18) -------------------------------------------------------
    "ai_intro": _s("Yapay zekâ yardımcısı varsayılan olarak kapalıdır; hiçbir şey gönderilmez. Yapay zekâ ayarlarında "
                   "Claude'u (kendi API anahtarınızla) ya da kurumunuzun yerel sunucusunu (Ollama, LM Studio) seçebilirsiniz. "
                   "Her sorudan önce gidecek metnin tamamı gösterilir; Gönder'e basmadıkça bir şey çıkmaz. Sonucu yorumla, "
                   "yapay zekâ kapalıyken de çevrimdışı denetimlerle çalışır.",
                   "The AI assistant is off by default; nothing is sent. In AI Settings you can choose Claude (with your "
                   "own API key) or your institution's local server (Ollama, LM Studio). Before every question you see "
                   "the full text that would be sent; nothing leaves until you press Send. Interpret Result works with "
                   "offline checks even when the AI is off."),
    "ai_status_off": _s("Yapay zekâ: kapalı (hiçbir şey gönderilmez)", "AI: off (nothing is sent)"),
    "ai_status_claude": _s("Yapay zekâ: Claude · {model} (Anthropic API, sizin anahtarınız)",
                           "AI: Claude · {model} (Anthropic API, your key)"),
    "ai_status_local": _s("Yapay zekâ: yerel · {model} ({url})", "AI: local · {model} ({url})"),
    "ai_status_remote": _s("Yapay zekâ: sunucu · {model} ({url}) — veri bu bilgisayardan çıkar",
                           "AI: server · {model} ({url}) - data leaves this computer"),
    "ai_off": _s("Yapay zekâ kapalı. Açmak için Yapay zekâ ayarları'na girin; Sonucu yorumla çevrimdışı çalışmaya devam eder.",
                 "The AI is off. Turn it on in AI Settings; Interpret Result keeps working offline."),
    "ai_need_key": _s("Claude için API anahtarı yok. Yapay zekâ ayarları'na anahtarınızı girin.",
                      "No API key for Claude yet. Enter your key in AI Settings."),
    "ai_need_url": _s("Yerel sunucunun adresi ya da model adı eksik. Yapay zekâ ayarları'nda girin.",
                      "The local server address or model name is missing. Enter them in AI Settings."),
    "ai_settings_title": _s("Yapay zekâ ayarları", "AI Settings"),
    "ai_settings_sub": _s("Hangi yapay zekânın kullanılacağını siz seçersiniz. Her gönderimden önce gidecek metin gösterilir.",
                          "You choose which AI is used. Before anything is sent you see exactly what goes out."),
    "ai_prov_off": _s("Kapalı (varsayılan) — hiçbir şey gönderilmez", "Off (default) - nothing is sent"),
    "ai_prov_claude": _s("Claude — Anthropic API, kendi anahtarınızla", "Claude - Anthropic API with your own key"),
    "ai_prov_local": _s("Yerel / kurum sunucusu — OpenAI uyumlu (Ollama, LM Studio)",
                        "Local or institutional server - OpenAI-compatible (Ollama, LM Studio)"),
    "ai_model": _s("Model:", "Model:"),
    "ai_key": _s("API anahtarı:", "API key:"),
    "ai_key_opt": _s("Anahtar (isteğe bağlı):", "Key (optional):"),
    "ai_url": _s("Adres:", "Address:"),
    "ai_local_box": _s("Yerel / kurum sunucusu", "Local or institutional server"),
    "ai_remove_key": _s("Anahtarı sil", "Remove key"),
    "ai_key_note": _s("Anahtar yalnızca bu bilgisayarda, kullanıcı ayar klasörünüzde saklanır; kayıtlara ve hata "
                      "raporlarına yazılmaz. Modeli kutuya yazarak değiştirebilirsiniz.",
                      "The key is kept only on this computer, in your user settings folder; it is never written to "
                      "logs or error reports. You can type another model id in the box."),
    "ai_remote_warn": _s("Bu adres bu bilgisayarda değil: sorular ve bağlam o sunucuya gider.",
                         "This address is not on this computer: questions and context go to that server."),
    "ai_save": _s("Kaydet", "Save"),
    "ai_cancel": _s("Vazgeç", "Cancel"),
    "ai_close": _s("Kapat", "Close"),
    "ai_send": _s("Gönder", "Send"),
    "ai_sending": _s("Gönderiliyor...", "Sending..."),
    "ai_preview_title": _s("Gönderilecek metin", "What will be sent"),
    "ai_preview_sub_claude": _s("Aşağıdaki istek Anthropic'e (Claude) gider. Anahtar gizlendi. Gönder'e basmadıkça bir şey gitmez.",
                                "The request below goes to Anthropic (Claude). The key is hidden. Nothing goes until you press Send."),
    "ai_preview_sub_local": _s("Aşağıdaki istek bu bilgisayardaki sunucuya ({url}) gider. Gönder'e basmadıkça bir şey gitmez.",
                               "The request below goes to the server on this computer ({url}). Nothing goes until you press Send."),
    "ai_preview_sub_remote": _s("Aşağıdaki istek başka bir bilgisayardaki sunucuya ({url}) gider. Gönder'e basmadıkça bir şey gitmez.",
                                "The request below goes to a server on another computer ({url}). Nothing goes until you press Send."),
    "ai_interp_title": _s("Sonucu yorumla", "Interpret Result"),
    "ai_interp_sub": _s("Projedeki biten hesapların kural tabanlı denetimi. Bu bilgisayarda yapılır; hiçbir şey gönderilmez.",
                        "Rule-based checks of the finished calculations in this project. Done on this computer; nothing is sent."),
    "ai_ask_too": _s("Yapay zekâya da sor...", "Ask the AI too..."),
    "ai_offline_only": _s("Yapay zekâ kapalı: yalnız çevrimdışı denetim.", "AI off: offline checks only."),
    "ai_to_notes": _s("Bilgi notlarına ekle", "Add to Knowledge"),
}

# Literal English UI strings (menus) -> Turkish.
UI_UI_PAIRS: list[tuple[str, str]] = [
    ("Window", "Pencere"), ("Filter:", "Süz:"),
    ("Light", "Açık"), ("Dark", "Koyu"), ("Same as the System", "Sistemle aynı"),
    ("Active Learning Studio", "Aktif Öğrenme Stüdyosu"),
    ("Active Learning in Its Own Window...", "Aktif Öğrenme (ayrı pencerede)..."), ("Physics Laboratories: Physics Campus...", "Fizik laboratuvarları: Physics Campus..."),
    ("Active Learning Workspace", "Aktif Öğrenme çalışma alanı"),
    ("Active Learning Cascade", "Aktif Öğrenme pencereleri (basamaklı)"),
    ("Active Learning Views", "Aktif Öğrenme görünümleri"),
    ("Pool View", "Havuz görünümü"), ("Models View", "Model görünümü"), ("Uncertainty View", "Belirsizlik görünümü"),
    ("Selection View", "Seçim görünümü"), ("DFT View", "DFT görünümü"), ("Fine-tune View", "İnce ayar görünümü"),
    ("Report View", "Rapor görünümü"), ("Log View", "Kayıt görünümü"),
    ("AI Settings...", "Yapay zekâ ayarları..."), ("AI Assistant:", "Yapay zekâ yardımcısı:"),
    ("✎ Edit", "✎ Düzenle"), ("Delete", "Sil"), ("Change Element", "Elementi değiştir"), ("Add Atom", "Atom ekle"),
    ("Add Water", "Su ekle"), ("Undo", "Geri al"), ("Redo", "İleri al"), ("Edit", "Düzen"), ("Cut", "Kes"), ("Copy", "Kopyala"), ("Paste", "Yapıştır"), ("Select All", "Tümünü seç"),
    ("Save as New Structure...", "Yeni yapı olarak kaydet..."),
    ("Cascade", "Basamakla"), ("Tile Horizontally", "Yatay döşe"), ("Tile Vertically", "Dikey döşe"), ("Close All", "Tümünü kapat"), ("Live View...", "Canlı görünüm..."),
]
