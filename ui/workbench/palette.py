"""The command palette (stage 76): Ctrl+K or Ctrl+Shift+P, type a few letters, Enter.

It lists every command of the menu bar (read from the menus each time, so a command added there is here too), the calculation types,
the recent projects and structures. A calculation opens Compute Setup with that calculation ticked; it never starts a job. What cannot
run now is pale, with the reason. The search itself is in core/workflow/find_command.py.
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from core.workflow.find_command import CALC_WORDS, COMMAND_WORDS, Entry, find
from services.i18n import i18n
from services.i18n.i18n import t, translate_text
from ui.textsize import fnt, px

USED_MAX = 12
_TEXT_CLASSES = ("Text", "Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox")       # Tk's own Ctrl+K deletes to the end of the line there
KEYS = ("<Control-k>", "<Control-K>", "<Control-Shift-P>", "<Control-Shift-p>")

# shown first while nothing was used yet
STARTER = ["cmd:" + k for k in ("Calculation/Compute Setup", "Calculation/Run Job", "File/Load Structure (CIF/XYZ/POSCAR)", "Structure/Slab and Defect Builder", "Structure/Crystal Builder",
                                "Analysis/Workflow Results", "Analysis/Structure and Trajectory Analysis", "Calculation/Model Catalogue", "View › Theme/Dark", "Help/Workbench Help")]

# the icon of a command, by its English name; the others have none
ICONS = {
    "New Project": "new", "Open Project": "open", "Load Structure (CIF/XYZ/POSCAR)": "open", "Save": "save", "Save Structure As": "save", "Undo": "undo",
    "Redo": "redo", "Cut": "cut", "Copy": "copy", "Paste": "paste", "Delete": "delete", "Compute Setup": "setup", "Run Job": "play", "Stop Job": "stop",
    "Run the queue": "queue", "Model Catalogue": "table", "Compatibility Table": "table", "Workflow Results": "chart", "Powder XRD": "chart",
    "MD / EOS / RDF / MSD Plots": "chart", "Crystal Builder": "cube", "Molecule Sketcher": "structure", "Slab and Defect Builder": "cube", "Interface Builder": "cube",
    "Fill the Pores with Molecules": "water", "Find a Structure Online (COD)": "load", "Voice Commands": "mic", "Live View": "eye", "Workbench Help": "help",
    "Simulation & Workspace Settings": "gear", "AI Settings": "gear", "Active Learning Studio": "learning", "Search in the Project Explorer": "search",
}


def _both(text: str) -> tuple[str, str]:
    """A label of the interface in Turkish and in English, without its dots."""
    return tuple(translate_text(text, lang).removesuffix("...").removesuffix("…").strip() for lang in ("tr", "en"))


def _menu_entries(menu: tk.Menu, path: tuple = ()) -> list[Entry]:
    out = []
    look = str(menu.cget("postcommand"))
    if look:
        menu.tk.eval(look)                                      # what is on and off right now
    end = menu.index("end")
    for i in range(0 if end is None else end + 1):
        kind = menu.type(i)
        if kind == "cascade":
            sub = menu.nametowidget(menu.entrycget(i, "menu"))
            if not getattr(sub, "_recent", False):              # recent files have entries of their own
                out += _menu_entries(sub, (*path, str(menu.entrycget(i, "label"))))
        elif kind in ("command", "checkbutton", "radiobutton"):
            names = _both(str(menu.entrycget(i, "label")))
            where = tuple(" › ".join(_both(p)[k] for p in path) for k in (0, 1))
            out.append(Entry("cmd:" + "/".join((where[1], names[1])), "command", names, where, str(menu.entrycget(i, "accelerator") or ""), COMMAND_WORDS.get(names[1], ""),
                             lambda m=menu, k=i: m.invoke(k), "" if str(menu.entrycget(i, "state")) != "disabled" else t("pl_not_now"), ICONS.get(names[1], "")))
    return out


def reasons(app) -> dict[str, str]:
    """Why a command cannot run now, by its English name ('' or no entry: it can)."""
    from ui import edit_actions as ea
    from ui.workbench.main_edit import MENU
    running = app.job_runner.is_running()
    no_structure = "" if app.active_structure_id in app.structures else t("pl_no_structure")
    queued = any(j.get("status") == "Queued" for j in app.jobs)
    out = {"Run Job": t("ui_already_running") if running else no_structure,
           "Stop Job": "" if running else t("sc_nothing_running"),
           "Run the queue": t("ui_already_running") if running else ("" if queued else t("pl_no_queue")),
           "Save Structure As": no_structure,
           "Send Structures to Active Learning": "" if app.loaded_atoms else no_structure or t("pl_no_structure")}
    for it in MENU:
        if it is not None:
            fn, _what, why = ea.resolve(app.root, it[0])
            out[it[1]] = "" if fn is not None else (why or t("pl_not_now"))
    return out


def entries(app) -> list[Entry]:
    """Everything the palette can find, in the order of the menus."""
    from core.workflow.calc_catalog import CALCS
    from core.workflow.capability import NO
    from ui.workbench import basics

    out = _menu_entries(app._menubar)
    calc_menu = _both("Calculation")
    run = next((k for k, e in enumerate(out) if e.names[1] == "Run Job"), len(out) - 1)
    out.insert(run + 1, Entry("cmd:queue", "command", (t("rq_title", "tr"), t("rq_title", "en")), calc_menu, "", COMMAND_WORDS["Run the queue"], app.run_queued_jobs, icon="queue"))
    out.append(Entry("cmd:find", "command", _both("Search in the Project Explorer"), _both("Project Explorer"), "Ctrl+F", "find filter ara süz", app.shortcuts.do_find, icon="search"))
    tabs = tuple(t("pl_tab", lang) for lang in ("tr", "en"))
    for frame in app.center_tabs.tabs():
        label = str(app.center_tabs.tab(frame, "text"))
        out.append(Entry("tab:" + _both(label)[1], "command", _both(label), tabs, "", "tab sekme", lambda f=frame: app.center_tabs.select(f)))
    why = reasons(app)
    for e in out:
        e.why_not = why.get(e.names[1], e.why_not) if e.kind == "command" else e.why_not

    setup = _both("Compute Setup")
    for c in CALCS:
        cap = app.compute_panel.capability_of(c.id)
        out.append(Entry("calc:" + c.id, "calc", (t("calc_" + c.id, "tr"), t("calc_" + c.id, "en")), setup, "", CALC_WORDS.get(c.id, "") + " calculation hesap",
                         lambda cid=c.id: choose_calc(app, cid), t(cap.key, **cap.kw) if cap.status == NO else "", "chart"))
    for kind, one, icon in (("projects", "project", "folder"), ("structures", "structure", "structure")):
        where = _both("Recent Projects" if kind == "projects" else "Recent Structures")
        for it in basics.recent(app, kind):
            p = Path(it["path"])
            name = str(it.get("name") or p.name) if kind == "projects" else p.name
            out.append(Entry(f"{one}:{p}", one, (name, name), where, "", str(p.parent.name), lambda k=kind, q=str(p): basics.open_recent(app, k, q), icon=icon))
    return out


def choose_calc(app, cid: str) -> None:
    """Compute Setup with this calculation ticked. What was chosen before stays, nothing is started."""
    panel = app.compute_panel
    if cid not in panel.selected:
        panel.toggle_calc(cid)
    else:
        panel.set_focus(cid)
    panel.open_setup_window()


class Palette(tk.Frame):
    """A box over the window it was opened in. Esc, a click outside or a command closes it."""

    def __init__(self, app, host) -> None:
        from ui import icons, theme
        p = self.pal = theme.palette()
        super().__init__(host, bg=p["accent"], padx=1, pady=1)
        self.app, self.host = app, host
        self.back = host.focus_get() if host is app.root else host.focus_lastfor()
        self.used = [str(it.get("name")) for it in app.recent.data.get("commands", [])]
        self.all = entries(app)                                 # read before the palette takes the keyboard: Undo depends on where it was
        self.hits: list[Entry] = []
        inner = tk.Frame(self, bg=p["surface"])
        inner.pack(fill="both", expand=True)
        top = tk.Frame(inner, bg=p["surface"])
        top.pack(fill="x", padx=px(10), pady=(px(9), px(6)))
        pic = icons.photo(self, "search", p["muted"], icons.size_of(self, 16))
        tk.Label(top, bg=p["surface"], **({"image": pic} if pic is not None else {})).pack(side="left", padx=(px(2), px(8)))
        self._pic = pic
        self.said = tk.StringVar(master=self)
        self.entry = tk.Entry(top, textvariable=self.said, font=fnt("Segoe UI", 12), relief="flat", bd=0, highlightthickness=0, bg=p["surface"], fg=p["ink"], insertbackground=p["ink"])
        self.entry.pack(side="left", fill="x", expand=True)
        self.hint = tk.Label(self.entry, text=t("pl_hint"), font=fnt("Segoe UI", 12), bg=p["surface"], fg=p["muted"], cursor="xterm")
        self.hint.bind("<Button-1>", lambda _e: self.entry.focus_set())
        tk.Frame(inner, bg=p["line"], height=1).pack(fill="x")
        mid = tk.Frame(inner, bg=p["surface"])
        mid.pack(fill="both", expand=True, padx=px(4), pady=px(4))
        st = ttk.Style(self)
        st.configure("Palette.Treeview", borderwidth=0, relief="flat", bordercolor=p["surface"])
        st.layout("Palette.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        self.list = ttk.Treeview(mid, show="tree", columns=("where", "key"), style="Palette.Treeview", selectmode="browse", height=1, takefocus=0)
        self.bar = ttk.Scrollbar(mid, orient="vertical", command=self.list.yview)
        self.list.configure(yscrollcommand=self.bar.set)
        self.list.pack(side="left", fill="both", expand=True)
        self.list.tag_configure("off", foreground=p["muted"])
        tk.Frame(inner, bg=p["line"], height=1).pack(fill="x")
        self.foot = tk.Label(inner, anchor="w", justify="left", font=fnt("Segoe UI", 9), bg=p["bg"], fg=p["muted"], padx=px(12), pady=px(5))
        self.foot.pack(fill="x")

        self.said.trace_add("write", lambda *_a: self.fill())
        for seq, step in (("<Down>", 1), ("<Up>", -1), ("<Next>", 9), ("<Prior>", -9), ("<Tab>", 1)):
            self.entry.bind(seq, lambda _e, s=step: self.move(s))
        self.entry.bind("<Return>", lambda _e: self.go())
        self.entry.bind("<KP_Enter>", lambda _e: self.go())
        self.entry.bind("<Escape>", lambda _e: self.close())
        self.entry.bind("<FocusOut>", lambda _e: self.after(60, self._left))
        self.list.bind("<<TreeviewSelect>>", lambda _e: self._say())
        self.list.bind("<ButtonRelease-1>", self._clicked)
        self.list.bind("<Motion>", self._over)
        side = icons.size_of(self.list, 14)
        self._blank = tk.PhotoImage(master=self, width=side, height=side)      # so the names stand under each other
        self.fill()
        self.entry.focus_set()

    # ---- place and content
    def _where(self) -> None:
        """In the middle of the window, near its top; as wide as three fifths of it, at least what a row needs."""
        w, h = self.host.winfo_width(), self.host.winfo_height()
        wide = min(w - px(24), max(px(640), int(w * 0.5)))
        y = min(px(84), max(px(8), h // 9))
        row = int(ttk.Style(self).lookup("Treeview", "rowheight") or 26)
        rest = self.entry.winfo_reqheight() + self.foot.winfo_reqheight() + px(26)      # the line to write in and the line below
        rows = max(3, min(12, len(self.hits), (h - y - rest - px(20)) // row))
        self.place(relx=0.5, y=y, anchor="n", width=wide, height=rest + rows * row)
        self.bar.pack(side="right", fill="y", before=self.list) if len(self.hits) > rows else self.bar.pack_forget()
        key = px(110)
        where = int((wide - key) * 0.42)
        self.list.column("#0", width=wide - key - where - px(30), stretch=True)
        self.list.column("where", width=where, stretch=False)
        self.list.column("key", width=key, stretch=False, anchor="e")
        self.lift()

    def fill(self) -> None:
        from ui import icons
        said = self.said.get()
        self.hint.place(x=0, rely=0.5, anchor="w") if not said else self.hint.place_forget()
        self.hits = find(said, self.all, self.used if self.used or said else STARTER)
        k = 0 if i18n.get_language() == "tr" else 1
        self.list.delete(*self.list.get_children())
        for i, e in enumerate(self.hits):
            pic = icons.row(self.list, e.icon, "muted") if e.icon else {"image": self._blank}
            where = e.why_not or (t("pl_calc") if e.kind == "calc" else e.path[k])
            self.list.insert("", "end", iid=str(i), text="  " + e.names[k], values=(where, e.accel), tags=("off",) if e.why_not else (), **pic)
        if self.hits:
            self.list.selection_set("0")
            self.list.see("0")
        self._say()
        self._where()

    def current(self) -> Entry | None:
        sel = self.list.selection()
        return self.hits[int(sel[0])] if sel and int(sel[0]) < len(self.hits) else None

    def _say(self) -> None:
        e = self.current()
        if e is None:
            self.foot.configure(text=t("pl_none"), fg=self.pal["muted"])
        elif e.why_not:
            self.foot.configure(text=e.why_not, fg=self.pal["warn"])
        else:
            self.foot.configure(text=t("pl_calc_long") if e.kind == "calc" else t("pl_keys"), fg=self.pal["muted"])

    # ---- keys and mouse
    def move(self, step: int) -> str:
        if self.hits:
            sel = self.list.selection()
            here = int(sel[0]) if sel else 0
            to = (here + step) % len(self.hits) if abs(step) == 1 else max(0, min(len(self.hits) - 1, here + step))
            self.list.selection_set(str(to))
            self.list.see(str(to))
        return "break"

    def _over(self, event) -> None:
        row = self.list.identify_row(event.y)
        if row and row not in self.list.selection():
            self.list.selection_set(row)

    def _clicked(self, event) -> None:
        row = self.list.identify_row(event.y)
        if row:
            self.list.selection_set(row)
            self.go()

    def go(self) -> str:
        e = self.current()
        if e is None or e.why_not:                              # the reason is in the line below the list
            self.entry.focus_set()
            return "break"
        self.app.recent.add_item("commands", {"name": e.key}, limit=USED_MAX)
        self.close()
        self.app.root.after_idle(e.run)
        return "break"

    def _left(self) -> None:
        """The keyboard went elsewhere: the palette is not needed any more."""
        try:
            w = self.focus_get()
        except (KeyError, tk.TclError):                         # a popdown list
            w = None
        if self.winfo_exists() and w is not None and w is not self.entry and not str(w).startswith(str(self)):
            self.close(back=False)

    def close(self, back: bool = True) -> str:
        if self.app._palette is self:
            self.app._palette = None
        if back:
            try:
                (self.back if self.back is not None and self.back.winfo_exists() else self.host).focus_set()
            except tk.TclError:
                pass
        self.destroy()
        return "break"


def show(app, window=None) -> Palette | None:
    """Opens the palette in this window (the main one if it is small); a second call closes it."""
    old = getattr(app, "_palette", None)
    if old is not None and old.winfo_exists():
        old.close()
        return None
    host = window or app.root
    if host is not app.root and (host.winfo_width() < px(560) or host.winfo_height() < px(360)):
        host = app.root
        host.lift()
    app._palette = Palette(app, host)
    if not getattr(host, "_palette_click", False):              # a click beside the box closes it
        host._palette_click = True
        host.bind("<Button-1>", lambda e: _outside(app, e), add="+")
        host.bind("<Configure>", lambda e: app._palette._where() if e.widget is host and app._palette is not None and app._palette.host is host else None, add="+")
    return app._palette


def _outside(app, event) -> None:
    now = getattr(app, "_palette", None)
    if now is not None and now.winfo_exists() and not str(event.widget).startswith(str(now)):
        now.close(back=False)


def install(app) -> None:
    """Ctrl+K and Ctrl+Shift+P in every window of the Workbench, also in its text boxes, where Tk uses Ctrl+K to delete."""
    root = app.root

    def key(event):
        try:
            if event.widget.grab_current() is not None:         # a question is open
                return "break"
            top = event.widget.winfo_toplevel()
        except (AttributeError, KeyError, tk.TclError):
            return None
        if top is not root and not str(top).startswith(str(root).rstrip(".") + "."):
            return None
        show(app, top)
        return "break"
    for seq in KEYS:
        for cls in _TEXT_CLASSES:
            root.bind_class(cls, seq, key)
        root.bind(seq, key)                                     # before Ctrl+P (the report), whose capital P would take Ctrl+Shift+P
        root.bind_all(seq, key, add="+")
