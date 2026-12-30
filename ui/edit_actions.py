"""Undo, redo, cut, copy and paste, the same in every window (stage 73).

The five icons (``EditStrip``), the Edit menu and the keys Ctrl+Z / Y / X / C / V ask ``resolve`` what they would do now. They act
on what has the keyboard in their window: a text box, a table, or else the window's own provider (the calculation settings, the
structure edited in 3D, ...). A window names its provider with ``provide``; ``History`` keeps snapshots of settings, so a value
that depends on the changed one comes back with it.

A provider has ``action(name) -> (function or None, what it acts on, why not)`` and ``owns_text(widget)``: True when typing in
that box is a step of the provider's own history."""
from __future__ import annotations

import sys
import time
import tkinter as tk

from services.i18n.i18n import t
from ui import clipboard as cb

FLAG = "::mlip_edit_actions"
ACTIONS = ("undo", "redo", "cut", "copy", "paste")
KEYS = {"undo": "Ctrl+Z", "redo": "Ctrl+Y", "cut": "Ctrl+X", "copy": "Ctrl+C", "paste": "Ctrl+V", "delete": "Del", "all": "Ctrl+A"}
LETTERS = {"z": "undo", "y": "redo", "x": "cut", "c": "copy", "v": "paste", "a": "all"}
VIRTUAL = {"cut": "<<Cut>>", "copy": "<<Copy>>", "paste": "<<Paste>>", "delete": "<<Clear>>"}
FIELDS = cb.ENTRIES                                        # one-line boxes; "Text" has an undo of its own in Tk
JOIN_S = 3.0                                               # typing in one box is one step while the pauses are shorter
NOTHING = (None, "", "")


def by_key_code(keysym: str, code: int, windows: bool | None = None) -> str:
    """The action of Ctrl + a letter key while a keyboard without Latin letters is on (Russian): Windows still gives the key's
    own number. "" for every other key."""
    windows = sys.platform.startswith("win") if windows is None else windows
    if not windows or (len(keysym) == 1 and keysym.isascii()) or not 65 <= code <= 90:
        return ""
    return LETTERS.get(chr(code).lower(), "")


# ------------------------------------------------------------------------------------------------ history of settings
class History:
    """Snapshots of a set of values. ``get()`` returns a dict (new objects, nothing shared with the live values), ``put(state)``
    writes one back. ``note()`` after a change makes it a step; changes seen in one ``note`` are one step. ``typed``: names of
    values that are typed; one after the other in the same box they make one step. ``quiet``: names that are kept and brought
    back but are no step of their own."""

    def __init__(self, get, put, typed=(), quiet=(), on_change=None, limit: int = 100) -> None:
        self.get, self.put, self.typed, self.quiet = get, put, typed, set(quiet)
        self.on_change = on_change or (lambda: None)
        self.limit = limit
        self.busy = False
        self.reset()

    def reset(self) -> None:
        """Forget the steps; the values of now are the start."""
        self._undo: list[tuple[dict, tuple]] = []
        self._redo: list[tuple[dict, tuple]] = []
        self._join = (None, 0.0)
        self.last = self.get()
        self.on_change()

    def split(self) -> None:
        """What is typed next is a new step."""
        self._join = (None, 0.0)

    def absorb(self) -> None:
        """The program filled something in by itself (a value that follows from another): part of the step before."""
        if not self.busy:
            self.last = self.get()

    def _changed(self, a: dict, b: dict) -> tuple:
        return tuple(k for k in dict.fromkeys((*a, *b)) if k not in self.quiet and a.get(k) != b.get(k))

    def note(self) -> bool:
        if self.busy:
            return False
        now = self.get()
        what = self._changed(self.last, now)
        if not what:
            self.last = now
            return False
        is_typed = len(what) == 1 and (self.typed(what[0]) if callable(self.typed) else what[0] in self.typed)
        key, at = self._join
        clock = time.monotonic()
        if not (is_typed and key == what[0] and clock - at < JOIN_S and self._undo):
            self._undo.append((self.last, what))
            del self._undo[:-self.limit]
        elif not self._changed(self._undo[-1][0], now):         # typed back to what it was: no step at all
            self._undo.pop()
            is_typed = False
        self._join = (what[0], clock) if is_typed else (None, 0.0)
        self._redo.clear()
        self.last = now
        self.on_change()
        return True

    def what(self, redo: bool = False) -> tuple:
        """The names changed by the step that would be undone (redone); () when there is none."""
        s = self._redo if redo else self._undo
        return s[-1][1] if s else ()

    def undo(self) -> tuple:
        return self._go(self._undo, self._redo)

    def redo(self) -> tuple:
        return self._go(self._redo, self._undo)

    def _go(self, here, there) -> tuple:
        if not here:
            return ()
        state, what = here.pop()
        there.append((self.get(), what))
        self.busy = True
        try:
            self.put(state)
        finally:
            self.busy = False
        self._join = (None, 0.0)
        self.last = self.get()
        self.on_change()
        return what


