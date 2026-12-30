"""What every program has, for the main window (stage 74): a question before unsaved changes are lost, recent projects and
structures, Save Structure As, the window at its last place, and the right-click menu of the Project Explorer.

Nothing here deletes a file. "Move to the trash folder" moves it to <project>/Trash, where it can be taken back; files
outside the project are never moved or renamed, and neither are files that a queued or running job needs.
"""
from __future__ import annotations

import re
import shutil
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from services.i18n.i18n import t

TRASH = "Trash"
# extension -> (ASE format, needs a cell); the first one is the default
FORMATS = {".cif": ("cif", True), ".xyz": ("extxyz", False), ".vasp": ("vasp", True), ".pdb": ("proteindatabank", False),
           ".xsd": ("xsd", True), ".cell": ("cell", True), ".gen": ("gen", False), ".json": ("json", False)}
FILE_TYPES = [("CIF", "*.cif"), ("XYZ (extended)", "*.xyz"), ("VASP POSCAR", "*.vasp"), ("PDB", "*.pdb"),
              ("Materials Studio", "*.xsd"), ("CASTEP cell", "*.cell"), ("DFTB+ gen", "*.gen"), ("ASE JSON", "*.json")]


# ------------------------------------------------------------------------------------------------ unsaved changes
def unsaved(app) -> int:
    """How many changes made in the 3D view would be lost if the structure went away now."""
    ed = getattr(getattr(app, "viewer_3d", None), "editor", None)
    return len(ed.history()) if ed is not None and ed.changed else 0


def keep_edits(app, cancel: bool = True) -> bool:
    """Before a structure edited in the 3D view goes away: save it, drop the changes or stay. True: go on. Asks nothing when
    there is nothing to lose. ``cancel=False`` where staying is no choice any more (a finished job brings its structure)."""
    n = unsaved(app)
    if not n or getattr(app, "_keeping", False):
        return True
    view = app.viewer_3d
    ask = messagebox.askyesnocancel if cancel else messagebox.askyesno
    ans = ask(t("ba_keep_title"), t("ba_keep").format(name=view.structure_name or "?", n=n), parent=app.root, icon="warning")
    if ans is None:
        return False
    if ans:
        app._keeping = True
        try:
            out = view.edit_save()
        finally:
            app._keeping = False
        return bool(out) or not cancel
    view.editor = None                                        # dropped on purpose: not asked a second time
    atoms = getattr(app, "loaded_atoms", {}).get(app.active_structure_id)
    if atoms is not None:
        view.set_atoms(atoms, name=app.active_structure_id)
    return True


def save_notes(app) -> bool:
    """The notebook text, when it was changed since it was read or saved."""
    try:
        if app.notes_changed():
            app.save_notebook_note()
            return True
    except (OSError, tk.TclError):
        pass
    return False


# ------------------------------------------------------------------------------------------------ recent files
def recent(app, kind: str) -> list[dict]:
    """Recent "projects" or "structures" that still exist, newest first, without the open project."""
    here = str(Path(app.project.project_dir))
    out = []
    for it in app.recent.data.get(kind, []):
        p = str(it.get("path") or "")
        if p and Path(p).exists() and not (kind == "projects" and str(Path(p)) == here):
            out.append(it)
    return out


def _fill_recent(app, menu: tk.Menu, kind: str) -> None:
    menu.delete(0, "end")
    items = recent(app, kind)
    for it in items:
        p = Path(it["path"])
        name = str(it.get("name") or p.name) if kind == "projects" else p.name
        folder = str(p.parent)
        if len(folder) > 60:
            folder = folder[:22] + "…" + folder[-37:]
        menu.add_command(label=f"{name}    ({folder})", command=lambda q=str(p): open_recent(app, kind, q))
    if not items:
        menu.add_command(label=t("ba_none"), state="disabled")
        return
    menu.add_separator()
    menu.add_command(label=t("ba_clear"), command=lambda: clear_recent(app, kind))


def open_recent(app, kind: str, path: str) -> bool:
    if not Path(path).exists():
        app.status_var.set(t("ba_gone").format(p=path))
        return False
    if kind == "projects":
        if app._can_leave_project():
            app._switch_project(path)
            return True
        return False
    if not keep_edits(app):
        return False
    app.load_structure(path)
    return True


