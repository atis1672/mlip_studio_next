"""Hybrid MDI: the project explorer and the 3D view stay fixed in the Workbench; outputs open as child windows.

The Active Learning views (Pool, Models, Uncertainty, Selection, DFT, Fine-tune, Report, Log) are small read-only
windows over the Active Learning workspace's project, titled "<view> [Active Learning]"; they refresh themselves
every few seconds and have a button back to the matching tab. The Window menu arranges every child window the
Workbench has open (these views and its other pop-up windows): Cascade, Tile Horizontally, Tile Vertically,
Close All. Positions come from ui/window_layout.py and always stay on the screen.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from active_learning import views
from services.i18n import i18n
from ui import window_layout

t = i18n.t
MONO = ("Consolas", 9) if sys.platform.startswith("win") else ("DejaVu Sans Mono", 9)
# Active Learning notebook tab each view belongs to (index into App.tabs; "mc" is the Monte Carlo tab).
_AL_TAB = {"pool": 0, "models": 1, "uncertainty": 2, "selection": 2, "dft": 3, "finetune": 4, "report": 4, "log": 5}
CASCADE_VIEWS = ("pool", "models", "uncertainty", "selection")


class ALViewWindow(tk.Toplevel):
    REFRESH_MS = 3000

    def __init__(self, manager: "ChildWindows", key: str) -> None:
        app = manager.app
        super().__init__(app.root)
        self.manager, self.key, self.app = manager, key, app
        p = app._T
        self.configure(bg=p["bg"])
        self.transient(app.root)
        self.minsize(320, 200)
        head = tk.Frame(self, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1, padx=10, pady=6)
        head.pack(fill="x", padx=8, pady=(8, 4))
        self.title_lbl = tk.Label(head, font=("TkDefaultFont", 10, "bold"), bg=p["surface"], fg=p["ink"], anchor="w")
        self.title_lbl.pack(side="left")
        self.btn_tab = ttk.Button(head, command=self.go_to_tab)
        self.btn_tab.pack(side="right")
        self.btn_refresh = ttk.Button(head, command=self.refresh)
        self.btn_refresh.pack(side="right", padx=(0, 4))
        body = tk.Frame(self, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1)
        body.pack(fill="both", expand=True, padx=(8, 10), pady=(0, 10))       # a little more on the right: card depth
        self.text = tk.Text(body, wrap="none", font=MONO, relief="flat", bg=p["surface"], fg=p["ink"], padx=8, pady=6,
                            insertbackground=p["ink"], height=16, width=72)
        ys = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(body, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.bind("<Key>", lambda e: None if (e.state & 0x4) else "break")     # read-only, Ctrl+C still copies
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())
        self._job = None
        self._last = None
        self.refresh()

    def lines(self) -> list[str]:
        al = self.app.al_workspace.al
        lang = "tr" if i18n.get_language() == "tr" else "en"
        if self.key == "log":
            if al is None:
                return views.view_lines(None, "log", lang)
            try:
                return al.log.get("1.0", "end-1c").splitlines()[-400:] or ["–"]
            except tk.TclError:
                return ["–"]
        return views.view_lines(getattr(al, "session", None), self.key, lang)

    def refresh(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        lang = "tr" if i18n.get_language() == "tr" else "en"
        name = views.title(self.key, lang)
        self.title(f"{name} [Active Learning]")
        self.title_lbl.config(text=f"{name} [Active Learning]")
        self.btn_refresh.config(text=t("cw_refresh"))
        self.btn_tab.config(text=t("cw_to_tab"))
        text = "\n".join(self.lines())
        if text != self._last:
            pos = self.text.yview()[0]
            self.text.delete("1.0", "end")
            self.text.insert("1.0", text)
            self.text.yview_moveto(pos if self.key != "log" else 1.0)
            self._last = text
        self._job = self.after(self.REFRESH_MS, self.refresh)

    def go_to_tab(self) -> None:
        self.app.open_al_workspace()
        al = self.app.al_workspace.al
        if al is not None:
            try:
                al.nb.select(al.tabs[_AL_TAB.get(self.key, 0)])
            except Exception:
                pass

    def close(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        self.manager.views.pop(self.key, None)
        self.destroy()


class ChildWindows:
    def __init__(self, app) -> None:
        self.app = app
        self.views: dict[str, ALViewWindow] = {}

    # -------------------------------------------------------------------------------------- views
    def open_view(self, key: str) -> ALViewWindow:
        win = self.views.get(key)
        if win is not None and win.winfo_exists():
            win.deiconify()
            win.lift()
            win.refresh()
            return win
        win = ALViewWindow(self, key)
        self.views[key] = win
        x, y, w, h = window_layout.cascade(len(self.windows()), self.area(), size=(560, 380))[-1]
        win.geometry(f"{w}x{h}+{x}+{y}")
        return win

    def open_al_cascade(self) -> list[ALViewWindow]:
        """Window → Active Learning Cascade: the workspace tab plus its main views, cascaded over the Workbench."""
        self.app.open_al_workspace()
        out = [self.open_view(k) for k in CASCADE_VIEWS]
        self.cascade()
        return out

    # ---------------------------------------------------------------------------------- arrange
    def windows(self) -> list[tk.Toplevel]:
        """Every child window to arrange: the views and the Workbench's other open pop-up windows."""
        out = [w for w in self.views.values() if w.winfo_exists()]
        for w in list(getattr(self.app, "_popup_windows", {}).values()):
            try:
                if isinstance(w, tk.Toplevel) and w.winfo_exists() and w not in out:
                    out.append(w)
            except tk.TclError:
                pass
        return out

    def area(self) -> tuple[int, int, int, int]:
        """The Workbench window's area on the screen, below its menu and top bar (child windows stay inside it)."""
        r = self.app.root
        r.update_idletasks()
        x, y, w, h = r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height()
        if w < 50 or h < 50:
            x, y, w, h = 0, 0, r.winfo_screenwidth(), r.winfo_screenheight()
        top = min(90, h // 6)
        return window_layout.visible_area((x, y + top, w, h - top), (r.winfo_screenwidth(), r.winfo_screenheight()), margin=8)

    def _place(self, rects) -> None:
        # a window's frame (title bar, border) is outside its geometry; leave room for it
        for win, (x, y, w, h) in zip(self.windows(), rects):
            try:
                win.deiconify()
                win.geometry(f"{max(200, w - 8)}x{max(120, h - 30)}+{x}+{y}")
                # some X window managers apply the new size and keep the old place: set the place once more
                win.after(60, lambda w_=win, p=f"+{x}+{y}": w_.winfo_exists() and w_.geometry(p))
                win.lift()
            except tk.TclError:
                pass

    def cascade(self) -> None:
        wins = self.windows()
        self._place(window_layout.cascade(len(wins), self.area(), size=(560, 380)))

    def tile(self, orient: str = "horizontal") -> None:
        wins = self.windows()
        self._place(window_layout.tile(len(wins), self.area(), orient))

    def close_all(self) -> None:
        for key in list(self.views):
            try:
                self.views[key].close()
            except tk.TclError:
                self.views.pop(key, None)
        for key, w in list(getattr(self.app, "_popup_windows", {}).items()):
            try:
                if w.winfo_exists():
                    w.destroy()
            except tk.TclError:
                pass
            self.app._popup_windows.pop(key, None)
