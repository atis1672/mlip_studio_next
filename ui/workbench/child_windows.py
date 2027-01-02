"""Hybrid MDI: the project explorer and the 3D view stay fixed in the Workbench; outputs open as child windows.

The Active Learning views (Pool, Models, Uncertainty, Selection, DFT, Fine-tune, Report, Log) are small read-only
windows over the Active Learning workspace's project, titled "<view> [Active Learning]"; they refresh themselves
every few seconds and have a button back to the matching tab. View > Arrange Windows arranges every child window the
Workbench has open (these views and its other pop-up windows): Cascade, Tile Horizontally, Tile Vertically,
Close All. Positions come from ui/window_layout.py and always stay on the screen.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from active_learning import views
from ui import icons
from services.i18n import i18n
from ui import window_layout
from ui.textsize import fnt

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
        self.title_lbl = tk.Label(head, font=fnt("TkDefaultFont", 10, "bold"), bg=p["surface"], fg=p["ink"], anchor="w")
        self.title_lbl.pack(side="left")
        self.btn_tab = ttk.Button(head, command=self.go_to_tab)
        self.btn_tab.pack(side="right")
        self.btn_refresh = ttk.Button(head, command=self.refresh)
        self.btn_refresh.pack(side="right", padx=(0, 4))
        body = tk.Frame(self, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1)
        body.pack(fill="both", expand=True, padx=(8, 10), pady=(0, 10))       # a little more on the right: card depth
        self.text = tk.Text(body, wrap="none", font=fnt(*MONO), relief="flat", bg=p["surface"], fg=p["ink"], padx=8, pady=6,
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
        self.title(f"{name} [{t('alw_title')}]")
        self.title_lbl.config(text=f"{name} [{t('alw_title')}]")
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
        """Active Learning → Active Learning Cascade: the workspace tab plus its main views, cascaded over the Workbench."""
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
        """Where child windows go: the work area right of the Project Explorer and above the Jobs panel (the
        centre tabs and the right panel), so the explorer and the jobs stay in view, as in
        Materials Studio. Falls back to the whole Workbench window when that area is too small to use."""
        r = self.app.root
        r.update_idletasks()
        work = self._work_area()
        if work is not None:
            return window_layout.visible_area(work, (r.winfo_screenwidth(), r.winfo_screenheight()), margin=4)
        return self._window_area()

    def _work_area(self) -> tuple[int, int, int, int] | None:
        r = self.app.root
        centre, paned = getattr(self.app, "_center_pane", None), getattr(self.app, "main_paned", None)
        try:
            if centre is None or paned is None or not centre.winfo_ismapped():
                return None
            x, y = centre.winfo_rootx(), paned.winfo_rooty()
            right = min(paned.winfo_rootx() + paned.winfo_width(), r.winfo_rootx() + r.winfo_width())
            w, h = right - x, paned.winfo_height()
        except tk.TclError:
            return None
        if w < 420 or h < 260:
            return None
        return x, y, w, h

    def _window_area(self) -> tuple[int, int, int, int]:
        r = self.app.root
        x, y, w, h = r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height()
        if w < 50 or h < 50:
            x, y, w, h = 0, 0, r.winfo_screenwidth(), r.winfo_screenheight()
        top = min(90, h // 6)
        return window_layout.visible_area((x, y + top, w, h - top), (r.winfo_screenwidth(), r.winfo_screenheight()), margin=8)

    def _place(self, rects) -> None:
        for win, rect in zip(self.windows(), rects):
            place(win, rect)

    def _any(self, wins: list) -> bool:
        """With nothing to arrange the command would seem dead: the bottom line says why nothing happens."""
        if not wins:
            self.app.status_var.set(t("cw_none"))
        return bool(wins)

    def cascade(self) -> None:
        wins = self.windows()
        if not self._any(wins):
            return
        area = self.area()
        # each window about three quarters of the work area, so a results page or a 3D view is still usable
        size = (max(560, int(area[2] * 0.75)), max(380, int(area[3] * 0.8)))
        self._place(window_layout.cascade(len(wins), area, size=size))

    def tile(self, orient: str = "horizontal") -> None:
        wins = self.windows()
        if self._any(wins):
            least = [max(m) for m in zip(*(w.minsize() for w in wins))]
            self._place(window_layout.tile(len(wins), self.area(), orient, (least[0] + FRAME_W, least[1] + FRAME_H)))

    def close_active(self) -> str | None:
        """Closes the child window in front (the one with the keyboard focus, else the top one); returns its title,
        or None when no child window is open. Child windows show results and files only, so nothing is lost."""
        wins = self.windows()
        if not wins:
            return None
        root = self.app.root
        target = None
        try:
            f = root.focus_get()
            top = f.winfo_toplevel() if f is not None else None
            if top in wins:
                target = top
        except (tk.TclError, KeyError):
            pass
        if target is None:
            try:
                order = [str(p) for p in root.tk.splitlist(root.tk.call("wm", "stackorder", "."))]
            except tk.TclError:
                order = []
            ranked = sorted(wins, key=lambda w: order.index(str(w)) if str(w) in order else -1)
            target = ranked[-1]
        title = target.title()
        for key, v in list(self.views.items()):
            if v is target:
                v.close()
                return title
        for key, w in list(getattr(self.app, "_popup_windows", {}).items()):
            if w is target:
                self.app._popup_windows.pop(key, None)
        target.destroy()
        return title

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


FRAME_W, FRAME_H = 8, 30     # room for a window's frame (border, title bar), which lies outside its geometry


def place(win: tk.Toplevel, rect: tuple[int, int, int, int]) -> None:
    """Put a child window in ``rect`` with its frame included (on Windows the title bar adds about 30 px), so the
    window's bottom edge does not run over the Jobs panel."""
    x, y, w, h = rect
    try:
        win.deiconify()
        want = win._placed = f"{max(200, w - FRAME_W)}x{max(120, h - FRAME_H)}+{x}+{y}"
        win.geometry(want)
        # a window opened just now can still take its first size after this, and some X window managers keep the old place: once more
        win.after(60, lambda: win.winfo_exists() and win._placed == want and win.geometry(want))
        win.lift()
    except tk.TclError:
        pass