class HistoryProvider:
    """A window whose settings are a ``History``. ``name(what)``: the changed names as a text for the tooltip."""

    def __init__(self, history: History, name=None, say=None, owns=True) -> None:
        self.history, self.name, self.say, self.owns = history, name or (lambda what: ""), say or (lambda text: None), owns

    def owns_text(self, w) -> bool:
        return self.owns(w) if callable(self.owns) else self.owns

    def action(self, name: str) -> tuple:
        if name not in ("undo", "redo"):
            return NOTHING
        what = self.history.what(name == "redo")
        if not what:
            return None, "", t("ea_no_" + name)
        return (lambda: self._go(name)), self.name(what), ""

    def _go(self, name: str) -> None:
        what = self.history.undo() if name == "undo" else self.history.redo()
        if what:
            self.say(t("ea_undone" if name == "undo" else "ea_redone", what=self.name(what)))


def provide(window, provider) -> None:
    window._edit_provider = provider
    touch(window)


# ------------------------------------------------------------------------------------------------ one-line boxes
class _Field:
    """What was typed in a box that belongs to no window history."""

    def __init__(self, w) -> None:
        self.w = w
        self.h = History(lambda: {"v": w.get()}, self._put, typed=("v",), on_change=lambda: touch(w))

    def _put(self, state: dict) -> None:
        w = self.w
        w.delete(0, "end")
        w.insert(0, state["v"])
        w.icursor("end")


def _field(w) -> _Field | None:
    if w.winfo_class() not in FIELDS or cb._state(w) != "normal":
        return None
    try:
        if str(w.cget("show")):                                # a password or key: nothing of it is kept
            return None
    except tk.TclError:
        pass
    if getattr(w, "_edit_field", None) is None:
        w._edit_field = _Field(w)
    return w._edit_field


def _field_seen(e) -> None:
    f = _field(e.widget) if not isinstance(e.widget, str) else None
    if f is not None:
        f.h.note()


def _field_block(e) -> None:
    """Cut or pasted: a step of its own, not joined with the typing around it."""
    f = _field(e.widget) if not isinstance(e.widget, str) else None
    if f is not None:
        f.h.split()
        f.h.note()
        f.h.split()


def _field_entered(e) -> None:
    """The program may have written into the box since: that is the new start, not something typed."""
    f = _field(e.widget) if not isinstance(e.widget, str) else None
    if f is not None and f.h.last != f.h.get():
        f.h.reset()


def writable(w) -> bool:
    """A Text the user writes in. Read-only ones are disabled or swallow the keys; the program's logs are marked."""
    return cb._state(w) == "normal" and not getattr(w, "_program_text", False) and not cb._own(w, "<Key>")


def _text_entered(e) -> None:
    w = e.widget
    if isinstance(w, str) or not writable(w):
        return
    if not int(w.cget("undo")):
        w.configure(undo=True, autoseparators=True, maxundo=500)
    elif w.get("1.0", "end-1c") != getattr(w, "_edit_seen", None):
        w.edit_reset()                                         # another project's note, for instance


def _text_left(e) -> None:
    w = e.widget
    if not isinstance(w, str) and writable(w):
        w._edit_seen = w.get("1.0", "end-1c")


def _text_can(w, what: str) -> bool:
    try:
        return bool(int(w.cget("undo"))) and bool(w.tk.getboolean(w.tk.call(w._w, "edit", what)))
    except tk.TclError:                                        # an older Tk cannot tell
        return bool(int(w.cget("undo")))


def _text_do(w, name: str):
    def go():
        try:
            w.edit_undo() if name == "undo" else w.edit_redo()
            w.see("insert")
        except tk.TclError:                                    # nothing left
            pass
    return go


