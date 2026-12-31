"""Analysis > Powder XRD...: the pattern of a structure, an experimental pattern on top, and the matched peaks (plan
stage 31). The numbers come from core.reports.xrd; the pattern itself from pymatgen in a model environment."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np

from core.reports import xrd
from services.i18n import decimals
from services.i18n.decimals import shown
from services.i18n import i18n
from services.i18n.i18n import t
from ui.textsize import fit_table

EXP_TYPES = [("XRD", "*.xy *.xye *.txt *.dat *.csv *.xrdml"), ("All files", "*.*")]
STRUCT_TYPES = [("Structure", "*.cif *.vasp *.xyz *.extxyz *.traj *.xsd *.car CONTCAR* POSCAR*"), ("All files", "*.*")]


def _lang() -> str:
    return i18n.get_language() if i18n.get_language() in ("tr", "en") else "en"


class XRDWindow(tk.Toplevel):
    def __init__(self, master, project_dir, structure: str = "", app=None, python: str | None = None) -> None:
        super().__init__(master)
        self.app = app
        self.python = python
        self.project_dir = Path(project_dir)
        self.title(t("xr_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("1100x760")
        self.minsize(760, 560)
        self.choices: list[tuple[str, str]] = []
        self.struct_var = tk.StringVar()
        self.exp_var = tk.StringVar()
        self.wl_var = tk.StringVar(value=shown(xrd.WAVELENGTHS[0][0]))
        self.lo_var, self.hi_var = tk.StringVar(value="5"), tk.StringVar(value="90")
        self.fwhm_var = tk.StringVar(value="0.15")
        self.tol_var = tk.StringVar(value="0.25")
        self.bg_var = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="")
        self.summary = tk.StringVar(value="")
        self.calc = self.calc_peaks = self.exp = self.result = None
        self.saved: dict = {}
        self._build()
        self._fill_choices(structure)
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass
        from ui import dnd
        dnd.register(self, self.on_drop)

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        from ui.widgets import FlowFrame, PathEntry
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        frm.rowconfigure(5, weight=1)
        ttk.Label(frm, text=t("xr_structure")).grid(row=0, column=0, sticky="w")
        self.struct_cb = ttk.Combobox(frm, textvariable=self.struct_var, state="readonly")
        self.struct_cb.grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(frm, text=t("xr_pick"), command=self.pick_structure).grid(row=0, column=2, sticky="e")
        ttk.Label(frm, text=t("xr_exp")).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.exp_entry = PathEntry(frm, textvariable=self.exp_var)
        self.exp_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=(4, 0))
        ttk.Button(frm, text=t("xr_pick"), command=self.pick_exp).grid(row=1, column=2, sticky="e", pady=(4, 0))

        opts = FlowFrame(frm, gap=6)
        opts.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 4))

        def field(label, var, width=6, values=None):
            box = ttk.Frame(opts)
            ttk.Label(box, text=label).pack(side="left")
            if values:
                w = ttk.Combobox(box, textvariable=var, values=values, width=width)
            else:
                w = ttk.Entry(box, textvariable=var, width=width)
            w.pack(side="left", padx=(4, 0))
            opts.add(box)
            return w
        field(t("xr_wl"), self.wl_var, 18, [shown(w) for w, _k in xrd.WAVELENGTHS])
        field(t("xr_range"), self.lo_var, 5)
        field("–", self.hi_var, 5)
        field(t("xr_fwhm"), self.fwhm_var, 5)
        field(t("xr_tol"), self.tol_var, 5)
        opts.add(ttk.Checkbutton(opts, text=t("xr_bg"), variable=self.bg_var))

        btns = FlowFrame(frm, gap=4)
        btns.grid(row=3, column=0, columnspan=3, sticky="ew")
        self.b_run = btns.add(ttk.Button(btns, text=t("xr_run"), command=self.run, style="Accent.TButton"))
        self.b_report = btns.add(ttk.Button(btns, text=t("xr_open_report"), command=lambda: self._open("md"), state="disabled"))
        self.b_folder = btns.add(ttk.Button(btns, text=t("xr_open_folder"), command=lambda: self._open("dir"), state="disabled"))
        btns.add(ttk.Button(btns, text=t("xr_close"), command=self.destroy), push=True)
        stat = ttk.Label(frm, textvariable=self.status, style="Muted.TLabel", justify="left")
        stat.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(4, 2))
        frm.bind("<Configure>", lambda e: stat.configure(wraplength=max(300, e.width - 30)), add="+")

        body = ttk.Panedwindow(frm, orient="vertical")
        body.grid(row=5, column=0, columnspan=3, sticky="nsew")
        self.plot_box = ttk.Frame(body)
        body.add(self.plot_box, weight=3)
        low = ttk.Frame(body)
        body.add(low, weight=2)
        low.columnconfigure(0, weight=1)
        low.rowconfigure(1, weight=1)
        summ = ttk.Label(low, textvariable=self.summary, justify="left")
        summ.grid(row=0, column=0, sticky="ew", pady=(4, 4))
        low.bind("<Configure>", lambda e: summ.configure(wraplength=max(300, e.width - 20)), add="+")
        cols = ("hkl", "tc", "te", "d", "ic", "ie")
        self.tree = ttk.Treeview(low, columns=cols, show="headings", height=7)
        for c, w, anchor in (("hkl", 220, "w"), ("tc", 110, "e"), ("te", 110, "e"), ("d", 90, "e"), ("ic", 90, "e"), ("ie", 90, "e")):
            self.tree.heading(c, text=t("xr_col_" + c))
            self.tree.column(c, width=w, minwidth=60, anchor=anchor, stretch=(c == "hkl"))
        fit_table(self.tree)
        ys = ttk.Scrollbar(low, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.grid(row=1, column=0, sticky="nsew")
        ys.grid(row=1, column=1, sticky="ns")
        self.canvas = None

    # ------------------------------------------------------------------------------------------------ inputs
    def _fill_choices(self, structure: str = "") -> None:
        choices = []
        if structure:
            choices.append((t("xr_loaded", n=Path(structure).name), str(structure)))
        try:
            from core.reports.reference_compare import candidates
            for c in candidates(self.project_dir):
                choices.append((f"{c['label']} · {c.get('structure', '')}", str(c["path"])))
        except Exception:
            pass
        self.choices = choices
        self.struct_cb.configure(values=[c[0] for c in choices])
        if choices:
            self.struct_cb.current(0)

    def structure_path(self) -> str:
        label = self.struct_var.get()
        for lab, path in self.choices:
            if lab == label:
                return path
        return label

    def set_structure(self, path: str) -> None:
        lab = t("xr_file", n=Path(path).name)
        self.choices = [(lab, str(path))] + [c for c in self.choices if c[1] != str(path)]
        self.struct_cb.configure(values=[c[0] for c in self.choices])
        self.struct_cb.current(0)

    def pick_structure(self) -> None:
        p = filedialog.askopenfilename(parent=self, filetypes=STRUCT_TYPES)
        if p:
            self.set_structure(p)

    def pick_exp(self) -> None:
        p = filedialog.askopenfilename(parent=self, filetypes=EXP_TYPES)
        if p:
            self.exp_var.set(p)

    def on_drop(self, paths) -> None:
        """Stage 28: an XRD file becomes the experiment, a structure file the structure."""
        for p in paths or ():
            suf = Path(p).suffix.lower()
            if suf in (".xy", ".xye", ".xrdml", ".dat", ".csv", ".txt"):
                self.exp_var.set(p)
            elif Path(p).is_file():
                self.set_structure(p)

    def wavelength(self):
        v = self.wl_var.get().strip()
        for lab, key in xrd.WAVELENGTHS:
            if v in (lab, shown(lab, "tr")):
                return key
        try:
            return float(v.replace(",", ".").split()[0])
        except (ValueError, IndexError):
            raise ValueError(t("xr_bad_wl"))

    # ------------------------------------------------------------------------------------------------ work
    def run(self, wait: bool = False) -> None:
        try:
            struct = self.structure_path()
            if not struct or not Path(struct).exists():
                raise ValueError(t("xr_no_structure"))
            wl = self.wavelength()
            lo, hi = float(self.lo_var.get().replace(",", ".")), float(self.hi_var.get().replace(",", "."))
            fwhm = float(self.fwhm_var.get().replace(",", "."))
            tol = float(self.tol_var.get().replace(",", "."))
            exp_path = self.exp_var.get().strip()
            no_bg = not self.bg_var.get()           # Tk variables are read here, not in the worker thread
            lang = _lang()
            if exp_path and not Path(exp_path).exists():
                raise ValueError(t("xr_no_exp"))
        except ValueError as exc:
            messagebox.showerror(t("xr_title"), str(exc), parent=self)
            return
        self.b_run.configure(state="disabled")
        self.status.set(t("xr_working"))
        box = {}

        def work():
            try:
                calc = xrd.compute_pattern(struct, wl, (lo, hi), python=self.python)
                peaks = xrd.merge_close(calc)
                exp = result = None
                if exp_path:
                    x, y = xrd.read_experimental(exp_path)
                    keep = (x >= lo) & (x <= hi)
                    x, y = x[keep], y[keep]
                    if not no_bg:
                        y = xrd.subtract_background(x, y)
                    exp = (x, y)
                    result = xrd.match(peaks, xrd.find_peaks(x, y), calc["wavelength_a"], tol)
                    result["rp"] = xrd.r_profile(x, y, result["moved_peaks"], fwhm)
                out_dir = xrd.report_dir(self.project_dir)
                saved = xrd.save(out_dir, Path(struct).name, calc, peaks, exp, result, fwhm, lang)
                box.update(calc=calc, peaks=peaks, exp=exp, result=result, saved=saved, dir=out_dir, fwhm=fwhm)
            except Exception as exc:
                box["error"] = f"{type(exc).__name__}: {exc}" if not isinstance(exc, RuntimeError) else str(exc)

        th = threading.Thread(target=work, daemon=True)
        th.start()
        if wait:
            th.join()
            self._done(box)
        else:
            def poll():
                if th.is_alive():
                    self.after(150, poll)
                else:
                    self._done(box)
            self.after(150, poll)

    def _done(self, box: dict) -> None:
        self.b_run.configure(state="normal")
        if "error" in box:
            self.status.set(t("xr_failed", e=box["error"]))
            return
        self.calc, self.calc_peaks, self.exp, self.result = box["calc"], box["peaks"], box["exp"], box["result"]
        self.saved = dict(box["saved"], dir=box["dir"])
        self.status.set(t("xr_done", sg=self.calc.get("spacegroup", ""), n=len(self.calc_peaks), d=box["dir"]) + " " + t("xr_hkl_conventional"))
        for b in (self.b_report, self.b_folder):
            b.configure(state="normal")
        self._draw(box["fwhm"])
        self._fill_table()

    def _fill_table(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if self.result is None:
            for p in self.calc_peaks:
                if p["intensity"] >= 1:
                    self.tree.insert("", "end", values=(p["hkl"], shown(f"{p['two_theta']:.3f}"), "—", shown(f"{p['d']:.4f}"),
                                                        shown(f"{p['intensity']:.1f}"), "—"))
            self.summary.set(t("xr_summary_calc"))
            return
        for r in self.result["pairs"]:
            self.tree.insert("", "end", values=(r["hkl"], *map(shown, (f"{r['two_theta_calc']:.3f}", f"{r['two_theta_exp']:.3f}", f"{r['d_calc']:.4f}",
                                                                              f"{r['i_calc']:.1f}", f"{r['i_exp']:.1f}"))))
        s = self.result["summary"]
        share = s.get("share_strong_matched")
        self.summary.set(t("xr_summary",
            share=f"{100 * share:.0f}" if share is not None else "—", pairs=s["n_pairs"],
            cell=f"{s['cell_larger_than_exp_pct']:+.2f}", zero=f"{s['zero_shift_deg']:+.3f}",
            rp=f"{self.result.get('rp', float('nan')):.1f}", extra=s["n_unmatched_exp"], missing=s["n_missing_calc"]))

    def _draw(self, fwhm: float) -> None:
        try:
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            from matplotlib.figure import Figure
        except Exception:
            return
        from ui import theme
        pal = theme.palette()
        for ch in self.plot_box.winfo_children():
            ch.destroy()
        fig = Figure(figsize=(7, 3.4), dpi=92, facecolor=pal["surface"], layout="constrained")   # labels stay in view when resized
        xrd.plot(fig, self.calc, self.calc_peaks, self.exp, self.result, fwhm, _lang() == "tr")
        for ax in fig.axes:
            ax.set_facecolor(pal["surface"])
            for sp in ax.spines.values():
                sp.set_color(pal["muted"])
            ax.tick_params(colors=pal["ink"])
            ax.xaxis.label.set_color(pal["ink"])
            ax.yaxis.label.set_color(pal["ink"])
            leg = ax.get_legend()
            if leg is not None:
                leg.get_frame().set_facecolor(pal["surface"])
                for txt in leg.get_texts():
                    txt.set_color(pal["ink"])
            if theme.effective() == "dark":
                for line in ax.get_lines():
                    if line.get_color() in ("#444444",):
                        line.set_color("#c8ccd4")
        decimals.figure(fig)
        self.canvas = FigureCanvasTkAgg(fig, master=self.plot_box)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.figure = fig

    def _open(self, what: str) -> None:
        target = self.saved.get("dir") if what == "dir" else self.saved.get("md")
        if not target:
            return
        try:
            from ui.workbench.results_window import open_folder
            open_folder(str(target))
        except Exception:
            pass
