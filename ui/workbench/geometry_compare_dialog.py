"""Workbench window: geometry comparison report (reference structure vs MLIP result).

The numbers come from ``core.reports.geometry_compare`` (unchanged, the same code as the command line); this window
only picks the two files, shows the Markdown report and saves it with a CSV next to it.
"""
from __future__ import annotations

import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from services.i18n import i18n
from services.i18n.i18n import t
from ui.textsize import fnt
from ui.widgets import ScrolledText

FILE_TYPES = [("Structure / VASP files", "*.cif *.xyz *.extxyz *.vasp *.traj *.xml OUTCAR* CONTCAR* POSCAR* *.json"),
              ("All files", "*.*")]


class GeometryCompareDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, test_path: str = "", ref_path: str = "", out_dir: Path | None = None) -> None:
        super().__init__(master)
        self.title(t("gc_title"))
        self.transient(master.winfo_toplevel())
        self.out_dir = Path(out_dir) if out_dir else None
        self.result: dict | None = None
        self.report_text = ""
        self.ref_var = tk.StringVar(value=ref_path)
        self.test_var = tk.StringVar(value=test_path)
        self.match_var = tk.BooleanVar(value=False)
        self.cutoff_var = tk.StringVar(value="1.25")
        self.status_var = tk.StringVar(value="")
        self._build()
        self.geometry("820x620")

    def _build(self) -> None:
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text=t("gc_intro"), wraplength=760, justify="left").grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        for r, (key, var) in enumerate((("gc_ref", self.ref_var), ("gc_test", self.test_var)), start=1):
            ttk.Label(frm, text=t(key)).grid(row=r, column=0, sticky="w", pady=3)
            ttk.Entry(frm, textvariable=var).grid(row=r, column=1, sticky="ew", padx=6)
            ttk.Button(frm, text=t("gc_browse"), command=lambda v=var: self._browse(v)).grid(row=r, column=2, sticky="e")
        opts = ttk.Frame(frm)
        opts.grid(row=3, column=0, columnspan=3, sticky="w", pady=6)
        ttk.Checkbutton(opts, text=t("gc_match"), variable=self.match_var).pack(side="left")
        ttk.Label(opts, text="   " + t("gc_cutoff")).pack(side="left")
        ttk.Entry(opts, textvariable=self.cutoff_var, width=6).pack(side="left", padx=4)
        btns = ttk.Frame(frm)
        btns.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(2, 8))
        self.btn_run = ttk.Button(btns, text=t("gc_run"), style="Run.TButton", command=self.run)
        self.btn_run.pack(side="left")
        self.btn_save = ttk.Button(btns, text=t("gc_save"), command=self.save, state="disabled")
        self.btn_save.pack(side="left", padx=6)
        ttk.Button(btns, text=t("gc_close"), command=self.destroy).pack(side="right")
        ttk.Label(btns, textvariable=self.status_var).pack(side="left", padx=10)
        self.txt = ScrolledText(frm, wrap="none", font=fnt("Consolas", 9), height=20)
        self.txt.grid(row=5, column=0, columnspan=3, sticky="nsew")
        frm.rowconfigure(5, weight=1)

    def _browse(self, var: tk.StringVar) -> None:
        cur = var.get().strip()
        p = filedialog.askopenfilename(parent=self, filetypes=FILE_TYPES,
                                       initialdir=str(Path(cur).parent) if cur else None)
        if p:
            var.set(p)

    def run(self) -> dict | None:
        from core.reports.geometry_compare import GeometryCompareError, format_report
        from core.reports.geometry_export import run_compare

        ref, test = self.ref_var.get().strip(), self.test_var.get().strip()
        if not ref or not test:
            messagebox.showinfo(t("gc_title"), t("gc_need"), parent=self)
            return None
        try:
            cut = float(self.cutoff_var.get().replace(",", "."))
        except ValueError:
            cut = 1.25
        self.configure(cursor="watch")
        self.update_idletasks()
        t0 = time.time()
        try:
            res = run_compare(ref, test, match_order=bool(self.match_var.get()), cutoff_scale=cut)
        except (GeometryCompareError, OSError, ValueError, KeyError, IndexError) as exc:
            self.configure(cursor="")
            from core.reports.geometry_compare import error_text
            lang = i18n.get_language() if i18n.get_language() in ("tr", "en") else "en"
            messagebox.showerror(t("gc_title"), t("gc_err", e=error_text(exc, lang)), parent=self)
            return None
        self.configure(cursor="")
        self.result = res
        self.report_text = format_report(res, Path(ref).name, Path(test).name, i18n.get_language() if i18n.get_language() in ("tr", "en") else "en")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", self.report_text)
        self.btn_save.configure(state="normal")
        self.status_var.set(t("gc_done", s=time.time() - t0, r=res["displacement"]["rmsd"]))
        return res

    def save(self, path: str | None = None):
        from core.reports.geometry_export import save_report

        if self.result is None:
            messagebox.showinfo(t("gc_title"), t("gc_nothing"), parent=self)
            return None
        ask = path is None
        if ask:
            init_dir = None
            if self.out_dir is not None:
                try:
                    self.out_dir.mkdir(parents=True, exist_ok=True)
                    init_dir = str(self.out_dir)
                except OSError:
                    init_dir = None
            stem = f"geometri_kiyas_{Path(self.test_var.get()).stem or 'test'}"
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".md", initialdir=init_dir, initialfile=stem + ".md",
                                                filetypes=[("Markdown", "*.md")])
            if not path:
                return None
        lang = i18n.get_language() if i18n.get_language() in ("tr", "en") else "en"
        md, cs = save_report(self.result, path, Path(self.ref_var.get()).name, Path(self.test_var.get()).name, lang)
        if ask:
            messagebox.showinfo(t("gc_title"), t("gc_saved", md=md, csv=cs), parent=self)
        else:
            self.status_var.set(t("gc_saved", md=md, csv=cs).replace("\n", " "))
        return md, cs
