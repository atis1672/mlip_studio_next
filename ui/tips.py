"""Explanations under the mouse for settings and buttons (stage 74). The texts are in services/i18n/strings_tips.py.

``setting`` gives the explanation of a calculation setting. ``explain`` goes through a finished window once and gives every
button, box and name that has an explanation there a tooltip, found by its visible text in either language: a window needs no
code for it. What already has a tooltip keeps it.
"""
from __future__ import annotations

import re

from services.i18n.i18n import get_language, t

_TEXT = {"Label", "TLabel", "Button", "TButton", "TCheckbutton", "Checkbutton", "TRadiobutton", "Radiobutton", "TMenubutton"}
_BOX = {"Entry", "TEntry", "TCombobox", "TSpinbox", "Spinbox"}
_english: dict[str, set[str]] = {}


def _bare(text: str) -> str:
    return str(text).strip().rstrip(" :….").strip()


def _index() -> dict[str, set[str]]:
    """Visible text (Turkish or English) -> its English texts."""
    if not _english:
        from services.i18n.strings import STRINGS, UI_PAIRS
        pairs = [(v.get("tr", ""), v.get("en", "")) for v in STRINGS.values()] + [(tr, en) for en, tr in UI_PAIRS] + [("Tekrar", "Repeat")]
        for tr, en in pairs:
            for text in (tr, en):
                if text and len(text) < 90:
                    _english.setdefault(_bare(text), set()).add(_bare(en))
    return _english


def label_tip(window: str, text: str) -> dict[str, str] | None:
    """The explanation of a button or name of ``window`` by its visible text, as {"tr": ..., "en": ...}."""
    from services.i18n.strings_tips import TIP_LABELS

    table = TIP_LABELS.get(window)
    text = _bare(text)
    if not table or not text:
        return None
    for name, tip in table.items():
        star, key = name.endswith("*"), _bare(name.rstrip("*"))
        for seen in {text, *_index().get(text, ())}:
            if seen == key or (star and seen.startswith(key)):
                return tip
    return None


def setting(calc: str, name: str) -> str:
    """The key of the explanation of a calculation setting ('' for none)."""
    from services.i18n.strings_tips import TIP_STRINGS

    group = ["md"] if calc in ("nve", "nvt", "npt") else []
    for key in (f"tp_{calc}_{name}", *(f"tp_{g}_{name}" for g in group), f"tp_{name}", "tp_" + re.sub(r"_[1-4]$", "", name)):
        if key in TIP_STRINGS:
            return key
    return ""


def give(widget, tip) -> None:
    """``tip``: a key of the texts, or the two texts themselves. The language is that of the moment it is shown."""
    from ui.widgets import Tooltip

    if tip and getattr(widget, "_tooltip", None) is None:
        Tooltip(widget, (lambda: t(tip)) if isinstance(tip, str) else (lambda: tip.get(get_language()) or tip["en"]))


def give_tree(widget, tip) -> None:
    """A field with everything in it: its name, its box, its button."""
    give(widget, tip)
    for w in widget.winfo_children():
        give_tree(w, tip)


def _box_of(label):
    """The entry or list a name stands beside (same row of the grid, next in the row of a pack) or above."""
    try:
        how = label.winfo_manager()
        if how == "grid":
            at = label.grid_info()
            row, col = int(at["row"]), int(at["column"])
            near = [(int(g["column"]), w) for w in label.master.grid_slaves(row=row) for g in [w.grid_info()] if int(g["column"]) > col]
            for _c, w in sorted(near, key=lambda x: x[0]):
                if w.winfo_class() in _BOX:
                    return w
                if w.winfo_class() in ("Label", "TLabel"):
                    break
            under = label.master.grid_slaves(row=row + 1, column=col)
            return next((w for w in under if w.winfo_class() in _BOX), None)
        if how == "pack":
            row = label.master.pack_slaves()
            after = row[row.index(label) + 1:]
            return after[0] if after and after[0].winfo_class() in _BOX else None
    except Exception:
        pass
    return None


def window_name(win) -> str:
    name = type(win).__name__
    return {"Tk": "main", "WorkflowResultsWindow": "results"}.get(name, name)


def explain(win, name: str | None = None) -> int:
    """Gives the tooltips of one window; returns how many. Safe to call again after parts of the window were rebuilt."""
    from services.i18n.strings_tips import TIP_LABELS

    given = 0
    stack = [(win, name or window_name(win))]
    while stack:
        w, here = stack.pop()
        if type(w).__name__ == "Structure3DViewer":
            here = "viewer"
        for ch in w.winfo_children():
            if ch.winfo_class() != "Toplevel":
                stack.append((ch, here))
        if w.winfo_class() not in _TEXT or here not in TIP_LABELS or getattr(w, "_tooltip", None) is not None:
            continue
        tip = label_tip(here, w.cget("text"))
        if tip:
            give(w, tip)
            given += 1
            if w.winfo_class() in ("Label", "TLabel"):
                box = _box_of(w)
                if box is not None:
                    give(box, tip)
    return given
