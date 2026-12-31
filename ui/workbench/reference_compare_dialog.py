"""Workbench window: one reference structure (VASP / Quantum ESPRESSO / any structure file) against the results of
several models, in one report (plan stage 27).

The numbers come from ``core.reports.reference_compare`` (which uses the same comparison as the two-structure geometry
report). The window lists the final structures of the project's finished jobs, ticks the ones with the reference's
atom count, and writes Markdown + CSV + a picture into Reports/reference_compare_<date>/.
"""
from __future__ import annotations

import json
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from services.i18n.decimals import shown
from services.i18n import i18n
from services.i18n.i18n import t
from ui.skin import row_mark
from ui.textsize import fit_table, px

REF_TYPES = [("VASP / Quantum ESPRESSO / structure",
              "OUTCAR* CONTCAR* POSCAR* vasprun*.xml *.xml *.out *.pwo *.cif *.vasp *.xyz *.extxyz *.traj"),
             ("All files", "*.*")]
MODEL_TYPES = [("Structure files", "*.cif *.vasp *.xyz *.extxyz *.traj CONTCAR* POSCAR*"), ("All files", "*.*")]
LAST_FILE = ".last_reference.json"


def _lang() -> str:
    return i18n.get_language() if i18n.get_language() in ("tr", "en") else "en"


class ReferenceCompareDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, project_dir, ref_path: str = "", app=None) -> None:
        super().__init__(master)
        self.app = app
        self.title(t("rc_title"))
        self.transient(master.winfo_toplevel())
        self.project_dir = Path(project_dir)
        self.reports = self.project_dir / "Reports"
        self.ref_var = tk.StringVar(value=ref_path or self._last_reference())
        self.ref_info = tk.StringVar(value="")
        self.cutoff_var = tk.StringVar(value="1.25")
        self.status_var = tk.StringVar(value="")
        self.ref_atoms = None
        self.rows: list[dict] = []
        self.saved: dict | None = None
        self.items: dict[str, dict] = {}         # tree iid -> candidate (label, path, natoms, use)
        self._build()
        self.geometry("980x660")
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass
        self._fill_candidates()
        from ui import dnd                   # stage 28: files dropped on the reference box / on the window
        dnd.register(self, self.on_drop)
        dnd.register(self.ref_entry, self.drop_reference)
        if self.ref_var.get():
            self.after(50, self.read_reference)

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        from ui.widgets import FlowFrame, PathEntry, ScrollFrame
        sf = ScrollFrame(self, padding=12)
        sf.pack(fill="both", expand=True)
        frm = sf.body
        frm.columnconfigure(1, weight=1)
        intro = ttk.Label(frm, text=t("rc_intro"), justify="left")
        intro.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        frm.bind("<Configure>", lambda e: intro.configure(wraplength=max(300, e.width - 30)), add="+")
        ttk.Label(frm, text=t("rc_ref")).grid(row=1, column=0, sticky="w")
        self.ref_entry = PathEntry(frm, textvariable=self.ref_var)
        self.ref_entry.grid(row=1, column=1, sticky="ew", padx=6)
        ttk.Button(frm, text=t("gc_browse"), command=self.browse_reference).grid(row=1, column=2, sticky="e")
        ttk.Label(frm, textvariable=self.ref_info, style="Muted.TLabel").grid(row=2, column=1, columnspan=2, sticky="w", pady=(2, 8))

        box = ttk.Labelframe(frm, text=t("rc_models"), padding=6)
        box.grid(row=3, column=0, columnspan=3, sticky="nsew")
        box.columnconfigure(0, weight=1)
        cols = ("model", "job", "structure", "atoms")
        self.tree = ttk.Treeview(box, columns=cols, show="tree headings", height=7, selectmode="browse")
        self.tree.heading("#0", text=t("rc_col_use"))
        self.tree.column("#0", width=px(80), minwidth=60, stretch=False)
        widths = {"model": 260, "job": 120, "structure": 200, "atoms": 70}
        for c in cols:
            self.tree.heading(c, text=t(f"rc_col_{c}"))
            self.tree.column(c, width=widths[c], stretch=c in ("model", "structure"), anchor="center" if c == "atoms" else "w")
        fit_table(self.tree)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<Button-1>", self._on_click, add="+")
        self.tree.bind("<space>", lambda _e: self._toggle(self.tree.focus()))
        from ui import theme
        pal = theme.palette()
        self.tree.tag_configure("off", foreground=pal["muted"])
        try:
            from ui.widgets import EmptyHint
            self._hint = EmptyHint(self.tree, lambda: t("rc_none"))
        except Exception:
            pass
        mb = FlowFrame(box, gap=6)
        mb.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        mb.add(ttk.Button(mb, text=t("rc_add"), command=self.add_files))
        mb.add(ttk.Button(mb, text=t("rc_all"), command=lambda: self._set_all(True)))
        mb.add(ttk.Button(mb, text=t("rc_none_btn"), command=lambda: self._set_all(False)))
        opt = ttk.Frame(mb)
        ttk.Label(opt, text=t("gc_cutoff")).pack(side="left")
        ttk.Entry(opt, textvariable=self.cutoff_var, width=6).pack(side="left", padx=4)
        mb.add(opt, gap=12)

        act = FlowFrame(frm, gap=6)
        act.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(10, 6))
        self.btn_run = act.add(ttk.Button(act, text=t("rc_run"), style="Run.TButton", command=self.run))
        self.btn_report = act.add(ttk.Button(act, text=t("rc_open_report"), command=self.open_report, state="disabled"))
        self.btn_plot = act.add(ttk.Button(act, text=t("rc_open_plot"), command=self.open_plot, state="disabled"))
        self.btn_folder = act.add(ttk.Button(act, text=t("jf_open_folder"), command=self.open_folder, state="disabled"))
        act.add(ttk.Button(act, text=t("gc_close"), command=self.destroy), push=True)
        st = ttk.Label(frm, textvariable=self.status_var, justify="left")
        st.grid(row=5, column=0, columnspan=3, sticky="ew")
        frm.bind("<Configure>", lambda e: st.configure(wraplength=max(300, e.width - 30)), add="+")

        res = ttk.Labelframe(frm, text=t("rc_summary"), padding=6)
        res.grid(row=6, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        res.columnconfigure(0, weight=1)
        scol = ("model", "dv", "da", "dc", "rmsd", "bond", "note")
        self.sum_tree = ttk.Treeview(res, columns=scol, show="headings", height=5)
        sw = {"model": 230, "dv": 66, "da": 66, "dc": 66, "rmsd": 70, "bond": 86, "note": 180}
        for c in scol:
            self.sum_tree.heading(c, text=t(f"rc_s_{c}"))
            self.sum_tree.column(c, width=px(sw[c]), minwidth=px(40), stretch=c in ("model", "note"), anchor="w" if c in ("model", "note") else "e")
        fit_table(self.sum_tree)
        self.sum_tree.grid(row=0, column=0, sticky="nsew")
        self.sum_tree.tag_configure("best", foreground=pal["teal_ink"])
        self.sum_tree.tag_configure("err", foreground=pal["err"])

    # --------------------------------------------------------------------------------------------- reference
    def _last_reference(self) -> str:
        try:
            p = json.loads((self.project_dir / "Reports" / LAST_FILE).read_text(encoding="utf-8")).get("path", "")
            return p if p and Path(p).exists() else ""
        except (OSError, ValueError):
            return ""

    def _remember(self, path: str) -> None:
        try:
            self.reports.mkdir(parents=True, exist_ok=True)
            (self.reports / LAST_FILE).write_text(json.dumps({"path": path}), encoding="utf-8")
        except OSError:
            pass

    def browse_reference(self) -> None:
        cur = self.ref_var.get().strip()
        p = filedialog.askopenfilename(parent=self, filetypes=REF_TYPES, initialdir=str(Path(cur).parent) if cur else None)
        if p:
            self.ref_var.set(p)
            self.read_reference()

    def drop_reference(self, paths) -> None:
        """Files dropped on the reference box: the first is the reference, the rest are added to compare."""
        paths = list(paths or ())
        if not paths:
            return
        self.ref_var.set(paths[0])
        self.read_reference()
        if len(paths) > 1:
            self.add_files(paths[1:])

    def on_drop(self, paths) -> None:
        """Files dropped elsewhere on the window are added to compare (the first is the reference while there is none)."""
        if not self.ref_var.get().strip():
            self.drop_reference(paths)
        else:
            self.add_files(list(paths or ()))

    def read_reference(self):
        from core.reports.reference_compare import read_reference, reference_kind
        path = self.ref_var.get().strip()
        if not path:
            return None
        try:
            self.ref_atoms = read_reference(path)
        except Exception as exc:
            self.ref_atoms = None
            self.ref_info.set(t("rc_ref_bad", e=str(exc)[:200]))
            return None
        kind = {"vasp": "VASP", "qe": "Quantum ESPRESSO", "structure": t("rc_kind_structure")}[reference_kind(path)]
        a = self.ref_atoms
        self.ref_info.set(t("rc_ref_ok", kind=kind, f=a.get_chemical_formula(), n=len(a),
                            cell=" ".join(f"{x:.3f}" for x in a.cell.lengths())))
        self._remember(path)
        self._mark_matching()
        return a

    # ------------------------------------------------------------------------------------------------ models
    def _fill_candidates(self) -> None:
        from core.reports.reference_compare import candidates
        for c in candidates(self.project_dir):
            self._add_item(c["label"], c["path"], c.get("natoms"), c.get("job", ""), c.get("structure", ""), c.get("model", ""))

    def _add_item(self, label, path, natoms, job="", structure="", model="") -> str:
        iid = self.tree.insert("", "end", **row_mark(self.tree, True), values=(model or label, job, structure or Path(path).name, natoms if natoms else "?"))
        self.items[iid] = {"label": label, "path": str(path), "natoms": natoms, "use": True}
        return iid

    def add_files(self, paths=None) -> None:
        from core.reports.reference_compare import _read
        if paths is None:
            paths = filedialog.askopenfilenames(parent=self, filetypes=MODEL_TYPES)
        for p in paths or ():
            try:
                n = len(_read(p))
            except Exception:
                n = None
            self._add_item(Path(p).name, p, n, "", Path(p).name, Path(p).stem)
        self._mark_matching()

    def _mark_matching(self) -> None:
        n_ref = len(self.ref_atoms) if self.ref_atoms is not None else None
        for iid, it in self.items.items():
            if n_ref is not None and it["natoms"] not in (None, "?") and int(it["natoms"]) != n_ref:
                it["use"] = False
            self._show(iid)

    def _show(self, iid: str) -> None:
        it = self.items[iid]
        self.tree.item(iid, **row_mark(self.tree, it["use"]), tags=() if it["use"] else ("off",))

    def _toggle(self, iid: str) -> None:
        if iid in self.items:
            self.items[iid]["use"] = not self.items[iid]["use"]
            self._show(iid)

    def _on_click(self, event):
        if self.tree.identify_column(event.x) == "#0" and self.tree.identify_row(event.y):
            self._toggle(self.tree.identify_row(event.y))
            return "break"
        return None

    def _set_all(self, on: bool) -> None:
        for iid in self.items:
            self.items[iid]["use"] = on
            self._show(iid)

    def chosen(self) -> list[dict]:
        return [{"label": it["label"], "path": it["path"]} for it in self.items.values() if it["use"]]

    # --------------------------------------------------------------------------------------------------- run
    def run(self, out_dir=None):
        from core.reports import reference_compare as rc
        if self.ref_atoms is None and self.read_reference() is None:
            messagebox.showinfo(t("rc_title"), t("rc_need_ref"), parent=self)
            return None
        models = self.chosen()
        if not models:
            messagebox.showinfo(t("rc_title"), t("rc_need_models"), parent=self)
            return None
        try:
            cut = float(self.cutoff_var.get().replace(",", "."))
        except ValueError:
            cut = 1.25
        self.configure(cursor="watch")
        self.update_idletasks()
        t0 = time.time()
        try:
            self.rows = rc.compare_many(self.ref_atoms, models, cut, _lang())
            out_dir = Path(out_dir) if out_dir else self.reports / f"reference_compare_{time.strftime('%Y%m%d_%H%M%S')}"
            self.saved = rc.save(self.rows, Path(self.ref_var.get()).name, self.ref_atoms, out_dir, _lang())
        finally:
            self.configure(cursor="")
        self._fill_summary()
        ok = sum(1 for r in self.rows if "res" in r)
        self.status_var.set(t("rc_done", ok=ok, n=len(self.rows), s=time.time() - t0, d=str(self.saved["md"].parent)))
        for b in (self.btn_report, self.btn_folder):
            b.configure(state="normal")
        self.btn_plot.configure(state="normal" if self.saved.get("png") else "disabled")
        return self.rows

    def _fill_summary(self) -> None:
        from core.reports.reference_compare import summary
        self.sum_tree.delete(*self.sum_tree.get_children())
        ok = [r for r in self.rows if "res" in r]
        best = min(ok, key=lambda r: abs(summary(r["res"])["dv_pct"])) if len(ok) > 1 else None
        for r in self.rows:
            if "res" in r:
                s = summary(r["res"])
                note = t("rc_paired") if s["paired"] else ""
                if r is best:
                    note = (t("rc_best") + ("; " + note if note else ""))
                self.sum_tree.insert("", "end", values=(r["label"], *map(shown, (f"{s['dv_pct']:+.2f} %", f"{s['da_pct']:+.2f} %", f"{s['dc_pct']:+.2f} %",
                                                                                     f"{s['rmsd']:.3f} Å", f"{s['bond_mae']:.4f} Å")), note),
                                     tags=("best",) if r is best else ())
            else:
                self.sum_tree.insert("", "end", values=(r["label"], "", "", "", "", "", r["error"]), tags=("err",))

    # ---------------------------------------------------------------------------------------------- outputs
    def _open(self, path) -> None:
        if self.app is not None and hasattr(self.app, "open_file_window"):
            self.app.open_file_window(str(path))
            return
        from ui.workbench.job_files import _open_path
        _open_path(Path(path))

    def open_report(self) -> None:
        if self.saved:
            self._open(self.saved["md"])

    def open_plot(self) -> None:
        if self.saved and self.saved.get("png"):
            self._open(self.saved["png"])

    def open_folder(self) -> None:
        if self.saved:
            from ui.workbench.job_files import _open_path
            _open_path(Path(self.saved["md"]).parent)