def toggle_fill(win: tk.Toplevel, area_fn, button: tk.Widget | None = None) -> bool:
    """One click: the child window fills the work area (``area_fn()`` gives it); the next click puts back the size
    and place it had. Returns True when the window now fills the area."""
    if not win.winfo_exists():
        return False
    old = getattr(win, "_fill_restore", None)
    if old:
        win.geometry(old)
        win._fill_restore = None
        filled = False
    else:
        win.update_idletasks()
        win._fill_restore = f"{win.winfo_width()}x{win.winfo_height()}+{win.winfo_x()}+{win.winfo_y()}"
        try:
            x, y, w, h = area_fn()
        except Exception:
            x, y, w, h = 0, 0, win.winfo_screenwidth(), win.winfo_screenheight() - 60
        place(win, (x, y, w, h))
        filled = True
    win.lift()
    if button is not None:
        try:
            button.configure(text=i18n.t("cw_restore" if filled else "cw_fill"))
            icons.put(button, "shrink" if filled else "grow")
        except tk.TclError:
            pass
    return filled


def add_fill_button(win: tk.Toplevel, header: tk.Widget, area_fn, make_button=None) -> tk.Widget:
    """The Enlarge / Restore button on a child window's header (and a double-click on the header)."""
    holder = {}
    cmd = lambda: toggle_fill(win, area_fn, holder.get("b"))
    b = make_button(header, i18n.t("cw_restore" if getattr(win, "_fill_restore", None) else "cw_fill"), cmd) if make_button \
        else ttk.Button(header, text=i18n.t("cw_fill"), command=cmd)
    holder["b"] = b
    icons.put(b, "shrink" if getattr(win, "_fill_restore", None) else "grow")
    header.bind("<Double-Button-1>", lambda _e: cmd(), add="+")
    try:
        from ui.widgets import Tooltip
        Tooltip(b, lambda: i18n.t("cw_fill_tip"))
    except Exception:
        pass
    return b