def clear_recent(app, kind: str) -> None:
    """Empties the list; the files stay where they are."""
    app.recent.data[kind] = [it for it in app.recent.data.get(kind, []) if kind == "projects"
                             and str(Path(str(it.get("path")))) == str(Path(app.project.project_dir))]
    app.recent.save()


def recent_menu(app, master: tk.Menu, kind: str) -> tk.Menu:
    m = tk.Menu(master, tearoff=0)
    m._recent = kind
    m.configure(postcommand=lambda: _fill_recent(app, m, kind))
    _fill_recent(app, m, kind)
    return m


# ------------------------------------------------------------------------------------------------ Save As
def write_structure(atoms, path) -> Path:
    """Writes ``atoms`` in the format its extension names (POSCAR and CONTCAR without one too). ValueError: the format needs a
    cell and there is none."""
    from ase.io import write

    p = Path(path)
    ext = p.suffix.lower()
    if p.name.upper().startswith(("POSCAR", "CONTCAR")) or ext == ".poscar":
        fmt, cell, ext = "vasp", True, "POSCAR"
    elif ext == ".extxyz":
        fmt, cell = "extxyz", False
    else:
        if ext not in FORMATS:
            p, ext = p.with_name(p.name + ".cif"), ".cif"
        fmt, cell = FORMATS[ext]
    if cell and atoms.cell.rank < 3:
        raise ValueError(t("ba_saveas_cell").format(ext=ext))
    tmp = p.with_name(f".{p.name}.part")                      # a failed write must not damage a file that is there
    try:
        if fmt == "cell":                                     # ASE would look for a CASTEP program first
            tmp.write_text(_castep_cell(atoms), encoding="utf-8")
        else:
            write(str(tmp), atoms, format=fmt)
        tmp.replace(p)
    finally:
        if tmp.exists():
            tmp.unlink()
    return p


def _castep_cell(atoms) -> str:
    rows = [f"  {v[0]:.10f}  {v[1]:.10f}  {v[2]:.10f}" for v in atoms.cell]
    pos = [f"{s:<3s}{p[0]:.10f}  {p[1]:.10f}  {p[2]:.10f}" for s, p in zip(atoms.get_chemical_symbols(), atoms.get_scaled_positions(wrap=False))]
    return "\n".join(["%BLOCK LATTICE_CART", "ANG", *rows, "%ENDBLOCK LATTICE_CART", "", "%BLOCK POSITIONS_FRAC", *pos, "%ENDBLOCK POSITIONS_FRAC", ""])


def save_as(app, sid: str | None = None, path: str | None = None):
    """Save Structure As: the structure as the 3D view shows it (with changes not saved yet), or a loaded one by its name."""
    active = sid is None or sid == app.active_structure_id
    edited = active and unsaved(app) > 0
    atoms = app.viewer_3d.editor.atoms if edited else app.loaded_atoms.get(sid or app.active_structure_id)
    if atoms is None:
        app.status_var.set(t("ba_saveas_none"))
        return None
    stem = re.sub(r"[^\w\-.()]+", "_", str(sid or app.active_structure_id)) + ("_edit" if edited else "")
    if path is None:
        folder = Path(app.project.project_dir) / "Structures"
        path = filedialog.asksaveasfilename(parent=app.root, title=t("ba_saveas_title"), initialdir=str(folder) if folder.exists() else None,
                                            initialfile=f"{stem}.cif", defaultextension=".cif", filetypes=[*FILE_TYPES, ("*", "*.*")])
    if not path:
        return None
    try:
        out = write_structure(atoms.copy(), path)
    except Exception as exc:                                  # an unwritable folder or a format that cannot hold this structure
        messagebox.showerror(t("ba_saveas_title"), str(exc) if isinstance(exc, ValueError) else t("ba_saveas_fail").format(e=exc),
                             parent=app.root)
        return None
    if edited:                                                # what is on the screen is now this file
        app._keeping = True
        try:
            app.load_structure(str(out))
        finally:
            app._keeping = False
    app.status_var.set(t("ba_saveas_done").format(p=out))
    return out