# ------------------------------------------------------------------------------------------------ what an action would do
def focused(top):
    """The widget with the keyboard in this window, also while another window is in front."""
    try:
        w = top.nametowidget(str(top.tk.call("focus", "-lastfor", top._w)))
        return w if w.winfo_toplevel() is top else top
    except (tk.TclError, KeyError):
        return top


def provider_of(top, w):
    p = getattr(top, "_edit_provider", None)
    while p is None and w is not None and w is not top:
        p, w = getattr(w, "_edit_provider", None), w.master
    return p


def resolve(top, name: str, w=None) -> tuple:
    """(function or None, what it acts on, why it cannot act now) for one action in this window."""
    try:
        w = focused(top) if w is None else w
        c = w.winfo_class()
        prov = provider_of(top, w)
        if c in FIELDS and cb._state(w) != "normal" and not (c in ("Entry", "TEntry") and name in ("copy", "all")):
            c = ""                                             # a list to choose from: not a place to write
        if name in ("undo", "redo"):
            if c == "Text" and writable(w):
                return (_text_do(w, name) if _text_can(w, "can" + name) else None), t("ea_text"), t("ea_no_" + name)
            if c in FIELDS and not (prov is not None and prov.owns_text(w)):
                f = _field(w)
                if f is None or not f.h.what(name == "redo"):
                    return None, "", t("ea_no_" + name)
                return (f.h.undo if name == "undo" else f.h.redo), t("ea_text"), ""
        elif c == "Text" or c in FIELDS:
            return _text_action(w, c, name)
        elif c in ("Treeview", "Listbox"):
            picked = w.selection() if c == "Treeview" else w.curselection()
            if name == "copy" and picked:
                return (lambda: cb.copy_rows(w) if c == "Treeview" else cb.put(w, cb._list_text(w, False))), t("ea_rows"), ""
            if name == "all" and str(w["selectmode"]) in ("extended", "multiple"):
                return (lambda: cb.select_all(w)), "", ""
            return None, "", t("ea_no_" + name)
        if prov is not None:
            fn, what, why = prov.action(name)
            return fn, what, why or ("" if fn else t("ea_no_" + name))
    except (tk.TclError, AttributeError):                      # a window that is just closing
        pass
    return None, "", t("ea_no_" + name)


def _text_action(w, c: str, name: str) -> tuple:
    if name == "all":
        return (lambda: cb.select_all(w)), "", ""
    items = {k: fn for k, fn in cb.menu_items(w)[:3]}
    fn = items.get(t("cp_" + ("cut" if name == "delete" else name)))
    if name == "delete" and fn is not None:
        fn = lambda: w.event_generate("<<Clear>>")             # noqa: E731
    return fn, (t("ea_text") if fn else ""), ("" if fn else t("ea_no_" + name))


def run(top, name: str, w=None) -> bool:
    fn, _what, why = resolve(top, name, w)
    if fn is None:
        say = getattr(provider_of(top, w or focused(top)), "say", None)
        if say is not None and why:
            say(why)
        return False
    fn()
    touch(top)
    return True


# ------------------------------------------------------------------------------------------------ the icons follow
def _strips(w) -> list:
    r = w._root()
    if not hasattr(r, "_edit_strips"):
        r._edit_strips = []
    return r._edit_strips


def touch(w) -> None:
    """Something changed: look again which icons apply (once, when the program is idle)."""
    try:
        r = w._root()
        if not getattr(r, "_edit_strips", None) or getattr(r, "_edit_job", None):
            return
        r._edit_job = r.after_idle(_look, r)
    except (tk.TclError, AttributeError, RuntimeError):
        pass


def _look(r) -> None:
    r._edit_job = None
    for s in list(_strips(r)):
        s.look()


