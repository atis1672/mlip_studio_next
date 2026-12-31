"""Calculation > Batch Screening...: every structure in a folder through the calculations chosen in the calculation setup,
queued as one job (or one per model), and the results as one table and one CSV, one row per structure (plan stage 35)."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from core.reports import screening
from services.i18n.decimals import shown
from services.i18n import i18n
from services.i18n.i18n import t
from ui.textsize import fit_table


class ScreeningWindow(tk.Toplevel):
    def __init__(self, master, project_dir, app=None) -> None:
        super().__init__(master)
        self.app = app
        self.project_dir = Path(project_dir)
        self.title(t("bs_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("1100x760")
        self.minsize(760, 560)
        self.folder_var = tk.StringVar()
        self.rec_var = tk.BooleanVar(value=False)
        self.count_var = tk.StringVar(value="")
        self.setup_var = tk.StringVar(value="")
        self.job_var = tk.StringVar()
        self.sort_var = tk.StringVar()
        self.desc_var = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value=t("bs_hint"))
        self.files: list[Path] = []
        self.cols: list[str] = []
        self.rows: list[dict] = []
        self.job_dir: Path | None = None
        self._build()
        self.refresh_setup()
        self.refresh_jobs()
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
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(1, weight=1)
        frm.rowconfigure(3, weight=2)

        top = ttk.LabelFrame(frm, text=t("bs_box_input"), padding=8)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text=t("bs_folder")).grid(row=0, column=0, sticky="w")
        PathEntry(top, textvariable=self.folder_var).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(top, text=t("bs_pick"), command=self.pick_folder).grid(row=0, column=2)
        ttk.Checkbutton(top, text=t("bs_recursive"), variable=self.rec_var, command=self.scan).grid(row=1, column=1, sticky="w", pady=(4, 0))
        ttk.Label(top, textvariable=self.count_var).grid(row=1, column=2, sticky="e", pady=(4, 0))
        setup = ttk.Label(top, textvariable=self.setup_var, style="Muted.TLabel", justify="left")
        setup.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        top.bind("<Configure>", lambda e: setup.configure(wraplength=max(300, e.width - 20)), add="+")
        btns = FlowFrame(top, gap=4)
        btns.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.b_queue = btns.add(ttk.Button(btns, text=t("bs_queue"), command=self.queue, style="Accent.TButton"))
        self.b_queue_many = btns.add(ttk.Button(btns, text=t("bs_queue_many"), command=self.queue_many))
        btns.add(ttk.Button(btns, text=t("bs_proto"), command=self.make_prototypes))
        btns.add(ttk.Button(btns, text=t("bs_open_setup"), command=self.open_setup))
        btns.add(ttk.Button(btns, text=t("bs_run_queue"), command=self.run_queue))

        self.listbox = tk.Listbox(frm, selectmode="extended", height=6, exportselection=False, relief="flat", highlightthickness=1)
        try:
            from ui import theme
            pal = theme.palette()
            self.listbox.configure(bg=pal["surface"], fg=pal["ink"], selectbackground=pal["sel"], selectforeground=pal["ink"],
                                   highlightbackground=pal["line"])
        except Exception:
            pass
        self.listbox.grid(row=1, column=0, sticky="nsew", pady=(6, 6))

        mid = ttk.LabelFrame(frm, text=t("bs_box_results"), padding=8)
        mid.grid(row=2, column=0, sticky="ew")
        mid.columnconfigure(1, weight=1)
        ttk.Label(mid, text=t("bs_job")).grid(row=0, column=0, sticky="w")
        self.job_cb = ttk.Combobox(mid, textvariable=self.job_var, state="readonly")
        self.job_cb.grid(row=0, column=1, sticky="ew", padx=6)
        self.job_cb.bind("<<ComboboxSelected>>", lambda e: self.load_job())
        ttk.Button(mid, text=t("bs_pick_results"), command=self.pick_results).grid(row=0, column=2)
        opts = FlowFrame(mid, gap=6)
        opts.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        box = ttk.Frame(opts)
        ttk.Label(box, text=t("bs_sort")).pack(side="left")
        self.sort_cb = ttk.Combobox(box, textvariable=self.sort_var, state="readonly", width=34)
        self.sort_cb.pack(side="left", padx=(4, 0))
        self.sort_cb.bind("<<ComboboxSelected>>", lambda e: self.fill_table())
        opts.add(box)
        opts.add(ttk.Checkbutton(opts, text=t("bs_desc"), variable=self.desc_var, command=self.fill_table))
        self.b_csv = opts.add(ttk.Button(opts, text=t("bs_save_csv"), command=self.save_csv, state="disabled"))
        self.b_folder = opts.add(ttk.Button(opts, text=t("bs_open_folder"), command=self.open_folder, state="disabled"))

        tbl = ttk.Frame(frm)
        tbl.grid(row=3, column=0, sticky="nsew", pady=(6, 0))
        tbl.columnconfigure(0, weight=1)
        tbl.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(tbl, show="headings", height=10)
        ys = ttk.Scrollbar(tbl, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(tbl, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        end = ttk.Frame(frm)
        end.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        close = ttk.Button(end, text=t("po_close"), command=self.destroy)
        close.pack(side="right", anchor="s", padx=(10, 0))
        stat = ttk.Label(end, textvariable=self.status, style="Muted.TLabel", justify="left")
        stat.pack(side="left", fill="x", expand=True)
        frm.bind("<Configure>", lambda e: stat.configure(wraplength=max(300, e.width - close.winfo_reqwidth() - 50)), add="+")

    # ------------------------------------------------------------------------------------------------ input side
    def pick_folder(self) -> None:
        p = filedialog.askdirectory(parent=self)
        if p:
            self.set_folder(p)

    def make_prototypes(self, symbol: str | None = None) -> None:
        """sc, bcc, fcc, hcp and diamond of one element, ready to be compared (stage 50)."""
        if symbol is None:
            from tkinter import simpledialog
            symbol = simpledialog.askstring(t("bs_title"), t("bs_proto_ask"), parent=self)
        if not symbol or not symbol.strip():
            return
        from core.structure.prototypes import write_prototypes
        try:
            d = write_prototypes(symbol, Path(self.project_dir) / "Structures")
        except (ValueError, OSError) as exc:
            self.status.set(t("bs_proto_bad", s=exc))
            return
        self.set_folder(str(d))
        self.status.set(t("bs_proto_done"))

    def on_drop(self, paths) -> None:
        for p in paths or ():
            q = Path(p)
            self.set_folder(str(q if q.is_dir() else q.parent))
            break

    def set_folder(self, path: str) -> None:
        self.folder_var.set(path)
        self.scan()

    def scan(self) -> None:
        folder = self.folder_var.get().strip()
        self.files = screening.find_structures(folder, self.rec_var.get()) if folder and Path(folder).is_dir() else []
        self.listbox.delete(0, "end")
        base = Path(folder) if folder else None
        for f in self.files:
            self.listbox.insert("end", str(f.relative_to(base)) if base else f.name)
        self.listbox.select_set(0, "end")
        self.count_var.set(t("bs_count", n=len(self.files)))

    def chosen(self) -> list[str]:
        sel = self.listbox.curselection()
        return [str(self.files[i]) for i in sel]

    def refresh_setup(self) -> None:
        cp = getattr(self.app, "compute_panel", None)
        if cp is None:
            self.setup_var.set("")
            return
        try:
            names = [t(f"calc_{s.id}") for s in cp.plan.steps]
            self.setup_var.set(t("bs_setup", model=cp.model.name, steps=", ".join(names) if names else t("bs_no_steps")))
        except Exception:
            self.setup_var.set("")

    def _check(self) -> list[str] | None:
        self.refresh_setup()
        paths = self.chosen()
        if not paths:
            messagebox.showinfo(t("bs_title"), t("bs_no_files"), parent=self)
            return None
        cp = getattr(self.app, "compute_panel", None)
        if cp is None or not cp.plan.steps:
            messagebox.showinfo(t("bs_title"), t("bs_no_steps_msg"), parent=self)
            return None
        return paths

    def queue(self) -> None:
        paths = self._check()
        if not paths:
            return
        done, _skipped = self.app.compute_panel.queue_batch(paths, name=Path(self.folder_var.get()).name, parent=self)
        self.status.set(t("bs_queued", n=len(paths), jobs=len(done)) if done else t("bs_not_queued"))

    def queue_many(self) -> None:
        paths = self._check()
        if not paths:
            return
        from ui.workbench.setup_window import MultiModelDialog
        dlg = MultiModelDialog(self, self.app.compute_panel)
        self.wait_window(dlg)
        if not dlg.result:
            return
        done, skipped = self.app.compute_panel.queue_batch(paths, keys=dlg.result, name=Path(self.folder_var.get()).name, parent=self)
        self.status.set(t("bs_queued", n=len(paths), jobs=len(done)) + (" " + t("bs_skipped", n=len(skipped)) if skipped else ""))

    def open_setup(self) -> None:
        try:
            self.app.compute_panel.open_setup_window()
        except Exception:
            pass

    def run_queue(self) -> None:
        try:
            self.app.run_queued_jobs()
        except Exception:
            pass

    # ------------------------------------------------------------------------------------------------ results side
    def refresh_jobs(self) -> None:
        runs = self.project_dir / "Runs"
        items = []
        if runs.is_dir():
            for d in sorted(runs.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if (d / "results.json").exists():
                    items.append(d)
        self._jobs = items
        self.job_cb.configure(values=[d.name for d in items])

    def pick_results(self) -> None:
        p = filedialog.askopenfilename(parent=self, filetypes=[("results.json", "results.json"), ("JSON", "*.json")])
        if p:
            self.load_job(Path(p).parent)

    def load_job(self, job_dir: Path | None = None) -> None:
        if job_dir is None:
            name = self.job_var.get()
            job_dir = next((d for d in self._jobs if d.name == name), None)
            if job_dir is None:
                return
        try:
            self.cols, self.rows, self.job_dir = screening.from_job_dir(job_dir, i18n.get_language())
        except Exception as exc:
            self.status.set(t("bs_load_failed", e=exc))
            return
        nums = screening.numeric_columns(self.cols, self.rows)
        self.sort_cb.configure(values=[""] + nums)
        self.sort_var.set("")
        for b in (self.b_csv, self.b_folder):
            b.configure(state="normal")
        self.fill_table()
        self.status.set(t("bs_loaded", n=len(self.rows), c=len(self.cols), d=self.job_dir))

    def ordered(self) -> list[dict]:
        col = self.sort_var.get()
        return screening.sort_rows(self.rows, col, self.desc_var.get()) if col else list(self.rows)

    def display_cols(self) -> list[str]:
        """The sort column right after the structure name, so it is in view without scrolling."""
        col = self.sort_var.get()
        if col and col in self.cols:
            return ["structure", col] + [c for c in self.cols if c not in ("structure", col)]
        return list(self.cols)

    def fill_table(self) -> None:
        self.tree.delete(*self.tree.get_children())
        cols = self.display_cols()
        self.tree.configure(columns=cols)
        narrow = ("natoms", "steps_ok", "steps_failed", "kind")
        for c in cols:
            self.tree.heading(c, text=c, command=lambda c=c: self._sort_by(c))
            self.tree.column(c, width=170 if c == "structure" else (80 if c in narrow else 150), minwidth=60, stretch=False,
                             anchor="w" if c in ("structure", "formula", "kind", "error") else "e")
        fit_table(self.tree)
        for r in self.ordered():
            vals = []
            for c in cols:
                v = r.get(c, "")
                vals.append(shown(f"{v:.6g}") if isinstance(v, float) else shown(v) if c == "error" else v)
            self.tree.insert("", "end", values=vals)

    def _sort_by(self, col: str) -> None:
        if col in screening.numeric_columns(self.cols, self.rows):
            self.desc_var.set(not self.desc_var.get() if self.sort_var.get() == col else False)
            self.sort_var.set(col)
            self.fill_table()

    def save_csv(self, path: str | None = None) -> Path | None:
        if not self.rows:
            return None
        if path is None:
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialdir=str(self.job_dir or self.project_dir),
                                                initialfile="screening.csv", filetypes=[("CSV", "*.csv")])
            if not path:
                return None
        p = screening.write_csv(path, self.display_cols(), self.ordered())
        self.status.set(t("bs_saved", f=p))
        return p

    def open_folder(self) -> None:
        if self.job_dir:
            try:
                from ui.workbench.results_window import open_folder
                open_folder(str(self.job_dir))
            except Exception:
                pass
