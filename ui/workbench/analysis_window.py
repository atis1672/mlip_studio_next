"""Analysis > Structure and Trajectory Analysis...: a file or a job's trajectory, a ready set of analyses for the topic, settings, plots,
tables and a report (stage 48). All numbers come from core.analysis."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from core.analysis import REGISTRY, runner, templates
from core.analysis.base import Cancelled, set_lang
from core.analysis.trajectory import load
from services.i18n import decimals
from services.i18n.decimals import shown
from services.i18n import i18n
from services.i18n.i18n import t
from ui.skin import row_mark
from ui.textsize import fit_table, fnt

TYPES = [("Structure / trajectory", "*.extxyz *.xyz *.traj *.cif *.vasp *.pdb XDATCAR* CONTCAR* POSCAR*"), ("All files", "*.*")]


def _lang() -> str:
    return i18n.get_language() if i18n.get_language() in ("tr", "en") else "en"


def job_files(project_dir) -> list[tuple[str, str]]:
    """(label, path) of the MD trajectories and final structures of the project's jobs, newest job first."""
    from core.reports.reference_compare import candidates
    out = []
    try:
        dirs = sorted((d for d in (Path(project_dir) / "Runs").iterdir() if d.is_dir()), key=lambda d: -d.stat().st_mtime)
    except OSError:
        dirs = []
    for d in dirs[:200]:
        for f in sorted(d.rglob("*trajectory*.extxyz")):
            out.append((t("an_traj", n=f.relative_to(d.parent).as_posix()), str(f)))
    try:
        out += [(t("an_final", n=f"{c['label']} · {c.get('structure', '')}"), str(c["path"])) for c in candidates(project_dir)]
    except Exception:
        pass
    return out