# ------------------------------------------------------------------------------------------------ pictures
def _draw(name: str, size: int, colour: str, edge: int = 0):
    """One icon, drawn large and made small, so its lines are smooth, with ``edge`` empty pixels around it. None without Pillow."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:                                        # pragma: no cover - comes with matplotlib
        return None
    k = 8 * size / 24.0
    big = Image.new("L", (8 * size, 8 * size), 0)
    d = ImageDraw.Draw(big)
    w = max(1, round(1.9 * k))
    r = w / 2

    def line(*p):
        p = [(x * k, y * k) for x, y in p]
        d.line(p, fill=255, width=w, joint="curve")
        for x, y in p:
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)

    def box(x1, y1, x2, y2, rad=2.0, **kw):
        d.rounded_rectangle((x1 * k, y1 * k, x2 * k, y2 * k), radius=rad * k, outline=255, width=w, **kw)

    if name in ("undo", "redo"):
        m = (lambda x: x) if name == "undo" else (lambda x: 24 - x)
        line((m(8.5), 5), (m(4.5), 9), (m(8.5), 13))
        line((m(4.5), 9), (m(14.5), 9))
        import math
        line(*[(m(14.5 + 5 * math.sin(math.pi * i / 24)), 14 - 5 * math.cos(math.pi * i / 24)) for i in range(25)])
        line((m(14.5), 19), (m(9), 19))
    elif name == "cut":
        for y in (6.5, 17.5):
            d.ellipse(((6.5 - 3) * k - r, (y - 3) * k - r, (6.5 + 3) * k + r, (y + 3) * k + r), outline=255, width=w)
        line((8.9, 8.6), (20, 18.5))
        line((8.9, 15.4), (20, 5.5))
    elif name == "copy":
        box(8.5, 8.5, 20.5, 20.5)
        line((5.2, 15.5), (4.4, 15), (4, 14), (4, 5.6), (4.5, 4.4), (5.6, 4), (14, 4), (15, 4.4), (15.5, 5.2))
    else:
        box(4.5, 4.5, 19.5, 21)
        box(8.5, 2.5, 15.5, 7, 1.2, fill=255)
        line((8.5, 12), (15.5, 12))
        line((8.5, 16), (13.5, 16))
    small = big.resize((size, size), Image.LANCZOS)
    img = Image.new("RGBA", (size, size), colour)
    img.putalpha(small)
    out = Image.new("RGBA", (size + 2 * edge, size + 2 * edge), (0, 0, 0, 0))
    out.paste(img, (edge, edge))
    return out


def mix(a: str, b: str, f: float) -> str:
    """Colour a with the share f of colour b."""
    x, y = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * f):02x}" for p, q in zip(x, y))


class EditStrip(tk.Frame):
    """The icons. They never take the keyboard, so what they act on keeps it. ``ground``: the palette colour behind them."""

    SIGNS = {"undo": "↶", "redo": "↷", "cut": "✂", "copy": "⧉", "paste": "▣"}

    def __init__(self, master, actions=ACTIONS, ground: str = "bg") -> None:
        super().__init__(master, bd=0, highlightthickness=0, takefocus=0)
        from ui import theme
        from ui.widgets import Tooltip
        self.actions, self.ground = tuple(actions), ground
        self.on: dict[str, bool] = {}
        self._over = ""
        self._pics: dict = {}
        self.buttons: dict[str, tk.Label] = {}
        size = float(self.tk.call("tk", "scaling")) / 1.3333
        self.size, self.edge = max(16, round(18 * size)), round(5 * size)
        theme.keep(self)
        for k, name in enumerate(self.actions):
            b = self.buttons[name] = theme.keep(tk.Label(self, bd=0, highlightthickness=0, padx=0, pady=0, takefocus=0))
            b.pack(side="left", padx=(round(5 * size) if name == "cut" and k else 0, 0))
            b.bind("<Enter>", lambda _e, n=name: self._hover(n))
            b.bind("<Leave>", lambda _e: self._hover(""))
            b.bind("<ButtonRelease-1>", lambda e, n=name: self._released(e, n))
            Tooltip(b, lambda n=name: self.tip(n))
        self.bind("<<ThemeChanged>>", lambda _e: self.after_idle(self.restyle), add="+")
        self.bind("<Destroy>", self._gone, add="+")
        self.bind("<Map>", lambda _e: self.look(), add="+")
        _strips(self).append(self)
        self.restyle()

    def _gone(self, e) -> None:
        if e.widget is self and self in _strips(self):
            _strips(self).remove(self)

    def restyle(self) -> None:
        from ui import theme
        try:
            if not self.winfo_exists():
                return
            p = theme.palette()
            self._ground, self._hot = p[self.ground], p["hover"]
            self.configure(bg=self._ground)
            self._pics = {}
            for name in self.actions:
                for on, colour in ((True, p["ink"]), (False, mix(p["ink"], self._ground, 0.72))):
                    img = _draw(name, self.size, colour, self.edge)
                    if img is not None:
                        from PIL import ImageTk
                        self._pics[name, on] = ImageTk.PhotoImage(img, master=self)
                    else:
                        self._pics[name, on] = colour
            self.on = {}
            self.look()
        except tk.TclError:                                    # closed meanwhile
            pass

    def look(self) -> None:
        try:
            top = self.winfo_toplevel()
            for name, b in self.buttons.items():
                on = resolve(top, name)[0] is not None
                if self.on.get(name) != on:
                    self.on[name] = on
                    pic = self._pics[name, on]
                    b.configure(cursor="hand2" if on else "arrow", **({"text": self.SIGNS[name], "fg": pic} if isinstance(pic, str) else {"image": pic}))
                b.configure(bg=self._hot if on and self._over == name else self._ground)
        except (tk.TclError, KeyError):
            pass

    def tip(self, name: str) -> str:
        fn, what, why = resolve(self.winfo_toplevel(), name)
        head = t("ea_" + name)
        if fn is not None and what:
            head += ": " + what
        return f"{head}  ({KEYS[name]})" + (f"\n{why}" if fn is None and why else "")

    def _hover(self, name: str) -> None:
        self._over = name
        self.look()

    def _released(self, e, name: str) -> None:
        b = self.buttons[name]
        if 0 <= e.x < b.winfo_width() and 0 <= e.y < b.winfo_height():
            self.press(name)

    def press(self, name: str) -> bool:
        return run(self.winfo_toplevel(), name)


# ------------------------------------------------------------------------------------------------ keys
def _shift(e) -> bool:
    return isinstance(e.state, int) and bool(e.state & 0x1)


def _key(e, name: str):
    w = e.widget
    if isinstance(w, str):                                     # a drop-down list
        return None
    name = "redo" if name == "undo" and _shift(e) else name
    c = w.winfo_class()
    if name in ("undo", "redo") or not (c in ("Text", "Treeview", "Listbox") or c in FIELDS):
        run(w.winfo_toplevel(), name, w)
        return "break"
    return None                                                # Tk's own keys and ui.clipboard did it


def _other_keyboard(e):
    name = by_key_code(str(e.keysym), int(e.keycode)) if not isinstance(e.widget, str) else ""
    if not name:
        return None
    run(e.widget.winfo_toplevel(), name, e.widget)
    return "break"


def install(root) -> None:
    """Once per Tk interpreter."""
    if int(root.tk.call("info", "exists", FLAG)):
        return
    root.tk.call("set", FLAG, 1)
    mac = str(root.tk.call("tk", "windowingsystem")) == "aqua"
    for mod in ("Control", "Command") if mac else ("Control",):
        for low, name in LETTERS.items():
            for a in (low, low.upper()):                       # the capital: Caps Lock is on (or Shift is held)
                root.bind_all(f"<{mod}-{a}>", lambda e, n=name: _key(e, n), add="+")
                if name in ("undo", "redo"):
                    for c in ("Text", *FIELDS):
                        root.bind_class(c, f"<{mod}-{a}>", lambda e, n=name: _key(e, n))
    root.bind_all("<Control-KeyPress>", _other_keyboard, add="+")
    for c in ("Text", *FIELDS):
        root.bind_class(c, "<Control-KeyPress>", _other_keyboard, add="+")
    for c in FIELDS:
        root.bind_class(c, "<FocusIn>", _field_entered, add="+")
        for seq in ("<KeyRelease>", "<ButtonRelease-1>", "<FocusOut>"):
            root.bind_class(c, seq, _field_seen, add="+")
        for seq in ("<<Cut>>", "<<Paste>>", "<<Clear>>"):
            root.bind_class(c, seq, _field_block, add="+")
    root.bind_class("Text", "<FocusIn>", _text_entered, add="+")
    root.bind_class("Text", "<FocusOut>", _text_left, add="+")
    for seq in ("<FocusIn>", "<KeyRelease>", "<ButtonRelease>", "<<NotebookTabChanged>>", "<<Selection>>", "<<TreeviewSelect>>", "<<UndoStack>>"):
        root.bind_all(seq, lambda e: touch(e.widget) if not isinstance(e.widget, str) else None, add="+")
