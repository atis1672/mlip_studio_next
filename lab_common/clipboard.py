"""Copy, select all and the right-click menu of the laboratories (a copy of ui/clipboard.py, so that they need nothing
from the Workbench; the words come from lab_common.settings in the laboratory's language).

Class bindings, installed once per Tk interpreter by lab_common.theme: text boxes, entries, tables, lists and labels get them without any code in the
windows. A widget with a right-click menu or Ctrl+C of its own keeps it."""
from __future__ import annotations

import tkinter as tk

from lab_common.settings import get_language

WORDS = {
    "cp_cut": ("Kes", "Cut"),
    "cp_copy": ("Kopyala", "Copy"),
    "cp_paste": ("Yapıştır", "Paste"),
    "cp_all": ("Tümünü seç", "Select all"),
    "cp_cell": ("Hücreyi kopyala", "Copy cell"),
    "cp_rows": ("Seçili satırları kopyala", "Copy selected rows"),
    "cp_table": ("Bütün tabloyu kopyala", "Copy whole table"),
    "cp_list": ("Bütün listeyi kopyala", "Copy whole list"),
}


def t(key: str) -> str:
    tr, en = WORDS[key]
    return tr if get_language() == "tr" else en

FLAG = "::lab_clipboard"
ENTRIES = ("Entry", "TEntry", "TCombobox", "TSpinbox", "Spinbox")


def put(w, text: str) -> None:
    if text:
        w.clipboard_clear()
        w.clipboard_append(text)


def _own(w, seq: str) -> bool:
    """The widget has its own handler for this event."""
    try:
        return bool(w.bind(seq))
    except tk.TclError:
        return False


def _state(w) -> str:
    try:
        return str(w.cget("state"))
    except tk.TclError:
        return "normal"


# ------------------------------------------------------------------------------------------------ tables
def _columns(tree):
    cols = list(tree["columns"])
    shown = tree["displaycolumns"]
    if shown and str(shown[0]) != "#all":
        cols = [cols[int(c)] if str(c).isdigit() and str(c) not in cols else c for c in shown]
    show = " ".join(map(str, tree["show"])) if isinstance(tree["show"], (tuple, list)) else str(tree["show"])
    return (["#0"] if "tree" in show else []) + cols, "headings" in show


def _cell(tree, item, col) -> str:
    return str(tree.item(item, "text")) if col == "#0" else str(tree.set(item, col))


def _rows(tree, parent=""):
    for i in tree.get_children(parent):
        yield i
        if tree.item(i, "open"):
            yield from _rows(tree, i)


def table_text(tree, items=None) -> str:
    """Rows as tab-separated text with the headings: pastes into Excel as a table. items None: every visible row."""
    cols, head = _columns(tree)
    clean = lambda s: s.replace("\t", " ").replace("\n", " ")  # noqa: E731
    out = ["\t".join(clean(str(tree.heading(c, "text"))) for c in cols)] if head else []
    out += ["\t".join(clean(_cell(tree, i, c)) for c in cols) for i in (_rows(tree) if items is None else items)]
    return "\n".join(out)


def copy_rows(tree) -> None:
    s = tree.selection()
    if s:
        put(tree, table_text(tree, s) if len(s) > 1 else "\t".join(_cell(tree, s[0], c) for c in _columns(tree)[0]))


def select_all(w):
    c = w.winfo_class()
    if c == "Treeview":
        if str(w["selectmode"]) == "extended":
            w.selection_set(list(_rows(w)))
    elif c == "Text":
        w.tag_add("sel", "1.0", "end-1c")
    elif c == "Listbox":
        if str(w["selectmode"]) in ("extended", "multiple"):
            w.selection_set(0, "end")
            w.event_generate("<<ListboxSelect>>")
    else:
        w.selection_range(0, "end")
        w.icursor("end")
    return "break"


def _list_text(w, everything: bool) -> str:
    k = range(w.size()) if everything else w.curselection()
    return "\n".join(str(w.get(i)) for i in k)


