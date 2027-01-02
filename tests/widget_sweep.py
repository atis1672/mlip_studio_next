"""Mouse, wheel and keys over every widget of a window, also over those that only Tk knows (the open list of a combo box).

``sweep(win)`` sends the events a person sends without meaning anything by them: the pointer passes, the wheel turns, a right click,
a click and a drag on a drawing, the common keys. Tabs are opened in turn, lists are opened. Errors reach
``root.report_callback_exception``; the caller counts them. Used by tests/test_every_widget.py."""
from __future__ import annotations

import time
import tkinter as tk

MOUSE = ("<Enter>", "<Motion>", "<MouseWheel>", "<Button-4>", "<Button-5>", "<Shift-MouseWheel>", "<Control-MouseWheel>", "<Leave>")
KEYS = ("<Control-a>", "<Control-c>", "<Control-z>", "<Control-y>", "<Up>", "<Down>", "<Left>", "<Right>", "<Home>", "<End>", "<Prior>", "<Next>",
        "<F2>", "<Shift-Tab>")
WRITE = ("Entry", "TEntry", "TCombobox", "TSpinbox", "Spinbox", "Text")
VALUES = ("TCombobox", "TSpinbox", "Spinbox", "TScale", "Scale")
turned: list[str] = []                                                # fields whose value a turn of the wheel changed: there must be none
SKIP_KEYS = ("TButton", "Button", "TLabel", "Label", "TFrame", "Frame", "TPanedwindow", "Panedwindow", "TSeparator", "TProgressbar", "TScrollbar", "Menu")


def pump(root, seconds: float = 0.0) -> None:
    end = time.monotonic() + seconds
    while True:
        root.update()
        if time.monotonic() >= end:
            return
        time.sleep(0.01)


def tk_tree(root, path: str) -> list[str]:
    """Every widget below ``path`` by its Tk name; other windows are not entered."""
    out, stack = [], [path]
    call = root.tk.call
    while stack:
        p = stack.pop()
        out.append(p)
        for c in root.tk.splitlist(call("winfo", "children", p)):
            c = str(c)
            if str(call("winfo", "class", c)) not in ("Toplevel", "Menu", "ComboboxPopdown") and not c.rsplit(".", 1)[1].startswith("!palette"):      # a click in the palette runs any command, Exit too
                stack.append(c)
    return out


def _alive(root, p: str) -> bool:
    return bool(int(root.tk.call("winfo", "exists", p)))


def _send(root, p: str, seq: str, *opts) -> None:
    if _alive(root, p):
        try:
            root.tk.call("event", "generate", p, seq, *opts)
        except tk.TclError:                                            # an event this Tk does not know
            pass