# ------------------------------------------------------------------------------------------------ place of the window
_GEO = re.compile(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$")


def parse_geometry(text: str):
    m = _GEO.match(str(text or ""))
    return tuple(int(v) for v in m.groups()) if m else None


def on_screen(root, geo) -> bool:
    """A place whose title bar can still be reached with the mouse: a second screen may be gone."""
    w, h, x, y = geo
    left, right, top = x + 40, x + w - 40, y + 4
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            u.MonitorFromRect.restype = ctypes.c_void_p
            r = wintypes.RECT(left, top, right, top + 24)
            return bool(u.MonitorFromRect(ctypes.byref(r), 0))
        except Exception:
            pass
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    return right > 80 and left < sw - 80 and -10 <= y < sh - 60


def restore_place(app) -> bool:
    """The size and place the main window had when it was closed, if that place is still on a screen."""
    from ui.workbench import layout
    data = layout.load(app.state_dir)
    geo = parse_geometry(data.get("window", ""))
    done = False
    if geo and on_screen(app.root, geo):
        w, h, x, y = geo
        w, h = max(820, w), max(600, h)
        if not sys.platform.startswith("win"):
            w, h = min(w, app.root.winfo_screenwidth()), min(h, app.root.winfo_screenheight())
        app.root.geometry(f"{w}x{h}+{x}+{y}")
        done = True
    if data.get("zoomed"):
        try:
            app.root.state("zoomed")
            done = True
        except tk.TclError:                                   # X11 has no such state
            pass
    return done


def remember_place(app) -> None:
    from ui.workbench import layout
    root = app.root
    try:
        state = str(root.state())
        if state == "zoomed":                                 # the size before it filled the screen stays as it was saved
            layout.save(app.state_dir, zoomed=True)
        elif state == "normal" and parse_geometry(root.geometry()) and root.winfo_width() > 1 and not getattr(root, "_before_full", None):
            layout.save(app.state_dir, window=root.geometry(), zoomed=False)
    except (tk.TclError, AttributeError):
        pass


# ------------------------------------------------------------------------------------------------ Project Explorer
def _inside(app, path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(app.project.project_dir).resolve())
        return True
    except (ValueError, OSError):
        return False


def used_by(app, path) -> str:
    """The queued or running job that reads this file ('' for none)."""
    p = Path(path)
    for j in app.jobs:
        if j.get("status") in ("Queued", "Running"):
            text = str((j.get("spec") or {}))
            if str(p) in text or repr(str(p))[1:-1] in text or p.as_posix() in text:
                return str(j.get("id"))
    return ""


def to_trash(app, path) -> Path:
    """Moves a file or folder of the project to <project>/Trash under a free name."""
    src = Path(path)
    box = Path(app.project.project_dir) / TRASH
    box.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest, k = box / f"{stamp}_{src.name}", 1
    while dest.exists():
        k += 1
        dest = box / f"{stamp}_{k}_{src.name}"
    shutil.move(str(src), str(dest))
    return dest


def _size_text(folder: Path) -> str:
    n = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
    return f"{n / 1024:.0f} kB" if n < 1024 ** 2 else (f"{n / 1024 ** 2:.1f} MB" if n < 1024 ** 3 else f"{n / 1024 ** 3:.2f} GB")


class ExplorerMenu:
    """Right click, F2 and Delete in the Project Explorer."""

    def __init__(self, app) -> None:
        self.app, self.tree = app, app.tree
        self.menu = tk.Menu(self.tree, tearoff=0)
        for seq in ("<Button-3>", "<Button-2>") if sys.platform == "darwin" else ("<Button-3>",):
            self.tree.bind(seq, self._popup)
        for seq in ("<Key-App>", "<Shift-F10>", "<Key-Menu>"):           # the menu key of the keyboard
            try:
                self.tree.bind(seq, self._popup_key)
            except tk.TclError:                                          # a key this system does not know
                pass
        self.tree.bind("<F2>", lambda _e: self._do("rename"))
        self.tree.bind("<Delete>", lambda _e: self._do("trash"))

    def item(self) -> tuple[str, str]:
        sel = self.tree.selection()
        vals = self.tree.item(sel[0], "values") if sel else ()
        return (str(vals[0]), str(vals[1])) if len(vals) >= 2 else ("", "")

    def path(self, kind: str, item: str) -> Path | None:
        if kind == "Structure":
            p = str(self.app.structures.get(item, {}).get("path") or "")
            return Path(p) if p else None
        if kind == "Job":
            return self.app._run_dir(item)
        if kind in ("JobFile", "JobDir"):
            return Path(item)
        if kind == "Project":
            return Path(self.app.project.project_dir)
        return None

    def entries(self, kind: str, item: str) -> list:
        """(action, text key, possible now); None for a line between groups."""
        p = self.path(kind, item)
        there = p is not None and p.exists()
        if kind == "Structure":
            mine = there and _inside(self.app, p)
            return [("saveas", "ba_x_saveas", item in self.app.loaded_atoms), ("folder", "ba_x_folder", there), ("path", "ba_x_path", p is not None),
                    None, ("rename", "ba_x_rename", mine), ("drop", "ba_x_drop", True), ("trash", "ba_x_trash", mine)]
        if kind == "Job":
            return [("results", "ba_x_results", (p / "results.json").exists()), ("folder", "ba_x_folder", there), ("path", "ba_x_path", there),
                    None, ("trash", "ba_x_trash", there)]
        if kind in ("JobFile", "JobDir"):
            return [*([("open", "ba_x_open", there)] if kind == "JobFile" else []), ("folder", "ba_x_folder", there), ("path", "ba_x_path", there)]
        if kind == "Project":
            return [("folder", "ba_x_folder", there), ("path", "ba_x_path", there),
                    ("opentrash", "ba_x_opentrash", (Path(self.app.project.project_dir) / TRASH).is_dir())]
        return []

    def fill(self) -> int:
        self.menu.delete(0, "end")
        kind, item = self.item()
        rows = self.entries(kind, item)
        for r in rows:
            if r is None:
                self.menu.add_separator()
            else:
                key = {"rename": "F2", "trash": "Del"}.get(r[0], "")
                self.menu.add_command(label=t(r[1]), accelerator=key, state="normal" if r[2] else "disabled",
                                      command=lambda a=r[0]: self._do(a))
        return len(rows)

    def _popup(self, event) -> str:
        node = self.tree.identify_row(event.y)
        if node:
            if node not in self.tree.selection():
                self.tree.selection_set(node)
            self.tree.focus(node)
            self.tree.focus_set()
            if self.fill():
                self._post(event.x_root, event.y_root)
        return "break"

    def _popup_key(self, _event) -> str:
        sel = self.tree.selection()
        box = self.tree.bbox(sel[0]) if sel else ""
        if box and self.fill():
            self._post(self.tree.winfo_rootx() + box[0] + 20, self.tree.winfo_rooty() + box[1] + box[3])
        return "break"

    def _post(self, x: int, y: int) -> None:
        try:
            self.menu.tk_popup(x, y)
        finally:
            self.menu.grab_release()

    def _do(self, action: str) -> str:
        kind, item = self.item()
        row = next((r for r in self.entries(kind, item) if r and r[0] == action), None)
        if row is not None:
            if row[2]:
                getattr(self, "do_" + action)(kind, item)
            elif kind == "Structure" and action in ("rename", "trash"):
                self.app.status_var.set(t("ba_outside"))
        return "break"

    # ---------------------------------------------------------------------------------------- what the entries do
    def do_saveas(self, _kind, item):
        return save_as(self.app, item)

    def do_results(self, _kind, item):
        return self.app.open_job_results(str(self.app._run_dir(item)))

    def do_open(self, _kind, item):
        return self.app.open_file_window(item)

    def do_folder(self, kind, item) -> None:
        from ui.workbench.job_files import _open_path
        p = self.path(kind, item)
        _open_path(p if p.is_dir() else p.parent)

    def do_opentrash(self, _kind, _item) -> None:
        from ui.workbench.job_files import _open_path
        _open_path(Path(self.app.project.project_dir) / TRASH)

    def do_path(self, kind, item) -> None:
        from ui import clipboard
        p = str(self.path(kind, item))
        clipboard.put(self.tree, p)
        self.app.status_var.set(t("ba_path_done").format(p=p))

    def _busy(self, path) -> bool:
        j = used_by(self.app, path)
        if j:
            messagebox.showinfo(t("ba_tr_title"), t("ba_in_use").format(j=j), parent=self.app.root)
        return bool(j)

    def _drop_edits(self, item: str) -> bool:
        return item != self.app.active_structure_id or keep_edits(self.app)

    def do_rename(self, _kind, item, name: str | None = None) -> str:
        app = self.app
        p = self.path("Structure", item)
        if self._busy(p) or not self._drop_edits(item):
            return ""
        if name is None:
            name = simpledialog.askstring(t("ba_rn_title"), t("ba_rn_ask"), initialvalue=item, parent=app.root)
        name = str(name or "").strip()
        if not name or name == item:
            return ""
        if re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or name.strip(". ") == "" or name.endswith(".") or name.split(".")[0].upper() in (
                "CON", "PRN", "AUX", "NUL", *(f"{d}{i}" for d in ("COM", "LPT") for i in range(1, 10))):
            messagebox.showwarning(t("ba_rn_title"), t("ba_rn_bad"), parent=app.root)
            return ""
        new = p.with_name(name + p.suffix)
        if name in app.structures or (new.exists() and new.name.lower() != p.name.lower()):
            messagebox.showwarning(t("ba_rn_title"), t("ba_rn_exists").format(n=name), parent=app.root)
            return ""
        try:
            p.rename(new)
        except OSError as exc:
            messagebox.showerror(t("ba_rn_title"), t("ba_tr_fail").format(e=exc), parent=app.root)
            return ""
        sid = new.stem                                        # as load_structure names it ("a.b" keeps its point)
        order = list(app.structures.items())
        app.structures.clear()
        for k, info in order:                                 # the same place in the list
            app.structures[sid if k == item else k] = {**info, "file": new.name, "path": str(new)} if k == item else info
        if item in app.loaded_atoms:
            app.loaded_atoms[sid] = app.loaded_atoms.pop(item)
        for it in app.recent.data.get("structures", []):
            if str(it.get("path")) == str(p):
                it.update(name=sid, path=str(new))
        app.recent.save()
        if app.active_structure_id == item:
            app.active_structure_id = app.selected_id = sid
            if sid in app.loaded_atoms:
                app.viewer_3d.set_atoms(app.loaded_atoms[sid], name=sid)
            app.compute_panel.set_structure(sid, str(new))
        self._refresh()
        app.status_var.set(t("ba_rn_done").format(n=new.name))
        return sid

    def do_drop(self, _kind, item) -> bool:
        """Off the list; the file stays."""
        app = self.app
        if not self._drop_edits(item):
            return False
        app.structures.pop(item, None)
        app.loaded_atoms.pop(item, None)
        if app.active_structure_id == item:
            rest = next(reversed(app.structures), None)
            if rest is not None:
                app.active_structure_id, app.selected_kind, app.selected_id = rest, "Structure", rest
                if rest in app.loaded_atoms:
                    app.viewer_3d.set_atoms(app.loaded_atoms[rest], name=rest)
                app.compute_panel.set_structure(rest, str(app.structures[rest].get("path", "")))
            else:
                app.active_structure_id = app.selected_id = ""
                app.viewer_3d.clear_structure()
                app.compute_panel.set_structure("", "")
        self._refresh()
        return True

    def do_trash(self, kind, item, ask: bool = True) -> Path | None:
        app = self.app
        p = self.path(kind, item)
        if kind == "Job":
            job = next((j for j in app.jobs if str(j.get("id")) == item), None)
            if job is not None and job.get("status") in ("Running", "Queued"):
                messagebox.showinfo(t("ba_tr_title"), t("ba_job_live"), parent=app.root)
                return None
            text = t("ba_tr_job").format(n=item, s=_size_text(p))
        else:
            job = None
            text = t("ba_tr_structure").format(n=item)
        if self._busy(p):
            return None
        if ask and not messagebox.askyesno(t("ba_tr_title"), text, parent=app.root, icon="warning", default="no"):
            return None
        if kind == "Structure" and item == app.active_structure_id and unsaved(app):
            if not keep_edits(app):
                return None
        try:
            dest = to_trash(app, p)
        except (OSError, shutil.Error) as exc:                # Windows: a file of it is open somewhere
            messagebox.showerror(t("ba_tr_title"), t("ba_tr_fail").format(e=exc), parent=app.root)
            return None
        if kind == "Structure":
            self.do_drop(kind, item)
        else:
            if job is not None:
                app.jobs.remove(job)
                app._save_job_state()
            app._open_job_nodes.discard(item)
            self._refresh()
        app.status_var.set(t("ba_tr_done").format(n=dest.name))
        return dest

    def _refresh(self) -> None:
        self.app._refresh_explorer()
        self.app._refresh_overview_tab()
        self.app._refresh_inspector_panel()
        self.app._fill_jobs_panel()
        self.app._refresh_guide()