# ------------------------------------------------------------------------------------------------ menu
def menu_items(w, x: int = 0, y: int = 0) -> list:
    """[(text, function or None when it does not apply now)]; None in the list is a separator."""
    c = w.winfo_class()
    if c == "Treeview":
        item, col = w.identify_row(y), w.identify_column(x)
        cols, _h = _columns(w)
        name = "#0" if col == "#0" else None
        if col and col != "#0":
            k = int(col[1:]) - 1 + (1 if cols and cols[0] == "#0" else 0)
            name = cols[k] if 0 <= k < len(cols) else None
        cell = _cell(w, item, name) if item and name is not None else ""
        many = str(w["selectmode"]) == "extended"
        return [(t("cp_cell"), (lambda: put(w, cell)) if cell else None), (t("cp_rows"), (lambda: copy_rows(w)) if w.selection() else None),
                (t("cp_table"), (lambda: put(w, table_text(w))) if w.get_children() else None)] + ([None, (t("cp_all"), lambda: select_all(w))] if many else [])
    if c == "Listbox":
        return [(t("cp_copy"), (lambda: put(w, _list_text(w, False))) if w.curselection() else None), (t("cp_list"), (lambda: put(w, _list_text(w, True))) if w.size() else None)]
    if c in ("Label", "TLabel"):
        s = str(w.cget("text"))
        return [(t("cp_copy"), lambda: put(w, s))] if s.strip() else []
    if c == "Text":
        sel, write = bool(w.tag_ranges("sel")), _state(w) == "normal"
    else:
        hidden = bool(str(w.cget("show"))) if c in ("Entry", "TEntry") else False       # a key or password is not copied out
        sel, write = bool(w.selection_present()) and not hidden, _state(w) == "normal"
    ev = lambda name: lambda: w.event_generate(name)  # noqa: E731
    return [(t("cp_cut"), ev("<<Cut>>") if sel and write else None), (t("cp_copy"), ev("<<Copy>>") if sel else None),
            (t("cp_paste"), ev("<<Paste>>") if write else None), None, (t("cp_all"), lambda: select_all(w))]


def _popup(e):
    w = e.widget
    if isinstance(w, str) or any(_own(w, s) for s in ("<Button-3>", "<Button-2>", "<ButtonPress-3>")):
        return None
    c = w.winfo_class()
    if c == "Treeview":
        item = w.identify_row(e.y)
        if item and item not in w.selection():
            w.selection_set(item)
            w.focus(item)
    elif c == "Listbox" and w.size() and not w.curselection():
        w.selection_set(w.nearest(e.y))
    if c not in ("Label", "TLabel"):
        w.focus_set()
    items = menu_items(w, e.x, e.y)
    if not items:
        return None
    old = getattr(w, "_copy_menu", None)
    if old is not None:
        old.destroy()
    m = w._copy_menu = tk.Menu(w, tearoff=0)
    for it in items:
        if it is None:
            m.add_separator()
        else:
            m.add_command(label=it[0], command=it[1] or (lambda: None), state="normal" if it[1] else "disabled")
    try:
        m.tk_popup(e.x_root, e.y_root)
    finally:
        m.grab_release()
    return "break"


def _ctrl_c(e):
    w = e.widget
    if _own(w, "<Control-c>"):
        return None
    copy_rows(w) if w.winfo_class() == "Treeview" else put(w, _list_text(w, False))
    return "break"


def install(root) -> None:
    """Once per Tk interpreter."""
    if int(root.tk.call("info", "exists", FLAG)):
        return
    root.tk.call("set", FLAG, 1)
    mac = str(root.tk.call("tk", "windowingsystem")) == "aqua"
    keys = ("Control", "Command") if mac else ("Control",)
    for c in ("Text", "Treeview", "Listbox", "Label", "TLabel", *ENTRIES):
        root.bind_class(c, "<Button-3>", _popup, add="+")
        if mac:
            root.bind_class(c, "<Button-2>", _popup, add="+")
            root.bind_class(c, "<Control-Button-1>", _popup, add="+")
    for k in keys:
        for c in ("Text", "Treeview", "Listbox", *ENTRIES):
            for a in "aA":
                root.bind_class(c, f"<{k}-{a}>", lambda e: select_all(e.widget))
        for c in ("Treeview", "Listbox"):
            for a in "cC":
                root.bind_class(c, f"<{k}-{a}>", _ctrl_c)
    # a read-only text box takes the keyboard when clicked, otherwise Ctrl+C in it does nothing
    root.bind_class("Text", "<Button-1>", lambda e: e.widget.focus_set(), add="+")
