"""Job folders, properties and the jobs panel (plan stage 24).

Every calculation writes into ``<project>/Runs/<job id>/`` (results.json, summary.md, one folder per step with its
structures, logs, tables and plots). This module shows those folders in the Project Explorer, opens a file in a
child window by its kind (text, picture, structure in a 3D view), lists the properties of whatever is selected, and
draws the jobs table at the bottom of the Workbench.

The functions at the top need no display (tests/test_job_files.py); the widgets below them import tkinter only.
"""
from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path
from typing import Any, Callable

from services.i18n import i18n

t = i18n.t

STRUCTURE_EXT = {".cif", ".xyz", ".extxyz", ".vasp", ".poscar", ".traj", ".pdb", ".xsd", ".car", ".res", ".gen"}
STRUCTURE_NAMES = {"POSCAR", "CONTCAR"}
IMAGE_EXT = {".png", ".gif", ".jpg", ".jpeg"}
TEXT_EXT = {".log", ".txt", ".md", ".json", ".csv", ".dat", ".out", ".in", ".param", ".cell", ".svg", ".tsv", ".yaml",
            ".yml", ".cfg", ".ini", ".castep", ".pwi", ".pwo"}
HIDDEN = {"__pycache__", ".git", ".DS_Store"}
MAX_TEXT_BYTES = 2_000_000          # bigger text files open with their first 2 MB


def file_kind(path: str | os.PathLike) -> str:
    """'folder', 'structure', 'image', 'text' or 'other' (by extension or name)."""
    p = Path(path)
    if p.is_dir():
        return "folder"
    if p.name.upper() in STRUCTURE_NAMES or p.suffix.lower() in STRUCTURE_EXT:
        return "structure"
    if p.suffix.lower() in IMAGE_EXT:
        return "image"
    if p.suffix.lower() in TEXT_EXT:
        return "text"
    return "other"


def list_dir(path: str | os.PathLike) -> list[Path]:
    """The entries of a job folder to show: folders first, then files, by name; hidden and cache entries left out."""
    try:
        items = [c for c in Path(path).iterdir() if c.name not in HIDDEN and not c.name.startswith(".")]
    except OSError:
        return []
    return sorted(items, key=lambda c: (not c.is_dir(), c.name.lower()))


def job_number(job_id: str) -> int:
    """JOB_OPT_007 -> 7 (0 when there is no number)."""
    tail = str(job_id).rsplit("_", 1)[-1]
    return int(tail) if tail.isdigit() else 0


def _calc_names(spec: dict) -> list[str]:
    names = []
    for st in spec.get("steps") or []:
        sid = st.get("id") if isinstance(st, dict) else str(st)
        if not sid:
            continue
        key = f"calc_{sid}"
        name = t(key)
        names.append(name if name != key else str(sid))
    if not names and spec.get("workflow") and spec.get("workflow") != "Workflow":
        names.append(str(spec["workflow"]))
    return names


STATUS_ICON = {"completed": "✓", "failed": "✗", "running": "▶", "queued": "⏳", "stopped": "■", "interrupted": "⏸"}


def status_text(status: str) -> str:
    """A job status in the interface language: 'Completed' → 'Tamamlandı'; 'Completed (with failures)' kept apart."""
    st = str(status or "").strip()
    if not st:
        return ""
    if "with failures" in st:
        return t("jf_st_partial")
    key = f"jf_st_{st.split(' ')[0].lower()}"
    txt = t(key)
    return st if txt == key else txt


def job_description(job: dict, short: bool = False) -> str:
    """'001 MACE-MP medium · Geometry optimisation + Equation of state' for a job of the Workbench (``short``: only the
    first calculation and how many more, for the narrow Project Explorer)."""
    spec = job.get("spec") or {}
    model = str(spec.get("model_name") or spec.get("model_variant") or job.get("model") or "").strip()
    calcs = _calc_names(spec)
    keep = 1 if short else 2
    what = " + ".join(calcs[:keep]) + (f" (+{len(calcs) - keep})" if len(calcs) > keep else "")
    num = job_number(str(job.get("id", "")))
    head = f"{num:03d}" if num else str(job.get("id", ""))
    return " · ".join(x for x in (f"{head} {model}".strip(), what) if x)


