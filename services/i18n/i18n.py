"""Application-wide language state (Turkish / English).

Two mechanisms work together:

* ``t(key, **kw)`` looks a message key up in ``STRINGS`` (new code: the
  compute panel, workflow planner, preflight checks and results window).
* ``translate_text(text)`` maps a literal English UI string to Turkish and back
  (``UI_PAIRS``). The windows call it on every widget, menu entry, notebook tab
  and tree heading when the language changes, so older code that builds its
  widgets with English literals is translated without being rewritten.

The chosen language is stored in ``~/.mlip_studio/settings.json``. With no
stored choice, Turkish is used when the operating system language is Turkish,
English otherwise.
"""
from __future__ import annotations

import json
import locale
import os
import re
from pathlib import Path
from typing import Callable

from services.i18n.decimals import shown
from services.i18n.strings import STRINGS, UI_PAIRS

SUPPORTED = ("tr", "en")
_listeners: list[Callable[[str], None]] = []


def settings_path() -> Path:
    root = os.environ.get("MLIP_STUDIO_SETTINGS_DIR")
    base = Path(root).expanduser() if root else Path.home() / ".mlip_studio"
    return base / "settings.json"


def _read_settings() -> dict:
    try:
        return json.loads(settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _system_language() -> str:
    for getter in (lambda: locale.getlocale()[0], lambda: os.environ.get("LANG", "")):
        try:
            val = (getter() or "").lower()
        except Exception:
            val = ""
        if val.startswith("tr") or "turkish" in val:
            return "tr"
    try:  # Windows UI language
        import ctypes  # noqa: PLC0415

        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
        if lang_id & 0x3FF == 0x1F:  # LANG_TURKISH
            return "tr"
    except Exception:
        pass
    return "en"


def _initial_language() -> str:
    env = os.environ.get("MLIP_STUDIO_LANG", "").lower()
    if env in SUPPORTED:
        return env
    stored = str(_read_settings().get("language", "")).lower()
    if stored in SUPPORTED:
        return stored
    return _system_language()


_LANG = _initial_language()

# English -> Turkish and Turkish -> English lookups for literal UI strings.
_EN2TR: dict[str, str] = {en: tr for en, tr in UI_PAIRS}
_TR2EN: dict[str, str] = {tr: en for en, tr in UI_PAIRS}


def get_language() -> str:
    return _LANG


def set_language(lang: str, persist: bool = True) -> str:
    global _LANG
    lang = (lang or "").lower()
    if lang not in SUPPORTED:
        return _LANG
    _LANG = lang
    if persist:
        try:
            data = _read_settings()
            data["language"] = lang
            p = settings_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    for cb in list(_listeners):
        try:
            cb(lang)
        except Exception:
            pass
    return _LANG


def add_listener(cb: Callable[[str], None]) -> None:
    if cb not in _listeners:
        _listeners.append(cb)


def remove_listener(cb: Callable[[str], None]) -> None:
    if cb in _listeners:
        _listeners.remove(cb)


_PATH = re.compile(r"[A-Za-z]:[\\/]|~?/\w|\\\\")              # a value that is a path


def t(key: str, lang: str | None = None, **kw) -> str:
    """Translate a message key; unknown keys come back unchanged. The numbers put into the text are written as in that language (0,5 or 0.5);
    a value that is a path stays as it is."""
    entry = STRINGS.get(key)
    if entry is None:
        text = key
    else:
        text = entry.get(lang or _LANG) or entry.get("en") or key
    if kw:
        paths = {k: str(v) for k, v in kw.items() if isinstance(v, (str, os.PathLike)) and _PATH.match(str(v))}
        try:
            text = shown(text.format(**{**kw, **{k: f"\x01{k}\x01" for k in paths}}), lang or _LANG)
        except Exception:
            return text
        for k, v in paths.items():
            text = text.replace(f"\x01{k}\x01", v)
    return text


def translate_text(text: str, lang: str | None = None) -> str:
    """Translate a literal UI string into the current language (both ways)."""
    if not isinstance(text, str) or not text:
        return text
    target = lang or _LANG
    if target == "tr":
        return _EN2TR.get(text, text)
    return _TR2EN.get(text, text)


def retranslate_widget_tree(root) -> None:
    """Translate every widget text, menu label, notebook tab, tree heading and
    window title under ``root`` into the current language."""
    seen_menus: set[str] = set()

    def _menu(menu) -> None:
        try:
            name = str(menu)
            if name in seen_menus:
                return
            seen_menus.add(name)
            end = menu.index("end")
            if end is None:
                return
            for i in range(end + 1):
                try:
                    kind = menu.type(i)
                except Exception:
                    continue
                if kind in ("separator", "tearoff"):
                    continue
                try:
                    label = menu.entrycget(i, "label")
                    new = translate_text(label)
                    if new != label:
                        menu.entryconfigure(i, label=new)
                except Exception:
                    pass
                if kind == "cascade":
                    try:
                        sub = menu.nametowidget(menu.entrycget(i, "menu"))
                        _menu(sub)
                    except Exception:
                        pass
        except Exception:
            pass

    def _walk(w) -> None:
        try:
            cls = w.winfo_class()
        except Exception:
            return
        if cls in ("Toplevel", "Tk"):
            try:
                title = w.title()
                new = translate_text(title)
                if new != title:
                    w.title(new)
            except Exception:
                pass
            try:
                menu_name = w.cget("menu")
                if menu_name:
                    _menu(w.nametowidget(menu_name))
            except Exception:
                pass
        if cls == "Menu":
            _menu(w)
        if cls == "TNotebook":
            try:
                for tid in w.tabs():
                    cur = w.tab(tid, "text")
                    new = translate_text(cur)
                    if new != cur:
                        w.tab(tid, text=new)
            except Exception:
                pass
        if cls == "Treeview":
            try:
                for col in ("#0",) + tuple(w["columns"]):
                    cur = w.heading(col, "text")
                    new = translate_text(cur)
                    if new != cur:
                        w.heading(col, text=new)
            except Exception:
                pass
        # Combobox values are left alone on purpose: code compares them with
        # literals. Widgets that need translated choices manage them via t().
        if cls not in ("TCombobox", "TEntry", "Entry", "Text"):
            try:
                txt = w.cget("text")
                if isinstance(txt, str):
                    new = translate_text(txt)
                    if new != txt:
                        w.configure(text=new)
            except Exception:
                pass
        for ch in w.winfo_children():
            _walk(ch)

    _walk(root)