def poke(root, p: str, seen: list | None = None) -> None:
    """All events over one widget."""
    call = root.tk.call
    if not _alive(root, p) or not int(call("winfo", "viewable", p)):
        return
    cls = str(call("winfo", "class", p))
    if seen is not None:
        seen.append(cls)
    w, h = int(call("winfo", "width", p)), int(call("winfo", "height", p))
    at = ("-x", w // 2, "-y", h // 2, "-rootx", int(call("winfo", "rootx", p)) + w // 2, "-rooty", int(call("winfo", "rooty", p)) + h // 2)
    value = lambda: str(call(p, "get")) if cls in VALUES and _alive(root, p) else ""                     # noqa: E731
    old = value()
    for seq in MOUSE:
        for delta in ((-120, 120) if "Wheel" in seq else (None,)):
            _send(root, p, seq, *at, *(("-delta", delta) if delta else ()))
            if value() != old:
                turned.append(f"{p} {seq}: {old!r} -> {value()!r}")
                old = value()
    if cls in ("Canvas",):
        _send(root, p, "<Button-1>", *at)
        _send(root, p, "<B1-Motion>", "-x", w // 2 + 15, "-y", h // 2 + 9)
        _send(root, p, "<ButtonRelease-1>", "-x", w // 2 + 15, "-y", h // 2 + 9)
    if cls in ("Treeview", "Listbox"):
        for y in (4, h // 3, h - 4):
            _send(root, p, "<Button-1>", "-x", w // 3, "-y", y)
            _send(root, p, "<ButtonRelease-1>", "-x", w // 3, "-y", y)
    if cls not in SKIP_KEYS and _alive(root, p):
        call("focus", "-force", p)
        for seq in KEYS:
            _send(root, p, seq)
        if cls in WRITE and _alive(root, p):
            _send(root, p, "<KeyPress>", "-keysym", "7")
            _send(root, p, "<BackSpace>")
            _send(root, p, "<Control-z>")
    _send(root, p, "<Button-3>", *at)
    if _alive(root, p):
        for m in root.tk.splitlist(call("winfo", "children", p)):
            if str(call("winfo", "class", str(m))) == "Menu" and int(call("winfo", "ismapped", str(m))):
                call(str(m), "unpost")
        call("grab", "release", p)
    if cls == "TCombobox" and _alive(root, p):
        try:
            call("ttk::combobox::Post", p)
        except tk.TclError:
            return
        root.update()
        if _alive(root, p):
            lst = str(call("ttk::combobox::PopdownWindow", p)) + ".f.l"
            for seq in MOUSE + KEYS + ("<Button-3>",):
                _send(root, lst, seq, *(("-delta", -120) if "Wheel" in seq else ()))
            root.update()
            if _alive(root, p):
                call("ttk::combobox::Unpost", p)


def sweep(win, seen: list | None = None) -> int:
    """Pokes every visible widget of a window, on every tab of its notebooks. Returns how many."""
    root, n, done = win._root(), 0, set()
    call = root.tk.call

    def level() -> None:
        nonlocal n
        books = []
        for p in tk_tree(root, str(win)):
            if p in done or not _alive(root, p) or not int(call("winfo", "viewable", p)):
                continue
            done.add(p)
            if str(call("winfo", "class", p)) == "TNotebook":
                books.append(p)
            poke(root, p, seen)
            n += 1
            root.update()
        for b in books:
            for t in root.tk.splitlist(call(b, "tabs")) if _alive(root, b) else ():
                if _alive(root, b) and str(call(b, "tab", t, "-state")) == "normal":
                    call(b, "select", t)
                    pump(root, 0.1)
                    level()
    level()
    return n


def press(win, skip: tuple = (), log=None) -> int:
    """Presses every button, tick box and round button of a window once and chooses every entry of its lists, on every tab.
    ``skip``: words of buttons that are left alone. Windows that open are closed again. Returns how many were pressed."""
    root, n, done, times = win._root(), 0, set(), {}
    call = root.tk.call

    def windows() -> set:
        return {str(c) for c in root.tk.splitlist(call("winfo", "children", ".")) if str(call("winfo", "class", str(c))) not in ("Menu",) and str(call("winfo", "toplevel", str(c))) == str(c)}

    def once(p: str, what) -> None:
        nonlocal n
        old = windows()
        n += 1
        try:
            what()
            root.update()
        except tk.TclError as exc:
            if _alive(root, p):
                root.report_callback_exception(type(exc), exc, exc.__traceback__)
        for w in windows() - old:
            if _alive(root, w):
                call("destroy", w)

    def level() -> None:
        books, again = [], True
        while again:                                                   # a button may build the page again: look until nothing new is left
            again = False
            for p in tk_tree(root, str(win)) if _alive(root, str(win)) else ():
                if p in done or not _alive(root, p) or not int(call("winfo", "viewable", p)):
                    continue
                done.add(p)
                again = True
                cls = str(call("winfo", "class", p))
                if cls == "TNotebook":
                    books.append(p)
                elif cls in ("TButton", "Button", "TCheckbutton", "Checkbutton", "TRadiobutton", "Radiobutton"):
                    text = str(call(p, "cget", "-text"))
                    if any(s in text for s in skip) or str(call(p, "cget", "-state")) == "disabled":
                        continue
                    times[text] = times.get(text, 0) + 1
                    if times[text] > 4:                                # rows that a button makes and another takes away: not for ever
                        continue
                    if log:
                        log(f"{p} '{text}'")
                    once(p, lambda: call(p, "invoke"))
                    if "heck" in cls and _alive(root, p):              # back to where it was
                        once(p, lambda: call(p, "invoke"))
                elif cls == "TCombobox" and str(call(p, "cget", "-state")) != "disabled":
                    was, k = call(p, "current"), len(root.tk.splitlist(call(p, "cget", "-values")))
                    times[p.rsplit(".", 1)[0]] = times.get(p.rsplit(".", 1)[0], 0) + 1
                    if len(times) > 400:
                        continue
                    for i in [*range(min(k, 12)), was]:
                        if log:
                            log(f"{p} entry {i}")
                        if _alive(root, p) and int(i) >= 0:
                            once(p, lambda: (call(p, "current", i), call("event", "generate", p, "<<ComboboxSelected>>")))
        for b in books:
            for t in root.tk.splitlist(call(b, "tabs")) if _alive(root, b) else ():
                if _alive(root, b) and str(call(b, "tab", t, "-state")) == "normal":
                    call(b, "select", t)
                    pump(root, 0.1)
                    level()
    level()
    return n


def points(win) -> list[str]:
    """Texts of a window (labels, tables, drawings; not what stands in the fields) that show a decimal point in a Turkish window."""
    from services.i18n.decimals import shown
    root, out = win._root(), []
    call, many = root.tk.call, root.tk.splitlist
    for p in tk_tree(root, str(win)):
        try:
            kind = str(call("winfo", "class", p))
            if kind == "Treeview":
                here = [call(p, "heading", c, "-text") for c in ("#0", *many(call(p, "cget", "-columns")))]
                for i in many(call(p, "children", "")):
                    here += [call(p, "item", i, "-text"), *many(call(p, "item", i, "-values"))]
            elif kind == "Canvas":
                here = [call(p, "itemcget", i, "-text") for i in many(call(p, "find", "all")) if str(call(p, "type", i)) == "text"]
            elif kind in WRITE:
                continue
            else:
                here = [call(p, "cget", "-text")]
        except tk.TclError:                                    # a widget without a text
            continue
        out += [x for x in map(str, here) if shown(x, "tr") != x]
    return out
