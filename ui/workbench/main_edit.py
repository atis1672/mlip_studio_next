"""What undo, redo, cut, copy and paste mean in the main window, and its Edit menu (stage 73)."""
from __future__ import annotations

import tkinter as tk

from services.i18n.i18n import t
from ui import edit_actions as ea
from ui.edit_actions import HistoryProvider

MENU = (("undo", "Undo"), ("redo", "Redo"), None, ("cut", "Cut"), ("copy", "Copy"), ("paste", "Paste"), ("delete", "Delete"), None, ("all", "Select All"))


class MainEdit:
    """The atoms while the 3D view is being edited, otherwise the calculation settings."""

    def __init__(self, app) -> None:
        self.app = app
        self.settings = HistoryProvider(app.compute_panel.history, app.compute_panel.choice_name, self.say, owns=False)

    def owns_text(self, _w) -> bool:
        return False

    def say(self, text: str) -> None:
        self.app.status_var.set(text)

    def _tab(self) -> str:
        return str(self.app.center_tabs.select())

    def action(self, name: str) -> tuple:
        app = self.app
        view, on_3d = app.viewer_3d, self._tab() == str(app.viewer_3d)
        if name in ("undo", "redo"):
            if on_3d and view.edit_mode:
                return view._edit_provider.action(name)
            if self._tab() == str(app.al_workspace):           # Active Learning has settings of its own
                return ea.NOTHING
            fn, what, why = self.settings.action(name)
            return fn, (f"{t('sw_title')}, {what}" if what else ""), why
        return view._edit_provider.action(name) if on_3d else ea.NOTHING


def edit_menu(app, menubar: tk.Menu) -> tk.Menu:
    """Undo ... Select All with their keys; what does not apply now is pale."""
    m = tk.Menu(menubar, tearoff=0)

    def look() -> None:
        k = 0
        for it in MENU:
            if it is not None:
                m.entryconfigure(k, state="normal" if ea.resolve(app.root, it[0])[0] else "disabled")
            k += 1
    m.configure(postcommand=look)
    for it in MENU:
        if it is None:
            m.add_separator()
        else:
            m.add_command(label=it[1], accelerator=ea.KEYS[it[0]], command=lambda n=it[0]: ea.run(app.root, n))
    return m
