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
}

# Literal English UI strings (menus) -> Turkish.
UI_UI_PAIRS: list[tuple[str, str]] = []