def read_results(run_dir: str | os.PathLike) -> dict:
    try:
        return json.loads((Path(run_dir) / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def disk_jobs(project_dir: str | os.PathLike, known: set[str]) -> list[dict]:
    """Job folders in <project>/Runs that the open Workbench does not list (earlier sessions), newest first."""
    runs = Path(project_dir) / "Runs"
    out = []
    for d in list_dir(runs):
        if not d.is_dir() or d.name in known:
            continue
        res = read_results(d)
        status = "Completed" if res else "Unknown"
        if res and (res.get("counts") or {}).get("failed"):
            status = "Completed (with failures)" if (res.get("counts") or {}).get("ok") else "Failed"
        spec = {"model_name": res.get("model_variant") or res.get("model_family") or "",
                "model_family": res.get("model_family"),
                "steps": [{"id": s.get("id")} for s in ((res.get("structures") or [{}])[0].get("steps") or [])]}
        out.append({"id": d.name, "status": status, "spec": spec, "model": res.get("model_family", ""),
                    "started": d.stat().st_mtime, "from_disk": True})
    return sorted(out, key=lambda j: -j["started"])


def _fmt_time(sec: float | None) -> str:
    if sec is None:
        return "–"
    sec = int(round(sec))
    return f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


def _fmt_num(v: Any, unit: str = "", digits: int = 6) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if math.isnan(x):
        return "–"
    return f"{x:.{digits}g} {unit}".strip()


def job_properties(job: dict, run_dir: str | os.PathLike | None) -> list[tuple[str, str]]:
    """What the Properties pane shows for a job: model, calculations, settings, time, status and the final energy."""
    spec = job.get("spec") or {}
    rows: list[tuple[str, str]] = [
        (t("jf_p_desc"), job_description(job)),
        (t("jf_p_id"), str(job.get("id", ""))),
        (t("jf_p_status"), status_text(str(job.get("status", ""))) or "–"),
        (t("jf_p_model"), str(spec.get("model_name") or spec.get("model_variant") or job.get("model") or "–")),
        (t("jf_p_family"), str(spec.get("model_family") or job.get("model") or "–")),
        (t("jf_p_calcs"), ", ".join(_calc_names(spec)) or "–"),
    ]
    if spec.get("device"):
        rows.append((t("jf_p_device"), f"{spec.get('device')} / {spec.get('precision', '')}".strip(" /")))
    if spec.get("d3_dispersion") not in (None, ""):
        rows.append(("D3", str(spec.get("d3_dispersion"))))
    for st in spec.get("steps") or []:
        prm = (st.get("params") or {}) if isinstance(st, dict) else {}
        if "fmax" in prm:
            rows.append((t("jf_p_fmax"), f"{prm['fmax']} eV/Å"))
            break
    res = read_results(run_dir) if run_dir else {}
    if res:
        rows.append((t("jf_p_time"), _fmt_time(res.get("time_s"))))
        c = res.get("counts") or {}
        rows.append((t("jf_p_steps"), f"{c.get('ok', 0)} ok · {c.get('failed', 0)} ✗ · {c.get('skipped', 0)} –"))
        energy = None
        for s in res.get("structures") or []:
            for r in s.get("steps") or []:
                rr = r.get("results") or {}
                for key in ("final_energy_ev", "energy_ev", "e0_ev"):
                    if rr.get(key) is not None:
                        energy = rr[key]
        if energy is not None:
            rows.append((t("jf_p_energy"), _fmt_num(energy, "eV", 10)))
    elif job.get("elapsed"):
        rows.append((t("jf_p_time"), str(job.get("elapsed"))))
    if job.get("started"):
        rows.append((t("jf_p_start"), time.strftime("%d.%m.%Y %H:%M", time.localtime(float(job["started"])))))
    if run_dir:
        rows.append((t("jf_p_folder"), str(run_dir)))
    return rows


def structure_properties(atoms) -> list[tuple[str, str]]:
    """Atoms, formula, cell lengths and angles, volume and density of an ASE Atoms object."""
    rows = [(t("jf_p_formula"), atoms.get_chemical_formula()), (t("jf_p_atoms"), str(len(atoms)))]
    try:
        if atoms.cell.volume > 1e-6:
            a, b, c, al, be, ga = atoms.cell.cellpar()
            vol = float(atoms.get_volume())
            mass = float(sum(atoms.get_masses()))
            rows += [(t("jf_p_cell"), f"{a:.4f}  {b:.4f}  {c:.4f} Å"),
                     (t("jf_p_angles"), f"{al:.2f}  {be:.2f}  {ga:.2f}°"),
                     (t("jf_p_volume"), f"{vol:.3f} Å³"),
                     (t("jf_p_density"), f"{mass / vol * 1.66053906660:.4f} g/cm³")]
        rows.append(("PBC", " ".join("T" if x else "F" for x in atoms.pbc)))
    except Exception:
        pass
    return rows


def file_properties(path: str | os.PathLike) -> list[tuple[str, str]]:
    p = Path(path)
    rows = [(t("jf_p_name"), p.name), (t("jf_p_kind"), t(f"jf_kind_{file_kind(p)}"))]
    try:
        stt = p.stat()
        if p.is_file():
            size = stt.st_size
            rows.append((t("jf_p_size"), f"{size / 1024:.1f} kB" if size < 1024 ** 2 else f"{size / 1024 ** 2:.2f} MB"))
        rows.append((t("jf_p_modified"), time.strftime("%d.%m.%Y %H:%M", time.localtime(stt.st_mtime))))
    except OSError:
        pass
    rows.append((t("jf_p_folder"), str(p.parent)))
    return rows


def read_structure(path: str | os.PathLike):
    """The structure in a file (the last frame of a trajectory), or None."""
    try:
        from ase.io import read
    except ImportError:
        return None
    try:
        a = read(str(path), index=-1)
        return a[-1] if isinstance(a, list) else a
    except Exception:
        return None


def filter_rows(rows: list[tuple[str, str]], query: str) -> list[tuple[str, str]]:
    q = (query or "").strip().lower()
    return [r for r in rows if not q or q in r[0].lower() or q in str(r[1]).lower()]


# ======================================================================================================= widgets
def _tk():
    import tkinter as tk
    from tkinter import ttk
    return tk, ttk


class PropertiesPane:
    """Below the Project Explorer: a filter box and a two-column table (property, value) for the selected node."""

    def __init__(self, master, pal: dict) -> None:
        tk, ttk = _tk()
        self.frame = ttk.Labelframe(master, text=t("jf_props"), padding=6)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)
        self.filter_var = tk.StringVar()
        top = ttk.Frame(self.frame)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        top.columnconfigure(1, weight=1)
        self.filter_lbl = ttk.Label(top, text=t("jf_filter"))
        self.filter_lbl.grid(row=0, column=0, padx=(0, 4))
        ttk.Entry(top, textvariable=self.filter_var).grid(row=0, column=1, sticky="ew")
        self.table = ttk.Treeview(self.frame, columns=("k", "v"), show="headings", height=5)
        self.table.heading("k", text=t("jf_col_prop"))
        self.table.heading("v", text=t("jf_col_value"))
        self.table.column("k", width=96, stretch=False)
        self.table.column("v", width=150, stretch=True)
        ys = ttk.Scrollbar(self.frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=ys.set)
        self.table.grid(row=1, column=0, sticky="nsew")
        ys.grid(row=1, column=1, sticky="ns")
        # the whole value of the row under the mouse (or the selected row), wrapped: long paths and formulas stay readable
        self.detail = ttk.Label(self.frame, text="", style="Muted.TLabel", justify="left", anchor="w")
        self.detail.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.frame.bind("<Configure>", lambda e: self.detail.configure(wraplength=max(120, e.width - 16)), add="+")
        self.rows: list[tuple[str, str]] = []
        self.filter_var.trace_add("write", lambda *_a: self._fill())
        self.table.bind("<Control-c>", lambda _e: self.copy())
        self.table.bind("<<TreeviewSelect>>", lambda _e: self._show_detail(self.table.focus()), add="+")
        self.table.bind("<Motion>", lambda e: self._show_detail(self.table.identify_row(e.y) or self.table.focus()), add="+")
        self.table.bind("<Leave>", lambda _e: self._show_detail(self.table.focus()), add="+")
        try:
            from ui.widgets import EmptyHint
            self._hint = EmptyHint(self.table, lambda: t("jf_props_empty"))
        except Exception:
            pass

    def show(self, rows: list[tuple[str, str]]) -> None:
        self.rows = list(rows)
        self._fill()

    def _fill(self) -> None:
        self.table.delete(*self.table.get_children())
        for k, v in filter_rows(self.rows, self.filter_var.get()):
            self.table.insert("", "end", values=(k, v))
        self._show_detail("")

    def _show_detail(self, iid: str) -> None:
        text = ""
        if iid and self.table.exists(iid):
            k, v = (list(self.table.item(iid, "values")) + ["", ""])[:2]
            text = f"{k}: {v}"
        self.detail.configure(text=text)

    def copy(self) -> str:
        text = "\n".join(f"{k}\t{v}" for k, v in filter_rows(self.rows, self.filter_var.get()))
        try:
            self.table.clipboard_clear()
            self.table.clipboard_append(text)
        except Exception:
            pass
        return text

    def retranslate(self) -> None:
        self.frame.configure(text=t("jf_props"))
        self.filter_lbl.configure(text=t("jf_filter"))
        self.table.heading("k", text=t("jf_col_prop"))
        self.table.heading("v", text=t("jf_col_value"))


JOB_COLS = ("desc", "id", "model", "status", "progress", "start", "folder")


class JobsPanel:
    """The jobs table at the bottom of the Workbench: one row per job with a right-click menu (stop, open folder,
    run again, show files). ``actions`` maps 'stop', 'open_folder', 'rerun', 'show' to callables taking a job id."""

    def __init__(self, master, pal: dict, actions: dict[str, Callable[[str], Any]]) -> None:
        tk, ttk = _tk()
        self.actions = actions
        self.frame = ttk.Frame(master)
        self.frame.columnconfigure(0, weight=1)
        self.table = ttk.Treeview(self.frame, columns=JOB_COLS, show="headings", height=4, selectmode="browse")
        widths = {"desc": 260, "id": 110, "model": 130, "status": 110, "progress": 70, "start": 110, "folder": 220}
        for c in JOB_COLS:
            self.table.heading(c, text=t(f"jf_col_{c}"))
            self.table.column(c, width=widths[c], stretch=c in ("desc", "folder"), anchor="w")
        ys = ttk.Scrollbar(self.frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=ys.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        for st, key in (("Completed", "ok"), ("Failed", "err"), ("Running", "accent"), ("Queued", "muted"), ("Stopped", "warn"),
                        ("Skipped", "warn"), ("Interrupted", "warn")):
            self.table.tag_configure(f"st_{st}", foreground=pal.get(key, "#000000"))
        self.table.bind("<Button-3>", self._menu)
        self.table.bind("<Button-2>", self._menu)
        self.table.bind("<Double-1>", lambda e: self._act("show", self.table.identify_row(e.y)))
        self.menu = tk.Menu(self.table, tearoff=0)
        try:
            from ui.widgets import EmptyHint
            self._hint = EmptyHint(self.table, lambda: t("jf_jobs_empty"))
        except Exception:
            pass

    def row_values(self, j: dict, run_dir_of: Callable[[str], Path]) -> tuple:
        jid = str(j.get("id", ""))
        st = str(j.get("status", ""))
        prog = j.get("progress")
        prog_s = "–" if prog in (None, "") else f"{int(prog)} %"
        start = j.get("started")
        start_s = time.strftime("%d.%m %H:%M", time.localtime(float(start))) if start else "–"
        folder = run_dir_of(jid)
        return (job_description(j), jid, str((j.get("spec") or {}).get("model_name") or j.get("model") or ""),
                status_text(st), prog_s, start_s, str(folder) if folder.exists() else "–")

    def fill(self, jobs: list[dict], run_dir_of: Callable[[str], Path]) -> None:
        """Rows for ``jobs``; rows already there are updated in place (the table is refreshed twice a second while a
        job runs, so the selection, the scroll position and an open menu stay put)."""
        ids = [str(j.get("id", "")) for j in jobs]
        cur = list(self.table.get_children())
        same = [str(self.table.item(i, "values")[1]) for i in cur] == ids
        if not same:
            sel = self.table.selection()
            keep = self.table.item(sel[0], "values")[1] if sel else None
            self.table.delete(*cur)
            cur = []
        for n, j in enumerate(jobs):
            vals = self.row_values(j, run_dir_of)
            tag = (f"st_{str(j.get('status', '')).split(' ')[0]}",)
            if same:
                if tuple(self.table.item(cur[n], "values")) != tuple(str(v) for v in vals):
                    self.table.item(cur[n], values=vals, tags=tag)
            else:
                iid = self.table.insert("", "end", values=vals, tags=tag)
                if vals[1] == keep:
                    self.table.selection_set(iid)

    def _menu(self, event) -> None:
        row = self.table.identify_row(event.y)
        if not row:
            return
        self.table.selection_set(row)
        vals = self.table.item(row, "values")
        status = str(vals[3])
        m = self.menu
        m.delete(0, "end")
        jid = str(vals[1])
        m.add_command(label=t("jf_m_show"), command=lambda: self._act("show", row))
        m.add_command(label=t("jf_m_folder"), command=lambda: self._act("open_folder", row))
        has = self.actions.get("has_results")
        if has is not None:
            m.add_command(label=t("jf_m_methods"), command=lambda: self._act("methods", row),
                          state="normal" if has(jid) else "disabled")
        m.add_separator()
        m.add_command(label=t("jf_m_stop"), command=lambda: self._act("stop", row),
                      state="normal" if status in (t("jf_st_running"), t("jf_st_queued")) else "disabled")
        can = self.actions.get("can_resume")
        if can is not None and can(jid):
            m.add_command(label=t("jf_m_resume"), command=lambda: self._act("resume", row))
        m.add_command(label=t("jf_m_rerun"), command=lambda: self._act("rerun", row),
                      state="disabled" if status == t("jf_st_running") else "normal")
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()
        return None

    def _act(self, key: str, row: str) -> None:
        if not row:
            return
        jid = str(self.table.item(row, "values")[1])
        fn = self.actions.get(key)
        if fn is not None:
            fn(jid)

    def retranslate(self) -> None:
        for c in JOB_COLS:
            self.table.heading(c, text=t(f"jf_col_{c}"))


class FileWindow:
    """A child window for one file of a job: text (read-only, searchable with Ctrl+F later), picture (fitted to the
    window) or structure (the 3D view). ``toplevel`` is the window; it goes into the Workbench's window list so
    Window → Cascade / Tile arranges it."""

    def __init__(self, app, path: str | os.PathLike) -> None:
        tk, ttk = _tk()
        self.app, self.path = app, Path(path)
        self.kind = file_kind(self.path)
        p = app._T
        win = tk.Toplevel(app.root)
        self.toplevel = win
        job = self.path.parent.name if self.path.parent.parent.name == "Runs" else self.path.parent.parent.name
        win.title(f"{self.path.name} [{job}]")
        win.configure(bg=p["bg"])
        win.minsize(320, 200)
        win.bind("<Escape>", lambda _e: win.destroy())
        head = tk.Frame(win, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1, padx=10, pady=6)
        head.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(head, text=self.path.name, font=("TkDefaultFont", 10, "bold"), bg=p["surface"], fg=p["ink"],
                 anchor="w").pack(side="left")
        tk.Label(head, text=t(f"jf_kind_{self.kind}"), bg=p["surface"], fg=p["muted"]).pack(side="left", padx=8)
        ttk.Button(head, text=t("jf_open_folder"), command=lambda: _open_path(self.path.parent)).pack(side="right")
        # one click fills the work area (to look at the atoms in a structure, say); the next click goes back
        from ui.workbench.child_windows import add_fill_button
        self.fill_button = add_fill_button(win, head, app.child_windows.area)
        self.fill_button.pack(side="right", padx=(0, 6))
        body = tk.Frame(win, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1)
        body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.body = body
        if self.kind == "image":
            self._image(body, p)
        elif self.kind == "structure":
            self._structure(body, p)
        else:
            self._text(body, p)

    def _text(self, body, p) -> None:
        tk, ttk = _tk()
        mono = ("Consolas", 9) if os.name == "nt" else ("DejaVu Sans Mono", 9)
        self.text = tk.Text(body, wrap="none", font=mono, relief="flat", bg=p["surface"], fg=p["ink"], padx=8, pady=6,
                            insertbackground=p["ink"], width=90, height=24)
        ys = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(body, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)
        try:
            raw = self.path.read_bytes()[:MAX_TEXT_BYTES]
            txt = raw.decode("utf-8", errors="replace")
            if self.path.suffix.lower() == ".json":
                try:
                    txt = json.dumps(json.loads(txt), indent=1, ensure_ascii=False)
                except ValueError:
                    pass
            txt = "".join(ch for ch in txt if ord(ch) <= 0xFFFF)       # Tk 8.6 text widgets and emoji do not mix
        except OSError as exc:
            txt = str(exc)
        self.text.insert("1.0", txt)
        self.text.bind("<Key>", lambda e: None if (e.state & 0x4) else "break")     # read-only, Ctrl+C copies

    def _image(self, body, p) -> None:
        tk, _ttk = _tk()
        self.canvas = tk.Canvas(body, bg=p["surface"], highlightthickness=0, width=640, height=460)
        self.canvas.pack(fill="both", expand=True)
        self._img_src = None
        try:
            from PIL import Image
            self._img_src = Image.open(self.path)
            self._img_src.load()
        except Exception as exc:
            self.canvas.create_text(20, 20, anchor="nw", text=str(exc), fill=p["ink"])
            return
        self.canvas.bind("<Configure>", lambda _e: self._fit_image())

    def _fit_image(self) -> None:
        try:
            from PIL import ImageTk
        except ImportError:
            return
        w, h = max(10, self.canvas.winfo_width()), max(10, self.canvas.winfo_height())
        im = self._img_src.copy()
        im.thumbnail((w - 10, h - 10))
        self._photo = ImageTk.PhotoImage(im)
        self.canvas.delete("all")
        self.canvas.create_image(w // 2, h // 2, image=self._photo)

    def _structure(self, body, p) -> None:
        tk, _ttk = _tk()
        atoms = read_structure(self.path)
        if atoms is None:
            tk.Label(body, text=t("jf_cannot_read"), bg=p["surface"], fg=p["err"]).pack(padx=20, pady=20)
            return
        from ui.viewer.structure_3d_canvas import Structure3DViewer
        self.viewer = Structure3DViewer(body)
        self.viewer.pack(fill="both", expand=True)
        self.viewer.set_atoms(atoms, name=self.path.stem)


def _open_path(path: Path) -> None:
    """Open a folder or file with the system (Explorer on Windows)."""
    try:
        from core import platform_utils as pu
        pu.open_path(path)
        return
    except Exception:
        pass
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass
