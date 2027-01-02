"""Keyboard shortcuts and dropped files for MLIP Workbench (plan stage 28).

Shortcuts (in the main window):
  Ctrl+O  load a structure            Ctrl+S  save what is not saved yet (an edited structure, notes, project memory)
  F5      run the calculation set up  Esc     stop the running job, after asking (main window only)
  F1      Help                        Ctrl+/  this list
  Ctrl+N  new project                 Ctrl+Shift+S  save the structure as
  Ctrl+P  report                      Ctrl+F  search in the Project Explorer
  Ctrl+Q  exit                        Ctrl+W  close a child window
  Ctrl+K, Ctrl+Shift+P  the command palette, in every window
  Ctrl+Z / Y / X / C / V: undo, redo, cut, copy, paste in every window (ui/edit_actions.py)
Ctrl+O, N, P and F also work while the cursor is in a text box (Tk's own keys there insert a line break or move the cursor).

Dropping files: structure files and VASP / Quantum ESPRESSO / CASTEP outputs are loaded as structures (the final
structure of an output), text and picture files open in a viewer window, a job folder opens its results, a folder of
structures loads each one. ``plan_drop`` decides this without a window, so it is tested on its own.
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from services.i18n.i18n import t
from ui.textsize import fnt

# (Tk event sequences, label shown in menus and in Help, action, string key of the description)
SHORTCUTS = (
    (("<Control-o>", "<Control-O>"), "Ctrl+O", "open", "sc_open"),
    (("<Control-s>", "<Control-S>"), "Ctrl+S", "save", "sc_save"),
    (("<F5>",), "F5", "run", "sc_run"),
    (("<Escape>",), "Esc", "stop", "sc_stop"),
    (("<Control-n>", "<Control-N>"), "Ctrl+N", "new", "sc_new"),
    (("<Control-Shift-S>", "<Control-Shift-s>"), "Ctrl+Shift+S", "saveas", "sc_saveas"),
    (("<Control-p>", "<Control-P>"), "Ctrl+P", "report", "sc_report"),
    (("<Control-f>", "<Control-F>"), "Ctrl+F", "find", "sc_find"),
    (("<Control-q>", "<Control-Q>"), "Ctrl+Q", "quit", "sc_quit"),
    ((), "Ctrl+K", "palette", "sc_palette"),                              # its keys work in every window: ui/workbench/palette.py
    (("<F1>",), "F1", "help", "sc_help"),
    (("<Control-slash>",), "Ctrl+/", "list", "sc_list"),
)
ACCEL = {action: label for _s, label, action, _k in SHORTCUTS}
MAX_FOLDER_STRUCTURES = 20
DFT_OUTPUT_SUFFIX = {".pwo", ".castep"}


def is_structure_like(path) -> bool:
    """A file the Workbench can load as a structure: a structure file, or a VASP / QE / CASTEP output (its last
    structure)."""
    from ui.workbench.job_files import file_kind
    p = Path(path)
    if file_kind(p) == "structure":
        return True
    name = p.name.upper()
    if name.startswith(("OUTCAR", "CONTCAR", "POSCAR")) or (name.endswith(".XML") and "VASPRUN" in name):
        return True
    if p.suffix.lower() in DFT_OUTPUT_SUFFIX:
        return True
    if p.suffix.lower() in (".out", ".xml"):
        try:
            from core.reports.reference_compare import reference_kind
            return reference_kind(p) == "qe"
        except Exception:
            return False
    return False


def plan_drop(paths) -> list[tuple[str, str]]:
    """What to do with each dropped path: ('structure', file), ('view', file), ('job', folder), ('skip', path),
    ('missing', path) or ('empty', folder)."""
    from ui.workbench.job_files import file_kind
    out: list[tuple[str, str]] = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            out.append(("missing", str(p)))
        elif p.is_dir():
            if (p / "results.json").is_file():
                out.append(("job", str(p)))
                continue
            found = [c for c in sorted(p.iterdir(), key=lambda c: c.name.lower()) if c.is_file() and is_structure_like(c)]
            if not found:
                out.append(("empty", str(p)))
            out += [("structure", str(c)) for c in found[:MAX_FOLDER_STRUCTURES]]
        elif is_structure_like(p):
            out.append(("structure", str(p)))
        elif file_kind(p) in ("text", "image"):
            out.append(("view", str(p)))
        else:
            out.append(("skip", str(p)))
    return out


def _in_dialog(event) -> bool:
    """True while a modal box (a message box or a file dialog) holds the keyboard."""
    try:
        return event.widget.grab_current() is not None
    except Exception:
        return False


class Shortcuts:
    """Binds the shortcuts to a MaterialsWorkbenchApp and takes dropped files on its window."""

    def __init__(self, app) -> None:
        self.app = app
        self.root = app.root
        self.dnd_ok = False

    # ------------------------------------------------------------------------------------------------ binding
    def install(self) -> "Shortcuts":
        """Keys work anywhere in the main window (its own child windows keep Esc for closing themselves)."""
        root = self.root
        for seqs, _label, action, _key in SHORTCUTS:
            for seq in seqs:
                root.bind(seq, lambda e, a=action: self._on_key(e, a), add="+")
        # Tk's text boxes have keys of their own (Ctrl+O a line break, Ctrl+N / P / F move the cursor); here they mean the same as
        # everywhere in the window
        for seq, action in (("<Control-o>", "open"), ("<Control-n>", "new"), ("<Control-p>", "report"), ("<Control-f>", "find")):
            root.bind_class("Text", seq, lambda e, a=action: self._text_key(e, a))
        for seq in ("<Control-w>", "<Control-W>"):
            root.bind_all(seq, self._close_child, add="+")
        from ui.workbench import palette
        palette.install(self.app)
        from ui import dnd
        self.dnd_ok = dnd.register(root, self.on_drop)
        return self

    def _text_key(self, event, action: str):
        if event.widget.winfo_toplevel() is self.root:
            return self._on_key(event, action)
        return None if action == "find" else "break"           # Ctrl+F goes on to the window's own search (Help)

    def _close_child(self, event):
        """Ctrl+W: the child window in front, the way its own X closes it (it may ask or save). Not the main window."""
        try:
            win = event.widget.winfo_toplevel()
            if win is self.root or win.winfo_class() != "Toplevel" or win.overrideredirect():
                return None
            cmd = win.tk.call("wm", "protocol", win._w, "WM_DELETE_WINDOW")
            if cmd:
                win.tk.eval(str(cmd))
            else:
                win.destroy()
        except (AttributeError, tk.TclError):                  # a menu, a popdown list, a window already gone
            return None
        return "break"

    def _on_key(self, event, action: str):
        if _in_dialog(event):
            return None
        self.root.after_idle(getattr(self, "do_" + action))
        return "break"

    # ------------------------------------------------------------------------------------------------ actions
    def do_open(self):
        return self.app.browse_structure()

    def do_save(self) -> list[str]:
        """Saves what is not saved yet: the structure edited in the 3D view (as a NEW file), the project notebook and
        the project memory. Returns what was saved (for the status line and the tests)."""
        app, saved = self.app, []
        viewer = getattr(app, "viewer_3d", None)
        ed = getattr(viewer, "editor", None)
        if ed is not None and getattr(ed, "changed", False):
            out = viewer.edit_save()
            if out:
                saved.append(Path(str(out)).name)
        try:
            saved.append(app.save_notebook_note().name)
        except Exception:
            pass
        try:
            if app.save_research_state(str(app._memory_json_path())):
                saved.append(app._memory_json_path().name)
        except Exception:
            pass
        app.status_var.set(t("sc_saved", items=", ".join(saved) if saved else "-"))
        return saved

    def do_new(self):
        return self.app.create_new_project()

    def do_saveas(self):
        from ui.workbench.basics import save_as
        return save_as(self.app)

    def do_report(self):
        return self.app.generate_project_report_pdf()

    def do_find(self):
        """The search box of the Project Explorer; a closed explorer opens."""
        app = self.app
        if not app.panel_open("left"):
            app.set_panel("left", True)
        app.search_entry.focus_set()
        app.search_entry.selection_range(0, "end")

    def do_palette(self):
        from ui.workbench import palette
        return palette.show(self.app)

    def do_quit(self):
        return self.app._on_close()

    def do_run(self):
        app = self.app
        if app.job_runner.is_running():
            app.status_var.set(t("ui_already_running"))
            return False
        app.run_active_compute_job()
        return True

    def do_stop(self, ask: bool = True) -> bool:
        app = self.app
        if not app.job_runner.is_running():
            app.status_var.set(t("sc_nothing_running"))
            return False
        jid = getattr(app, "_active_job_id", None) or "?"
        if ask and not messagebox.askyesno(t("sc_stop_title"), t("sc_stop_confirm", job=jid), parent=self.root,
                                           icon="warning", default="no"):
            return False
        app.stop_active_compute_job()
        return True

    def do_help(self):
        return self.app.open_help_window()

    def do_list(self):
        return ShortcutsWindow(self.root, dnd_ok=self.dnd_ok)

    # ------------------------------------------------------------------------------------------------ dropping
    def on_drop(self, paths) -> dict:
        """Loads or opens what was dropped; returns counts (for the status line and the tests)."""
        app = self.app
        done = {"structure": 0, "view": 0, "job": 0, "failed": 0, "skip": 0}
        for action, path in plan_drop(paths):
            try:
                if action == "structure":
                    self._load_structure(path)
                elif action == "view":
                    app.open_file_window(path)
                elif action == "job":
                    app.open_file_window(str(Path(path) / "results.json"))
                else:
                    done["skip"] += 1
                    continue
                done[action] += 1
            except Exception:
                done["failed"] += 1
        app.status_var.set(t("sc_dropped", s=done["structure"], v=done["view"] + done["job"],
                                                   f=done["failed"] + done["skip"]))
        return done

    def _load_structure(self, path: str):
        """Loads a dropped structure; a VASP / QE output that ASE cannot read directly goes through the reference
        reader (its final structure is written as Structures/<name>_final.cif and loaded)."""
        try:
            return self.app.load_structure(path)
        except Exception:
            from ase.io import write
            from core.reports.reference_compare import read_reference
            atoms = read_reference(path)
            folder = Path(self.app.project.project_dir) / "Structures"
            folder.mkdir(parents=True, exist_ok=True)
            out = folder / f"{Path(path).stem}_final.cif"
            write(str(out), atoms)
            return self.app.load_structure(str(out))


class ShortcutsWindow(tk.Toplevel):
    """The list of shortcuts and of what can be dropped where (Help > Keyboard Shortcuts, Ctrl+/). Labels, not a
    table, so long descriptions wrap instead of being cut off."""

    def __init__(self, master, dnd_ok: bool = True) -> None:
        super().__init__(master)
        self.title(t("sc_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("720x430")
        self.minsize(460, 300)
        from ui.widgets import ScrollFrame
        sf = ScrollFrame(self, padding=12)
        sf.pack(fill="both", expand=True)
        frm = sf.body
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text=t("sc_col_key"), font=fnt("TkDefaultFont", 10, "bold")).grid(row=0, column=0, sticky="w", padx=(0, 14))
        ttk.Label(frm, text=t("sc_col_what"), font=fnt("TkDefaultFont", 10, "bold")).grid(row=0, column=1, sticky="w")
        self.rows: list[tuple[str, str]] = [(label, t(key)) for _s, label, _a, key in SHORTCUTS]
        try:                                       # the hold-to-talk key of voice commands (chosen by the user)
            from core.voice.models import load_settings
            self.rows.append((load_settings()["ptt_key"], t("sc_voice_what")))
        except Exception:
            pass
        n_keys = len(self.rows)
        self.rows += [("Ctrl+Z / Ctrl+Y", t("sc_undo")), ("Ctrl+X / C / V", t("sc_cut")), ("F11", t("sc_full")), ("Ctrl+W", t("sc_closewin")), ("Ctrl++ / Ctrl+- / Ctrl+0", t("sc_size")), ("F2 / Del", t("sc_tree")), ("Ctrl+A / Ctrl+C", t("sc_copy"))]
        self.rows += [(t(label_key), t(key)) for label_key, key in DROP_ROWS]
        self._wrapping: list[ttk.Label] = []
        ttk.Separator(frm).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 6))
        r = 1
        for i, (left, right) in enumerate(self.rows, start=1):
            r += 1
            if i == n_keys + 1:                    # the drop targets below the keys
                ttk.Separator(frm).grid(row=r, column=0, columnspan=2, sticky="ew", pady=6)
                r += 1
            ttk.Label(frm, text=left, font=fnt("TkDefaultFont", 10, "bold") if i <= n_keys else None,
                      wraplength=170, justify="left").grid(row=r, column=0, sticky="nw", padx=(0, 14), pady=2)
            lab = ttk.Label(frm, text=right, justify="left", wraplength=480)
            lab.grid(row=r, column=1, sticky="nw", pady=2)
            self._wrapping.append(lab)
        if not dnd_ok:
            note = ttk.Label(frm, text=t("sc_no_dnd"), style="Muted.TLabel", justify="left", wraplength=640)
            note.grid(row=900, column=0, columnspan=2, sticky="w", pady=(10, 0))
            self._wrapping.append(note)
        frm.bind("<Configure>", self._rewrap, add="+")
        bar = ttk.Frame(self, padding=(12, 0, 12, 12))
        bar.pack(fill="x")
        ttk.Button(bar, text=t("sc_close"), command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass

    def _rewrap(self, event) -> None:
        width = max(220, event.width - self._wrapping[0].winfo_x() - 30)      # the column of the keys is wider with larger text
        for lab in self._wrapping[:-1] if len(self._wrapping) > len(self.rows) else self._wrapping:
            lab.configure(wraplength=width)
        if len(self._wrapping) > len(self.rows):
            self._wrapping[-1].configure(wraplength=max(260, event.width - 40))


DROP_ROWS = (("sc_drop_main", "sc_drop_main_what"), ("sc_drop_ref", "sc_drop_ref_what"),
             ("sc_drop_al", "sc_drop_al_what"))
