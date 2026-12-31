"""Analysis > Pore Analysis...: largest cavity, pore-limiting diameter, void fraction, accessible surface area and the
pore size distribution of a framework such as a MOF (plan stage 32). The numbers come from core.reports.pores."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from core.reports import pores
from services.i18n import decimals
from services.i18n.decimals import shown
from services.i18n import i18n
from services.i18n.i18n import t

STRUCT_TYPES = [("Structure", "*.cif *.vasp *.xyz *.extxyz *.traj *.xsd *.car CONTCAR* POSCAR*"), ("All files", "*.*")]


def _lang() -> str:
    return i18n.get_language() if i18n.get_language() in ("tr", "en") else "en"


class PoresWindow(tk.Toplevel):
    def __init__(self, master, project_dir, structure: str = "", app=None) -> None:
        super().__init__(master)
        self.app = app
        self.project_dir = Path(project_dir)
        self.title(t("po_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("1040x740")
        self.minsize(720, 540)
        self.choices: list[tuple[str, str]] = []
        self.struct_var = tk.StringVar()
        self.probe_var = tk.StringVar(value=shown(pores.PROBES[0][0]))
        self.spacing_var = tk.StringVar(value="0.25")
        self.status = tk.StringVar(value=t("po_hint"))
        self.summary = tk.StringVar(value="")
        self.result: dict | None = None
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

    def _build(self) -> None:
        from ui.widgets import FlowFrame
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        frm.rowconfigure(4, weight=1)
        ttk.Label(frm, text=t("po_structure")).grid(row=0, column=0, sticky="w")
        self.struct_cb = ttk.Combobox(frm, textvariable=self.struct_var, state="readonly")
        self.struct_cb.grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(frm, text=t("po_pick"), command=self.pick_structure).grid(row=0, column=2, sticky="e")

        opts = FlowFrame(frm, gap=6)
        opts.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 4))
        box = ttk.Frame(opts)
        ttk.Label(box, text=t("po_probe")).pack(side="left")
        ttk.Combobox(box, textvariable=self.probe_var, values=[shown(p) for p, _r in pores.PROBES], width=18).pack(side="left", padx=(4, 0))
        opts.add(box)
        box = ttk.Frame(opts)
        ttk.Label(box, text=t("po_spacing")).pack(side="left")
        ttk.Entry(box, textvariable=self.spacing_var, width=6).pack(side="left", padx=(4, 0))
        opts.add(box)

        btns = FlowFrame(frm, gap=4)
        btns.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.b_run = btns.add(ttk.Button(btns, text=t("po_run"), command=self.run, style="Accent.TButton"))
        self.b_report = btns.add(ttk.Button(btns, text=t("po_open_report"), command=lambda: self._open("md"), state="disabled"))
        self.b_folder = btns.add(ttk.Button(btns, text=t("po_open_folder"), command=lambda: self._open("dir"), state="disabled"))
        btns.add(ttk.Button(btns, text=t("po_close"), command=self.destroy), push=True)
        stat = ttk.Label(frm, textvariable=self.status, style="Muted.TLabel", justify="left")
        stat.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(4, 2))
        frm.bind("<Configure>", lambda e: stat.configure(wraplength=max(300, e.width - 30)), add="+")

        body = ttk.Panedwindow(frm, orient="horizontal")
        body.grid(row=4, column=0, columnspan=3, sticky="nsew")
        left = ttk.Frame(body, padding=(0, 4, 8, 0))
        body.add(left, weight=2)
        summ = ttk.Label(left, textvariable=self.summary, justify="left", anchor="nw")
        summ.pack(fill="both", expand=True)
        left.bind("<Configure>", lambda e: summ.configure(wraplength=max(240, e.width - 12)), add="+")
        self.plot_box = ttk.Frame(body)
        body.add(self.plot_box, weight=3)
        self.canvas = None

    # ------------------------------------------------------------------------------------------------ inputs
    def _fill_choices(self, structure: str = "") -> None:
        choices = []
        if structure:
            choices.append((t("po_loaded", n=Path(structure).name), str(structure)))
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
        lab = t("po_file", n=Path(path).name)
        self.choices = [(lab, str(path))] + [c for c in self.choices if c[1] != str(path)]
        self.struct_cb.configure(values=[c[0] for c in self.choices])
        self.struct_cb.current(0)

    def pick_structure(self) -> None:
        p = filedialog.askopenfilename(parent=self, filetypes=STRUCT_TYPES)
        if p:
            self.set_structure(p)

    def on_drop(self, paths) -> None:
        for p in paths or ():
            if Path(p).is_file():
                self.set_structure(p)
                break

    def probe_radius(self) -> float:
        v = self.probe_var.get().strip()
        for lab, r in pores.PROBES:
            if v in (lab, shown(lab, "tr")):
                return r
        try:
            r = float(v.replace(",", ".").replace("Å", " ").split()[0])
        except (ValueError, IndexError):
            raise ValueError(t("po_bad_probe"))
        if not 0 <= r <= 5:
            raise ValueError(t("po_bad_probe"))
        return r

    # ------------------------------------------------------------------------------------------------ work
    def run(self, wait: bool = False) -> None:
        try:
            struct = self.structure_path()
            if not struct or not Path(struct).exists():
                raise ValueError(t("po_no_structure"))
            probe = self.probe_radius()
            spacing = float(self.spacing_var.get().replace(",", "."))
            if not 0.08 <= spacing <= 1.0:
                raise ValueError(t("po_bad_spacing"))
            lang = _lang()                               # Tk variables are read here, not in the worker thread
        except ValueError as exc:
            messagebox.showerror(t("po_title"), str(exc), parent=self)
            return
        self.b_run.configure(state="disabled")
        self.status.set(t("po_working"))
        box: dict = {"step": ""}

        def work():
            try:
                atoms = pores.load(struct)
                res = pores.analyse(atoms, probe=probe, spacing=spacing, progress=lambda m: box.update(step=m))
                out_dir = pores.report_dir(self.project_dir)
                saved = pores.save(out_dir, Path(struct).name, res, lang)
                box.update(result=res, saved=saved, dir=out_dir)
            except Exception as exc:
                box["error"] = f"{type(exc).__name__}: {exc}"

        th = threading.Thread(target=work, daemon=True)
        th.start()
        if wait:
            th.join()
            self._done(box)
        else:
            def poll():
                if th.is_alive():
                    if box.get("step"):
                        self.status.set(t("po_working") + " · " + t("po_step_" + box["step"]))
                    self.after(200, poll)
                else:
                    self._done(box)
            self.after(200, poll)

    def _done(self, box: dict) -> None:
        self.b_run.configure(state="normal")
        if "error" in box:
            self.status.set(t("po_failed", e=box["error"]))
            return
        self.result = box["result"]
        self.saved = dict(box["saved"], dir=box["dir"])
        self.status.set(t("po_done", d=box["dir"]))
        for b in (self.b_report, self.b_folder):
            b.configure(state="normal")
        self.summary.set("\n".join(pores.summary_lines(self.result, _lang() == "tr")))
        self._draw()

    def _draw(self) -> None:
        try:
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
            from matplotlib.figure import Figure
        except Exception:
            return
        from ui import theme
        pal = theme.palette()
        for ch in self.plot_box.winfo_children():
            ch.destroy()
        fig = Figure(figsize=(5.6, 3.6), dpi=92, facecolor=pal["surface"], layout="constrained")
        pores.plot(fig, self.result, _lang() == "tr")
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