class AnalysisWindow(tk.Toplevel):
    def __init__(self, master, project_dir, path: str = "", app=None) -> None:
        super().__init__(master)
        set_lang(_lang())
        self.app, self.project_dir = app, Path(project_dir)
        self.title(t("an_title"))
        self.transient(master.winfo_toplevel())
        w, h = min(1240, self.winfo_screenwidth() - 60), min(800, self.winfo_screenheight() - 110)
        self.geometry(f"{w}x{h}")
        self.minsize(820, 520)
        self.choices: list[tuple[str, str]] = []
        self.traj = None
        self.on = {k: False for k in REGISTRY}
        self.params = {k: a.defaults() for k, a in REGISTRY.items()}
        self.results: dict = {}
        self.saved: dict = {}
        self.busy = False
        self._stop = threading.Event()
        self._progress = (0.0, "")
        self._load_no = 0
        self.file_var, self.set_var, self.status, self.about = (tk.StringVar() for _ in range(4))
        self.first_var, self.last_var = tk.StringVar(value="1"), tk.StringVar()
        self.every_var, self.dt_var = tk.StringVar(value="1"), tk.StringVar()
        self._build()
        self._fill_sets()
        self._fill_files(path)
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass
        from ui import dnd
        dnd.register(self, self.on_drop)

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        from ui.widgets import FlowFrame
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        frm.rowconfigure(5, weight=1)
        ttk.Label(frm, text=t("an_file")).grid(row=0, column=0, sticky="w")
        self.file_cb = ttk.Combobox(frm, textvariable=self.file_var, state="readonly")
        self.file_cb.grid(row=0, column=1, sticky="ew", padx=6)
        self.file_cb.bind("<<ComboboxSelected>>", lambda _e: self.load_file())
        ttk.Button(frm, text=t("an_pick"), command=self.pick).grid(row=0, column=2, sticky="ew")
        ttk.Label(frm, text=t("an_set")).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.set_cb = ttk.Combobox(frm, textvariable=self.set_var, state="readonly")
        self.set_cb.grid(row=1, column=1, sticky="ew", padx=6, pady=(4, 0))
        self.set_cb.bind("<<ComboboxSelected>>", lambda _e: self.apply_set())
        own = ttk.Frame(frm)
        own.grid(row=1, column=2, sticky="ew", pady=(4, 0))
        ttk.Button(own, text=t("an_save_set"), command=self.save_set).pack(side="left")
        self.b_delete = ttk.Button(own, text=t("an_delete_set"), command=self.delete_set, state="disabled")
        self.b_delete.pack(side="left", padx=(4, 0))
        about = ttk.Label(frm, textvariable=self.about, style="Muted.TLabel", justify="left")
        about.grid(row=2, column=1, columnspan=2, sticky="ew", padx=6)

        row = FlowFrame(frm, gap=4)
        row.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(6, 2))
        for key, var, width in (("an_first", self.first_var, 5), ("an_last", self.last_var, 5), ("an_every", self.every_var, 3), ("an_dt", self.dt_var, 5)):
            box = ttk.Frame(row)
            ttk.Label(box, text=t(key)).pack(side="left")
            ttk.Entry(box, textvariable=var, width=width).pack(side="left", padx=(4, 0))
            row.add(box)
        self.b_run = row.add(ttk.Button(row, text=t("an_run"), command=self.run, style="Accent.TButton"))
        self.b_one = row.add(ttk.Button(row, text=t("an_run_one"), command=self.run_one))
        self.b_stop = row.add(ttk.Button(row, text=t("an_stop"), command=self._stop.set, state="disabled"))
        self.b_report = row.add(ttk.Button(row, text=t("an_report"), command=lambda: self._open("md"), state="disabled"))
        self.b_folder = row.add(ttk.Button(row, text=t("an_folder"), command=lambda: self._open("dir"), state="disabled"))
        stat = ttk.Label(frm, textvariable=self.status, style="Muted.TLabel", justify="left")
        stat.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(2, 4))

        def wrap(e):
            stat.configure(wraplength=max(300, e.width - 30))
            about.configure(wraplength=max(300, e.width - 200))
        frm.bind("<Configure>", wrap, add="+")

        body = ttk.Panedwindow(frm, orient="horizontal")
        body.grid(row=5, column=0, columnspan=3, sticky="nsew")
        left = ttk.Frame(body)
        body.add(left, weight=0)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(left, columns=("state",), show="tree headings", height=9, selectmode="browse")
        self.tree.heading("#0", text=t("an_col"), anchor="w")
        self.tree.heading("state", text=t("an_state"), anchor="w")
        self.tree.column("#0", width=270, minwidth=160)
        self.tree.column("state", width=90, minwidth=60, stretch=False)
        fit_table(self.tree)
        ys = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        for k, a in REGISTRY.items():
            self.tree.insert("", "end", iid=k, text=a.title(), **row_mark(self.tree, False))
        self.tree.bind("<Button-1>", self._click)
        self.tree.bind("<space>", lambda _e: self.toggle(self.current()))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.show())
        self.box = ttk.LabelFrame(left, text=t("an_settings"), padding=6)
        self.box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.box.columnconfigure(1, weight=1)

        from ui import theme
        pal = theme.palette()
        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        body.add(right, weight=1)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self.text = tk.Text(right, height=8, wrap="word", relief="flat", bd=0, padx=6, pady=4, font="TkDefaultFont", bg=pal["surface"], fg=pal["ink"])
        self.text.tag_configure("h", font=fnt("TkDefaultFont", 11, "bold"))
        self.text.tag_configure("w", foreground=pal.get("warn", "#b45309"))
        self.text.tag_configure("m", foreground=pal["muted"])
        self.text.grid(row=0, column=0, sticky="ew")
        self.nb = ttk.Notebook(right)
        self.nb.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        self.plot_tab, self.table_tab = ttk.Frame(self.nb), ttk.Frame(self.nb)
        self.nb.add(self.plot_tab, text=t("an_plots"))
        self.nb.add(self.table_tab, text=t("an_tables"))
        self.tree.selection_set(next(iter(REGISTRY)))

    # ------------------------------------------------------------------------------------------------ file
    def _fill_files(self, path: str = "") -> None:
        self.choices = [(t("an_loaded", n=Path(path).name) if "trajectory" not in Path(path).name else t("an_file_n", n=Path(path).name), str(path))] if path else []
        self.choices += [c for c in job_files(self.project_dir) if c[1] != str(path)]
        self.file_cb.configure(values=[c[0] for c in self.choices])
        if self.choices:
            self.file_cb.current(0)
            self.after(10, lambda: self._load_no == 0 and self.load_file())
        else:
            self.status.set(t("an_no_file"))

    def path(self) -> str:
        k = self.file_cb.current()
        return self.choices[k][1] if 0 <= k < len(self.choices) else ""

    def set_file(self, path: str, wait: bool = False) -> None:
        self.choices = [(t("an_file_n", n=Path(path).name), str(path))] + [c for c in self.choices if c[1] != str(path)]
        self.file_cb.configure(values=[c[0] for c in self.choices])
        self.file_cb.current(0)
        self.load_file(wait)

    def pick(self) -> None:
        p = filedialog.askopenfilename(parent=self, filetypes=TYPES)
        if p:
            self.set_file(p)

    def on_drop(self, paths) -> None:
        for p in paths or ():
            if Path(p).is_file():
                self.set_file(p)
                break

    def load_file(self, wait: bool = False) -> None:
        path = self.path()
        if not path or self.busy:
            return
        self._load_no += 1
        no, lang, box = self._load_no, _lang(), {}
        self.traj = None
        self.status.set(t("an_loading"))

        def work():
            set_lang(lang)
            try:
                box["traj"] = load(path)
                box["set"] = templates.suggest(box["traj"])
            except Exception as exc:
                box["error"] = str(exc) or type(exc).__name__

        def done():
            if no != self._load_no:                                  # another file was chosen meanwhile
                return
            if "error" in box:
                self.status.set(t("an_failed", e=box["error"]))
                return
            tr = self.traj = box["traj"]
            self.first_var.set("1")
            self.last_var.set(str(len(tr)))
            self.every_var.set("1")
            self.dt_var.set(f"{tr.dt_fs:g}" if tr.time_known else "")
            self._clear_results()
            self.select_set(box["set"])
            from core.analysis.trajectory import formula
            name = next(x.title() for x in templates.TEMPLATES if x.key == box["set"])
            if len(tr) == 1:
                self.status.set(t("an_info_one", f=formula(tr.symbols), n=tr.natoms, s=name))
            else:
                d = t("an_dt_known", t=f"{tr.dt_fs:g}") if tr.time_known else t("an_dt_unknown")
                self.status.set(t("an_info", f=formula(tr.symbols), n=tr.natoms, k=len(tr), d=d, s=name))
        self._thread(work, done, wait)

    def _thread(self, work, done, wait: bool, tick=None) -> None:
        th = threading.Thread(target=work, daemon=True)
        th.start()
        if wait:
            th.join()
            done()
            return

        def poll():
            if not self.winfo_exists():
                self._stop.set()
                return
            if th.is_alive():
                if tick:
                    tick()
                self.after(100, poll)
            else:
                done()
        self.after(50, poll)

    # ------------------------------------------------------------------------------------------------ sets of analyses
    def _fill_sets(self) -> None:
        self.sets = templates.all_templates()
        self.set_cb.configure(values=[t("an_own", n=x.title()) if x.own else x.title() for x in self.sets])

    def select_set(self, key: str) -> None:
        for n, x in enumerate(self.sets):
            if x.key == key:
                self.set_cb.current(n)
                self.apply_set()

    def apply_set(self) -> None:
        k = self.set_cb.current()
        if k < 0:
            return
        s = self.sets[k]
        set_lang(_lang())
        self.about.set(s.about())
        self.b_delete.configure(state="normal" if s.own else "disabled")
        steps = templates.fitted(s, self.traj) if self.traj is not None else {a: {**REGISTRY[a].defaults(), **v} for a, v in s.steps.items()}
        for a in REGISTRY:
            self.on[a] = a in steps
            self.params[a] = dict(steps.get(a) or REGISTRY[a].defaults())
            self._mark(a)
        self.show()

    def save_set(self, name: str | None = None) -> None:
        steps = self.steps()
        if not steps:
            messagebox.showinfo(t("an_title"), t("an_none"), parent=self)
            return
        name = name or simpledialog.askstring(t("an_title"), t("an_save_ask"), parent=self)
        if not name or not name.strip():
            return
        try:
            f = templates.save_own(name, steps)
        except OSError as exc:
            messagebox.showerror(t("an_title"), str(exc), parent=self)
            return
        self._fill_sets()
        self.select_set("own:" + f.stem)

    def delete_set(self, ask: bool = True) -> None:
        k = self.set_cb.current()
        if k < 0 or not self.sets[k].own:
            return
        if ask and not messagebox.askyesno(t("an_title"), t("an_delete_ask", n=self.sets[k].title()), parent=self):
            return
        templates.delete_own(self.sets[k].key)
        self._fill_sets()
        self.select_set("general")

    def steps(self) -> dict:
        return {k: dict(self.params[k]) for k in REGISTRY if self.on[k]}

    # ------------------------------------------------------------------------------------------------ list and settings
    def _mark(self, k: str) -> None:
        self.tree.item(k, text=REGISTRY[k].title(), **row_mark(self.tree, self.on[k]))

    def _click(self, e):
        k = self.tree.identify_row(e.y)
        if k and self.tree.identify_column(e.x) == "#0" and str(self.tree.identify("element", e.x, e.y)).endswith("image"):
            self.toggle(k)

    def toggle(self, k: str):
        if k:
            self.on[k] = not self.on[k]
            self._mark(k)
        return "break"

    def current(self) -> str:
        s = self.tree.selection()
        return s[0] if s else ""

    def _settings(self, k: str) -> None:
        for c in self.box.winfo_children():
            c.destroy()
        a = REGISTRY[k]
        if not a.params:
            ttk.Label(self.box, text=t("an_no_settings"), style="Muted.TLabel").grid(row=0, column=0, sticky="w")
            return
        for n, p in enumerate(a.params):
            ttk.Label(self.box, text=p.label(), wraplength=190, justify="left").grid(row=n, column=0, sticky="w", pady=1)
            v = tk.StringVar(value=str(self.params[k].get(p.name, p.default)))
            v.trace_add("write", lambda *_a, k=k, n_=p.name, v=v: self.params[k].__setitem__(n_, v.get()))
            e = ttk.Entry(self.box, textvariable=v, width=14)
            e._var = v
            e.grid(row=n, column=1, sticky="ew", padx=(6, 0), pady=1)
            if p.hint():
                from ui.widgets import Tooltip
                Tooltip(e, p.hint())

        def back():
            self.params[k] = a.defaults()
            self._settings(k)
        ttk.Button(self.box, text=t("an_defaults"), command=back).grid(row=len(a.params), column=0, columnspan=2, sticky="w", pady=(4, 0))

    # ------------------------------------------------------------------------------------------------ run
    def run_one(self) -> None:
        k = self.current()
        if k:
            self.run(only=k)

    def run(self, wait: bool = False, only: str = "") -> None:
        if self.busy:
            return
        if self.traj is None:                                        # nothing chosen, still being read, or unreadable (said already)
            if not self.path():
                self.status.set(t("an_no_file"))
            return
        steps = {only: dict(self.params[only])} if only else self.steps()
        if not steps:
            self.status.set(t("an_none"))
            return
        try:
            first, every = max(1, int(self.first_var.get())), max(1, int(self.every_var.get()))
            last = int(self.last_var.get() or len(self.traj))
            raw = self.dt_var.get().strip().replace(",", ".")
            dt = float(raw) if raw else None
            if last < first or (dt is not None and dt <= 0):
                raise ValueError
        except ValueError:
            self.status.set(t("an_bad_number"))
            return
        from core.analysis.trajectory import Trajectory
        base = Trajectory(self.traj.frames, dt, self.traj.name)
        tr = base.cut(first - 1, last, every) if first <= len(base) else base
        lang, source, box = _lang(), self.path(), {}
        self.busy = True
        self._stop.clear()
        self._progress = (0.0, "")
        for b in (self.b_run, self.b_one):
            b.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.file_cb.configure(state="disabled")

        def work():
            try:
                res = runner.run(tr, steps, lang, lambda f, a: setattr(self, "_progress", (f, a)), self._stop.is_set)
                d = runner.report_dir(self.project_dir)
                box.update(res=res, saved=runner.save(d, tr, res, steps, lang, source))
            except Cancelled:
                box["stopped"] = True
            except Exception as exc:
                box["error"] = f"{type(exc).__name__}: {exc}"

        def tick():
            f, a = self._progress
            self.status.set(t("an_working", p=int(100 * f), a=a))

        def done():
            self.busy = False
            for b in (self.b_run, self.b_one):
                b.configure(state="normal")
            self.b_stop.configure(state="disabled")
            self.file_cb.configure(state="readonly")
            if "res" not in box:
                self.status.set(t("an_stopped") if "stopped" in box else t("an_failed", e=box.get("error", "")))
                return
            for k, _title, r, why in box["res"]:
                self.results[k] = (r, why)
                self.tree.set(k, "state", t("an_ok") if r is not None else t("an_not"))
            self.saved = box["saved"]
            good = sum(1 for x in box["res"] if x[2] is not None)
            self.status.set(t("an_done", k=good, m=len(box["res"]) - good, d=self.saved["dir"]))
            for b in (self.b_report, self.b_folder):
                b.configure(state="normal")
            if self.current() not in steps:
                self.tree.selection_set(next(iter(steps)))
            else:
                self.show(False)
        self._thread(work, done, wait, tick)

    def _clear_results(self) -> None:
        self.results = {}
        for k in REGISTRY:
            self.tree.set(k, "state", "")

    # ------------------------------------------------------------------------------------------------ result of the chosen analysis
    def show(self, settings: bool = True) -> None:
        k = self.current()
        if not k:
            return
        set_lang(_lang())
        a = REGISTRY[k]
        self.tree.see(k)
        if settings:
            self._settings(k)
        r, why = self.results.get(k, (None, ""))
        tx = self.text
        tx.configure(state="normal")
        tx.delete("1.0", "end")
        tx.insert("end", a.title() + "\n", "h")
        tx.insert("end", a.about() + "\n", "m")
        if r is None:
            tx.insert("end", why or t("an_not_run"), "w" if why else "m")
        else:
            tx.insert("end", shown("\n".join(r.lines)))
            for w in r.warnings:
                tx.insert("end", "\n⚠ " + shown(w), "w")
        n = len(r.lines) + 2 * len(r.warnings) + 2 if r is not None else 4
        tx.configure(state="disabled", height=min(12, max(4, n)))
        self.after_idle(self._fit_text)
        self._plots(r)
        self._tables(r)
        self.nb.select(self.plot_tab if r is None or r.plots else self.table_tab)

    def _fit_text(self) -> None:
        """Height from the lines as drawn (wrapped, larger heading), so that the last one is not cut."""
        try:
            tx = self.text
            tx.update_idletasks()
            px = tx.count("1.0", "end-1c", "update", "ypixels")
            px = px[0] if isinstance(px, tuple) else px
            line = tx.dlineinfo("2.0")
            if px and line:
                tx.configure(height=min(14, max(4, -(-(px + line[3]) // line[3]))))
        except (tk.TclError, IndexError):
            pass

    def _plots(self, r) -> None:
        for c in self.plot_tab.winfo_children():
            c.destroy()
        self.figure = None
        if r is None or not r.plots:
            return
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.figure import Figure
        from ui import theme
        pal = theme.palette()
        n = len(r.plots)
        cols = 1 if n == 1 else 2
        fig = Figure(figsize=(6, 3.4), dpi=92, facecolor=pal["surface"], layout="constrained")
        for i, p in enumerate(r.plots):
            ax = fig.add_subplot((n + cols - 1) // cols, cols, i + 1)
            ax.set_facecolor(pal["surface"])
            runner.draw(ax, p, pal["ink"], pal["muted"])
        decimals.figure(fig)
        cv = FigureCanvasTkAgg(fig, master=self.plot_tab)
        cv.draw()
        cv.get_tk_widget().pack(fill="both", expand=True)
        self.figure = fig

    def _tables(self, r) -> None:
        for c in self.table_tab.winfo_children():
            c.destroy()
        if r is None or not r.tables:
            return
        from ui.widgets import ScrollFrame
        sf = ScrollFrame(self.table_tab)
        sf.pack(fill="both", expand=True)
        for tb in r.tables:
            ttk.Label(sf.body, text=tb.title).pack(anchor="w", pady=(4, 2))
            hold = ttk.Frame(sf.body)
            hold.pack(fill="x")
            tv = ttk.Treeview(hold, columns=[str(i) for i in range(len(tb.columns))], show="headings", height=min(12, max(1, len(tb.rows))))
            for i, c in enumerate(tb.columns):
                tv.heading(str(i), text=c, anchor="w")
                tv.column(str(i), width=max(60, min(240, 14 + 8 * max([len(str(c))] + [len(str(q[i])) for q in tb.rows[:50]]))), anchor="w", stretch=(i == len(tb.columns) - 1))
            for q in tb.rows[:2000]:
                tv.insert("", "end", values=[shown(c) for c in q])
            tv.pack(side="top", fill="x")
            xs = ttk.Scrollbar(hold, orient="horizontal", command=tv.xview)
            tv.configure(xscrollcommand=xs.set)
            if len(tb.columns) > 7:
                xs.pack(side="top", fill="x")

    def _open(self, what: str) -> None:
        target = self.saved.get(what)
        if target:
            from ui.workbench.results_window import open_folder
            open_folder(str(target))
